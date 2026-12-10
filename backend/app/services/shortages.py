"""Phụ liệu thiếu: same fields and rules as Finishing's Excel "TheoDoi_ThieuPL_PPC" (rules fixed by Duy 30/11/2026).
PPC does not use this page (Duy 08/12): Finishing also fills in what PPC replied and added.

con_thieu : nhận đủ -> 0; có SL kiểm lại -> kiểm - add 2; còn lại -> thiếu - add 1 - add 2
trang_thai: Đủ / Chưa add / Chờ PL về / Còn thiếu
muc       : "do"   = chưa đủ và ngày cần còn <= 1 ngày (kể cả quá hạn), hoặc "cần luôn"
            "vang" = ngày dự kiến về cách ngày cần <= 2 ngày, hoặc về trễ hơn
Field names are the JSON names used by the page, dates are ISO text.
"""

import hashlib
import io
import re
import unicodedata
from datetime import date, datetime, time

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TrimShortage

TYPES = ["Thùng", "Lót vách U", "Vách lót", "Chỉ", "Cúc", "Mác size", "Mác chính", "Túi PE", "Tem / nhãn", "Khác"]
CARTON_TYPES = {"Thùng", "Lót vách U", "Vách lót"}

# field -> (header in the Excel file, kind)
FIELDS = {
    "ngay_bao": ("Ngày báo thiếu", "ngay"), "line": ("Line", "chu"), "jo": ("JO", "chu"), "mau": ("Màu", "chu"),
    "loai": ("Loại PL", "chu"), "code": ("Code PL", "chu"), "sl_thieu": ("SL thiếu", "so"), "gio_bao": ("Giờ báo PPC", "gio"),
    "nguoi_bao": ("Người báo (PIC)", "chu"), "ngay_can": ("Ngày cần PL", "ngay"),
    "ngay_ph": ("Ngày PPC phản hồi", "ngay"), "gio_ph": ("Giờ PPC phản hồi", "gio"), "noi_dung_ph": ("Nội dung PPC phản hồi", "chu"),
    "ngay_ve": ("Ngày dự kiến PL về", "ngay"),
    "ngay_add1": ("Ngày add lần 1", "ngay"), "gio_add1": ("Giờ add lần 1", "gio"), "sl_add1": ("SL add lần 1", "so"),
    "ngay_kiem": ("Ngày phát hiện còn thiếu", "ngay"), "sl_kiem": ("SL thiếu phát hiện", "so"),
    "ngay_add2": ("Ngày add lần 2", "ngay"), "gio_add2": ("Giờ add lần 2", "gio"), "sl_add2": ("SL add lần 2", "so"),
    "ngay_du": ("Ngày nhận đủ PL", "ngay"), "ghi_chu": ("Ghi chú", "chu"),
}
FLAGS = ("can_luon", "du_tay")
REQUIRED = ["ngay_bao", "line", "jo", "mau", "loai", "code", "sl_thieu", "gio_bao", "nguoi_bao"]
# An old Excel line with blank cells can still be closed, so nobody has to invent data for a finished order.
CLOSING = {"ngay_du", "du_tay", "ghi_chu"}


def clean_time(v) -> str | None:
    """8h25 / 15h / 9H10 / 16:22:00 -> HH:MM; anything else is kept as typed."""
    if v is None or v == "":
        return None
    if isinstance(v, (time, datetime)):
        return v.strftime("%H:%M")
    s = str(v).strip()
    m = re.fullmatch(r"(\d{1,2})\s*[hH:]\s*(\d{2})?(?::\d{2})?", s)
    if m and int(m[1]) < 24 and int(m[2] or 0) < 60:
        return f"{int(m[1]):02d}:{int(m[2] or 0):02d}"
    return s[:100] or None


def clean(field: str, v):
    """Validate one value sent by the page. Raises ValueError with a Vietnamese message."""
    if field in FLAGS:
        return bool(v)
    if field not in FIELDS:
        raise ValueError(f"Không có ô {field}")
    label, kind = FIELDS[field]
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if kind == "ngay":
        try:
            return date.fromisoformat(str(v)).isoformat()
        except ValueError:
            raise ValueError(f"{label}: ngày không đúng") from None
    if kind == "so":
        try:
            n = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: phải là số") from None
        if not 0 <= n < 1e9:
            raise ValueError(f"{label}: số không hợp lệ")
        return n
    s = str(v).replace("\x00", "").strip()[:1000]
    if kind == "gio":
        return clean_time(s)
    if field == "loai" and s not in TYPES:
        raise ValueError("Loại PL: chọn trong danh sách")
    return s.upper() if field in ("jo", "code") else s


