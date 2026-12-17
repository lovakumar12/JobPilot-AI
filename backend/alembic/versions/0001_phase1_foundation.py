"""Phase 1 foundation: system_settings table.

Revision ID: 0001_phase1_foundation
Revises:
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001_phase1_foundation"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("setting_key", sa.String(length=64), nullable=False),
        sa.Column("auto_apply_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("emergency_cost_stop", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_results_per_search", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("max_ai_evals_per_search", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("max_tailored_resumes_per_search", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("daily_application_limit", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("daily_api_budget_usd", sa.Float(), nullable=False, server_default="1.5"),
        sa.Column("monthly_api_budget_usd", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_system_settings_setting_key", "system_settings", ["setting_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_system_settings_setting_key", table_name="system_settings")
    op.drop_table("system_settings")
