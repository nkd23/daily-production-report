"""Carton status of every order ("Tiến độ > Thùng").

Duy's PC reads the Excel files and pushes them as one document, kept (compressed) in zalo_state under KEY:
  don  : orders per JO + line (bảng tiến độ + weekly plan; finished orders only keep jo/line/buyer/pic/trang_thai)
  file : the carton file (CanhBaoDinhMucThung): jo, ma, xac_nhan, cap_nhat, cach_tinh
  loi  : files that could not be read
Levels are worked out here, with the shortages Finishing has open on this web at that moment.
"""

import base64
import io
import json
import re
import zlib
from collections import defaultdict
from datetime import date, datetime, timedelta

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.services.shortages import CARTON_TYPES, safe_cell
from app.services.zalo_alerts import state_get, state_set

KEY = "thung:nguon"
RED_DAYS, YELLOW_DAYS = 2, 7  # days before start sew
DEAD_DAYS = 45  # not finished this many days after its start sew = a dead row of the tracker
SCHEDULE_DAYS = 14


def save(db: Session, src: dict, now: datetime) -> None:
    # ~1 MB of JSON read on every page view: compressed, it stays small on the database's traffic quota.
    raw = json.dumps({**src, "gui_luc": now.isoformat(timespec="minutes")}, ensure_ascii=False).encode()
    state_set(db, KEY, base64.b64encode(zlib.compress(raw)).decode(), now)


def load(db: Session) -> dict | None:
    v = state_get(db, KEY)
    return json.loads(zlib.decompress(base64.b64decode(v))) if v else None


def is_running(o: dict, today: date) -> bool:
    return o["trang_thai"] != "xong" and bool(o["start"]) and o["start"] >= (today - timedelta(days=DEAD_DAYS)).isoformat()


def packed_jos(src: dict | None) -> set[str]:
    states = defaultdict(set)
    for o in (src or {}).get("don", []):
        states[o["jo"]].add(o["trang_thai"])
    return {jo for jo, s in states.items() if s == {"xong"}}


def _n(v) -> str:
    return f"{v:,.0f}".replace(",", ".")


def level(o: dict, cartons: list[dict], reported: list[dict], today: date) -> dict:
    """do / vang / theo_doi (short), du (enough), chua_co_so (no arrival figure).

    "Đã cấp" in the carton file is what the line has drawn, NOT what has arrived, so it never counts as a shortage."""
    why, due = [], []
    for t in cartons:
        if t["da_ve"] is not None and t["da_ve"] < t["demand"]:
            why.append(f"{t['loai']}: cần {_n(t['demand'])}, đã về {_n(t['da_ve'])}, thiếu {_n(t['demand'] - t['da_ve'])}")
            due.append(t["ngay_ve"])
    for p in reported:
        if p["con_thieu"] > 0:
            why.append(f"Fin báo thiếu {p['loai'].lower()} {p['code'] or '(chưa ghi mã)'}: còn {_n(p['con_thieu'])}")
            due.append(p["ngay_ve"])
    if not why:
        known = any(t["loai"] == "Thùng" for t in cartons) and all(t["da_ve"] is not None for t in cartons)
        return {"muc": "du" if known else "chua_co_so", "ly_do": []}
    days = (date.fromisoformat(o["start"]) - today).days
    late = [v for v in due if v and v > o["start"]] if o["trang_thai"] == "chua_may" else []
    if late:
        why.append(f"Dự kiến về {date.fromisoformat(max(late)):%d/%m}, sau ngày vào may")
    urgent = o["trang_thai"] != "chua_may" or days <= RED_DAYS or late
    return {"muc": "do" if urgent else "vang" if days <= YELLOW_DAYS else "theo_doi", "ly_do": why}


def for_line(reported: list[dict], line: str, lines: set[str]) -> list[dict]:
    """A shortage reported by one of the lines sewing the JO belongs to that line only; otherwise to all of them."""
    out = []
    for p in reported:
        own = {x.lstrip("0") for x in re.findall(r"\d+", p["line"] or "")} & lines
        if not own or line in own:
            out.append(p)
    return out