def missing_first_part(d: dict) -> list[str]:
    """Duy 07/12: every cell of "Fin báo thiếu" must be filled before any later part opens."""
    out = [FIELDS[k][0] for k in REQUIRED if not d.get(k)]
    if not d.get("ngay_can") and not d.get("can_luon"):
        out.append(FIELDS["ngay_can"][0])
    return out


def split_jo(s: str | None) -> list[str]:
    """A cell may hold several JO: '26M05527TH06+TW08', one per line, joined by '+'."""
    out, go = [], ""
    for p in re.split(r"[+\n,;/ ]+", (s or "").upper()):
        if m := re.fullmatch(r"(\d\dM\d{5})([A-Z]{2}\d\d)", p):
            go = m[1]
            out.append(p)
        elif go and re.fullmatch(r"[A-Z]{2}\d\d", p):
            out.append(go + p)
    return list(dict.fromkeys(out))


def compute(r: dict, today: date) -> dict:
    def n(k):
        return r.get(k) or 0

    added = n("sl_add1") + n("sl_add2")
    done = r.get("ngay_du") or r.get("du_tay")
    if done:
        left = 0
    elif n("sl_kiem") > 0:
        left = max(0, n("sl_kiem") - n("sl_add2"))
    else:
        left = max(0, n("sl_thieu") - added)
    if done:
        state = "Đủ"
    elif added == 0:
        state = "Chờ PL về" if r.get("ngay_ve") else "Chưa add"
    else:
        state = "Còn thiếu" if left > 0 else "Đủ"

    level, alert = "", ""
    if state != "Đủ":
        if r.get("can_luon"):
            level, alert = "do", "Cần luôn"
        elif r.get("ngay_can"):
            need = date.fromisoformat(r["ngay_can"])
            d = (need - today).days
            if d < 0:
                level, alert = "do", f"Quá hạn {-d} ngày"
            elif d <= 1:
                level, alert = "do", "Cần hôm nay" if d == 0 else "Cần ngày mai"
            elif r.get("ngay_ve"):
                gap = (need - date.fromisoformat(r["ngay_ve"])).days
                if gap < 0:
                    level, alert = "vang", f"Dự kiến về trễ {-gap} ngày"
                elif gap <= 2:
                    level, alert = "vang", "Dự kiến về đúng ngày cần" if gap == 0 else f"Dự kiến về trước ngày cần {gap} ngày"
    days = None
    if r.get("ngay_bao"):
        since = date.fromisoformat(r["ngay_bao"])
        if r.get("ngay_du"):
            days = (date.fromisoformat(r["ngay_du"]) - since).days
        elif state != "Đủ":
            days = (today - since).days
    return {"con_thieu": left, "tong_add": added, "trang_thai": state, "muc": level, "canh_bao": alert, "so_ngay": days, "ds_jo": split_jo(r.get("jo"))}


def as_dict(row: TrimShortage) -> dict:
    return {k: getattr(row, k) for k in (*FIELDS, *FLAGS)}


def list_rows(db: Session, today: date) -> list[dict]:
    rows = db.scalars(select(TrimShortage).where(TrimShortage.is_deleted.is_(False)).order_by(TrimShortage.id.desc())).all()
    out = []
    for r in rows:
        d = as_dict(r)
        out.append({"id": r.id, **d, "tao_luc": r.created_at, "tao_boi": r.created_by, "tu_excel": bool(r.import_key), **compute(d, today)})
    return out


# ---------- Excel ----------
def _header(v) -> str:
    return unicodedata.normalize("NFC", str(v or "")).split("\n")[0].replace("*", "").strip().lower()


