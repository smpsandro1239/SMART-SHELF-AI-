"""Verify PostgreSQL serializes concurrent grants for one Edge device capability."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

from app import models
from app.database import SessionLocal
from app.edge_device_capability_service import (
    EdgeDeviceCapabilityError,
    grant_edge_device_capability,
)


def main() -> None:
    suffix = uuid4().hex[:12]
    db = SessionLocal()
    try:
        store = models.Store(
            code=f"EDGE-CAP-RACE-{suffix}",
            name="Edge capability concurrency smoke",
        )
        db.add(store)
        db.flush()
        actor = models.User(
            email=f"edge-cap-race-{suffix}@example.test",
            store_id=store.id,
            full_name="Edge capability smoke supervisor",
            password_hash="not-a-real-password-hash",
            role="SUPERVISOR",
            is_active=True,
        )
        device_id = f"edge-cap-race-{suffix}"
        db.add_all([
            actor,
            models.EdgeDevice(
                device_id=device_id,
                store_id=store.id,
                device_type="robot",
                status="ACTIVE",
            ),
        ])
        db.commit()
        store_id, actor_id = store.id, actor.id
    finally:
        db.close()

    barrier = Barrier(2)

    def grant_once(index: int) -> str:
        session = SessionLocal()
        try:
            # Use a detached actor snapshot so each worker has an independent DB session.
            worker_actor = SimpleNamespace(
                id=actor_id,
                role="SUPERVISOR",
                store_id=store_id,
                is_active=True,
            )
            barrier.wait(timeout=15)
            grant_edge_device_capability(
                session,
                store_id=store_id,
                device_id=device_id,
                capability_key="ack.accepted",
                actor=worker_actor,
                reason=f"Concurrent capability grant {index}",
            )
            return "created"
        except EdgeDeviceCapabilityError as exc:
            assert exc.status_code == 409, (exc.status_code, exc.code, str(exc))
            assert exc.code == "CAPABILITY_ALREADY_GRANTED", exc.code
            return "conflict"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(grant_once, (1, 2)))

    assert sorted(outcomes) == ["conflict", "created"], outcomes

    verify = SessionLocal()
    try:
        grants = verify.query(models.EdgeDeviceCapabilityGrant).filter_by(
            store_id=store_id,
            device_id=device_id,
            capability_key="ack.accepted",
        ).all()
        active = [grant for grant in grants if grant.revoked_at is None]
        events = verify.query(models.EdgeDeviceCapabilityEvent).filter_by(
            store_id=store_id,
            device_id=device_id,
            event_type="GRANTED",
        ).all()
        assert len(grants) == 1, [(g.id, g.grant_version, g.revoked_at) for g in grants]
        assert len(active) == 1, len(active)
        assert grants[0].grant_version == 1, grants[0].grant_version
        assert len(events) == 1, len(events)
        assert events[0].grant_id == grants[0].id
        assert events[0].actor_user_id == actor_id
        assert events[0].details == {
            "capability_key": "ack.accepted",
            "grant_version": 1,
        }
        assert len(events[0].reason.strip()) >= 3
    finally:
        verify.close()

    print(
        "PostgreSQL Edge capability concurrency smoke passed: two independent "
        "sessions raced for ack.accepted; exactly one grant and one GRANTED "
        "audit event persisted, while the competing request received 409."
    )


if __name__ == "__main__":
    main()
