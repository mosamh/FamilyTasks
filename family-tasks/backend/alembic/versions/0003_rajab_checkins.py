"""Add family-shared Rajab habit check-ins."""

import sqlalchemy as sa

from alembic import op

revision = "0003_rajab_checkins"
down_revision = "0002_phone_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("rajab_checkins"):
        op.create_table(
            "rajab_checkins",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("family_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("habit", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=12), nullable=False),
            sa.CheckConstraint("status IN ('done', 'skipped')", name="ck_rajab_checkin_status"),
            sa.ForeignKeyConstraint(["family_id"], ["families.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "family_id",
                "user_id",
                "day",
                "habit",
                name="uq_rajab_checkin_member_day_habit",
            ),
        )
        op.create_index("ix_rajab_checkins_family_id", "rajab_checkins", ["family_id"])
        op.create_index("ix_rajab_checkins_user_id", "rajab_checkins", ["user_id"])


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("rajab_checkins"):
        op.drop_index("ix_rajab_checkins_user_id", table_name="rajab_checkins")
        op.drop_index("ix_rajab_checkins_family_id", table_name="rajab_checkins")
        op.drop_table("rajab_checkins")
