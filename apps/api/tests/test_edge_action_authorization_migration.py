"""SQLite coverage for the versioned Edge ACK capability migration."""
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError


def _migration():
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0106_edge_action_authorization.py"
    spec = importlib.util.spec_from_file_location("edge_action_authorization_migration", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _apply(migration, connection, operation="upgrade"):
    with Operations.context(MigrationContext.configure(connection)):
        getattr(migration, operation)()


def test_sqlite_capability_migration_classifies_tasks_and_guards_history(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'edge-capabilities.db'}")
    migration = _migration()
    with engine.begin() as db:
        db.exec_driver_sql("PRAGMA foreign_keys=ON")
        db.exec_driver_sql("CREATE TABLE stores (id INTEGER PRIMARY KEY)")
        db.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        db.exec_driver_sql("""CREATE TABLE edge_devices (
            device_id VARCHAR(120) NOT NULL PRIMARY KEY, store_id INTEGER NOT NULL,
            UNIQUE(device_id, store_id))""")
        db.exec_driver_sql("CREATE TABLE replenishment_tasks (id INTEGER PRIMARY KEY, store_id INTEGER NOT NULL)")
        db.exec_driver_sql("INSERT INTO stores VALUES (1)")
        db.exec_driver_sql("INSERT INTO users VALUES (7)")
        db.exec_driver_sql("INSERT INTO edge_devices VALUES ('edge-1', 1)")
        db.exec_driver_sql("INSERT INTO replenishment_tasks VALUES (11, 1)")
        _apply(migration, db)
        assert db.exec_driver_sql("SELECT task_type FROM replenishment_tasks WHERE id=11").scalar_one() == "REPLENISHMENT"
        db.exec_driver_sql("""INSERT INTO edge_device_capability_grants
            (id, store_id, device_id, capability_key, grant_version, granted_by_user_id)
            VALUES (1, 1, 'edge-1', 'ack.completed', 1, 7)""")
        db.exec_driver_sql("""INSERT INTO edge_device_capability_events
            (grant_id, device_id, store_id, event_type, actor_user_id, reason)
            VALUES (1, 'edge-1', 1, 'GRANTED', 7, 'Aprovado')""")
        with pytest.raises(IntegrityError):
            db.exec_driver_sql("UPDATE edge_device_capability_events SET reason='Alterado' WHERE id=1")
        with pytest.raises(IntegrityError):
            db.exec_driver_sql("DELETE FROM edge_device_capability_grants WHERE id=1")
        db.exec_driver_sql("""UPDATE edge_device_capability_grants
            SET revoked_at=CURRENT_TIMESTAMP, revoked_by_user_id=7, revocation_reason='Retirada' WHERE id=1""")
        with pytest.raises(IntegrityError):
            db.exec_driver_sql("UPDATE edge_device_capability_grants SET revocation_reason='Segunda alteração' WHERE id=1")
        _apply(migration, db, "downgrade")
        assert "edge_device_capability_grants" not in {
            row[0] for row in db.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "task_type" not in {row[1] for row in db.exec_driver_sql("PRAGMA table_info(replenishment_tasks)")}
    engine.dispose()