def _type(v, code) -> tuple[str, str | None]:
    s = " ".join(unicodedata.normalize("NFC", str(v or "")).split())
    for name in TYPES:
        if s.lower() == name.lower():
            return name, None
    note = f"Loại ghi trong Excel: {s}" if s else None
    if s.lower().startswith("chỉ") or str(code or "").startswith("964"):
        return "Chỉ", note
    return "Khác", note


def read_excel(source) -> list[dict]:
    """Rows of the tracking workbook. Columns are found by header text (people insert and delete columns)."""
    wb = openpyxl.load_workbook(source, data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            for i, r in enumerate(rows[:12]):
                h = [_header(x) for x in r]
                if "code pl" in h and "jo" in h and "sl thiếu" in h:
                    return _excel_rows(h, rows[i + 1 :])
    finally:
        wb.close()
    raise ValueError("không thấy dòng tiêu đề (JO, Code PL, SL thiếu)")


def _excel_rows(h: list[str], rows: list[list]) -> list[dict]:
    ix = {k: h.index(t.lower()) for k, (t, _) in FIELDS.items() if t.lower() in h}
    state_col = h.index("trạng thái") if "trạng thái" in h else None
    out, seen = [], {}
    for r in rows:
        def g(i, r=r):
            return r[i] if i is not None and i < len(r) else None

        if g(ix.get("sl_thieu")) in (None, "") or not (g(ix.get("jo")) or g(ix.get("code"))):
            continue
        d, notes = {"can_luon": False}, []
        for k, i in ix.items():
            label, kind = FIELDS[k]
            v = g(i)
            if isinstance(v, str):
                v = v.strip() or None
            if v is None:
                d[k] = None
            elif kind == "ngay":
                d[k] = v.date().isoformat() if isinstance(v, datetime) else None
                if d[k] is None:
                    if k == "ngay_can" and re.search("luôn|gấp", unicodedata.normalize("NFC", str(v)).lower()):
                        d["can_luon"] = True
                    else:
                        notes.append(f"{label} (Excel): {v}")
            elif kind == "so":
                d[k] = float(v) if isinstance(v, (int, float)) else None
                if d[k] is None:
                    notes.append(f"{label} (Excel): {v}")
            elif kind == "gio":
                d[k] = clean_time(v)
            else:
                d[k] = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
        key = "|".join(str(d.get(k) or "") for k in ("ngay_bao", "line", "jo", "mau", "code", "sl_thieu"))
        seen[key] = seen.get(key, 0) + 1
        d["import_key"] = hashlib.sha256(f"{key}|{seen[key]}".encode()).hexdigest()
        d["jo"] = (d.get("jo") or "").upper() or None
        d["loai"], extra = _type(d.get("loai"), d.get("code"))
        if extra:
            notes.append(extra)
        if d.get("nguoi_bao"):
            d["nguoi_bao"] = d["nguoi_bao"][:1].upper() + d["nguoi_bao"][1:]
        d["ghi_chu"] = "; ".join(x for x in [d.get("ghi_chu"), *notes] if x) or None
        typed = unicodedata.normalize("NFC", str(g(state_col) or "")).strip().lower()
        d["du_tay"] = typed.startswith(("đủ", "done")) and compute(d, date.today())["trang_thai"] != "Đủ"
        out.append(d)
    return out


def import_excel(db: Session, data: bytes, who: str, now: str) -> dict:
    """Safe to run again: a row already imported is skipped, web edits are never overwritten."""
    rows = read_excel(io.BytesIO(data))
    known = set(db.scalars(select(TrimShortage.import_key).where(TrimShortage.import_key.is_not(None))).all())
    new = [d for d in rows if d["import_key"] not in known]
    db.add_all([TrimShortage(**d, created_at=now, created_by=who) for d in new])
    db.commit()
    return {"doc": len(rows), "moi": len(new), "da_co": len(rows) - len(new)}


EXCEL_WHO = "Excel (n8n)"
SYNC_FIELDS = (*FIELDS, *FLAGS)


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) < 1e-9
    return (a if a not in ("",) else None) == (b if b not in ("",) else None)