def view(src: dict, shortages: list[dict], today: date) -> dict:
    f = src["file"]
    by_jo, codes, short, where = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(set)
    for t in f["jo"]:
        by_jo[t["jo"]].append(t)
    for t in f["ma"]:
        codes[t["jo"], t["loai"]].append(t)
    for p in shortages:
        if p["loai"] in CARTON_TYPES and p["trang_thai"] != "Đủ":
            for jo in p["ds_jo"]:
                short[jo].append(p)
    for o in src["don"]:
        where[o["jo"]].add((int(o["line"]), o["pic"]))
    last, orders = (today + timedelta(days=SCHEDULE_DAYS - 1)).isoformat(), []
    for o in src["don"]:
        if is_running(o, today):
            reported = for_line(short.get(o["jo"], []), o["line"], {str(x) for x, _ in where[o["jo"]]})
            o = {**o, **level(o, by_jo.get(o["jo"], []), reported, today)}
            if o["muc"] in ("do", "vang", "theo_doi") or (o["trang_thai"] == "chua_may" and o["start"] <= last):
                orders.append(o)
    orders.sort(key=lambda o: (o["start"], int(o["line"])))
    demand = [
        {**t, "line": [str(x) for x, _ in sorted(where[jo])], "pic": sorted({p for _, p in where[jo] if p}), "chi_tiet": codes[jo, t["loai"]]}
        for jo, rows in by_jo.items()
        for t in rows
    ]
    return {
        "hom_nay": today.isoformat(), "gui_luc": src["gui_luc"], "cap_nhat": f["cap_nhat"], "cach_tinh": f["cach_tinh"], "loi": src.get("loi", []),
        "co_so_ve": any(t["da_ve"] is not None for t in demand), "don": orders, "dinh_muc": demand, "ct": ct_surplus(src, shortages),
    }


# ---------- Charles Tyrwhitt: every order uses the same 3 sizes, so what a packed order left over can go to a short one.
# Suffix of 9230000320.Axxxx -> size; the same size exists under three code families.
SIZES = {"68 x 35.5 x 33": ("0020", "0041", "0044"), "68 x 35.5 x 18": ("0021", "0042", "0045"), "45.8 x 35.3 x 17.75": ("0022", "0043", "0046")}
SIZE_OF = {suffix: k for k, group in SIZES.items() for suffix in group}
NOT_DONE = {"chua_may": "chưa may", "dang_may": "đang may", "may_xong": "may xong, đang đóng gói"}


def ct_suffix(code) -> str | None:
    """'9230000320.A0022' -> '0022' (also the common typo 9320000320)."""
    m = re.search(r"9[23]{2}0000320\W*A(\d{4})", str(code or "").upper())
    return m[1] if m and m[1] in SIZE_OF else None


def is_ct(buyer) -> bool:
    return str(buyer or "").strip().upper().startswith("CHA")  # not "CT", which would take Tendam (CTF)


def take(need: float, suffix: str, stock: list[dict]) -> list[dict]:
    """Take `need` cartons from `stock` (its numbers go down). Same code first; one order that covers everything beats several."""
    out = []
    while need > 0:
        left = [x for x in stock if x["sl"] > 0]
        if not left:
            break
        same = [x for x in left if x["duoi"] == suffix] or left
        enough = [x for x in same if x["sl"] >= need]
        x = min(enough, key=lambda x: x["sl"]) if enough else max(same, key=lambda x: x["sl"])
        n = min(need, x["sl"])
        x["sl"] -= n
        need -= n
        out.append({"jo": x["jo"], "line": x["line"], "ma": x["ma"], "sl": n, "khac_ma": x["duoi"] != suffix})
    return out


