"""Reproduce the Product -> Store -> Task -> Product PostgreSQL deadlock.

Three real API requests hold their first row lock before being released to
request the next lock. The smoke passes only after PostgreSQL exposes the
complete three-PID wait cycle, selects exactly one 40P01 victim, and persisted
state proves transaction atomicity for both victim and survivors.
"""
from threading import Event, Lock, Thread, local
from time import monotonic, sleep
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError

from app import main as main_module, models
from app.database import SessionLocal, engine, get_db
from app.main import app


DEADLOCK_TIMEOUT = "15s"
LOCK_TIMEOUT = "30s"
STATEMENT_TIMEOUT = "35s"
COORDINATION_TIMEOUT_SECONDS = 12
TRANSACTION_TIMEOUT_SECONDS = 40

_state = local()
_state_lock = Lock()
_first_lock_reached = {label: Event() for label in ("T1", "T2", "T3")}
_release_first_locks = Event()
_backend_pids: dict[str, int] = {}
_outcomes: dict[str, dict[str, object]] = {}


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


def _after_cursor_execute(
    _connection, _cursor, statement, _parameters, _context, _executemany
) -> None:
    label = _connection.info.get("deadlock_smoke_label")
    if label not in _first_lock_reached:
        return
    sql = statement.lower()
    if "for update" not in sql:
        return
    expected_table = {
        "T1": "from products",
        "T2": "from stores",
        "T3": "from replenishment_tasks",
    }[label]
    if expected_table not in sql or _first_lock_reached[label].is_set():
        return

    # after_cursor_execute runs only after PostgreSQL returned the locked row.
    _first_lock_reached[label].set()
    if not _release_first_locks.wait(timeout=TRANSACTION_TIMEOUT_SECONDS):
        raise TimeoutError(f"coordinator did not release {label} after first row lock")


def _fixture(suffix: str) -> dict[str, int | str]:
    now = models.utc_now()
    with SessionLocal() as db:
        store = models.Store(
            code=f"PG-3WAY-{suffix}",
            name="PostgreSQL three-way deadlock smoke",
        )
        product = models.Product(
            sku=f"PG-3WAY-{suffix}",
            name="PostgreSQL three-way deadlock smoke product",
            is_active=True,
        )
        db.add_all([store, product])
        db.flush()

        zone = models.Zone(store_id=store.id, name=f"Three-way deadlock zone {suffix}")
        user = models.User(
            email=f"pg-3way-{suffix}@example.test",
            full_name="PostgreSQL three-way deadlock smoke",
            password_hash="smoke-test-only",
            role="SUPERVISOR",
            store_id=store.id,
            is_active=True,
        )
        device = models.EdgeDevice(
            device_id=f"pg-3way-device-{suffix}",
            store_id=store.id,
            device_type="fixed_camera",
            status="ACTIVE",
        )
        db.add_all([zone, user, device])
        db.flush()

        shelf = models.Shelf(zone_id=zone.id, code=f"PG-3WAY-{suffix}")
        db.add(shelf)
        db.flush()

        link = models.ShelfProduct(
            shelf_id=shelf.id,
            product_id=product.id,
            target_quantity=10,
            min_display_quantity=2,
        )
        task = models.ReplenishmentTask(
            store_id=store.id,
            shelf_id=shelf.id,
            product_id=product.id,
            status="PENDING",
            priority="NORMAL",
        )
        observation = models.Observation(
            shelf_id=shelf.id,
            product_id=product.id,
            source="pg_3way_deadlock",
            status="LOW_STOCK",
            confidence=0.95,
            observed_quantity=1,
            observed_at=now,
        )
        policy = models.InventoryFreshnessPolicy(
            store_id=store.id,
            source="WMS",
            max_age_minutes=240,
            backroom_location_code="BACKROOM-CI",
        )
        snapshot = models.InventorySnapshot(
            store_id=store.id,
            product_id=product.id,
            on_hand_quantity=10,
            reserved_quantity=0,
            source="WMS",
            external_reference=f"PG-3WAY-{suffix}",
            location_code="BACKROOM-CI",
            availability_status="AVAILABLE",
            captured_at=now,
        )
        db.add_all([link, task, observation, policy, snapshot])
        db.commit()

        return {
            "store_id": store.id,
            "zone_id": zone.id,
            "shelf_id": shelf.id,
            "product_id": product.id,
            "user_id": user.id,
            "device_id": device.device_id,
            "initial_task_id": task.id,
        }


