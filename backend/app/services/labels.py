"""Đặt tem (label ordering) - status pushed from Duy's PC, announced by the Zalo bot.

Duy's "Sổ theo dõi đặt tem" tool (outside this repo) reads the weekly THV
PRODUCTION PLAN, every "bảng tiến độ" and the warehouse's label-printing system
(IN TEM NỘI BỘ), then pushes here each morning / when a new plan arrives / after
it ordered labels by itself. One order here = JO + colour + line, the unit one
label request (SRN) is made for. Labels must be ordered 5 days before Start sew
(the warehouse prints 2 days after the request).

Nothing is stored in new tables: the latest push is kept as JSON in zalo_state
(labels:summary / labels:due / labels:orders), like the bot's other notes.

The bot posts:
- once a working day, the orders whose label deadline is past / today / within
  3 days and still not ordered, grouped by the person keeping the order;
- every push that reports SRNs the tool just ordered by itself.

MUJI has its own n8n run and keys (labels:muji:*): same posts, but "due" holds only
what n8n could not order by itself, with the reason in can_xem."""

import json
import re
from collections import defaultdict
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.services.close_order import holiday_set
from app.services.zalo_alerts import dm, is_working_day, post, short_line, state_get, state_set

KEY_SUMMARY = "labels:summary"
KEY_DUE = "labels:due"
KEY_ORDERS = "labels:orders"
KEY_MUJI = "labels:muji:orders"
KEY_MUJI_DUE = "labels:muji:due"
KEY_MUJI_SBD = "labels:muji:sbd_sent"
SBD_LIMIT = 15
PER_OWNER_LIMIT = 8
NO_OWNER = "Chưa rõ người phụ trách"
LEVEL_ORDER = {"QUÁ HẠN": 0, "HÔM NAY": 1, "SẮP HẠN": 2}


def _load(db: Session, key: str, default):
    raw = state_get(db, key)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return default


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def ingest(db: Session, payload, now: datetime) -> dict:
    state_set(db, KEY_SUMMARY, json.dumps(payload.summary, ensure_ascii=False), now)
    state_set(db, KEY_DUE, json.dumps(payload.due, ensure_ascii=False), now)
    state_set(db, KEY_ORDERS, json.dumps(payload.orders, ensure_ascii=False), now)
    state_set(db, "labels:received", now.isoformat(timespec="minutes"), now)
    ctn = getattr(payload, "ctn_rows", None) or []
    if ctn:
        cartons_from_warehouse(db, now, ctn)
    return {"orders": len(payload.orders), "due": len(payload.due), "new_srn": len(payload.new_srn), "ctn_srn": len(ctn)}


# ----------------------------------------------------------------- texts

def _order_label(o: dict) -> str:
    return f"L{short_line(str(o.get('line') or '?'))} {o.get('jo', '?')} {o.get('color', '')}".strip()


def _due_bullet(o: dict) -> str:
    days = o.get("con_ngay")
    level = o.get("muc") or ""
    if level == "QUÁ HẠN" and isinstance(days, int):
        when = f"quá hạn {-days} ngày"
    elif level == "HÔM NAY":
        when = "hạn hôm nay"
    elif isinstance(days, int):
        when = f"còn {days} ngày"
    else:
        when = level.lower()
    start = _day(o.get("start_sew"))
    extra = f", Start sew {dm(start)}" if start else ""
    return f"• {_order_label(o)} – {when}{extra}"


