"""Administrative policy lifecycle with mandatory real-engine checks."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.authorization.permissions import authorized_session
from app.policy_engine import store
from app.policy_engine.opa import verify_engine
from app.schemas.policies import PolicyDraft, PolicyEdit, PolicyRevision, PolicyTest

router = APIRouter(prefix="/policies", tags=["Security policies"])
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("")
def list_policies(request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "policy.read") as (db, _):
        return store.list_policies(db, offset, limit)


@router.get("/versions")
def versions(request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    return list_policies(request, offset, limit)


@router.post("", status_code=201)
def create(body: PolicyDraft, request: Request) -> dict:
    with authorized_session(request, "policy.create", write=True) as (db, actor):
        return store.create(db, actor["user_id"], body.model_dump()["rules"])


@router.get("/{policy_id}")
def detail(policy_id: int, request: Request) -> dict:
    with authorized_session(request, "policy.read") as (db, _):
        return store.get_policy(db, policy_id)


@router.patch("/{policy_id}")
def edit(policy_id: int, body: PolicyEdit, request: Request) -> dict:
    with authorized_session(request, "policy.create", write=True) as (db, actor):
        return store.edit(db, actor["user_id"], policy_id, body)


@router.post("/{policy_id}/validate")
def validate(policy_id: int, body: PolicyRevision, request: Request) -> dict:
    with authorized_session(request, "policy.test", write=True) as (db, _):
        item = store.checked(db, policy_id, body.expected_hash)
        store.verify_targets(db, item)
    verify_engine(request.app.state.opa, item["rego_source"])
    return {"valid": True, "policy_hash": item["policy_hash"]}


@router.post("/{policy_id}/test")
def test(policy_id: int, body: PolicyTest, request: Request) -> dict:
    with authorized_session(request, "policy.test", write=True) as (db, _):
        item = store.checked(db, policy_id, body.expected_hash)
    value = request.app.state.opa.evaluate(
        item["rego_source"], {**body.target.model_dump(), "rules": item["rules"]}, "decision"
    )
    return {"decision": value, "passed": value == body.expected, "policy_hash": item["policy_hash"]}


def _activate(policy_id, body, request, status):
    with authorized_session(request, "policy.activate", write=True) as (db, _):
        item = store.checked(db, policy_id, body.expected_hash, status)
        store.verify_targets(db, item)
    verify_engine(request.app.state.opa, item["rego_source"])
    with authorized_session(request, "policy.activate", write=True) as (db, actor):
        return store.activate(db, actor["user_id"], policy_id, body.expected_hash, status)


@router.post("/{policy_id}/activate")
def activate(policy_id: int, body: PolicyRevision, request: Request) -> dict:
    return _activate(policy_id, body, request, "DRAFT")


@router.post("/{policy_id}/rollback")
def rollback(policy_id: int, body: PolicyRevision, request: Request) -> dict:
    return _activate(policy_id, body, request, "RETIRED")


@router.post("/{policy_id}/deactivate")
def deactivate(policy_id: int, body: PolicyRevision, request: Request) -> dict:
    with authorized_session(request, "policy.activate", write=True) as (db, actor):
        return store.deactivate(db, actor["user_id"], policy_id, body.expected_hash)
