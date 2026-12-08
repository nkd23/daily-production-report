"""Phụ liệu thiếu: trim_shortages and its change log

Revision ID: c5e9a3b7d1f2
Revises: b4d8f2a6c0e1
Create Date: 2026-12-08 08:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c5e9a3b7d1f2'
down_revision: Union[str, None] = 'b4d8f2a6c0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    def day(name):
        return sa.Column(name, sa.Unicode(10), nullable=True)

    def clock(name):
        return sa.Column(name, sa.Unicode(100), nullable=True)

    def text(name):
        return sa.Column(name, sa.UnicodeText(), nullable=True)

    def qty(name):
        return sa.Column(name, sa.Float(), nullable=True)

    op.create_table(
        'trim_shortages',
        sa.Column('id', sa.Integer(), primary_key=True),
        day('ngay_bao'), clock('gio_bao'), text('line'), text('jo'), text('mau'), text('loai'), text('code'),
        qty('sl_thieu'), text('nguoi_bao'), day('ngay_can'),
        sa.Column('can_luon', sa.Boolean(), nullable=False),
        day('ngay_ph'), clock('gio_ph'), text('noi_dung_ph'), day('ngay_ve'),
        day('ngay_add1'), clock('gio_add1'), qty('sl_add1'),
        day('ngay_kiem'), qty('sl_kiem'),
        day('ngay_add2'), clock('gio_add2'), qty('sl_add2'),
        day('ngay_du'),
        sa.Column('du_tay', sa.Boolean(), nullable=False),
        text('ghi_chu'),
        sa.Column('import_key', sa.Unicode(64), nullable=True),
        sa.Column('created_at', sa.Unicode(19), nullable=False),
        sa.Column('created_by', sa.Unicode(150), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
    )
    op.create_table(
        'trim_shortage_changes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('shortage_id', sa.Integer(), nullable=False),
        sa.Column('changed_at', sa.Unicode(19), nullable=False),
        sa.Column('changed_by', sa.Unicode(150), nullable=False),
        sa.Column('field', sa.Unicode(20), nullable=False),
        sa.Column('old_value', sa.UnicodeText(), nullable=True),
        sa.Column('new_value', sa.UnicodeText(), nullable=True),
    )
    op.create_index('ix_trim_shortage_changes_shortage_id', 'trim_shortage_changes', ['shortage_id'])


def downgrade() -> None:
    op.drop_table('trim_shortage_changes')
    op.drop_table('trim_shortages')