def _headers(_user_id: int) -> dict[str, str]:
    # The smoke injects its isolated supervisor actor through _request_user,
    # matching the established PostgreSQL Edge-assignment smoke contract.
    return {}

def _prepare_completed_task(data: dict[str, int | str]) -> int:
    headers = _headers(int(data["user_id"]))
    task_id = int(data["initial_task_id"])
    valid_from = models.utc_now()

    with TestClient(app) as client:
        assignment_response = client.post(
            f"/api/v1/stores/{data['store_id']}/edge-devices/{data['device_id']}"
            f"/tasks/{task_id}/assignment",
            headers=headers,
            json={
                "reason": "Preparação do smoke de deadlock de três vias",
                "valid_from": valid_from.isoformat(),
                "valid_until": (valid_from + timedelta(hours=2)).isoformat(),
                "allowed_actions": [],
            },
        )
        assert assignment_response.status_code == 201, (
            "Edge assignment fixture creation failed: "
            f"{assignment_response.status_code} {assignment_response.text[:1000]}"
        )
        assignment_id = int(assignment_response.json()["id"])

        assigned = client.patch(
            f"/api/v1/tasks/{task_id}/status",
            headers=headers,
            json={"status": "ASSIGNED", "assigned_to": "CI Supervisor"},
        )
        assert assigned.status_code == 200, (
            f"Task ASSIGNED transition failed: {assigned.status_code} {assigned.text[:1000]}"
        )

        in_progress = client.patch(
            f"/api/v1/tasks/{task_id}/status",
            headers=headers,
            json={"status": "IN_PROGRESS"},
        )
        assert in_progress.status_code == 200, (
            f"Task IN_PROGRESS transition failed: {in_progress.status_code} {in_progress.text[:1000]}"
        )

        completed = client.patch(
            f"/api/v1/tasks/{task_id}/status",
            headers=headers,
            json={"status": "COMPLETED", "actual_quantity": 1},
        )
        assert completed.status_code == 200, (
            f"Task COMPLETED transition failed: {completed.status_code} {completed.text[:1000]}"
        )

    with SessionLocal() as db:
        assignment = db.get(models.EdgeDeviceTaskAssignment, assignment_id)
        task = db.get(models.ReplenishmentTask, task_id)
        assert assignment is not None and assignment.revoked_at is None
        assert task is not None and task.status == "COMPLETED"
        assert task.actual_quantity is not None and float(task.actual_quantity) == 1
        assert task.completed_at is not None
        return assignment_id


