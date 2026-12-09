"""Phụ liệu ERP đã gán cho JO ("Tiến độ > PL gán JO"), see app.services.trim_assign."""

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import local_now, local_today, require_dashboard_viewer
from app.models import User
from app.routers.labels import _check_key
from app.services import cartons, trim_assign

router = APIRouter(prefix="/api/trim-assign", tags=["trim-assign"])


@router.post("/ingest", include_in_schema=False)
def ingest(payload: dict = Body(...), x_label_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Pushed by n8n every 2 hours, with the key of the label pushes."""
    _check_key(x_label_key)
    if why := trim_assign.check(payload):
        raise HTTPException(status_code=400, detail=why)
    trim_assign.save(db, payload, local_now().replace(tzinfo=None))
    db.commit()
    return {"jo": len(payload["jo"]), "dong": len(payload["gan"])}


@router.get("/jos", include_in_schema=False)
def running_orders(x_label_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    """For n8n: orders per JO + line from the bảng tiến độ (the carton push from Duy's PC), so line / colour /
    status come from the trackers rather than the weekly plan (Duy 09/12: plans change, the trackers are right)."""
    _check_key(x_label_key)
    src = cartons.load(db)
    if not src:
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu bảng tiến độ")
    return trim_assign.running_orders(src, local_today()) | {"gui_luc": src.get("gui_luc")}


def _src(db: Session) -> dict:
    src = trim_assign.load(db)
    if not src:
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu phụ liệu gán JO")
    return src


@router.get("")
def get_summary(db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    src = trim_assign.load(db)
    return src and trim_assign.summary(src, local_today())


@router.get("/jo/{jo}")
def get_jo(jo: str, db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    return trim_assign.items_of(_src(db), jo)


@router.get("/search")
def search(q: str = "", db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    return trim_assign.search(_src(db), q[:100])
