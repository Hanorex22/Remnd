"""add_notification_lifecycle_and_ai_settings

Revision ID: 38ad811faf69
Revises: 612e293358f6
Create Date: 2026-12-15 21:34:37.314806
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '38ad811faf69'
down_revision: Union[str, None] = '612e293358f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('notification_logs', sa.Column('dedup_key', sa.String(length=160), nullable=True))
    op.add_column('notification_logs', sa.Column('dismissed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('notification_logs', sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_notification_logs_dedup_key'), 'notification_logs', ['dedup_key'], unique=False)
    op.add_column('user_settings', sa.Column('notification_dismissed_retention_days', sa.Integer(), nullable=False, server_default='7'))
    op.add_column('user_settings', sa.Column('notification_read_retention_days', sa.Integer(), nullable=False, server_default='30'))
    op.add_column('user_settings', sa.Column('notification_auto_cleanup_enabled', sa.Boolean(), nullable=False, server_default=sa.text('1')))
    op.add_column('user_settings', sa.Column('ai_enabled', sa.Boolean(), nullable=False, server_default=sa.text('1')))
    op.add_column('user_settings', sa.Column('ai_personalization_enabled', sa.Boolean(), nullable=False, server_default=sa.text('1')))
    op.add_column('user_settings', sa.Column('ai_require_confirmation', sa.Boolean(), nullable=False, server_default=sa.text('1')))


def downgrade() -> None:
    op.drop_column('user_settings', 'ai_require_confirmation')
    op.drop_column('user_settings', 'ai_personalization_enabled')
    op.drop_column('user_settings', 'ai_enabled')
    op.drop_column('user_settings', 'notification_auto_cleanup_enabled')
    op.drop_column('user_settings', 'notification_read_retention_days')
    op.drop_column('user_settings', 'notification_dismissed_retention_days')
    op.drop_index(op.f('ix_notification_logs_dedup_key'), table_name='notification_logs')
    op.drop_column('notification_logs', 'acknowledged_at')
    op.drop_column('notification_logs', 'dismissed_at')
    op.drop_column('notification_logs', 'dedup_key')