def due_text(due: list[dict], today: date) -> str | None:
    if not due:
        return None
    count = {k: sum(1 for o in due if o.get("muc") == k) for k in LEVEL_ORDER}
    head = [
        f"🏷️ Đặt tem hôm nay ({dm(today)}): {len(due)} đơn cần đặt (JO + màu + line)",
        f"🔴 Quá hạn {count['QUÁ HẠN']} • 🟠 Hạn hôm nay {count['HÔM NAY']} • 🟡 Sắp hạn {count['SẮP HẠN']}",
    ]
    by_owner: dict[str, list[dict]] = defaultdict(list)
    for o in due:
        by_owner[o.get("nguoi_phu_trach") or NO_OWNER].append(o)
    blocks = []
    for owner, items in sorted(by_owner.items(), key=lambda kv: (kv[0] == NO_OWNER, -len(kv[1]), kv[0])):
        items.sort(key=lambda o: (LEVEL_ORDER.get(o.get("muc"), 9), o.get("con_ngay") or 0))
        title = f"{owner} ơi ({len(items)}):" if owner != NO_OWNER else f"{NO_OWNER} ({len(items)}):"
        lines = [title] + [_due_bullet(o) for o in items[:PER_OWNER_LIMIT]]
        if len(items) > PER_OWNER_LIMIT:
            lines.append(f"… và {len(items) - PER_OWNER_LIMIT} đơn nữa")
        blocks.append("\n".join(lines))
    tail = "Tag bot: \"tem <JO>\" để xem đơn đã đặt chưa."
    return "\n".join(head) + "\n\n" + "\n\n".join(blocks) + "\n\n" + tail


def muji_due_text(due: list[dict], today: date) -> str | None:
    if not due:
        return None
    by_owner: dict[str, list[dict]] = defaultdict(list)
    for o in due:
        by_owner[o.get("nguoi_phu_trach") or NO_OWNER].append(o)
    blocks = [f"⚠️ Tem MUJI cần xem ({dm(today)}): {len(due)} mục chưa tự đặt được"]
    for owner, items in sorted(by_owner.items(), key=lambda kv: (kv[0] == NO_OWNER, kv[0])):
        items.sort(key=lambda o: o.get("start_sew") or "")
        lines = [f"{owner} ơi ({len(items)}):" if owner != NO_OWNER else f"{NO_OWNER} ({len(items)}):"]
        for o in items[:PER_OWNER_LIMIT]:
            head = f"{_order_label(o)}, Start sew {dm(_day(o.get('start_sew')))}: " if o.get("jo") else ""
            lines.append(f"• {head}{str(o.get('can_xem') or '')[:200]}")
        if len(items) > PER_OWNER_LIMIT:
            lines.append(f"… và {len(items) - PER_OWNER_LIMIT} mục nữa")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def muji_sbd_text(items: list[dict]) -> str | None:
    """Problems in the 'SBĐ MUJI' size-split files, worded for the people who upload them."""
    if not items:
        return None
    lines = [f"📄 File chia size MUJI (thư mục SBĐ MUJI) cần sửa - máy chưa đặt tem được ({len(items)}):"]
    for o in items[:SBD_LIMIT]:
        who = f" [{o['nguoi_phu_trach']}]" if o.get("nguoi_phu_trach") else ""
        lines.append(f"• {str(o.get('tin') or '')[:300]}{who}")
    if len(items) > SBD_LIMIT:
        lines.append(f"… và {len(items) - SBD_LIMIT} mục nữa")
    lines.append("Sửa file xong thì lượt sau (mỗi tiếng 9h30-16h30) máy tự đặt.")
    return "\n".join(lines)


def new_srn_text(new_srn: list[dict], kind: str = "in tem", limit: int = 30) -> str | None:
    if not new_srn:
        return None
    lines = [f"✅ Đã tự đặt {len(new_srn)} SRN {kind} (kho in sau 2 ngày):"]
    for s in new_srn[:limit]:
        rows = f", {s['so_dong']} dòng" if s.get("so_dong") else ""
        lines.append(f"• {_order_label(s)} → {s.get('request_code', '?')}{rows}")
    if len(new_srn) > limit:
        lines.append(f"… và {len(new_srn) - limit} SRN nữa")
    return "\n".join(lines)


# ------------------------------------------------------------- triggers

