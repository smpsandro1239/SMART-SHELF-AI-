"""Direct lifecycle tests for server-managed Edge ACK capability grants."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import models
from app.database import Base
from app.edge_device_capability_service import (
    EdgeDeviceCapabilityError,
    grant_edge_device_capability,
    revoke_edge_device_capability,
)


@pytest.fixture
def capability_context(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'edge-capabilities.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = factory()

    store_a = models.Store(code="CAP-STORE-A", name="Capability Store A")
    store_b = models.Store(code="CAP-STORE-B", name="Capability Store B")
    db.add_all([store_a, store_b])
    db.flush()

    admin = models.User(
        email="cap-admin@example.test", store_id=None, full_name="Platform Admin",
        password_hash="not-a-real-password-hash", role="ADMIN", is_active=True,
    )
    supervisor_a = models.User(
        email="cap-supervisor-a@example.test", store_id=store_a.id, full_name="Supervisor A",
        password_hash="not-a-real-password-hash", role="SUPERVISOR", is_active=True,
    )
    supervisor_b = models.User(
        email="cap-supervisor-b@example.test", store_id=store_b.id, full_name="Supervisor B",
        password_hash="not-a-real-password-hash", role="SUPERVISOR", is_active=True,
    )
    employee = models.User(
        email="cap-employee@example.test", store_id=store_a.id, full_name="Employee",
        password_hash="not-a-real-password-hash", role="EMPLOYEE", is_active=True,
    )
    inactive_supervisor = models.User(
        email="cap-inactive@example.test", store_id=store_a.id, full_name="Inactive Supervisor",
        password_hash="not-a-real-password-hash", role="SUPERVISOR", is_active=False,
    )
    device_a = models.EdgeDevice(
        device_id="edge-capability-a", store_id=store_a.id,
        device_type="fixed_camera", status="ACTIVE",
    )
    device_b = models.EdgeDevice(
        device_id="edge-capability-b", store_id=store_b.id,
        device_type="robot", status="ACTIVE",
    )
    db.add_all([admin, supervisor_a, supervisor_b, employee, inactive_supervisor, device_a, device_b])
    db.commit()

    context = {
        "db": db,
        "store_a": store_a,
        "store_b": store_b,
        "admin": admin,
        "supervisor_a": supervisor_a,
        "supervisor_b": supervisor_b,
        "employee": employee,
        "inactive_supervisor": inactive_supervisor,
        "device_a": device_a,
        "device_b": device_b,
    }
    yield context

    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def grant(context, *, actor=None, capability="ack.accepted", device=None, reason="Permitir ACK"):
    return grant_edge_device_capability(
        context["db"],
        store_id=(device or context["device_a"]).store_id,
        device_id=(device or context["device_a"]).device_id,
        capability_key=capability,
        actor=actor or context["supervisor_a"],
        reason=reason,
    )


@pytest.mark.parametrize("actor_key", ["admin", "supervisor_a"])
def test_admin_and_same_store_supervisor_can_grant(capability_context, actor_key):
    context = capability_context
    actor = context[actor_key]

    created = grant(context, actor=actor, capability="ack.started")

    assert created.store_id == context["store_a"].id
    assert created.device_id == context["device_a"].device_id
    assert created.capability_key == "ack.started"
    assert created.grant_version == 1
    assert created.granted_by_user_id == actor.id
    assert created.revoked_at is None


def test_supervisor_cannot_grant_for_another_store(capability_context):
    context = capability_context

    with pytest.raises(EdgeDeviceCapabilityError) as error:
        grant(context, actor=context["supervisor_b"], device=context["device_a"])

    assert (error.value.status_code, error.value.code) == (404, "STORE_NOT_FOUND")
    assert context["db"].query(models.EdgeDeviceCapabilityGrant).count() == 0


@pytest.mark.parametrize("actor_key", ["employee", "inactive_supervisor"])
def test_employee_and_inactive_actor_cannot_grant(capability_context, actor_key):
    context = capability_context

    with pytest.raises(EdgeDeviceCapabilityError) as error:
        grant(context, actor=context[actor_key])

    assert (error.value.status_code, error.value.code) == (403, "SUPERVISOR_REQUIRED")
    assert context["db"].query(models.EdgeDeviceCapabilityGrant).count() == 0


@pytest.mark.parametrize(
    ("capability", "reason", "expected_code"),
    [
        ("physical.replenish", "Permitir ACK", "UNKNOWN_CAPABILITY"),
        ("ack.accepted", "  ", "REASON_REQUIRED"),
        ("ack.accepted", "ab", "REASON_REQUIRED"),
    ],
)
def test_grant_rejects_unknown_capability_and_invalid_reason(
    capability_context, capability, reason, expected_code
):
    with pytest.raises(EdgeDeviceCapabilityError) as error:
        grant(capability_context, capability=capability, reason=reason)

    assert error.value.status_code == 422
    assert error.value.code == expected_code
    assert capability_context["db"].query(models.EdgeDeviceCapabilityGrant).count() == 0


def test_grant_rejects_missing_device(capability_context):
    context = capability_context

    with pytest.raises(EdgeDeviceCapabilityError) as error:
        grant_edge_device_capability(
            context["db"], store_id=context["store_a"].id, device_id="missing-device",
            capability_key="ack.accepted", actor=context["supervisor_a"], reason="Permitir ACK",
        )

    assert (error.value.status_code, error.value.code) == (404, "DEVICE_NOT_FOUND")


def test_grant_rejects_disabled_device(capability_context):
    context = capability_context
    context["device_a"].status = "DISABLED"
    context["db"].commit()

    with pytest.raises(EdgeDeviceCapabilityError) as error:
        grant(context)

    assert (error.value.status_code, error.value.code) == (409, "DEVICE_NOT_ACTIVE")
    assert context["db"].query(models.EdgeDeviceCapabilityGrant).count() == 0


def test_active_grant_is_unique_and_regrant_increments_version(capability_context):
    context = capability_context
    first = grant(context)

    with pytest.raises(EdgeDeviceCapabilityError) as duplicate:
        grant(context)

    assert (duplicate.value.status_code, duplicate.value.code) == (
        409, "CAPABILITY_ALREADY_GRANTED"
    )

    revoked = revoke_edge_device_capability(
        context["db"], grant_id=first.id, actor=context["supervisor_a"],
        reason="Substituir autorização",
    )
    second = grant(context)

    assert revoked.revoked_at is not None
    assert second.grant_version == first.grant_version + 1
    assert second.id != first.id


def test_revocation_records_actor_reason_and_append_only_event(capability_context):
    context = capability_context
    created = grant(context, reason="Autorizar comunicação ACK")

    revoked = revoke_edge_device_capability(
        context["db"], grant_id=created.id, actor=context["supervisor_a"],
        reason="Dispositivo substituído",
    )

    assert revoked.revoked_at is not None
    assert revoked.revoked_by_user_id == context["supervisor_a"].id
    assert revoked.revocation_reason == "Dispositivo substituído"
    events = (
        context["db"].query(models.EdgeDeviceCapabilityEvent)
        .filter_by(grant_id=created.id)
        .order_by(models.EdgeDeviceCapabilityEvent.id)
        .all()
    )
    assert [event.event_type for event in events] == ["GRANTED", "REVOKED"]
    assert [event.actor_user_id for event in events] == [
        context["supervisor_a"].id, context["supervisor_a"].id
    ]
    assert [event.reason for event in events] == [
        "Autorizar comunicação ACK", "Dispositivo substituído"
    ]
    assert events[0].details == {"capability_key": "ack.accepted", "grant_version": 1}
    assert events[1].details == {"capability_key": "ack.accepted", "grant_version": 1}


def test_revocation_rejects_unauthorized_actor_and_duplicate_revocation(capability_context):
    context = capability_context
    created = grant(context)

    with pytest.raises(EdgeDeviceCapabilityError) as unauthorized:
        revoke_edge_device_capability(
            context["db"], grant_id=created.id, actor=context["employee"],
            reason="Revogação não autorizada",
        )

    assert (unauthorized.value.status_code, unauthorized.value.code) == (
        403, "SUPERVISOR_REQUIRED"
    )
    assert context["db"].get(models.EdgeDeviceCapabilityGrant, created.id).revoked_at is None

    revoke_edge_device_capability(
        context["db"], grant_id=created.id, actor=context["supervisor_a"],
        reason="Revogação autorizada",
    )
    with pytest.raises(EdgeDeviceCapabilityError) as duplicate:
        revoke_edge_device_capability(
            context["db"], grant_id=created.id, actor=context["supervisor_a"],
            reason="Segunda revogação",
        )

    assert (duplicate.value.status_code, duplicate.value.code) == (
        409, "CAPABILITY_ALREADY_REVOKED"
    )


def test_grant_is_atomic_when_commit_fails(capability_context, monkeypatch):
    context = capability_context
    db = context["db"]

    original_commit = db.commit

    def fail_commit():
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        grant(context)

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    assert db.query(models.EdgeDeviceCapabilityGrant).count() == 0
    assert db.query(models.EdgeDeviceCapabilityEvent).count() == 0


def test_revocation_rejects_unknown_grant(capability_context):
    context = capability_context

    with pytest.raises(EdgeDeviceCapabilityError) as error:
        revoke_edge_device_capability(
            context["db"], grant_id=999999, actor=context["supervisor_a"],
            reason="Revogar concessão",
        )

    assert (error.value.status_code, error.value.code) == (
        404, "CAPABILITY_GRANT_NOT_FOUND"
    )


def test_revocation_is_atomic_when_commit_fails(capability_context, monkeypatch):
    context = capability_context
    db = context["db"]
    created = grant(context)
    original_commit = db.commit

    def fail_commit():
        raise RuntimeError("simulated revocation commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated revocation commit failure"):
        revoke_edge_device_capability(
            db, grant_id=created.id, actor=context["supervisor_a"],
            reason="Revogação com falha simulada",
        )

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    persisted = db.get(models.EdgeDeviceCapabilityGrant, created.id)
    assert persisted is not None
    assert persisted.revoked_at is None
    assert persisted.revoked_by_user_id is None
    assert persisted.revocation_reason is None
    events = db.query(models.EdgeDeviceCapabilityEvent).filter_by(
        grant_id=created.id
    ).all()
    assert [event.event_type for event in events] == ["GRANTED"]
