"""Chia đơn OS - n8n announces who took which outsourced (OS) orders.

Duy's n8n workflow "Chia đơn OS" (04/12/2026) watches the mailbox for PPC's
"List ... OS / farming / outsource" mails that ask "@SUB.FIN ... update pic",
splits the new JOs between the Finishing staff (fewest open OS orders first,
JOs of one GO kept together), writes them into "OS 2026.xlsx" and pushes:

- tom: mail subject + id, run time, written or dry run, counts;
- tin: the ready-made group message (one line per person);
- giao: JO -> person.

The bot posts the message once per mail (only when the run really wrote to the
file; a dry run is only stored). The latest push is kept in zalo_state."""

import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.services.zalo_alerts import post, state_get, state_set

KEY_LAST = "os_chia:last"
MAX_TEXT = 3500


def after_os_assign(db: Session, now: datetime, payload: dict) -> None:
    tom = payload.get("tom") or {}
    state_set(db, KEY_LAST, json.dumps(payload, ensure_ascii=False)[:200000], now)
    text = str(payload.get("tin") or "").strip()
    if not tom.get("ghi") or not text:
        return  # dry run or nothing new: keep it for the record only
    key = f"os_chia:sent:{tom.get('mail_id') or tom.get('mail') or now.isoformat(timespec='minutes')}"
    if state_get(db, key) is not None:
        return
    if len(text) > MAX_TEXT:
        text = text[: MAX_TEXT - 40] + "\n… (xem đủ trong file OS 2026)"
    post(db, text)
    state_set(db, key, "sent", now)