def after_label_ingest(db: Session, now: datetime, new_srn: list[dict]) -> None:
    text = new_srn_text(new_srn)
    if text:
        post(db, text)
    today = now.date()
    warn_line_changes(db, now)
    key = f"labels:due:{today.isoformat()}"
    if is_working_day(today, holiday_set(db)) and state_get(db, key) is None:
        text = due_text(_load(db, KEY_DUE, []), today)
        if text:
            post(db, text)
        state_set(db, key, "sent" if text else "none", now)


def ingest_muji(db: Session, payload, now: datetime) -> dict:
    state_set(db, KEY_MUJI, json.dumps(payload.orders, ensure_ascii=False), now)
    state_set(db, KEY_MUJI_DUE, json.dumps(payload.due, ensure_ascii=False), now)
    return {"orders": len(payload.orders), "due": len(payload.due), "new_srn": len(payload.new_srn)}


def after_muji_ingest(db: Session, now: datetime, new_srn: list[dict], sbd: list[dict] | None = None) -> None:
    text = new_srn_text(new_srn, "tem MUJI", limit=60)
    if text:
        post(db, text)
    # SBĐ file problems: posted at once (any run, any day), each problem once while it lasts.
    # Only the problems of this run are kept, so a fixed problem that comes back is posted again.
    current = {str(o["khoa"]): str(o.get("tin") or "") for o in (sbd or []) if o.get("khoa")}
    sent = _load(db, KEY_MUJI_SBD, {})
    fresh = [o for o in (sbd or []) if o.get("khoa") and sent.get(str(o["khoa"])) != current[str(o["khoa"])]]
    text = muji_sbd_text(fresh)
    if text:
        post(db, text)
    if current != sent:
        state_set(db, KEY_MUJI_SBD, json.dumps(current, ensure_ascii=False), now)
    today = now.date()
    warn_line_changes(db, now)
    key = f"labels:muji:due:{today.isoformat()}"
    if is_working_day(today, holiday_set(db)) and state_get(db, key) is None:
        text = muji_due_text(_load(db, KEY_MUJI_DUE, []), today)
        if text:
            post(db, text)
        state_set(db, key, "sent" if text else "none", now)


# -------------------------------------------------------------- answers

def answer(db: Session, term: str | None, today: date) -> str:
    summary = _load(db, KEY_SUMMARY, {})
    if not summary:
        return "Chưa có dữ liệu đặt tem trên web."
    if not term:
        due = _load(db, KEY_DUE, [])
        counts = summary.get("theo_trang_thai") or {}
        when = summary.get("cap_nhat_luc", "?")
        lines = [
            f"🏷️ Đặt tem (cập nhật {when}, {summary.get('plan', '')}):",
            f"• Tổng {summary.get('tong_don', 0)} đơn: " + ", ".join(f"{k.lower()} {v}" for k, v in counts.items()),
        ]
        if due:
            lines.append("")
            lines.append(due_text(due, today) or "")
        else:
            lines.append("• Không có đơn nào đến hạn đặt tem trong 3 ngày tới.")
        muji = muji_due_text(_load(db, KEY_MUJI_DUE, []), today)
        if muji:
            lines += ["", muji]
        moved = line_change_text(current_line_changes(db, today))
        if moved:
            lines += ["", moved]
        return "\n".join(lines).strip()
    t = term.upper().replace(" ", "")
    found = [o for o in _load(db, KEY_ORDERS, []) + _load(db, KEY_MUJI, []) if t in str(o.get("jo", "")).upper()]
    if not found:
        return f"Không thấy JO \"{term}\" trong sổ đặt tem (chỉ có đơn ở line số trong plan tuần)."
    out = []
    for o in sorted(found, key=lambda x: (x.get("jo", ""), x.get("color", ""), x.get("line", "")))[:20]:
        status = o.get("trang_thai") or "?"
        if status.startswith("ĐÃ ĐẶT") or status.startswith("CHUNG"):
            day = _day(o.get("ngay_dat"))
            srn = f" · {o['ma_srn']}" + (f" ({o['tt_srn']})" if o.get("tt_srn") else "") if o.get("ma_srn") else ""
            detail = f"{status}" + (f" {dm(day)}" if day else "") + srn
        else:
            han = _day(o.get("han_dat"))
            detail = f"{status} – hạn đặt {dm(han)}" if han else status
        owner = f" ({o['nguoi_phu_trach']})" if o.get("nguoi_phu_trach") else ""
        out.append(f"• {_order_label(o)}{owner}: {detail}")
        if o.get("can_xem"):
            out.append(f"  ⚠️ {o['can_xem'][:150]}")
    if len(found) > 20:
        out.append(f"… và {len(found) - 20} dòng nữa")
    return "\n".join(out)


