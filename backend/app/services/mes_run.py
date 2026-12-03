"""Cập nhật bảng tiến độ từ MES - run report pushed by n8n, announced in the group.

Duy's n8n workflow "Cập nhật bảng tiến độ từ MES" (7:30 every day) fills
Cut / Sew / Pack / End sew / End pack (+ the SUB sheet) of every "bảng tiến
độ" in FINISHING/Bảng tiến độ mới from MES, then pushes its summary here:

- tom: run time, plan file, written or dry run, tables that failed, lines
  in the weekly plan that are in no table;
- bang: per table - cells changed, "cần xem" notes, write errors;
- don_plan_chua_co: plan orders (line + JO + colour) missing from the table
  that keeps that line.

The bot posts one message per run (only when the run really wrote to the
tables, a dry run is only stored), calling people by their file's name.
The latest push is kept as JSON in zalo_state (tiendo_mes:last)."""

import json
from collections import defaultdict
from datetime import datetime

from sqlalchemy.orm import Session

from app.services.zalo_alerts import person_name, post, state_get, state_set

KEY_LAST = "tiendo_mes:last"
NOTES_PER_TABLE = 5
MISSING_PER_LINE = 4


def _when(luc: str) -> str:
    """'2026-12-03 07:31' -> '07:31 03/12'."""
    try:
        d = datetime.fromisoformat(luc)
        return f"{d:%H:%M} {d:%d/%m}"
    except (TypeError, ValueError):
        return luc or "?"


def _note(n: dict) -> str:
    where = f"dòng {n.get('Dong')}" if not str(n.get("Dong", "")).startswith("SUB") else str(n.get("Dong"))
    order = f"{n.get('JO') or ''} {n.get('Mau') or ''}".strip()
    text = str(n.get("GhiChu") or "").strip()
    if len(text) > 140:
        text = text[:137] + "..."
    return f"• L{n.get('Line', '?')} {where} {order}: {text}".replace("  ", " ")


def run_text(payload: dict) -> str | None:
    tom = payload.get("tom") or {}
    tables = payload.get("bang") or []
    if not tables:
        return None
    ok = [b for b in tables if not b.get("loi")]
    cells = sum(int(b.get("so_o_doi") or 0) for b in ok)
    lines = [
        f"📊 Cập nhật bảng tiến độ từ MES – {_when(tom.get('luc'))}",
        f"Đã cập nhật {len(ok)}/{len(tables)} bảng, {cells} ô (Cut / Sew / Pack / End sew / End pack / SUB).",
    ]
    for b in tables:
        name = person_name(b.get("ten") or "?")
        if b.get("loi"):
            lines.append(f"• {name}: ❌ chưa cập nhật được")
            continue
        notes = int(b.get("so_can_xem") or len(b.get("notes") or []))
        write_err = len(b.get("loi_ghi") or [])
        extra = f", {notes} mục cần xem" if notes else ""
        extra += f", ⚠️ {write_err} lần ghi lỗi" if write_err else ""
        lines.append(f"• {name}: {int(b.get('so_o_doi') or 0)} ô{extra}")

    failed = [b for b in tables if b.get("loi")]
    if failed:
        lines.append("")
        lines.append("⚠️ Bảng chưa cập nhật được (lần sau bot chạy lại):")
        for b in failed:
            lines.append(f"• {person_name(b.get('ten') or '?')} ơi, bảng của bạn: {str(b.get('loi'))[:150]}")

    with_notes = [b for b in ok if b.get("notes")]
    if with_notes:
        lines.append("")
        lines.append("🔎 Cần xem (kiểm tay giúp bot):")
        for b in with_notes:
            items = b["notes"]
            total = int(b.get("so_can_xem") or len(items))
            lines.append(f"{person_name(b.get('ten') or '?')} ơi ({total}):")
            lines.extend(_note(n) for n in items[:NOTES_PER_TABLE])
            if total > NOTES_PER_TABLE:
                lines.append(f"… và {total - NOTES_PER_TABLE} mục nữa")

    no_table = tom.get("line_plan_khong_co_bang") or []
    missing = payload.get("don_plan_chua_co") or []
    if no_table or missing:
        lines.append("")
        lines.append(f"📅 Đối chiếu plan ({tom.get('plan') or 'plan tuần'}):")
        for item in no_table:
            lines.append(f"• {str(item)[:1].upper() + str(item)[1:]} chưa có trong bảng tiến độ nào – ai nhận line này nhé?")
        by_line: dict[str, list[dict]] = defaultdict(list)
        for d in missing:
            by_line[str(d.get("line") or "?")].append(d)
        for ln, items in sorted(by_line.items(), key=lambda kv: (len(kv[0]), kv[0])):
            shown = ", ".join(f"{d.get('jo')} {d.get('mau') or ''}".strip() for d in items[:MISSING_PER_LINE])
            more = f" … +{len(items) - MISSING_PER_LINE}" if len(items) > MISSING_PER_LINE else ""
            lines.append(f"• Line {ln}: {len(items)} đơn trong plan chưa có ở bảng tiến độ ({shown}{more})")
    return "\n".join(lines)


def after_mes_run(db: Session, now: datetime, payload: dict) -> None:
    tom = payload.get("tom") or {}
    state_set(db, KEY_LAST, json.dumps(payload, ensure_ascii=False)[:200000], now)
    if not tom.get("ghi"):
        return  # dry run: keep it for the record, don't post to everyone
    key = f"tiendo_mes:sent:{tom.get('luc') or now.isoformat(timespec='minutes')}"
    if state_get(db, key) is not None:
        return
    text = run_text(payload)
    if text:
        post(db, text)
    state_set(db, key, "sent" if text else "none", now)
