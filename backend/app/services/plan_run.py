"""Cập nhật PLAN tuần vào bảng tiến độ - run report pushed by n8n, announced in the group.

Duy's n8n workflow "Cập nhật PLAN tuần vào bảng tiến độ" (4:00 every Saturday)
rebuilds the order list of every line in every "bảng tiến độ" (and its SUB
sheet) from the weekly THV PRODUCTION PLAN: new orders added, dropped ones
removed, order moved to the plan's sequence. It backs each file up first,
re-reads it afterwards and restores the backup when the result does not match
the plan. Then it pushes its summary here:

- tom: run time, mode (che_do: 'ghi' = real write, 'chay_thu' / 'ban_sao' =
  test), plan file, tables written / failed / restored;
- bang: per table - lines, per-line changes (theo_line: moi = new orders,
  bo = removed), "cần xem" notes, warnings (canh_bao), write errors.

The bot posts one message per real run (che_do 'ghi'); test runs are only
stored. The latest push is kept as JSON in zalo_state (tiendo_plan:last)."""

import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.services.zalo_alerts import person_name, post, state_get, state_set

KEY_LAST = "tiendo_plan:last"
NOTES_PER_TABLE = 4


def _when(luc: str) -> str:
    """'2026-12-12 04:03' -> '04:03 12/12'."""
    try:
        d = datetime.fromisoformat(luc)
        return f"{d:%H:%M} {d:%d/%m}"
    except (TypeError, ValueError):
        return luc or "?"


def _cut(text: str, n: int = 150) -> str:
    text = str(text or "").strip()
    return text if len(text) <= n else text[: n - 3] + "..."


def _main_lines(b: dict) -> list[dict]:
    """Per-line changes on the main sheet only (SUB repeats the same orders)."""
    return [t for t in (b.get("theo_line") or []) if str(t.get("sheet", "")).lower() != "sub"]


def run_text(payload: dict) -> str | None:
    tom = payload.get("tom") or {}
    tables = payload.get("bang") or []
    if not tables:
        return None
    done = [b for b in tables if b.get("da_ghi") and b.get("dat")]
    same = [b for b in tables if not b.get("da_ghi") and not b.get("loi") and b.get("khong_ghi_vi") == "khớp plan, không có gì để ghi"]
    lines = [
        f"🗓️ Cập nhật PLAN tuần vào bảng tiến độ – {_when(tom.get('luc'))}",
        f"Plan: {tom.get('plan') or '?'}. Đã cập nhật {len(done)}/{len(tables)} bảng"
        + (f", {len(same)} bảng đã khớp plan sẵn" if same else "")
        + ". Mở bảng của mình ra làm việc luôn, không cần chạy cập nhật plan nữa.",
    ]
    for b in done:
        ls = _main_lines(b)
        new = sum(len(t.get("moi") or []) for t in ls)
        gone = sum(len(t.get("bo") or []) for t in ls)
        parts = [f"{len(b.get('lines') or [])} line"]
        if new:
            parts.append(f"+{new} đơn mới")
        if gone:
            parts.append(f"-{gone} đơn plan bỏ")
        if b.get("dong_doi_cho"):
            parts.append(f"{b['dong_doi_cho']} dòng xếp lại theo plan")
        lines.append(f"• {person_name(b.get('ten') or '?')}: " + ", ".join(parts))

    failed = [b for b in tables if b.get("loi") or (b.get("da_ghi") and not b.get("dat"))
              or (not b.get("da_ghi") and b.get("khong_ghi_vi") not in (None, "khớp plan, không có gì để ghi"))]
    if failed:
        lines.append("")
        lines.append("⚠️ Bảng CHƯA cập nhật plan (tự cập nhật plan như cũ giúp bot nhé):")
        for b in failed:
            if b.get("tra_sao_luu"):
                why = "bot ghi xong kiểm lại chưa khớp plan → đã trả lại bảng như trước khi chạy" if b.get("da_tra_sao_luu") else \
                      "bot ghi lỗi và CHƯA trả lại được bản sao lưu → báo Duy ngay"
            else:
                why = b.get("loi") or b.get("sao_luu_loi") or b.get("khong_ghi_vi") or "?"
            lines.append(f"• {person_name(b.get('ten') or '?')} ơi, bảng của bạn: {_cut(why)}")

    warned = [b for b in done if b.get("canh_bao")]
    notes = [b for b in done if b.get("can_xem")]
    if warned or notes:
        lines.append("")
        lines.append("🔎 Cần xem:")
        for b in tables:
            items = [f"⚠️ {_cut(w, 200)}" for w in (b.get("canh_bao") or [])] if b in warned else []
            if b in notes:
                items += [_cut(n) for n in b["can_xem"]]
            if not items:
                continue
            lines.append(f"{person_name(b.get('ten') or '?')} ơi ({len(items)}):")
            lines.extend(f"• {x}" for x in items[:NOTES_PER_TABLE])
            if len(items) > NOTES_PER_TABLE:
                lines.append(f"… và {len(items) - NOTES_PER_TABLE} mục nữa")
    return "\n".join(lines)


def after_plan_run(db: Session, now: datetime, payload: dict) -> None:
    tom = payload.get("tom") or {}
    state_set(db, KEY_LAST, json.dumps(payload, ensure_ascii=False)[:200000], now)
    if tom.get("che_do") != "ghi":
        return  # test run: keep it for the record, don't post to everyone
    key = f"tiendo_plan:sent:{tom.get('luc') or now.isoformat(timespec='minutes')}"
    if state_get(db, key) is not None:
        return
    text = run_text(payload)
    if text:
        post(db, text)
    state_set(db, key, "sent" if text else "none", now)