# ------------------------------------------------------- carton labels

KEY_CARTONS = "labels:cartons"
CARTON_LIMIT = 25


def _carton_label(c: dict) -> str:
    line = f"L{short_line(str(c.get('line')))} " if c.get("line") else ""
    tu, den = c.get("tu_thung"), c.get("den_thung")
    thung = f"thùng {tu}" if tu == den else f"thùng {tu}–{den}"
    return f"{line}{c.get('lpo', '?')} {c.get('jo', '?')} {c.get('color', '')} {thung}".replace("  ", " ")


def carton_text(can_dat: list[dict], da_dat: list[dict], can_xem: list[dict]) -> str | None:
    """Tem thùng CT (SRN CTN) from a new pre-packing list in 'PrePKL CT - NEW'."""
    if not (can_dat or da_dat or can_xem):
        return None
    blocks = []
    if da_dat:
        lines = [f"✅ Đã tự đặt {len(da_dat)} SRN tem thùng:"]
        lines += [f"• {_carton_label(c)} → {c.get('request_code', '?')}" for c in da_dat[:CARTON_LIMIT]]
        blocks.append("\n".join(lines))
    if can_dat:
        ngay = _day(can_dat[0].get("ngay_can"))
        lines = [f"📦 Pre-PKL CT mới - {len(can_dat)} SRN tem thùng cần đặt (SRN CTN, tem/thùng 1"
                 + (f", ngày cần {dm(ngay)}" if ngay else "") + "):"]
        lines += [f"• {_carton_label(c)}" for c in can_dat[:CARTON_LIMIT]]
        if len(can_dat) > CARTON_LIMIT:
            lines.append(f"… và {len(can_dat) - CARTON_LIMIT} SRN nữa")
        blocks.append("\n".join(lines))
    if can_xem:
        lines = [f"⚠️ Pre-PKL cần xem lại ({len(can_xem)}) - chưa đặt tem thùng:"]
        for c in can_xem[:CARTON_LIMIT]:
            lines.append(f"• {c.get('lpo', '?')} {c.get('jo', '?')} {c.get('color', '')}: {c.get('ly_do', '')}".replace("  ", " "))
        if len(can_xem) > CARTON_LIMIT:
            lines.append(f"… và {len(can_xem) - CARTON_LIMIT} mục nữa")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def ingest_cartons(db: Session, payload, now: datetime) -> dict:
    state_set(db, KEY_CARTONS, json.dumps({"at": now.isoformat(timespec="minutes"), "can_dat": payload.can_dat,
                                           "da_dat": payload.da_dat, "can_xem": payload.can_xem}, ensure_ascii=False), now)
    return {"can_dat": len(payload.can_dat), "da_dat": len(payload.da_dat), "can_xem": len(payload.can_xem)}


def after_carton_ingest(db: Session, now: datetime, payload) -> None:
    remember_cartons(db, now, payload.da_dat)
    text = carton_text(payload.can_dat, payload.da_dat, payload.can_xem)
    if text:
        post(db, text)
    warn_line_changes(db, now)


