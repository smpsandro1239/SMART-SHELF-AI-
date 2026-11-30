"""Observe the real reconciliation endpoint against the tenant shelf-lock helper.

Two independent PostgreSQL transactions are coordinated at the boundary between
Zone and Shelf locking. The API transaction uses the real HTTP endpoint and
migration 0099 trigger; the helper transaction calls the production helper.
"""
from threading import Event, Thread, local
from time import monotonic, sleep
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError

from app import main as main_module, models
from app.database import SessionLocal, engine, get_db
from app.main import app
from app.security import create_access_token


LOCK_TIMEOUT = "8s"
OBSERVATION_TIMEOUT_SECONDS = 5
TRANSACTION_TIMEOUT_SECONDS = 12

_pause_state = local()
helper_at_shelf_lock = Event()
release_helper = Event()


def _sqlstate(error: BaseException | None) -> str | None:
    seen: set[int] = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        code = getattr(current, "sqlstate", None)
        if code:
            return code
        original = getattr(current, "orig", None)
        code = getattr(original, "sqlstate", None)
        if code:
            return code
        current = getattr(current, "__cause__", None) or getattr(current, "__context__", None)
    return None


def _pause_before_helper_shelf_lock(
    _connection, _cursor, statement, _parameters, _context, _executemany
) -> None:
    sql = statement.lower()
    if (
        getattr(_pause_state, "enabled", False)
        and "from shelves" in sql
        and "for update" in sql
    ):
        _pause_state.enabled = False
        helper_at_shelf_lock.set()
        if not release_helper.wait(timeout=TRANSACTION_TIMEOUT_SECONDS):
            raise TimeoutError("coordinator did not release helper before timeout")


def _fixture(suffix: str) -> dict[str, int]:
    with SessionLocal() as db:
        store = models.Store(code=f"PG-RECON-LOCK-{suffix}", name="Reconciliation lock smoke")
        product = models.Product(
            sku=f"PG-RECON-LOCK-{suffix}",
            name="Reconciliation lock smoke product",
            is_active=True,
        )
        db.add_all([store, product])
        db.flush()
        zone = models.Zone(store_id=store.id, name=f"Reconciliation lock zone {suffix}")
        db.add(zone)
        db.flush()
        shelf = models.Shelf(zone_id=zone.id, code=f"PG-RECON-LOCK-{suffix}")
        db.add(shelf)
        db.flush()
        link = models.ShelfProduct(
            shelf_id=shelf.id,
            product_id=product.id,
            target_quantity=10,
            min_display_quantity=1,
        )
        supervisor = models.User(
            email=f"pg-recon-lock-{suffix}@example.test",
            full_name="PostgreSQL reconciliation lock smoke",
            password_hash="smoke-test-only",
            role="SUPERVISOR",
            store_id=store.id,
            is_active=True,
        )
        db.add_all([link, supervisor])
        db.commit()
        return {
            "store_id": store.id,
            "zone_id": zone.id,
            "shelf_id": shelf.id,
            "product_id": product.id,
            "user_id": supervisor.id,
        }


def _bearer(user_id: int) -> dict[str, str]:
    token, _ = create_access_token(user_id=user_id, role="SUPERVISOR")
    return {"Authorization": f"Bearer {token}"}


def _cleanup(data: dict[str, int]) -> None:
    with SessionLocal() as db:
        db.execute(
            text(
                """
                DELETE FROM inventory_reconciliation_events
                WHERE reconciliation_id IN (
                    SELECT id FROM inventory_reconciliations WHERE shelf_id = :shelf_id
                )
                """
            ),
            {"shelf_id": data["shelf_id"]},
        )
        db.execute(
            text("DELETE FROM inventory_reconciliations WHERE shelf_id = :shelf_id"),
            {"shelf_id": data["shelf_id"]},
        )
        db.execute(text("DELETE FROM shelf_products WHERE shelf_id = :shelf_id"),
                   {"shelf_id": data["shelf_id"]})
        db.execute(text("DELETE FROM shelves WHERE id = :shelf_id"),
                   {"shelf_id": data["shelf_id"]})
        db.execute(text("DELETE FROM zones WHERE id = :zone_id"),
                   {"zone_id": data["zone_id"]})
        db.execute(text("DELETE FROM products WHERE id = :product_id"),
                   {"product_id": data["product_id"]})
        db.execute(text("DELETE FROM users WHERE id = :user_id"),
                   {"user_id": data["user_id"]})
        db.execute(text("DELETE FROM stores WHERE id = :store_id"),
                   {"store_id": data["store_id"]})
        db.commit()


