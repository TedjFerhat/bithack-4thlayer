from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261203_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    op.execute(
        "CREATE TYPE property_unit_type AS ENUM ('universite', 'faculte', 'batiment', 'bloc', 'etage', 'local');"
    )
    op.execute(
        "CREATE TYPE user_role AS ENUM ('A1', 'A2', 'A3', 'N1', 'N2', 'N3', 'N4');"
    )
    op.execute(
        "CREATE TYPE room_space_type AS ENUM ('amphitheatre', 'td', 'tp', 'labo_pedagogique', 'reunion', 'visioconference', 'espace_sportif');"
    )
    op.execute("CREATE TYPE room_status AS ENUM ('disponible', 'maintenance');")
    op.execute(
        "CREATE TYPE reservation_usage_type AS ENUM ('cours_regulier', 'examen', 'evenement', 'reunion', 'usage_libre');"
    )
    op.execute(
        "CREATE TYPE reservation_status AS ENUM ('demandee', 'confirmee', 'en_arbitrage', 'refusee', 'annulee');"
    )
    op.execute("CREATE TYPE reservation_source AS ENUM ('UI', 'R2', 'R6');")
    op.execute(
        "CREATE TYPE arbitrage_trigger_type AS ENUM ('priority_override', 'maintenance_block');"
    )
    op.execute(
        "CREATE TYPE arbitrage_status AS ENUM ('pending', 'approved', 'rejected');"
    )
    op.execute(
        "CREATE TYPE maintenance_urgency AS ENUM ('basse', 'moyenne', 'haute', 'critique');"
    )
    op.execute(
        "CREATE TYPE maintenance_status AS ENUM ('declare', 'planifie', 'en_cours', 'resolu', 'cloture');"
    )
    op.execute(
        "CREATE TYPE maintenance_provider_type AS ENUM ('interne', 'externe');"
    )
    op.execute(
        "CREATE TYPE r7_budget_status AS ENUM ('pending', 'approved', 'rejected');"
    )
    op.execute(
        "CREATE TYPE notification_channel AS ENUM ('in_app', 'email', 'sms_mock');"
    )

    op.create_table(
        "property_units",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "type",
            postgresql.ENUM(
                "universite",
                "faculte",
                "batiment",
                "bloc",
                "etage",
                "local",
                name="property_unit_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("surface_m2", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("construction_year", sa.SmallInteger(), nullable=True),
        sa.Column("condition_state", sa.String(length=32), nullable=True),
        sa.Column("estimated_value", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("plan_file_url", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "parent_id IS DISTINCT FROM id",
            name="chk_property_units_no_self_parent",
        ),
        sa.CheckConstraint(
            "surface_m2 IS NULL OR surface_m2 >= 0",
            name="chk_property_units_surface_non_negative",
        ),
        sa.CheckConstraint(
            "construction_year IS NULL OR (construction_year BETWEEN 1850 AND 2100)",
            name="chk_property_units_year_valid",
        ),
        sa.CheckConstraint(
            "estimated_value IS NULL OR estimated_value >= 0",
            name="chk_property_units_value_non_negative",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["property_units.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        "idx_property_units_parent_id", "property_units", ["parent_id"], unique=False
    )
    op.create_index(
        "idx_property_units_type", "property_units", ["type"], unique=False
    )

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            postgresql.ENUM(
                "A1",
                "A2",
                "A3",
                "N1",
                "N2",
                "N3",
                "N4",
                name="user_role",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"], ["property_units.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("idx_users_unit_id", "users", ["unit_id"], unique=False)

    op.create_table(
        "rooms",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("building_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "floor_level",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "space_type",
            postgresql.ENUM(
                "amphitheatre",
                "td",
                "tp",
                "labo_pedagogique",
                "reunion",
                "visioconference",
                "espace_sportif",
                name="room_space_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("nominal_capacity", sa.Integer(), nullable=False),
        sa.Column("max_capacity", sa.Integer(), nullable=False),
        sa.Column(
            "equipment",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(
                '\'{"vp": false, "tbi": false, "clim": false, "pmr": false, "reseau": false}\'::jsonb'
            ),
            nullable=False,
        ),
        sa.Column(
            "responsible_user_id", postgresql.UUID(as_uuid=True), nullable=True
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "disponible",
                "maintenance",
                name="room_status",
                create_type=False,
            ),
            server_default=sa.text("'disponible'"),
            nullable=False,
        ),
        sa.Column(
            "qr_passport_token",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "nominal_capacity > 0 AND max_capacity >= nominal_capacity",
            name="chk_rooms_capacity_valid",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(equipment) = 'object' "
            "AND jsonb_typeof(equipment->'vp') = 'boolean' "
            "AND jsonb_typeof(equipment->'tbi') = 'boolean' "
            "AND jsonb_typeof(equipment->'clim') = 'boolean' "
            "AND jsonb_typeof(equipment->'pmr') = 'boolean' "
            "AND jsonb_typeof(equipment->'reseau') = 'boolean'",
            name="chk_rooms_equipment_flags",
        ),
        sa.ForeignKeyConstraint(
            ["building_id"], ["property_units.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["responsible_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"], ["property_units.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("qr_passport_token"),
    )
    op.create_index(
        "idx_rooms_equipment_gin",
        "rooms",
        ["equipment"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "idx_rooms_catalog_filter",
        "rooms",
        ["building_id", "space_type", "max_capacity", "status"],
        unique=False,
    )
    op.create_index(
        "idx_rooms_available_capacity",
        "rooms",
        ["space_type", "max_capacity"],
        unique=False,
        postgresql_where=sa.text("status = 'disponible'"),
    )
    op.create_index("idx_rooms_unit_id", "rooms", ["unit_id"], unique=False)
    op.create_index(
        "idx_rooms_responsible_user_id",
        "rooms",
        ["responsible_user_id"],
        unique=False,
    )

    op.create_table(
        "priority_rules",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "usage_type",
            postgresql.ENUM(
                "cours_regulier",
                "examen",
                "evenement",
                "reunion",
                "usage_libre",
                name="reservation_usage_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column(
            "auto_approve",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "rank BETWEEN 1 AND 5", name="chk_priority_rules_rank_range"
        ),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usage_type"),
    )

    op.create_table(
        "reservations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requester_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motif", sa.Text(), nullable=False),
        sa.Column(
            "usage_type",
            postgresql.ENUM(
                "cours_regulier",
                "examen",
                "evenement",
                "reunion",
                "usage_libre",
                name="reservation_usage_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("priority_rank", sa.Integer(), nullable=False),
        sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column(
            "required_equipment",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "demandee",
                "confirmee",
                "en_arbitrage",
                "refusee",
                "annulee",
                name="reservation_status",
                create_type=False,
            ),
            server_default=sa.text("'demandee'"),
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("series_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "source",
            postgresql.ENUM(
                "UI",
                "R2",
                "R6",
                name="reservation_source",
                create_type=False,
            ),
            server_default=sa.text("'UI'"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "qr_access_token",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("validated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "end_time > start_time", name="chk_reservations_time_window"
        ),
        sa.CheckConstraint(
            "priority_rank BETWEEN 1 AND 5", name="chk_reservations_priority_rank"
        ),
        sa.CheckConstraint(
            "headcount > 0", name="chk_reservations_headcount_positive"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(required_equipment) = 'object'",
            name="chk_reservations_required_equipment_object",
        ),
        postgresql.ExcludeConstraint(
            ("room_id", "="),
            (
                sa.func.tstzrange(
                    sa.column("start_time"),
                    sa.column("end_time"),
                    "[)",
                ),
                "&&",
            ),
            name="excl_reservations_confirmed_overlap",
            using="gist",
            where=sa.text("status = 'confirmee'"),
        ),
        sa.ForeignKeyConstraint(["requester_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["validated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("qr_access_token"),
    )
    op.create_index(
        "uq_reservations_idempotency_key",
        "reservations",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "idx_reservations_room_time",
        "reservations",
        ["room_id", "start_time", "end_time"],
        unique=False,
    )
    op.create_index(
        "idx_reservations_calendar_window",
        "reservations",
        ["start_time", "end_time", "status"],
        unique=False,
    )
    op.create_index(
        "idx_reservations_exam_4h_lookup",
        "reservations",
        ["room_id", "start_time"],
        unique=False,
        postgresql_where=sa.text("status = 'confirmee' AND usage_type = 'examen'"),
    )
    op.create_index(
        "idx_reservations_requester_created",
        "reservations",
        ["requester_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "idx_reservations_series_id",
        "reservations",
        ["series_id"],
        unique=False,
        postgresql_where=sa.text("series_id IS NOT NULL"),
    )
    op.create_index(
        "idx_reservations_pending_queue",
        "reservations",
        ["priority_rank", "created_at"],
        unique=False,
        postgresql_where=sa.text("status IN ('demandee', 'en_arbitrage')"),
    )

    op.create_table(
        "arbitrage_proposals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "trigger_type",
            postgresql.ENUM(
                "priority_override",
                "maintenance_block",
                name="arbitrage_trigger_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("trigger_ref_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "displaced_reservation_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("proposed_room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proposed_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ai_reasoning", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending",
                "approved",
                "rejected",
                name="arbitrage_status",
                create_type=False,
            ),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "proposed_end > proposed_start", name="chk_arbitrage_proposed_window"
        ),
        sa.ForeignKeyConstraint(
            ["displaced_reservation_id"], ["reservations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["proposed_room_id"], ["rooms.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_arbitrage_proposals_pending",
        "arbitrage_proposals",
        [sa.text("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "idx_arbitrage_proposals_displaced_id",
        "arbitrage_proposals",
        ["displaced_reservation_id"],
        unique=False,
    )
    op.create_index(
        "idx_arbitrage_proposals_trigger_ref",
        "arbitrage_proposals",
        ["trigger_type", "trigger_ref_id"],
        unique=False,
    )

    op.create_table(
        "maintenance_tickets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("ticket_number", sa.String(length=32), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reporter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "photos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "urgency",
            postgresql.ENUM(
                "basse",
                "moyenne",
                "haute",
                "critique",
                name="maintenance_urgency",
                create_type=False,
            ),
            server_default=sa.text("'moyenne'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "declare",
                "planifie",
                "en_cours",
                "resolu",
                "cloture",
                name="maintenance_status",
                create_type=False,
            ),
            server_default=sa.text("'declare'"),
            nullable=False,
        ),
        sa.Column(
            "progress_pct", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "provider_type",
            postgresql.ENUM(
                "interne",
                "externe",
                name="maintenance_provider_type",
                create_type=False,
            ),
            server_default=sa.text("'interne'"),
            nullable=False,
        ),
        sa.Column("provider_name", sa.String(length=255), nullable=True),
        sa.Column("quote_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("final_cost", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column(
            "r7_budget_status",
            postgresql.ENUM(
                "pending",
                "approved",
                "rejected",
                name="r7_budget_status",
                create_type=False,
            ),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "ai_triage_result",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "exam_escalation_flag",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(photos) = 'array'", name="chk_maintenance_photos_array"
        ),
        sa.CheckConstraint(
            "progress_pct BETWEEN 0 AND 100", name="chk_maintenance_progress_range"
        ),
        sa.CheckConstraint(
            "quote_amount IS NULL OR quote_amount >= 0",
            name="chk_maintenance_quote_non_negative",
        ),
        sa.CheckConstraint(
            "final_cost IS NULL OR final_cost >= 0",
            name="chk_maintenance_final_cost_non_negative",
        ),
        sa.CheckConstraint(
            "scheduled_start IS NULL OR scheduled_end IS NULL OR scheduled_end > scheduled_start",
            name="chk_maintenance_schedule_window",
        ),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_number"),
    )
    op.create_index(
        "idx_maintenance_tickets_room_status",
        "maintenance_tickets",
        ["room_id", "status", "urgency"],
        unique=False,
    )
    op.create_index(
        "idx_maintenance_tickets_reporter_id",
        "maintenance_tickets",
        ["reporter_id"],
        unique=False,
    )

    op.create_table(
        "preventive_contracts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("provider_name", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("frequency_days", sa.Integer(), nullable=False),
        sa.Column(
            "covered_room_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("last_check_date", sa.Date(), nullable=True),
        sa.Column("next_due_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "frequency_days > 0", name="chk_preventive_frequency_positive"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(covered_room_ids) = 'array'",
            name="chk_preventive_covered_rooms_array",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_preventive_contracts_next_due",
        "preventive_contracts",
        ["next_due_date"],
        unique=False,
    )

    op.create_table(
        "notifications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "channel",
            postgresql.ENUM(
                "in_app",
                "email",
                "sms_mock",
                name="notification_channel",
                create_type=False,
            ),
            server_default=sa.text("'in_app'"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(metadata) = 'object'",
            name="chk_notifications_metadata_object",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_notifications_user_unread",
        "notifications",
        ["user_id", sa.text("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("is_read = false"),
    )

    op.create_table(
        "audit_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(payload) = 'object'", name="chk_audit_logs_payload_object"
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_audit_logs_entity_lookup",
        "audit_logs",
        ["entity_type", "entity_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "idx_audit_logs_actor_created",
        "audit_logs",
        ["actor_id", sa.text("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("actor_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("preventive_contracts")
    op.drop_table("maintenance_tickets")
    op.drop_table("arbitrage_proposals")
    op.drop_table("reservations")
    op.drop_table("priority_rules")
    op.drop_table("rooms")
    op.drop_table("users")
    op.drop_table("property_units")

    op.execute("DROP TYPE IF EXISTS notification_channel;")
    op.execute("DROP TYPE IF EXISTS r7_budget_status;")
    op.execute("DROP TYPE IF EXISTS maintenance_provider_type;")
    op.execute("DROP TYPE IF EXISTS maintenance_status;")
    op.execute("DROP TYPE IF EXISTS maintenance_urgency;")
    op.execute("DROP TYPE IF EXISTS arbitrage_status;")
    op.execute("DROP TYPE IF EXISTS arbitrage_trigger_type;")
    op.execute("DROP TYPE IF EXISTS reservation_source;")
    op.execute("DROP TYPE IF EXISTS reservation_status;")
    op.execute("DROP TYPE IF EXISTS reservation_usage_type;")
    op.execute("DROP TYPE IF EXISTS room_status;")
    op.execute("DROP TYPE IF EXISTS room_space_type;")
    op.execute("DROP TYPE IF EXISTS user_role;")
    op.execute("DROP TYPE IF EXISTS property_unit_type;")