# ------------------------------------------- labels sent to an old line
# The plan moves orders between lines every week. Labels already ordered stay
# with the line they were ordered for, so when the plan moves an order the
# labels are printed for / delivered to the wrong line. The ledger marks such
# a regular-label order with "tem đặt cho line X, plan giờ ở line Y -> chuyển
# tem" (same words from the PC tool and from n8n); carton-label SRNs are kept
# here and compared with the plan line of their JO + colour. Each case is
# posted to the group once, while the order has not started sewing.

KEY_CARTON_HISTORY = "labels:cartons:history"
KEY_LINE_SENT = "labels:line_change:sent"
CARTON_HISTORY_DAYS = 60
_MOVED = re.compile(r"tem đặt cho line\s*([0-9][0-9 ,/]*?)\s*,\s*plan giờ ở line\s*0*([0-9]+)")


def _ln(value) -> str:
    """'27AB' / '027' / 27 -> '27' (line number only)."""
    m = re.match(r"\s*0*(\d+)", str(value or ""))
    return m.group(1) if m else ""


def remember_cartons(db: Session, now: datetime, da_dat: list[dict]) -> None:
    if not da_dat:
        return
    hist = _load(db, KEY_CARTON_HISTORY, [])
    have = {h.get("request_code") for h in hist}
    for c in da_dat:
        if c.get("request_code") and c["request_code"] not in have:
            hist.append({k: c.get(k) for k in ("request_code", "line", "lpo", "jo", "color", "tu_thung", "den_thung")}
                        | {"at": now.date().isoformat()})
    limit = date.fromordinal(now.date().toordinal() - CARTON_HISTORY_DAYS).isoformat()
    hist = [h for h in hist if str(h.get("at", "")) >= limit]
    state_set(db, KEY_CARTON_HISTORY, json.dumps(hist, ensure_ascii=False), now)


def cartons_from_warehouse(db: Session, now: datetime, rows: list[dict]) -> None:
    """Rows of the warehouse table 'SRN CTN (tem thùng)' (one row per carton) -> one entry per
    SRN (request_code + line + LPO + JO + colour), requested in the last CARTON_HISTORY_DAYS days.
    This list is complete (SRNs made by n8n and by hand), so it replaces the remembered one."""
    limit = date.fromordinal(now.date().toordinal() - CARTON_HISTORY_DAYS).isoformat()
    groups: dict[tuple, dict] = {}
    for r in rows:
        day = str(r.get("request_date") or r.get("d") or "")[:10]
        if day and day < limit:
            continue
        code = r.get("request_code") or r.get("c")
        line, lpo = r.get("line") or r.get("l"), r.get("lpo")
        jo, color = r.get("jo_no") or r.get("jo"), r.get("color") or r.get("col")
        if not (line and jo and color):
            continue
        try:
            n = int(float(r.get("carton_no") or r.get("n") or 0))
        except (TypeError, ValueError):
            n = 0
        g = groups.setdefault((code, str(line), lpo, jo, color),
                              {"request_code": code, "line": str(line), "lpo": lpo, "jo": jo, "color": color,
                               "tu_thung": n, "den_thung": n, "at": day or now.date().isoformat()})
        if n:
            g["tu_thung"] = min(g["tu_thung"] or n, n)
            g["den_thung"] = max(g["den_thung"], n)
    state_set(db, KEY_CARTON_HISTORY, json.dumps(list(groups.values()), ensure_ascii=False), now)


