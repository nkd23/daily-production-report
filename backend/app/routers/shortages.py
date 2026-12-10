"""Phụ liệu thiếu ("Tiến độ > Phụ liệu thiếu"), see app.services.shortages.
Everyone who sees Tiến độ can read it; Finishing and Manager edit."""

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import local_now, local_today, require_dashboard_viewer, require_finishing_editor
from app.models import TrimShortage, TrimShortageChange, User, UserRole
from app.routers.cartons import XLSX
from app.routers.labels import _check_key
from app.services import cartons, shortages, trim_assign

router = APIRouter(prefix="/api/shortages", tags=["shortages"])


def _now() -> str:
    return local_now().replace(tzinfo=None).isoformat(timespec="seconds")


def _clean(d: dict) -> dict:
    try:
        return {k: shortages.clean(k, v) for k, v in d.items()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


def _check_first_part(d: dict) -> None:
    if missing := shortages.missing_first_part(d):
        raise HTTPException(status_code=400, detail="Phần Fin báo thiếu chưa điền: " + ", ".join(missing))


def _log(db: Session, row_id: int, user: User, field: str, old, new) -> None:
    old, new = (None if v is None else str(int(v)) if isinstance(v, bool) else str(v) for v in (old, new))
    db.add(TrimShortageChange(shortage_id=row_id, changed_at=_now(), changed_by=user.full_name, field=field, old_value=old, new_value=new))


@router.get("")
def list_shortages(db: Session = Depends(get_db), user: User = Depends(require_dashboard_viewer)):
    today = local_today()
    rows, packed = shortages.list_rows(db, today), cartons.packed_jos(cartons.load(db))
    for r in rows:
        r["don_xong"] = bool(r["ds_jo"]) and all(j in packed for j in r["ds_jo"])
    kho = trim_assign.for_shortages(trim_assign.load(db), rows)
    return {"rows": rows, "kho": kho, "loai": shortages.TYPES, "hom_nay": today.isoformat(), "can_edit": user.role in (UserRole.sep, UserRole.finishing)}


@router.get("/options")
def report_options(db: Session = Depends(get_db), _: User = Depends(require_finishing_editor)):
    """For the report form: today, trim types, and running orders to fill in line / colour when a JO is typed."""
    src, today = cartons.load(db) or {"don": []}, local_today()
    orders = [{k: o[k] for k in ("jo", "line", "mau", "start")} for o in src["don"] if cartons.is_running(o, today)]
    return {"loai": shortages.TYPES, "hom_nay": today.isoformat(), "don": orders}


@router.get("/excel")
def export_excel(db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    return Response(shortages.build_excel(shortages.list_rows(db, local_today())[::-1]), media_type=XLSX)


def _import(db: Session, data: bytes, who: str) -> dict:
    try:
        return shortages.import_excel(db, data, who, _now())
    except Exception as e:  # noqa: BLE001 - any unreadable upload
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Không nhập được file này ({type(e).__name__})") from None


@router.post("/import")
def import_excel(data: bytes = Body(..., media_type=XLSX), db: Session = Depends(get_db), user: User = Depends(require_finishing_editor)):
    return _import(db, data, f"{user.full_name} (nhập Excel)")


@router.post("/ingest", include_in_schema=False)
def ingest_excel(data: bytes = Body(..., media_type=XLSX), x_label_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    """n8n (every hour) sends Fin's Excel with the key of the label pushes: full sync, see shortages.sync_excel.
    The page's own "Nhập từ Excel" button stays add-only (an old copy uploaded by hand must not undo anything)."""
    _check_key(x_label_key)
    try:
        return shortages.sync_excel(db, data, _now())
    except Exception as e:  # noqa: BLE001 - unreadable file or a read that looks wrong
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Không đồng bộ được file ({type(e).__name__}: {str(e)[:200]})") from None


@router.post("", status_code=201)
def create(items: list[dict] = Body(...), db: Session = Depends(get_db), user: User = Depends(require_finishing_editor)):
    if not 0 < len(items) <= 100:
        raise HTTPException(status_code=400, detail="Chưa có dòng nào")
    rows = []
    for i, d in enumerate(items, 1):
        try:
            rows.append(_clean(d))
            _check_first_part(rows[-1])
        except HTTPException as e:
            raise HTTPException(status_code=e.status_code, detail=f"Dòng {i}: {e.detail}") from None
    now = _now()
    db.add_all([TrimShortage(**d, created_at=now, created_by=user.full_name) for d in rows])
    db.commit()
    return {"so": len(rows)}


@router.patch("/{row_id}")
def update(row_id: int, changes: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(require_finishing_editor)):
    """Only the changed fields are sent, so two people can work on the same line at once."""
    changes = _clean(changes)
    row = db.get(TrimShortage, row_id, with_for_update=True)
    if row is None or row.is_deleted:
        raise HTTPException(status_code=404, detail="Dòng này đã bị xoá")
    old = shortages.as_dict(row)
    changes = {k: v for k, v in changes.items() if v != old[k]}
    if not (row.import_key and set(changes) <= shortages.CLOSING):
        _check_first_part({**old, **changes})
    for k, v in changes.items():
        setattr(row, k, v)
        _log(db, row_id, user, k, old[k], v)
    db.commit()
    return {"doi": len(changes)}


@router.delete("/{row_id}", status_code=204)
def delete(row_id: int, db: Session = Depends(get_db), user: User = Depends(require_finishing_editor)):
    """Hidden, not erased: the row and its history stay in the database."""
    row = db.get(TrimShortage, row_id, with_for_update=True)
    if row is not None and not row.is_deleted:
        row.is_deleted = True
        _log(db, row_id, user, "xoa", False, True)
        db.commit()


@router.get("/{row_id}/history")
def history(row_id: int, db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    rows = db.scalars(select(TrimShortageChange).where(TrimShortageChange.shortage_id == row_id).order_by(TrimShortageChange.id.desc())).all()
    return [{"luc": r.changed_at, "ai": r.changed_by, "truong": r.field, "cu": r.old_value, "moi": r.new_value} for r in rows]