def ct_surplus(src: dict, shortages: list[dict]) -> dict:
    """Surplus of a packed order = demand - "đã cấp" (what the lines drew), per item code."""
    f, where = src["file"], defaultdict(list)
    for o in src["don"]:
        where[o["jo"]].append(o)

    def place(jo):
        ds = sorted(where.get(jo, []), key=lambda o: int(o["line"]))
        return {"line": [o["line"] for o in ds], "pic": sorted({o["pic"] for o in ds if o["pic"]})}

    def not_packed(jo):
        """Why the tracker does not agree that the JO is packed; '' when it does."""
        if jo not in where:
            return "Không có trong bảng tiến độ"
        ds = [o for o in where[jo] if o["trang_thai"] != "xong"]
        return "Bảng tiến độ chưa End pack: " + ", ".join(f"line {o['line']} {NOT_DONE[o['trang_thai']]}" for o in ds) if ds else ""

    codes = defaultdict(list)
    for m in f["ma"]:
        if m["loai"] == "Thùng" and ct_suffix(m["ma"]):
            codes[m["jo"]].append({"duoi": ct_suffix(m["ma"]), "ma": m["ma"], "sl": max(0, (m["demand"] or 0) - (m["cap"] or 0))})

    # orders short of cartons (Finishing's reports, order not packed yet)
    short, short_jos = [], set()
    for p in shortages:
        if p["loai"] != "Thùng" or p["trang_thai"] == "Đủ" or p["con_thieu"] <= 0:
            continue
        open_jos, d = [jo for jo in p["ds_jo"] if not_packed(jo)], ct_suffix(p["code"])
        if not (d or any(is_ct(o["buyer"]) for jo in p["ds_jo"] for o in where.get(jo, []))) or (p["ds_jo"] and not open_jos):
            continue
        short_jos.update(open_jos)
        short.append({
            "id": p["id"], "jo": p["jo"], "line": p["line"], "ngay_bao": p["ngay_bao"], "ngay_can": p["ngay_can"], "ghi_chu": p["ghi_chu"],
            "ma": p["code"], "duoi": d, "kich": SIZE_OF.get(d), "sl": p["con_thieu"],
            "cua_minh": sum(m["sl"] for jo in open_jos for m in codes.get(jo, []) if SIZE_OF[m["duoi"]] == SIZE_OF.get(d)),
        })
    short.sort(key=lambda x: (x["kich"] is None, x["ngay_can"] or x["ngay_bao"] or "", x["id"]))

    # packed orders with cartons left
    left = []
    for t in f["jo"]:
        jo = t["jo"]
        if t["loai"] != "Thùng" or not is_ct(t["khach"]) or jo in short_jos:
            continue
        file_done, reason = "xong" in (t["tinh_trang"] or "").lower(), not_packed(jo)
        if not file_done and reason:
            continue
        ms = [m for m in codes.get(jo, []) if m["sl"] > 0]
        if ms:
            left.append({
                "jo": jo, "bpod": t["bpod"], **place(jo), "ma": ms, "tong": sum(m["sl"] for m in ms),
                "kich": {k: sum(m["sl"] for m in ms if SIZE_OF[m["duoi"]] == k) for k in SIZES},
                "kiem": reason or ("" if file_done else "File thùng còn ghi đang đóng gói"),
            })
    left.sort(key=lambda x: (bool(x["kiem"]), -x["tong"], x["jo"]))

    sure, stock = [x for x in left if not x["kiem"]], defaultdict(list)
    for x in sure:
        for m in x["ma"]:
            stock[SIZE_OF[m["duoi"]]].append({**m, "jo": x["jo"], "line": x["line"]})
    for x in short:
        x["lay"] = take(x["sl"], x["duoi"], stock[x["kich"]]) if x["kich"] else []
        x["chua_co"] = x["sl"] - sum(y["sl"] for y in x["lay"])
    return {
        "du": left, "thieu": short,
        "tong": [
            {"kich": k, "ma": "A" + SIZES[k][0], "du": sum(x["kich"][k] for x in sure), "so_don": sum(x["kich"][k] > 0 for x in sure),
             "thieu": sum(x["sl"] for x in short if x["kich"] == k)}
            for k in SIZES
        ],
        "kiem_lai": [{**x, **place(x["jo"])} for x in f["xac_nhan"] if is_ct(x["khach"]) and x["jo"] not in short_jos and not not_packed(x["jo"])],
    }


