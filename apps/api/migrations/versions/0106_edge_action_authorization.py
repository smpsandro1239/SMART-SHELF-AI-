"""Add explicit, versioned Edge ACK capability grants and task classification."""
from alembic import op
import sqlalchemy as sa

revision = "0106_edge_action_authorization"
down_revision = "0105_edge_observability_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("replenishment_tasks", sa.Column("task_type", sa.String(length=32), nullable=True))
    op.execute("UPDATE replenishment_tasks SET task_type = 'REPLENISHMENT' WHERE task_type IS NULL")
    with op.batch_alter_table("replenishment_tasks") as batch:
        batch.alter_column("task_type", existing_type=sa.String(length=32), nullable=False,
                           server_default=sa.text("'REPLENISHMENT'"))
        batch.create_check_constraint("ck_replenishment_task_type_nonempty",
                                      "length(trim(task_type)) BETWEEN 1 AND 32")

    op.create_table(
        "edge_device_capability_grants",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("store_id", sa.Integer(), sa.ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("device_id", sa.String(120), nullable=False),
        sa.Column("capability_key", sa.String(40), nullable=False),
        sa.Column("grant_version", sa.Integer(), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["device_id", "store_id"], ["edge_devices.device_id", "edge_devices.store_id"],
                                ondelete="RESTRICT", name="fk_edge_capability_grant_device_store"),
        sa.CheckConstraint("capability_key IN ('ack.accepted', 'ack.started', 'ack.completed')",
                           name="ck_edge_capability_grant_key"),
        sa.CheckConstraint("grant_version > 0", name="ck_edge_capability_grant_version"),
        sa.CheckConstraint(
            "(revoked_at IS NULL AND revoked_by_user_id IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) >= 3)", name="ck_edge_capability_grant_revocation"),
        sa.UniqueConstraint("id", "device_id", "store_id", name="uq_edge_capability_grant_identity"),
    )
    op.create_index("uq_edge_capability_active_device_key", "edge_device_capability_grants",
                    ["device_id", "capability_key"], unique=True,
                    postgresql_where=sa.text("revoked_at IS NULL"), sqlite_where=sa.text("revoked_at IS NULL"))
    op.create_index("ix_edge_capability_grant_store_device", "edge_device_capability_grants",
                    ["store_id", "device_id", "grant_version"])
    op.create_table(
        "edge_device_capability_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("grant_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(120), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(8), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["grant_id", "device_id", "store_id"],
            ["edge_device_capability_grants.id", "edge_device_capability_grants.device_id",
             "edge_device_capability_grants.store_id"],
            ondelete="RESTRICT", name="fk_edge_capability_event_grant_identity"),
        sa.UniqueConstraint("grant_id", "event_type", name="uq_edge_capability_event_type"),
        sa.CheckConstraint("event_type IN ('GRANTED', 'REVOKED')", name="ck_edge_capability_event_type"),
        sa.CheckConstraint("length(trim(reason)) >= 3", name="ck_edge_capability_event_reason"),
    )
    op.create_index("ix_edge_capability_events_device_created", "edge_device_capability_events",
                    ["device_id", "created_at"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION guard_edge_capability_grant_mutation_0106()
            RETURNS trigger LANGUAGE plpgsql AS $function$
            BEGIN
                IF TG_OP = 'DELETE' OR OLD.revoked_at IS NOT NULL
                   OR (NEW.id, NEW.store_id, NEW.device_id, NEW.capability_key, NEW.grant_version,
                       NEW.granted_by_user_id, NEW.granted_at)
                      IS DISTINCT FROM
                      (OLD.id, OLD.store_id, OLD.device_id, OLD.capability_key, OLD.grant_version,
                       OLD.granted_by_user_id, OLD.granted_at)
                   OR NEW.revoked_at IS NULL OR NEW.revoked_by_user_id IS NULL
                   OR NEW.revocation_reason IS NULL OR length(trim(NEW.revocation_reason)) < 3 THEN
                    RAISE EXCEPTION 'capability grant is immutable except for one valid revocation'
                        USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END;
            $function$
        """)
        op.execute("""CREATE TRIGGER trg_edge_capability_grant_update_guard_0106
            BEFORE UPDATE ON edge_device_capability_grants FOR EACH ROW
            EXECUTE FUNCTION guard_edge_capability_grant_mutation_0106()""")
        op.execute("""CREATE TRIGGER trg_edge_capability_grant_delete_guard_0106
            BEFORE DELETE ON edge_device_capability_grants FOR EACH ROW
            EXECUTE FUNCTION guard_edge_capability_grant_mutation_0106()""")
        op.execute("""
            CREATE FUNCTION guard_edge_capability_event_immutability_0106()
            RETURNS trigger LANGUAGE plpgsql AS $function$
            BEGIN
                RAISE EXCEPTION 'capability events are append-only' USING ERRCODE = '23514';
            END;
            $function$
        """)
        op.execute("""CREATE TRIGGER trg_edge_capability_event_immutable_0106
            BEFORE UPDATE OR DELETE ON edge_device_capability_events FOR EACH ROW
            EXECUTE FUNCTION guard_edge_capability_event_immutability_0106()""")
    elif bind.dialect.name == "sqlite":
        op.execute("""CREATE TRIGGER trg_edge_capability_grant_update_guard_0106
            BEFORE UPDATE ON edge_device_capability_grants
            WHEN OLD.revoked_at IS NOT NULL OR NEW.id IS NOT OLD.id OR NEW.store_id IS NOT OLD.store_id
              OR NEW.device_id IS NOT OLD.device_id OR NEW.capability_key IS NOT OLD.capability_key
              OR NEW.grant_version IS NOT OLD.grant_version OR NEW.granted_by_user_id IS NOT OLD.granted_by_user_id
              OR NEW.granted_at IS NOT OLD.granted_at OR NEW.revoked_at IS NULL
              OR NEW.revoked_by_user_id IS NULL OR length(trim(NEW.revocation_reason)) < 3
            BEGIN SELECT RAISE(ABORT, 'capability grant is immutable except for one valid revocation'); END""")
        op.execute("""CREATE TRIGGER trg_edge_capability_grant_delete_guard_0106
            BEFORE DELETE ON edge_device_capability_grants
            BEGIN SELECT RAISE(ABORT, 'capability grant history is append-only'); END""")
        op.execute("""CREATE TRIGGER trg_edge_capability_event_update_guard_0106
            BEFORE UPDATE ON edge_device_capability_events
            BEGIN SELECT RAISE(ABORT, 'capability events are append-only'); END""")
        op.execute("""CREATE TRIGGER trg_edge_capability_event_delete_guard_0106
            BEFORE DELETE ON edge_device_capability_events
            BEGIN SELECT RAISE(ABORT, 'capability events are append-only'); END""")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_edge_capability_event_immutable_0106 ON edge_device_capability_events")
        op.execute("DROP FUNCTION IF EXISTS guard_edge_capability_event_immutability_0106()")
        op.execute("DROP TRIGGER IF EXISTS trg_edge_capability_grant_delete_guard_0106 ON edge_device_capability_grants")
        op.execute("DROP TRIGGER IF EXISTS trg_edge_capability_grant_update_guard_0106 ON edge_device_capability_grants")
        op.execute("DROP FUNCTION IF EXISTS guard_edge_capability_grant_mutation_0106()")
    elif bind.dialect.name == "sqlite":
        for name in ("trg_edge_capability_event_delete_guard_0106", "trg_edge_capability_event_update_guard_0106",
                     "trg_edge_capability_grant_delete_guard_0106", "trg_edge_capability_grant_update_guard_0106"):
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
    op.drop_index("ix_edge_capability_events_device_created", table_name="edge_device_capability_events")
    op.drop_table("edge_device_capability_events")
    op.drop_index("ix_edge_capability_grant_store_device", table_name="edge_device_capability_grants")
    op.drop_index("uq_edge_capability_active_device_key", table_name="edge_device_capability_grants")
    op.drop_table("edge_device_capability_grants")
    with op.batch_alter_table("replenishment_tasks") as batch:
        batch.drop_constraint("ck_replenishment_task_type_nonempty", type_="check")
        batch.drop_column("task_type")