def _request_db_override(request: Request):
    db = SessionLocal()
    path = request.url.path
    if path == "/api/v1/tasks/from-operational-decision":
        label = "T1"
    elif path.endswith("/revoke"):
        label = "T2"
    elif path.endswith("/reconcile-inventory"):
        label = "T3"
    else:
        label = None
    try:
        if label:
            db.connection().info["deadlock_smoke_label"] = label
        if label:
            db.execute(
                text("SELECT set_config('application_name', :name, true)"),
                {"name": f"pg-3way-{label.lower()}"},
            )
            pid = int(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            with _state_lock:
                _backend_pids[label] = pid
            # deadlock_timeout is transaction-local and is restored automatically
            # when the request transaction ends or rolls back.
            db.execute(text(f"SET LOCAL deadlock_timeout = '{DEADLOCK_TIMEOUT}'"))
            db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
            db.execute(text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
        yield db
    finally:
        try:
            db.connection().info.pop("deadlock_smoke_label", None)
        except Exception:
            pass
        db.close()


def _run_request(label: str, url: str, payload: dict, headers: dict[str, str]) -> None:
    try:
        # A separate TestClient and request thread are used for each transaction.
        with TestClient(app) as client:
            response = client.post(url, json=payload, headers=headers)
        _outcomes[label] = {
            "status_code": response.status_code,
            "body": response.text[:1500],
        }
    except BaseException as exc:
        _outcomes[label] = {"error": exc, "sqlstate": _sqlstate(exc)}


def _probe_row_lock(table: str, row_id: int | str) -> bool:
    probe = SessionLocal()
    try:
        try:
            probe.execute(
                text(f"SELECT 1 FROM {table} WHERE id = :row_id FOR UPDATE NOWAIT"),
                {"row_id": row_id},
            ).one()
            probe.rollback()
            return False
        except DBAPIError as exc:
            probe.rollback()
            if _sqlstate(exc) == "55P03":
                return True
            raise
    finally:
        probe.close()


def _observe_cycle(pids: dict[str, int]) -> dict[str, list[int]] | None:
    observer = SessionLocal()
    try:
        rows = observer.execute(
            text(
                """
                SELECT pid, wait_event_type, wait_event,
                       pg_blocking_pids(pid) AS blockers,
                       left(query, 600) AS query
                FROM pg_stat_activity
                WHERE pid = ANY(:pids)
                """
            ),
            {"pids": list(pids.values())},
        ).mappings().all()
        by_pid = {int(row["pid"]): row for row in rows}
        expected = {
            "T1": pids["T2"],
            "T2": pids["T3"],
            "T3": pids["T1"],
        }
        graph: dict[str, list[int]] = {}
        for label, pid in pids.items():
            row = by_pid.get(pid)
            if row is None or row["wait_event_type"] != "Lock":
                return None
            blockers = [int(value) for value in (row["blockers"] or [])]
            graph[label] = blockers
            if expected[label] not in blockers:
                return None
        return graph
    finally:
        observer.close()


def _verify_persisted_outcomes(
    data: dict[str, int | str], assignment_id: int, victim: str
) -> None:
    store_id = int(data["store_id"])
    shelf_id = int(data["shelf_id"])
    product_id = int(data["product_id"])
    initial_task_id = int(data["initial_task_id"])

    with SessionLocal() as db:
        tasks = db.query(models.ReplenishmentTask).filter_by(
            store_id=store_id, shelf_id=shelf_id, product_id=product_id
        ).all()
        created_tasks = [task for task in tasks if task.id != initial_task_id]
        assert len(created_tasks) == (0 if victim == "T1" else 1), (
            f"T1 atomicity failed: victim={victim}, created task IDs="
            f"{[task.id for task in created_tasks]}"
        )
        if victim != "T1":
            task = created_tasks[0]
            event_types = [
                row.event_type for row in db.query(models.ReplenishmentTaskEvent)
                .filter_by(task_id=task.id).order_by(models.ReplenishmentTaskEvent.id).all()
            ]
            assert "CREATED" in event_types and "APPROVED" in event_types, (
                f"T1 committed task without its complete audit events: {event_types}"
            )

        assignment = db.get(models.EdgeDeviceTaskAssignment, assignment_id)
        assert assignment is not None
        revoke_events = db.query(models.EdgeDeviceTaskAssignmentEvent).filter_by(
            assignment_id=assignment_id, event_type="REVOKED"
        ).count()
        if victim == "T2":
            assert assignment.revoked_at is None and revoke_events == 0, (
                "T2 victim left partial revocation state"
            )
        else:
            assert assignment.revoked_at is not None and revoke_events == 1, (
                "T2 survivor did not persist revocation and its audit event"
            )

        movement_count = db.query(models.InventoryMovement).filter_by(
            task_id=initial_task_id
        ).count()
        movement_event_count = db.query(models.InventoryMovementEvent).filter(
            models.InventoryMovementEvent.store_id == store_id,
            models.InventoryMovementEvent.event_type == "MOVEMENT_RECORDED",
        ).count()
        reconciliation_events = db.query(models.ReplenishmentTaskEvent).filter_by(
            task_id=initial_task_id, event_type="INVENTORY_RECONCILED"
        ).count()
        if victim == "T3":
            assert movement_count == 0
            assert reconciliation_events == 0
            assert movement_event_count == 0
        else:
            assert movement_count == 1, "T3 survivor did not persist exactly one movement"
            assert reconciliation_events == 1, (
                "T3 survivor did not persist the task reconciliation event"
            )
            assert movement_event_count == 1, (
                "T3 survivor did not persist the movement audit event"
            )


def main() -> None:
    suffix = uuid4().hex[:10]
    data = _fixture(suffix)
    actor = SimpleNamespace(
        id=int(data["user_id"]),
        full_name="PostgreSQL three-way deadlock smoke",
        role="SUPERVISOR",
        store_id=int(data["store_id"]),
        is_active=True,
    )
    original_request_user = main_module._request_user
    main_module._request_user = lambda _db, _request: actor
    assignment_id = _prepare_completed_task(data)
    headers = _headers(int(data["user_id"]))
    task_id = int(data["initial_task_id"])

    urls = {
        "T1": "/api/v1/tasks/from-operational-decision?approved=true",
        "T2": f"/api/v1/edge-task-assignments/{assignment_id}/revoke",
        "T3": f"/api/v1/tasks/{task_id}/reconcile-inventory",
    }
    payloads = {
        "T1": {
            "store_id": data["store_id"],
            "shelf_id": data["shelf_id"],
            "product_id": data["product_id"],
            "priority": "NORMAL",
        },
        "T2": {"reason": "Revogação concorrente do smoke PostgreSQL"},
        "T3": {"reason": "Reconciliação concorrente do smoke PostgreSQL"},
    }

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = _request_db_override
    event.listen(engine, "after_cursor_execute", _after_cursor_execute)

    threads = [
        Thread(
            target=_run_request,
            args=(label, urls[label], payloads[label], headers),
            name=f"pg-3way-{label.lower()}",
            daemon=True,
        )
        for label in ("T1", "T2", "T3")
    ]

    try:
        for thread in threads:
            thread.start()

        reached = {
            label: _first_lock_reached[label].wait(timeout=COORDINATION_TIMEOUT_SECONDS)
            for label in ("T1", "T2", "T3")
        }
        assert all(reached.values()), (
            "Not all transactions acquired their first row lock before coordination "
            f"timeout; reached={reached}; pids={_backend_pids}"
        )
        assert set(_backend_pids) == {"T1", "T2", "T3"}

        # A NOWAIT probe must fail independently for each row, proving that
        # PostgreSQL—not merely the SQL event hook—currently protects it.
        owned = {
            "T1": _probe_row_lock("products", int(data["product_id"])),
            "T2": _probe_row_lock("stores", int(data["store_id"])),
            "T3": _probe_row_lock("replenishment_tasks", task_id),
        }
        assert all(owned.values()), (
            f"First-lock ownership was not independently confirmed: {owned}"
        )

        _release_first_locks.set()
        pids = dict(_backend_pids)
        deadline = monotonic() + COORDINATION_TIMEOUT_SECONDS
        observed_graph = None
        while monotonic() < deadline:
            observed_graph = _observe_cycle(pids)
            if observed_graph is not None:
                break
            if any(not thread.is_alive() for thread in threads):
                break
            sleep(0.01)

        assert observed_graph is not None, (
            "PostgreSQL did not expose the complete T1->T2->T3->T1 wait cycle "
            f"before a transaction ended; pids={pids}; outcomes={_outcomes}"
        )

        for thread in threads:
            thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        assert all(not thread.is_alive() for thread in threads), (
            "One or more API transactions exceeded the global transaction timeout"
        )

        victims = [
            label for label in ("T1", "T2", "T3")
            if _outcomes.get(label, {}).get("sqlstate") == "40P01"
        ]
        assert len(victims) == 1, (
            f"Expected exactly one PostgreSQL 40P01 victim, got {victims}; "
            f"outcomes={_outcomes}; graph={observed_graph}"
        )
        victim = victims[0]

        expected_success_status = {"T1": 201, "T2": 200, "T3": 201}
        for label, expected_status in expected_success_status.items():
            if label == victim:
                assert _outcomes[label].get("sqlstate") == "40P01"
            else:
                assert _outcomes[label].get("status_code") == expected_status, (
                    f"Surviving {label} request failed: {_outcomes[label]}"
                )

        _verify_persisted_outcomes(data, assignment_id, victim)

        print(
            "PostgreSQL three-way deadlock smoke PASSED: "
            f"graph={observed_graph}; victim={victim}; pids={pids}; "
            f"outcomes={_outcomes}. "
            "T1 task/audit, T2 Edge revocation/audit and T3 inventory movement/"
            "reconciliation audit were checked for atomic commit or rollback."
        )
    finally:
        _release_first_locks.set()
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=TRANSACTION_TIMEOUT_SECONDS)
        event.remove(engine, "after_cursor_execute", _after_cursor_execute)
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        main_module._request_user = original_request_user


if __name__ == "__main__":
    main()