def _sheet(ws, cols: list[tuple[str, int]], rows: list[list], fills: list | None = None) -> None:
    ws.append([t for t, _ in cols])
    for i, (_, width) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for i, r in enumerate(rows):
        ws.append([safe_cell(x) for x in r])
        for c in ws[ws.max_row]:
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(c.value, date):
                c.number_format = "dd/mm/yyyy"
            if fills and fills[i]:
                c.fill = PatternFill("solid", fgColor=fills[i])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="5C4426")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def ct_excel(v: dict) -> bytes:
    """For the person who stocks cartons: packed CT orders with cartons left, then which order each shortage can take from."""
    wb, sizes = Workbook(), [t["kich"] for t in v["tong"]]

    def n(x):
        return int(x) if x == int(x) else x

    def day(x):
        try:
            return date.fromisoformat(x or "")
        except ValueError:
            return x

    ws = wb.active
    ws.title = "Đơn đã pack còn dư"
    _sheet(
        ws,
        [("JO đã pack xong", 17), ("Line", 12), ("Phụ trách", 18), ("BPO date", 12), *[(f"Dư {k}", 14) for k in sizes], ("Tổng dư", 10),
         ("Mã thùng: số dư", 26), ("Kiểm lại trước khi lấy", 52)],
        [[x["jo"], ", ".join(x["line"]), ", ".join(x["pic"]), day(x["bpod"]), *[n(x["kich"][k]) or None for k in sizes], n(x["tong"]),
          "\n".join(f"{m['ma']}: {n(m['sl'])}" for m in x["ma"]), x["kiem"]] for x in v["du"]],
        ["FFF3D0" if x["kiem"] else None for x in v["du"]],
    )
    rows = []
    for x in v["thieu"]:
        head = [x["jo"] or "(chưa ghi JO)", x["line"], day(x["ngay_bao"]), x["kich"] or "(chưa ghi mã)", x["ma"], n(x["sl"])]
        note = "; ".join(t for t in (x["ghi_chu"], f"Chính đơn này còn {n(x['cua_minh'])} thùng chưa lấy" if x["cua_minh"] else "") if t)
        for y in x["lay"]:
            rows.append([*head, y["jo"], ", ".join(y["line"]), y["ma"] + (" (khác mã, cùng kích)" if y["khac_ma"] else ""), n(y["sl"]), note])
        if x["chua_co"]:
            rows.append([*head, "Chưa có chỗ lấy" if x["kich"] else "Cần biết kích thùng", None, None, None, note])
    _sheet(
        wb.create_sheet("Dồn cho đơn thiếu"),
        [("JO thiếu", 17), ("Line", 8), ("Ngày báo", 12), ("Kích thùng", 20), ("Mã thiếu", 19), ("Còn thiếu", 10), ("Lấy từ JO", 20),
         ("Line của JO đó", 14), ("Mã lấy", 24), ("Số lấy", 9), ("Ghi chú", 60)],
        rows,
    )
    _sheet(
        wb.create_sheet("Kho đếm lại"),
        [("JO", 17), ("Line", 12), ("Phụ trách", 18), ("BPO date", 12), ("Định mức", 10), ("Đã cấp", 10), ("Chênh", 10)],
        [[x["jo"], ", ".join(x["line"]), ", ".join(x["pic"]), day(x["bpod"]), x["demand"], x["cap"], (x["demand"] or 0) - (x["cap"] or 0)]
         for x in v["kiem_lai"]],
    )
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
