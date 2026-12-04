from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261204_0004"
down_revision: Union[str, Sequence[str], None] = "20261203_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE property_unit_type ADD VALUE IF NOT EXISTS 'departement';")
        op.execute("ALTER TYPE property_unit_type ADD VALUE IF NOT EXISTS 'rectorat';")
        op.execute("ALTER TYPE reservation_usage_type ADD VALUE IF NOT EXISTS 'manifestation';")
        op.execute("ALTER TYPE reservation_usage_type ADD VALUE IF NOT EXISTS 'soutenance';")
        op.execute("ALTER TYPE maintenance_urgency ADD VALUE IF NOT EXISTS 'urgent';")
        op.execute("ALTER TYPE maintenance_urgency ADD VALUE IF NOT EXISTS 'important';")
        op.execute("ALTER TYPE maintenance_urgency ADD VALUE IF NOT EXISTS 'normal';")

    op.execute(
        "DO $$ BEGIN CREATE TYPE room_owner_scope AS ENUM ('faculte', 'rectorat'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE user_sub_role AS ENUM ('gestionnaire_salles', 'responsable_maintenance', 'agent_maintenance'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE inventory_condition AS ENUM ('neuf', 'bon', 'usure', 'hors_service'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE attribution_status AS ENUM ('brouillon', 'publiee'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE academic_event_type AS ENUM ('jour_ferie', 'vacances', 'periode_examens', 'ramadan'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE reservation_usage_status AS ENUM ('oui', 'non', 'inconnu'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )

    op.add_column(
        "property_units",
        sa.Column(
            "opening_hours",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text(
                '\'{"sun": {"open": "07:30", "close": "18:30"}, '
                '"mon": {"open": "07:30", "close": "18:30"}, '
                '"tue": {"open": "07:30", "close": "18:30"}, '
                '"wed": {"open": "07:30", "close": "18:30"}, '
                '"thu": {"open": "07:30", "close": "18:30"}, '
                '"fri": null, "sat": null, '
                '"ramadan_override": {"open": "08:30", "close": "16:30"}}\'::jsonb'
            ),
        ),
    )
    op.add_column(
        "property_units",
        sa.Column(
            "is_map_anchor",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.add_column("rooms", sa.Column("exam_capacity", sa.Integer(), nullable=True))
    op.execute("UPDATE rooms SET exam_capacity = GREATEST(1, nominal_capacity / 2) WHERE exam_capacity IS NULL;")
    op.alter_column(
        "rooms",
        "exam_capacity",
        nullable=False,
        server_default=sa.text("1"),
    )
    op.create_check_constraint(
        "chk_rooms_exam_capacity_valid",
        "rooms",
        "exam_capacity > 0 AND exam_capacity <= max_capacity",
    )
    op.add_column(
        "rooms",
        sa.Column(
            "owner_scope",
            postgresql.ENUM("faculte", "rectorat", name="room_owner_scope", create_type=False),
            nullable=False,
            server_default=sa.text("'faculte'"),
        ),
    )
    op.create_index("idx_rooms_owner_scope", "rooms", ["owner_scope", "status"])

    op.add_column(
        "users",
        sa.Column(
            "sub_role",
            postgresql.ENUM(
                "gestionnaire_salles",
                "responsable_maintenance",
                "agent_maintenance",
                name="user_sub_role",
                create_type=False,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "users",
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("faculty_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_department_id",
        "users",
        "property_units",
        ["department_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_users_faculty_id",
        "users",
        "property_units",
        ["faculty_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_users_department_id", "users", ["department_id"])
    op.create_index("idx_users_faculty_id", "users", ["faculty_id"])
    op.create_index("idx_users_role_sub_role", "users", ["role", "sub_role"])

    op.add_column(
        "reservations",
        sa.Column("attendance_opened", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "reservations",
        sa.Column(
            "usage_status",
            postgresql.ENUM("oui", "non", "inconnu", name="reservation_usage_status", create_type=False),
            nullable=False,
            server_default=sa.text("'inconnu'"),
        ),
    )
    op.add_column(
        "reservations",
        sa.Column("activity_mode", sa.String(length=24), nullable=True),
    )
    op.add_column(
        "reservations",
        sa.Column(
            "override_calendar",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "reservations",
        sa.Column(
            "reminder_48h_sent",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_index(
        "idx_reservations_usage_reporting",
        "reservations",
        ["status", "usage_status", "attendance_opened", "start_time"],
    )

    op.create_table(
        "inventory_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("inventory_number", sa.String(length=64), nullable=False),
        sa.Column("designation", sa.String(length=255), nullable=False),
        sa.Column(
            "category",
            sa.String(length=64),
            server_default=sa.text("'mobilier'"),
            nullable=False,
        ),
        sa.Column(
            "condition",
            postgresql.ENUM("neuf", "bon", "usure", "hors_service", name="inventory_condition", create_type=False),
            server_default=sa.text("'bon'"),
            nullable=False,
        ),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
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
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("inventory_number"),
    )
    op.create_index("idx_inventory_items_room_id", "inventory_items", ["room_id"])
    op.create_index("idx_inventory_items_condition", "inventory_items", ["condition"])

    op.create_table(
        "inventory_movements",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("to_room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("moved_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "moved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "from_room_id IS NULL OR from_room_id <> to_room_id",
            name="chk_inventory_movement_distinct_rooms",
        ),
        sa.ForeignKeyConstraint(["from_room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["moved_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["to_room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_inventory_movements_item_moved_at",
        "inventory_movements",
        ["item_id", sa.text("moved_at DESC")],
    )

    op.add_column(
        "maintenance_tickets",
        sa.Column("inventory_item_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_maintenance_tickets_inventory_item_id",
        "maintenance_tickets",
        "inventory_items",
        ["inventory_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "maintenance_tickets",
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE maintenance_tickets SET due_at = CASE "
        "WHEN urgency::text IN ('urgent', 'critique') THEN created_at + INTERVAL '24 hours' "
        "WHEN urgency::text IN ('important', 'haute') THEN created_at + INTERVAL '72 hours' "
        "ELSE created_at + INTERVAL '7 days' END "
        "WHERE due_at IS NULL;"
    )
    op.alter_column(
        "maintenance_tickets",
        "due_at",
        nullable=False,
        server_default=sa.text("now()"),
    )
    op.add_column(
        "maintenance_tickets",
        sa.Column(
            "escalation_level",
            sa.SmallInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "maintenance_tickets",
        sa.Column(
            "is_blocking",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "maintenance_tickets",
        sa.Column(
            "is_recurring_alert",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_check_constraint(
        "chk_maintenance_escalation_level",
        "maintenance_tickets",
        "escalation_level BETWEEN 0 AND 2",
    )
    op.create_index(
        "idx_maintenance_overdue_scan",
        "maintenance_tickets",
        ["status", "due_at", "escalation_level"],
        postgresql_where=sa.text("status NOT IN ('resolu', 'cloture')"),
    )
    op.create_index(
        "idx_maintenance_room_created_30d",
        "maintenance_tickets",
        ["room_id", "created_at"],
    )

    op.create_table(
        "room_attributions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("semester", sa.String(length=16), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "shared_slots",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM("brouillon", "publiee", name="attribution_status", create_type=False),
            server_default=sa.text("'brouillon'"),
            nullable=False,
        ),
        sa.Column("attributed_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
            "semester ~ '^[0-9]{4}-S[12]$'",
            name="chk_room_attributions_semester_format",
        ),
        sa.ForeignKeyConstraint(["attributed_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["property_units.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("room_id", "semester", name="uq_room_attributions_room_semester"),
    )
    op.create_index(
        "idx_room_attributions_semester_dept",
        "room_attributions",
        ["semester", "department_id", "status"],
    )

    op.create_table(
        "academic_calendar",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                "jour_ferie",
                "vacances",
                "periode_examens",
                "ramadan",
                name="academic_event_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_date >= start_date", name="chk_academic_calendar_dates"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_academic_calendar_range",
        "academic_calendar",
        ["start_date", "end_date", "event_type"],
    )


def downgrade() -> None:
    op.drop_index("idx_academic_calendar_range", table_name="academic_calendar")
    op.drop_table("academic_calendar")

    op.drop_index("idx_room_attributions_semester_dept", table_name="room_attributions")
    op.drop_table("room_attributions")

    op.drop_index("idx_maintenance_room_created_30d", table_name="maintenance_tickets")
    op.drop_index("idx_maintenance_overdue_scan", table_name="maintenance_tickets")
    op.drop_constraint("chk_maintenance_escalation_level", "maintenance_tickets", type_="check")
    op.drop_column("maintenance_tickets", "is_recurring_alert")
    op.drop_column("maintenance_tickets", "is_blocking")
    op.drop_column("maintenance_tickets", "escalation_level")
    op.drop_column("maintenance_tickets", "due_at")
    op.drop_constraint(
        "fk_maintenance_tickets_inventory_item_id",
        "maintenance_tickets",
        type_="foreignkey",
    )
    op.drop_column("maintenance_tickets", "inventory_item_id")

    op.drop_index("idx_inventory_movements_item_moved_at", table_name="inventory_movements")
    op.drop_table("inventory_movements")

    op.drop_index("idx_inventory_items_condition", table_name="inventory_items")
    op.drop_index("idx_inventory_items_room_id", table_name="inventory_items")
    op.drop_table("inventory_items")

    op.drop_index("idx_reservations_usage_reporting", table_name="reservations")
    op.drop_column("reservations", "reminder_48h_sent")
    op.drop_column("reservations", "override_calendar")
    op.drop_column("reservations", "activity_mode")
    op.drop_column("reservations", "usage_status")
    op.drop_column("reservations", "attendance_opened")

    op.drop_index("idx_users_role_sub_role", table_name="users")
    op.drop_index("idx_users_faculty_id", table_name="users")
    op.drop_index("idx_users_department_id", table_name="users")
    op.drop_constraint("fk_users_faculty_id", "users", type_="foreignkey")
    op.drop_constraint("fk_users_department_id", "users", type_="foreignkey")
    op.drop_column("users", "faculty_id")
    op.drop_column("users", "department_id")
    op.drop_column("users", "sub_role")

    op.drop_index("idx_rooms_owner_scope", table_name="rooms")
    op.drop_column("rooms", "owner_scope")
    op.drop_constraint("chk_rooms_exam_capacity_valid", "rooms", type_="check")
    op.drop_column("rooms", "exam_capacity")

    op.drop_column("property_units", "is_map_anchor")
    op.drop_column("property_units", "opening_hours")

    op.execute("DROP TYPE IF EXISTS reservation_usage_status;")
    op.execute("DROP TYPE IF EXISTS academic_event_type;")
    op.execute("DROP TYPE IF EXISTS attribution_status;")
    op.execute("DROP TYPE IF EXISTS inventory_condition;")
    op.execute("DROP TYPE IF EXISTS user_sub_role;")
    op.execute("DROP TYPE IF EXISTS room_owner_scope;")
