"""Audited settings and operator-local maintenance; no live restore endpoint."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session
from app.database.integrity import check_integrity
from app.discovery.definitions import canonical_json
from app.maintenance import retention, settings
from app.schemas.maintenance import ConfirmMaintenance, SettingsUpdate

router = APIRouter(tags=["System settings and maintenance"])


def _audit(db, actor, event, outcome="SUCCESS", details=None):
    db.execute(
        """INSERT INTO audit_logs(user_id,event_code,outcome,details_json,created_at)
        VALUES (?,?,?,?,?)""",
        (actor, event, outcome, canonical_json(details or {}), timestamp()),
    )


@router.get("/settings")
def get_settings(request: Request):
    with authorized_session(request, "settings.manage") as (db, _):
        return settings.snapshot(db)


@router.patch("/settings")
def patch_settings(body: SettingsUpdate, request: Request):
    with authorized_session(request, "settings.manage", write=True) as (db, actor):
        return settings.update(db, actor["user_id"], body.expected_revision, body.values)


@router.get("/maintenance/integrity")
def integrity(request: Request):
    with authorized_session(request, "maintenance.run") as (db, _):
        try:
            check_integrity(db)
        except (RuntimeError, sqlite3.Error) as error:
            raise AuthError(503, "DATABASE_INTEGRITY_FAILED") from error
    return {"status": "OK", "checked_at": timestamp()}


@router.get("/backups")
def list_backups(
    request: Request,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    vault = request.app.state.backup_vault
    with vault.lock:
        with authorized_session(request, "backups.manage") as (db, _):
            keep = settings.read_value(db, "daily_backup_count")
        try:
            items = vault.list()
        except (OSError, RuntimeError) as error:
            raise AuthError(503, "BACKUP_UNAVAILABLE") from error
    return {"items": items[offset : offset + limit], "total": len(items), "keep": keep}


def _create_backup(request, permission):
    # Caller holds vault.lock. No write transaction is held while copying SQLite.
    with authorized_session(request, permission, write=True) as (db, actor):
        actor_id = actor["user_id"]
        _audit(db, actor_id, "BACKUP_CREATED", "STARTED")
    database = request.app.state.auth.database
    try:
        item = request.app.state.backup_vault.create()
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        with database.session(write=True) as db:
            _audit(db, actor_id, "BACKUP_CREATED", "FAILED")
        raise AuthError(503, "BACKUP_FAILED") from error
    with database.session(write=True) as db:
        _audit(db, actor_id, "BACKUP_CREATED", details={"backup_id": item["id"]})
    return item


@router.post("/backups", status_code=201)
def create_backup(request: Request):
    with request.app.state.backup_vault.lock:
        item = _create_backup(request, "backups.manage")
        with authorized_session(request, "backups.manage", write=True):
            return item


@router.post("/backups/rotate")
def rotate_backups(body: ConfirmMaintenance, request: Request):
    vault = request.app.state.backup_vault
    with vault.lock:
        with authorized_session(request, "backups.manage", write=True) as (db, actor):
            actor_id = actor["user_id"]
            keep = settings.read_value(db, "daily_backup_count")
            _audit(db, actor_id, "BACKUPS_ROTATED", "STARTED")
        try:
            removed = vault.rotate(keep)
        except (OSError, RuntimeError) as error:
            with request.app.state.auth.database.session(write=True) as db:
                _audit(db, actor_id, "BACKUPS_ROTATED", "FAILED")
            raise AuthError(503, "BACKUP_ROTATION_FAILED") from error
        with request.app.state.auth.database.session(write=True) as db:
            _audit(db, actor_id, "BACKUPS_ROTATED", details={"removed": removed})
        with authorized_session(request, "backups.manage", write=True):
            return {"removed": removed, "keep": keep}


@router.get("/maintenance/retention")
def retention_preview(request: Request):
    with authorized_session(request, "maintenance.run") as (db, _):
        return {"candidates": retention.preview(db), "batch_limit": retention.BATCH}


@router.post("/maintenance/retention")
def retention_run(body: ConfirmMaintenance, request: Request):
    with request.app.state.backup_vault.lock:
        # A fresh validated snapshot is mandatory before deleting any records.
        item = _create_backup(request, "maintenance.run")
        with authorized_session(request, "maintenance.run", write=True) as (db, actor):
            result = retention.run(db, actor["user_id"])
        return {"backup_id": item["id"], "removed": result}
