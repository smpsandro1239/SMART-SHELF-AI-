"""Server-controlled lifecycle for explicit Edge ACK capability grants."""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models

ACK_CAPABILITY_KEYS = frozenset({"ack.accepted", "ack.started", "ack.completed"})


class EdgeDeviceCapabilityError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def _validate_actor(actor: models.User, store_id: int) -> None:
    if actor is None or not actor.is_active or actor.role not in {"ADMIN", "SUPERVISOR"}:
        raise EdgeDeviceCapabilityError(403, "SUPERVISOR_REQUIRED", "É necessário um utilizador ADMIN ou SUPERVISOR activo.")
    if actor.role != "ADMIN" and actor.store_id != store_id:
        raise EdgeDeviceCapabilityError(404, "STORE_NOT_FOUND", "Loja não encontrada.")


def _lock_store_device(db: Session, store_id: int, device_id: str):
    store = db.query(models.Store).filter(models.Store.id == store_id).with_for_update().populate_existing().first()
    if store is None:
        raise EdgeDeviceCapabilityError(404, "STORE_NOT_FOUND", "Loja não encontrada.")
    device = (db.query(models.EdgeDevice)
        .filter(models.EdgeDevice.device_id == device_id, models.EdgeDevice.store_id == store_id)
        .with_for_update().populate_existing().first())
    if device is None:
        raise EdgeDeviceCapabilityError(404, "DEVICE_NOT_FOUND", "Dispositivo não encontrado.")
    if device.status != "ACTIVE":
        raise EdgeDeviceCapabilityError(409, "DEVICE_NOT_ACTIVE", "O dispositivo não está activo.")
    return device


def grant_edge_device_capability(db: Session, *, store_id: int, device_id: str,
                                 capability_key: str, actor: models.User, reason: str):
    reason = reason.strip() if isinstance(reason, str) else ""
    if capability_key not in ACK_CAPABILITY_KEYS:
        raise EdgeDeviceCapabilityError(422, "UNKNOWN_CAPABILITY", "A capacidade solicitada não é reconhecida.")
    if len(reason) < 3:
        raise EdgeDeviceCapabilityError(422, "REASON_REQUIRED", "O motivo deve conter pelo menos três caracteres.")
    try:
        _validate_actor(actor, store_id)
        device = _lock_store_device(db, store_id, device_id)
        version = db.query(func.max(models.EdgeDeviceCapabilityGrant.grant_version)).filter(
            models.EdgeDeviceCapabilityGrant.device_id == device_id,
            models.EdgeDeviceCapabilityGrant.store_id == store_id).scalar() or 0
        grant = models.EdgeDeviceCapabilityGrant(
            store_id=store_id, device_id=device.device_id, capability_key=capability_key,
            grant_version=version + 1, granted_by_user_id=actor.id, granted_at=models.utc_now())
        db.add(grant)
        db.flush()
        db.add(models.EdgeDeviceCapabilityEvent(
            grant_id=grant.id, device_id=device_id, store_id=store_id, event_type="GRANTED",
            actor_user_id=actor.id, reason=reason,
            details={"capability_key": capability_key, "grant_version": grant.grant_version}))
        db.commit()
        db.refresh(grant)
        return grant
    except EdgeDeviceCapabilityError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise EdgeDeviceCapabilityError(409, "CAPABILITY_ALREADY_GRANTED", "A capacidade já está concedida ao dispositivo.") from exc
    except Exception:
        db.rollback()
        raise


def revoke_edge_device_capability(db: Session, *, grant_id: int, actor: models.User, reason: str):
    reason = reason.strip() if isinstance(reason, str) else ""
    if len(reason) < 3:
        raise EdgeDeviceCapabilityError(422, "REASON_REQUIRED", "O motivo deve conter pelo menos três caracteres.")
    try:
        identity = (db.query(models.EdgeDeviceCapabilityGrant.store_id, models.EdgeDeviceCapabilityGrant.device_id)
            .filter(models.EdgeDeviceCapabilityGrant.id == grant_id).first())
        if identity is None:
            raise EdgeDeviceCapabilityError(404, "CAPABILITY_GRANT_NOT_FOUND", "Concessão não encontrada.")
        store_id, device_id = identity
        _validate_actor(actor, store_id)
        _lock_store_device(db, store_id, device_id)
        grant = (db.query(models.EdgeDeviceCapabilityGrant)
            .filter(models.EdgeDeviceCapabilityGrant.id == grant_id)
            .with_for_update().populate_existing().first())
        if grant is None:
            raise EdgeDeviceCapabilityError(404, "CAPABILITY_GRANT_NOT_FOUND", "Concessão não encontrada.")
        if grant.revoked_at is not None:
            raise EdgeDeviceCapabilityError(409, "CAPABILITY_ALREADY_REVOKED", "A concessão já foi revogada.")
        now = models.utc_now()
        grant.revoked_at, grant.revoked_by_user_id, grant.revocation_reason = now, actor.id, reason
        db.add(models.EdgeDeviceCapabilityEvent(
            grant_id=grant.id, device_id=device_id, store_id=store_id, event_type="REVOKED",
            actor_user_id=actor.id, reason=reason,
            details={"capability_key": grant.capability_key, "grant_version": grant.grant_version},
            created_at=now))
        db.commit()
        db.refresh(grant)
        return grant
    except EdgeDeviceCapabilityError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise EdgeDeviceCapabilityError(409, "CAPABILITY_CONFLICT", "A concessão foi alterada concorrentemente.") from exc
    except Exception:
        db.rollback()
        raise
