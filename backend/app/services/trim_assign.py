"""Trims the ERP has assigned to each running JO ("Tiến độ > PL gán JO").

n8n reads the warehouse API (SM_ASSIGN, read only) every 2 hours for the JOs whose start sew is
45 days back to 21 days ahead, and pushes one compact document, kept (compressed) in zalo_state under KEY:
  luc : when n8n read it (local time text)        plan: the weekly plan file it took the JOs from
  jo  : [[jo, line, start, buyer, colours, status, source], ...] (the API has no colour: an item is assigned to the whole JO)
        source "bang" = line / colour / start / status from the bảng tiến độ (running_orders below), "plan" = weekly plan only
  ma  : {item_code: [category, description, uom, on hand qty of the item (all JOs)]}
  gan : [[index into jo, item_code, assigned_type, assigned, allocated, last increase, date of it], ...]
The API only lists items that still have stock, so "not assigned" may also mean "already issued".
"""

import base64
import json
import re
import zlib
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.services.zalo_alerts import state_get, state_set

KEY = "plgan:nguon"
NEW_DAYS = 3  # "Mới add" list: increases seen in the last 3 days
BACK_DAYS, AHEAD_DAYS = 45, 21  # running = start sew from 45 days back to 21 days ahead, not End pack
STATUS = {"chua_may": "Chưa may", "dang_may": "Đang may", "may_xong": "May xong"}
ITEM = re.compile(r"[0-9A-Z]{9,10}\.[A-Z]\d{4}")


def check(src: dict) -> str | None:
    """Reason to refuse a push, or None."""
    if not isinstance(src.get("jo"), list) or not isinstance(src.get("gan"), list) or not isinstance(src.get("ma"), dict):
        return "Thiếu jo / gan / ma"
    if len(src["jo"]) < 30:
        return f"Chỉ có {len(src['jo'])} JO - nghi đọc sai plan"
    n = len(src["jo"])
    for g in src["gan"]:
        if not (isinstance(g, list) and len(g) == 7 and isinstance(g[0], int) and 0 <= g[0] < n and g[1] in src["ma"]):
            return "Dòng gán không đúng dạng"
    return None


def save(db: Session, src: dict, now: datetime) -> None:
    raw = json.dumps({**src, "gui_luc": now.isoformat(timespec="minutes")}, ensure_ascii=False, separators=(",", ":")).encode()
    state_set(db, KEY, base64.b64encode(zlib.compress(raw, 9)).decode(), now)


def load(db: Session) -> dict | None:
    v = state_get(db, KEY)
    return json.loads(zlib.decompress(base64.b64decode(v))) if v else None


def _mau(jo: list) -> str:
    return jo[4] if len(jo) > 4 else ""


def _more(jo: list) -> dict:
    return {"mau": _mau(jo), "trang_thai": STATUS.get(jo[5], "") if len(jo) > 5 else "", "nguon": jo[6] if len(jo) > 6 else "plan"}


def running_orders(src: dict, today: date) -> dict:
    """Orders of the bảng tiến độ (cartons push, already merged with the weekly plan) for n8n: the running ones
    (not End pack, start sew in the window) and every JO it knows, so n8n keeps a plan-only JO only when unknown here."""
    lo, hi = (today - timedelta(days=BACK_DAYS)).isoformat(), (today + timedelta(days=AHEAD_DAYS)).isoformat()
    run, known = [], set()
    for o in src.get("don", []):
        known.add(o["jo"])
        if o["trang_thai"] != "xong" and o.get("start") and lo <= o["start"] <= hi:
            run.append({"jo": o["jo"], "line": str(o["line"]), "start": o["start"], "buyer": o.get("buyer") or "", "mau": o.get("mau") or [], "trang_thai": o["trang_thai"]})
    return {"chay": run, "bang": sorted(known)}


def _row(src: dict, g: list) -> dict:
    jo, ma = src["jo"][g[0]], src["ma"][g[1]]
    return {
        "line": jo[1], "jo": jo[0], **_more(jo), "start": jo[2], "buyer": jo[3], "ma": g[1], "nhom": ma[0], "mo_ta": ma[1], "dvt": ma[2],
        "ton_ma": ma[3], "loai_gan": g[2], "gan": g[3], "cap": g[4], "tang": g[5], "ngay_tang": g[6],
    }


def summary(src: dict, today: date) -> dict:
    """One line per JO + the items added in the last NEW_DAYS days."""
    since = (today - timedelta(days=NEW_DAYS - 1)).isoformat()
    per = [{"line": j[1], "jo": j[0], **_more(j), "start": j[2], "buyer": j[3], "so_ma": 0, "moi": 0} for j in src["jo"]]
    new = []
    for g in src["gan"]:
        per[g[0]]["so_ma"] += 1
        if g[6] and g[6] >= since:
            per[g[0]]["moi"] += 1
            new.append(_row(src, g))
    new.sort(key=lambda r: (r["ngay_tang"], r["jo"], r["ma"]), reverse=True)
    return {"luc": src.get("luc"), "plan": src.get("plan"), "gui_luc": src.get("gui_luc"), "so_ngay_moi": NEW_DAYS, "jo": per, "moi_add": new[:500]}


def items_of(src: dict, jo: str) -> list[dict]:
    ix = {j[0]: i for i, j in enumerate(src["jo"])}.get(jo.upper())
    if ix is None:
        return []
    return sorted((_row(src, g) for g in src["gan"] if g[0] == ix), key=lambda r: (r["nhom"], r["ma"]))


def search(src: dict, q: str, limit: int = 300) -> list[dict]:
    """Rows whose item code or description holds every word of q."""
    words = q.upper().split()
    if not words:
        return []
    hit = {c for c, m in src["ma"].items() if all(w in f"{c} {m[1]}".upper() for w in words)}
    return [_row(src, g) for g in src["gan"] if g[1] in hit][:limit]


def for_shortages(src: dict | None, rows: list[dict]) -> None:
    """Adds erp_gan to each Phụ liệu thiếu row: what the ERP has assigned of its item(s) to its JO(s) right now.
    None = the row names no full item code, or there is no push yet."""
    if not src:
        return
    ix = {j[0]: i for i, j in enumerate(src["jo"])}
    by = {}
    for g in src["gan"]:
        k = (g[0], g[1])
        by[k] = by.get(k, 0) + g[3]
    for r in rows:
        codes = ITEM.findall((r.get("code") or "").upper())
        jos = [ix[j] for j in r.get("ds_jo") or [] if j in ix]
        r["erp_gan"] = sum(by.get((j, c), 0) for j in jos for c in codes) if codes and jos else None