def main() -> None:
    suffix = uuid4().hex[:10]
    data = _fixture(suffix)
    helper_name = f"ss-recon-helper-{suffix}"
    api_name = f"ss-recon-api-{suffix}"

    helper_pid: list[int] = []
    api_pid: list[int] = []
    helper_result: dict[str, object] = {}
    api_result: dict[str, object] = {}
    api_pid_ready = Event()
    api_finished = Event()

    original_settings = main_module.settings
    original_overrides = app.dependency_overrides.copy()

    def api_db_override():
        db = SessionLocal()
        try:
            db.execute(
                text("SELECT set_config('application_name', :name, false)"),
                {"name": api_name},
            )
            api_pid.append(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
            db.execute(text("SET LOCAL statement_timeout = '10000ms'"))
            api_pid_ready.set()
            yield db
        finally:
            db.close()

    def helper_transaction() -> None:
        db = SessionLocal()
        try:
            db.execute(
                text("SELECT set_config('application_name', :name, false)"),
                {"name": helper_name},
            )
            helper_pid.append(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
            db.execute(text("SET LOCAL statement_timeout = '10000ms'"))
            actor = db.get(models.User, data["user_id"])
            _pause_state.enabled = True
            main_module._lock_store_scoped_shelf(db, data["shelf_id"], actor)
            db.commit()
            helper_result["committed"] = True
        except BaseException as exc:
            db.rollback()
            helper_result["error"] = exc
        finally:
            _pause_state.enabled = False
            db.close()

    def reconciliation_request() -> None:
        try:
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/inventory/reconciliations",
                    json={
                        "store_id": data["store_id"],
                        "shelf_id": data["shelf_id"],
                        "product_id": data["product_id"],
                        "reason": "PostgreSQL lock interaction smoke",
                    },
                    headers=_bearer(data["user_id"]),
                )
            api_result["status_code"] = response.status_code
            api_result["body"] = response.text[:1000]
        except BaseException as exc:
            api_result["error"] = exc
        finally:
            api_finished.set()

    event.listen(engine, "before_cursor_execute", _pause_before_helper_shelf_lock)
    main_module.settings = original_settings.model_copy(update={"app_env": "production"})
    app.dependency_overrides[get_db] = api_db_override

    helper_thread = Thread(target=helper_transaction, name=helper_name, daemon=True)
    api_thread = Thread(target=reconciliation_request, name=api_name, daemon=True)

    try:
        helper_thread.start()
        assert helper_at_shelf_lock.wait(timeout=5), (
            "helper did not reach the instrumented point immediately before its Shelf lock"
        )
        assert helper_pid, "helper PostgreSQL backend PID was not captured"

        api_thread.start()
        assert api_pid_ready.wait(timeout=5), "API PostgreSQL backend PID was not captured"
        assert api_pid, "API backend PID holder is empty"

        observer = SessionLocal()
        observed_wait = None
        diagnostics = None
        deadline = monotonic() + OBSERVATION_TIMEOUT_SECONDS
        try:
            while monotonic() < deadline and not api_finished.is_set():
                row = observer.execute(
                    text(
                        """
                        SELECT wait_event_type, wait_event,
                               pg_blocking_pids(pid) AS blocking_pids,
                               left(query, 500) AS query
                        FROM pg_stat_activity
                        WHERE pid = :pid
                        """
                    ),
                    {"pid": api_pid[0]},
                ).one_or_none()
                if (
                    row is not None
                    and row.wait_event_type == "Lock"
                    and helper_pid[0] in (row.blocking_pids or [])
                ):
                    observed_wait = row
                    break
                sleep(0.02)

            if observed_wait is None:
                diagnostics = observer.execute(
                    text(
                        """
                        SELECT pid, application_name, state, wait_event_type,
                               wait_event, pg_blocking_pids(pid) AS blockers,
                               left(query, 500) AS query
                        FROM pg_stat_activity
                        WHERE application_name IN (:helper_name, :api_name)
                        ORDER BY pid
                        """
                    ),
                    {"helper_name": helper_name, "api_name": api_name},
                ).mappings().all()
        finally:
            observer.close()

        assert observed_wait is not None, (
            "API transaction did not enter a PostgreSQL lock wait blocked by the helper; "
            f"diagnostics={diagnostics}"
        )

        # While the helper is paused before locking Shelf, NOWAIT checks whether
        # the trigger already holds a conflicting lock on that same row.
        probe = SessionLocal()
        api_holds_shelf = False
        try:
            try:
                probe.execute(
                    text("SELECT id FROM shelves WHERE id = :shelf_id FOR UPDATE NOWAIT"),
                    {"shelf_id": data["shelf_id"]},
                ).one()
            except DBAPIError as exc:
                probe.rollback()
                if _sqlstate(exc) != "55P03":
                    raise
                api_holds_shelf = True
            else:
                probe.rollback()
        finally:
            probe.close()

        release_helper.set()
        helper_thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        api_thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        assert not helper_thread.is_alive(), "helper transaction exceeded the global timeout"
        assert not api_thread.is_alive(), "API reconciliation request exceeded the global timeout"

        helper_error = helper_result.get("error")
        api_error = api_result.get("error")
        helper_state = _sqlstate(helper_error) if isinstance(helper_error, BaseException) else None
        api_state = _sqlstate(api_error) if isinstance(api_error, BaseException) else None
        deadlock_victims = [
            label for label, state in (("helper", helper_state), ("api", api_state))
            if state == "40P01"
        ]
        timeout_states = {"55P03", "57014"}
        timeout_outcomes = [
            (label, state)
            for label, state in (("helper", helper_state), ("api", api_state))
            if state in timeout_states
        ]

        if timeout_outcomes:
            raise AssertionError(
                "PostgreSQL lock timeout occurred instead of a conclusive result: "
                f"{timeout_outcomes}"
            )

        if deadlock_victims:
            assert len(deadlock_victims) == 1, (
                f"expected exactly one PostgreSQL deadlock victim, got {deadlock_victims}"
            )
            survivor_succeeded = (
                helper_result.get("committed") is True
                if deadlock_victims[0] == "api"
                else api_result.get("status_code") == 201
            )
            assert survivor_succeeded, (
                "transaction not selected as deadlock victim did not complete successfully; "
                f"helper={helper_result}, api={api_result}"
            )
            outcome = f"deadlock detected (40P01); victim={deadlock_victims[0]}"
            expected_reconciliations = 0 if deadlock_victims[0] == "api" else 1
        else:
            assert helper_result.get("committed") is True, (
                f"helper transaction did not commit: {helper_result}"
            )
            assert api_result.get("status_code") == 201, (
                f"reconciliation endpoint did not return HTTP 201: {api_result}"
            )
            outcome = "serialized without deadlock"
            expected_reconciliations = 1

        with SessionLocal() as verify:
            reconciliation_count = verify.query(models.InventoryReconciliation).filter_by(
                store_id=data["store_id"],
                shelf_id=data["shelf_id"],
                product_id=data["product_id"],
            ).count()
            event_count = (
                verify.query(models.InventoryReconciliationEvent)
                .join(
                    models.InventoryReconciliation,
                    models.InventoryReconciliation.id
                    == models.InventoryReconciliationEvent.reconciliation_id,
                )
                .filter(models.InventoryReconciliation.shelf_id == data["shelf_id"])
                .count()
            )
            assert reconciliation_count == expected_reconciliations, (
                f"expected {expected_reconciliations} reconciliations, got {reconciliation_count}"
            )
            assert event_count == expected_reconciliations, (
                f"expected {expected_reconciliations} audit events, got {event_count}"
            )
            shelf = verify.query(models.Shelf).filter_by(id=data["shelf_id"]).one()
            zone = verify.query(models.Zone).filter_by(id=data["zone_id"]).one()
            assert shelf.zone_id == zone.id
            assert zone.store_id == data["store_id"]
            assert verify.query(models.ShelfProduct).filter_by(
                shelf_id=data["shelf_id"], product_id=data["product_id"]
            ).count() == 1

        print(
            "PostgreSQL reconciliation/shelf-lock interaction smoke passed: "
            f"{outcome}; API wait_event={observed_wait.wait_event}; "
            f"API held Shelf lock before helper release={api_holds_shelf}; "
            f"helper_pid={helper_pid[0]}; api_pid={api_pid[0]}. "
            "Reconciliation, audit-event and shelf/store lineage verified."
        )
    finally:
        release_helper.set()
        if helper_thread.ident is not None:
            helper_thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        if api_thread.ident is not None:
            api_thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        event.remove(engine, "before_cursor_execute", _pause_before_helper_shelf_lock)
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        main_module.settings = original_settings
        if not helper_thread.is_alive() and not api_thread.is_alive():
            _cleanup(data)


if __name__ == "__main__":
    main()
