"""Monitoring rules CRUD (authenticated, owner-scoped) + manual run."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import MonitoringRule, User
from app.services.audit import log_action
from app.services.monitoring import SOCIAL_PLATFORMS, run_rule

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

_ALLOWED_PLATFORMS = set(SOCIAL_PLATFORMS) | {"twitter", "facebook", "instagram"}


class RuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    keywords: list
    hashtags: list
    platforms: list
    languages: list
    config: Optional[dict] = None
    interval_minutes: int
    is_enabled: bool
    last_run_at: Optional[datetime] = None
    last_run_status: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    keywords: list[str] = []
    hashtags: list[str] = []
    platforms: list[str] = Field(default_factory=list)
    languages: list[str] = []
    config: Optional[dict] = None
    interval_minutes: int = Field(60, ge=5, le=10080)
    is_enabled: bool = True


class RuleUpdate(BaseModel):
    name: Optional[str] = None
    keywords: Optional[list[str]] = None
    hashtags: Optional[list[str]] = None
    platforms: Optional[list[str]] = None
    languages: Optional[list[str]] = None
    config: Optional[dict] = None
    interval_minutes: Optional[int] = Field(None, ge=5, le=10080)
    is_enabled: Optional[bool] = None


def _validate_platforms(platforms: list[str]) -> None:
    unknown = [p for p in platforms if p not in _ALLOWED_PLATFORMS]
    if unknown:
        raise HTTPException(422, f"Unsupported platforms: {unknown}. "
                                 f"Supported: {sorted(_ALLOWED_PLATFORMS)}")


async def _get_owned(session, rule_id: int, user: User) -> MonitoringRule:
    rule = (await session.execute(select(MonitoringRule).where(
        MonitoringRule.id == rule_id, MonitoringRule.owner_id == user.id))).scalar_one_or_none()
    if not rule:
        raise HTTPException(404, "monitoring rule not found")
    return rule


@router.get("/rules", response_model=list[RuleRead])
async def list_rules(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rules = (await session.execute(select(MonitoringRule).where(
            MonitoringRule.owner_id == user.id).order_by(MonitoringRule.created_at.desc()))).scalars().all()
        return [RuleRead.model_validate(r) for r in rules]


@router.post("/rules", response_model=RuleRead, status_code=201)
async def create_rule(payload: RuleCreate, request: Request, user: User = Depends(get_current_user)):
    _validate_platforms(payload.platforms)
    async with AsyncSessionLocal() as session:
        rule = MonitoringRule(owner_id=user.id, **payload.model_dump())
        session.add(rule)
        await session.flush()
        await log_action(session, user_id=user.id, action="monitoring_rule.create",
                         resource_type="monitoring_rule", resource_id=rule.id,
                         details={"platforms": payload.platforms},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(rule)
        return RuleRead.model_validate(rule)


@router.patch("/rules/{rule_id}", response_model=RuleRead)
async def update_rule(rule_id: int, payload: RuleUpdate, request: Request,
                      user: User = Depends(get_current_user)):
    if payload.platforms is not None:
        _validate_platforms(payload.platforms)
    async with AsyncSessionLocal() as session:
        rule = await _get_owned(session, rule_id, user)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(rule, field, value)
        await log_action(session, user_id=user.id, action="monitoring_rule.update",
                         resource_type="monitoring_rule", resource_id=rule.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(rule)
        return RuleRead.model_validate(rule)


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: int, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rule = await _get_owned(session, rule_id, user)
        await log_action(session, user_id=user.id, action="monitoring_rule.delete",
                         resource_type="monitoring_rule", resource_id=rule.id,
                         user_agent=request.headers.get("user-agent"))
        await session.delete(rule)
        await session.commit()
        return {"id": rule_id, "deleted": True}


@router.post("/rules/{rule_id}/run")
async def run_rule_now(rule_id: int, user: User = Depends(require_permission("collect:trigger"))):
    async with AsyncSessionLocal() as session:
        rule = await _get_owned(session, rule_id, user)
        detached = MonitoringRule(
            id=rule.id, owner_id=rule.owner_id, name=rule.name, keywords=rule.keywords,
            hashtags=rule.hashtags, platforms=rule.platforms, languages=rule.languages,
            config=rule.config, interval_minutes=rule.interval_minutes, is_enabled=rule.is_enabled)
    return await run_rule(detached, job_type="rule_manual")
