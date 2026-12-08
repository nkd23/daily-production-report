"""Carton status page ("Tiến độ > Thùng"), see app.services.cartons."""

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import local_now, local_today, require_dashboard_viewer
from app.models import User
from app.routers.labels import _check_key
from app.services import cartons, shortages

router = APIRouter(prefix="/api/cartons", tags=["cartons"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("/ingest", include_in_schema=False)
def ingest_cartons(
    payload: dict = Body(...),
    x_label_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Same key as the label pushes."""
    _check_key(x_label_key)
    if not payload.get("don") or not (payload.get("file") or {}).get("jo"):
        raise HTTPException(status_code=400, detail="Thiếu đơn hàng hoặc file thùng")
    cartons.save(db, payload, local_now().replace(tzinfo=None))
    db.commit()
    return {"don": len(payload["don"]), "thung": len(payload["file"]["jo"])}


@router.get("")
def get_cartons(db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    src, today = cartons.load(db), local_today()
    return src and cartons.view(src, shortages.list_rows(db, today), today)


@router.get("/ct-excel")
def ct_excel(db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    src = cartons.load(db)
    if not src:
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu thùng")
    return Response(cartons.ct_excel(cartons.ct_surplus(src, shortages.list_rows(db, local_today()))), media_type=XLSX)