def line_changes(orders: list[dict], cartons: list[dict], today: date) -> list[dict]:
    """Ordered labels whose line is no longer the plan line, for orders not yet sewing."""
    plan: dict[str, list[dict]] = defaultdict(list)
    for o in orders:
        plan[f"{o.get('jo')}|{o.get('color')}"].append(o)
    out = []
    for o in orders:
        m = _MOVED.search(o.get("can_xem") or "")
        start = _day(o.get("start_sew"))
        if not m or (start and start < today):
            continue
        old = "/".join(x for x in (_ln(t) for t in re.split(r"[ ,/]+", m.group(1))) if x)
        out.append({"key": f"tem|{o.get('jo')}|{o.get('color')}|{old}>{_ln(o.get('line'))}", "kind": "tem thường",
                    "jo": o.get("jo"), "color": o.get("color"), "old": old, "new": _ln(o.get("line")),
                    "owner": o.get("nguoi_phu_trach"), "start": start, "srn": o.get("ma_srn")})
    for c in cartons:
        os_ = plan.get(f"{c.get('jo')}|{c.get('color')}") or []
        lines = sorted({_ln(o.get("line")) for o in os_} - {""}, key=lambda x: int(x))
        if not lines or not _ln(c.get("line")) or _ln(c.get("line")) in lines:
            continue
        starts = [d for d in (_day(o.get("start_sew")) for o in os_) if d]
        start = min(starts) if starts else None
        if start and start < today:
            continue
        new = "/".join(lines)
        owner = next((o.get("nguoi_phu_trach") for o in os_ if o.get("nguoi_phu_trach")), None)
        out.append({"key": f"thung|{c.get('request_code')}|{c.get('lpo')}|{c.get('jo')}|{c.get('color')}|{_ln(c.get('line'))}>{new}",
                    "kind": "tem thùng",
                    "jo": c.get("jo"), "color": c.get("color"), "old": _ln(c.get("line")), "new": new,
                    "owner": owner, "start": start, "srn": c.get("request_code"),
                    "thung": f"{c.get('lpo', '')} thùng {c.get('tu_thung')}–{c.get('den_thung')}"})
    out.sort(key=lambda x: (x["start"] or date.max, x["jo"] or "", x["color"] or ""))
    return out


def line_change_text(items: list[dict]) -> str | None:
    if not items:
        return None
    head = f"⚠️ Tem về SAI LINE - plan đã đổi line ({len(items)}). Nhờ kho chuyển tem sang line mới, hoặc sang line cũ nhận:"
    by_owner: dict[str, list[dict]] = defaultdict(list)
    for x in items:
        by_owner[x["owner"] or NO_OWNER].append(x)
    blocks = []
    for owner, xs in sorted(by_owner.items(), key=lambda kv: (kv[0] == NO_OWNER, kv[0])):
        lines = [f"{owner} ơi ({len(xs)}):" if owner != NO_OWNER else f"{NO_OWNER} ({len(xs)}):"]
        for x in xs[:PER_OWNER_LIMIT * 2]:
            what = f"{x['kind']}" + (f" {x['thung']}" if x.get("thung") else "")
            srn = f" · {x['srn']}" if x.get("srn") else ""
            start = f" (Start sew {dm(x['start'])})" if x.get("start") else ""
            lines.append(f"• {x['jo']} {x['color']}: {what} đặt L{x['old']} → plan giờ L{x['new']}{start}{srn}")
        if len(xs) > PER_OWNER_LIMIT * 2:
            lines.append(f"… và {len(xs) - PER_OWNER_LIMIT * 2} mục nữa (tag bot \"tem\")")
        blocks.append("\n".join(lines))
    return head + "\n\n" + "\n\n".join(blocks)


def current_line_changes(db: Session, today: date) -> list[dict]:
    return line_changes(_load(db, KEY_ORDERS, []) + _load(db, KEY_MUJI, []), _load(db, KEY_CARTON_HISTORY, []), today)


def warn_line_changes(db: Session, now: datetime) -> None:
    """Post the cases not posted before (each case once)."""
    items = current_line_changes(db, now.date())
    sent = set(_load(db, KEY_LINE_SENT, []))
    new = [x for x in items if x["key"] not in sent]
    if not new:
        return
    if post(db, line_change_text(new)):
        keep = {x["key"] for x in items}                       # forget cases that are gone (sewn / fixed)
        state_set(db, KEY_LINE_SENT, json.dumps(sorted((sent & keep) | {x["key"] for x in new}), ensure_ascii=False), now)