def sync_excel(db: Session, data: bytes, now: str) -> dict:
    """n8n pushes Fin's Excel (FINISHING/TheoDoi_ThieuPL_PPC.xlsx) every hour while Fin still types there (Duy 10/12):
    the Excel is the source for its own rows.
      new row in Excel            -> added
      row edited in Excel         -> its fields updated, except a field someone changed on the web (the web keeps it)
      row gone from Excel         -> hidden, unless someone edited it on the web; never when over 30% would go (bad read)
    A row is matched by import_key (ngày báo, line, JO, màu, code, SL thiếu): changing one of these in Excel = old row hidden + new row.
    Every change is written to trim_shortage_changes as EXCEL_WHO."""
    from app.models import TrimShortageChange

    rows = read_excel(io.BytesIO(data))
    if len(rows) < 20:
        raise ValueError(f"chỉ đọc được {len(rows)} dòng - nghi đọc sai file, không đồng bộ")
    have = {r.import_key: r for r in db.scalars(select(TrimShortage).where(TrimShortage.import_key.is_not(None))).all()}
    web = {}
    for c in db.scalars(select(TrimShortageChange).where(TrimShortageChange.changed_by != EXCEL_WHO)).all():
        web.setdefault(c.shortage_id, set()).add(c.field)

    def log(row_id, field, old, new):
        old, new = (None if v is None else str(int(v)) if isinstance(v, bool) else str(v) for v in (old, new))
        db.add(TrimShortageChange(shortage_id=row_id, changed_at=now, changed_by=EXCEL_WHO, field=field, old_value=old, new_value=new))

    moi = cap_nhat = an = giu_web = 0
    seen = set()
    for d in rows:
        key = d["import_key"]
        seen.add(key)
        row = have.get(key)
        if row is None:
            db.add(TrimShortage(**d, created_at=now, created_by=EXCEL_WHO))
            moi += 1
            continue
        edited = web.get(row.id, set())
        changed = False
        if row.is_deleted:
            if "xoa" in edited:  # deleted on the web on purpose: stays deleted
                continue
            row.is_deleted = False  # back in the Excel
            log(row.id, "xoa", True, False)
            changed = True
        for f in SYNC_FIELDS:
            if f not in d or f in edited:
                giu_web += f in edited and f in d and not _same(getattr(row, f), d[f])
                continue
            if not _same(getattr(row, f), d[f]):
                log(row.id, f, getattr(row, f), d[f])
                setattr(row, f, d[f])
                changed = True
        cap_nhat += changed
    gone = [r for k, r in have.items() if k not in seen and not r.is_deleted]
    canh_bao = None
    live = sum(not r.is_deleted for r in have.values())
    if live and len(gone) > 0.3 * live:
        canh_bao = f"{len(gone)} dòng không còn trong Excel (quá 30%) - không ẩn dòng nào, kiểm tra file"
    else:
        for r in gone:
            if web.get(r.id):
                giu_web += 1
                continue
            r.is_deleted = True
            log(r.id, "xoa", False, True)
            an += 1
    db.commit()
    return {"doc": len(rows), "moi": moi, "cap_nhat": cap_nhat, "an": an, "giu_web": giu_web, "canh_bao": canh_bao}


def safe_cell(v):
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v


def build_excel(rows: list[dict]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "TheoDoiThieuPL"
    cols = [k for k in FIELDS if k != "ghi_chu"]
    ws.append(["STT", *[FIELDS[k][0] for k in cols], "Tổng PPC add", "SL còn thiếu", "Số ngày xử lý", "Trạng thái", "Cảnh báo", "Ghi chú"])
    fills = {"do": PatternFill("solid", fgColor="F8CBC4"), "vang": PatternFill("solid", fgColor="FBE7A8")}
    for i, r in enumerate(rows, 1):
        cells = []
        for k in cols:
            v = r.get(k)
            if k == "ngay_can" and not v and r.get("can_luon"):
                v = "Cần luôn"
            elif v and FIELDS[k][1] == "ngay":
                v = datetime.fromisoformat(v)
            cells.append(safe_cell(v))
        ws.append([i, *cells, r["tong_add"], r["con_thieu"], r["so_ngay"], r["trang_thai"], r["canh_bao"], safe_cell(r.get("ghi_chu"))])
        for c in ws[ws.max_row]:
            if isinstance(c.value, datetime):
                c.number_format = "dd/mm/yyyy"
            if r["muc"]:
                c.fill = fills[r["muc"]]
    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(c.column)].width = 15
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = ws.dimensions
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
