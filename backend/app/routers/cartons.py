"""Carton status page ("Tiến độ > Thùng"), temporary until Finishing's own web server is approved.

Duy's PC computes everything (D:/Dev/finishing-web) and pushes one JSON document; it is kept
as is in zalo_state, so there is no table and no migration. Nothing here is edited on the web."""

import json

from fastapi import APIRouter, Body, Depends, Header, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import local_now, require_dashboard_viewer
from app.models import User
from app.routers.labels import _check_key
from app.services.zalo_alerts import state_get, state_set

router = APIRouter(prefix="/api/cartons", tags=["cartons"])
KEY = "thung:last"


@router.post("/ingest", include_in_schema=False)
def ingest_cartons(
    payload: dict = Body(...),
    x_label_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Same key as the label pushes."""
    _check_key(x_label_key)
    now = local_now().replace(tzinfo=None)
    state_set(db, KEY, json.dumps({**payload, "gui_luc": now.isoformat(timespec="minutes")}, ensure_ascii=False), now)
    db.commit()
    return {"don": len(payload.get("don") or []), "dinh_muc": len(payload.get("dinh_muc") or [])}


@router.get("")
def get_cartons(db: Session = Depends(get_db), _: User = Depends(require_dashboard_viewer)):
    return Response(state_get(db, KEY) or "null", media_type="application/json")
