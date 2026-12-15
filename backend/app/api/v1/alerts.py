"""Alerts + notifications API (Phase 6, Parts 4 & 6).

Alert rules are owner-scoped. Triggered alerts are AlertMatch rows
linked to Notifications; read/archive state lives on the notification.
Email delivery is never claimed: no email provider is configured, so
preferences expose email as unavailable.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.deps import get_current_user
from app.core.database import AsyncSessionLocal
from app.db.models import (AlertMatch, AlertRule, Notification,
                           NotificationPreference, User)
from app.services.audit import log_action

router = APIRouter(prefix="/alerts", tags=["alerts"])
notif_router = APIRouter(prefix="/notifications", tags=["notifications"])


# ---------------- rules ----------------

class RuleInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    keywords: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    country_ids: list[int] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    category_ids: list[int] = Field(default_factory=list)
    entity_names: list[str] = Field(default_factory=list)
    source_ids: list[int] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    event_statuses: list[str] = Field(default_factory=list)
    min_confidence: Optional[float] = Field(None, ge=0, le=1)
    breaking_only: bool = False
    channels: list[str] = Field(default_factory=lambda: ["in_app"])
    is_enabled: bool = True


class RuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    keywords: list = Field(default_factory=list)
    hashtags: list = Field(default_factory=list)
    country_ids: list = Field(default_factory=list)
    cities: list = Field(default_factory=list)
    category_ids: list = Field(default_factory=list)
    entity_names: list = Field(default_factory=list)
    source_ids: list = Field(default_factory=list)
    platforms: list = Field(default_factory=list)
    event_statuses: list = Field(default_factory=list)
    min_confidence: Optional[float] = None
    breaking_only: bool
    channels: list = Field(default_factory=list)
    is_enabled: bool
    last_evaluated_at: Optional[datetime] = None
    created_at: datetime


async def _own_rule(session, rule_id: int, user_id: int) -> AlertRule:
    rule = (await session.execute(select(AlertRule).where(
        AlertRule.id == rule_id, AlertRule.owner_id == user_id))).scalar_one_or_none()
    if not rule:
        raise HTTPException(404, "alert rule not found")
    return rule


@router.get("/rules", response_model=list[RuleRead])
async def list_rules(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rules = (await session.execute(select(AlertRule).where(
            AlertRule.owner_id == user.id).order_by(AlertRule.created_at.desc()))).scalars().all()
        return [RuleRead.model_validate(r) for r in rules]


@router.post("/rules", response_model=RuleRead, status_code=201)
async def create_rule(payload: RuleInput, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rule = AlertRule(owner_id=user.id, **payload.model_dump())
        session.add(rule)
        await session.flush()
        await log_action(session, user_id=user.id, action="alert_rule.create",
                         resource_type="alert_rule", resource_id=rule.id,
                         details={"name": rule.name}, user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(rule)
        return RuleRead.model_validate(rule)


@router.patch("/rules/{rule_id}", response_model=RuleRead)
async def update_rule(rule_id: int, payload: RuleInput, request: Request,
                      user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rule = await _own_rule(session, rule_id, user.id)
        for k, v in payload.model_dump().items():
            setattr(rule, k, v)
        await log_action(session, user_id=user.id, action="alert_rule.update",
                         resource_type="alert_rule", resource_id=rule.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(rule)
        return RuleRead.model_validate(rule)


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: int, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rule = await _own_rule(session, rule_id, user.id)
        await session.delete(rule)
        await log_action(session, user_id=user.id, action="alert_rule.delete",
                         resource_type="alert_rule", resource_id=rule_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"id": rule_id, "deleted": True}


# ---------------- triggered alerts (matches + notifications) ----------------

class AlertRead(BaseModel):
    id: int
    rule_id: int
    rule_name: Optional[str] = None
    record_type: str
    record_id: int
    match_reason: str
    notification_id: Optional[int] = None
    is_read: bool = False
    is_archived: bool = False
    created_at: datetime


@router.get("", response_model=dict)
async def list_alerts(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    record_type: Optional[str] = Query(None, pattern="^(article|social_post|event)$"),
    include_archived: bool = False,
    user: User = Depends(get_current_user),
):
    stmt = (select(AlertMatch, AlertRule.name, Notification.is_read, Notification.is_archived)
            .join(AlertRule, AlertRule.id == AlertMatch.rule_id)
            .outerjoin(Notification, Notification.id == AlertMatch.notification_id)
            .where(AlertMatch.user_id == user.id, AlertRule.owner_id == user.id))
    if record_type:
        stmt = stmt.where(AlertMatch.record_type == record_type)
    if not include_archived:
        stmt = stmt.where((Notification.is_archived.is_(False)) | (Notification.id.is_(None)))
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await session.execute(stmt.order_by(AlertMatch.created_at.desc())
                                      .offset((page - 1) * size).limit(size))).all()
        items = []
        for match, rule_name, is_read, is_arch in rows:
            items.append({
                "id": match.id, "rule_id": match.rule_id, "rule_name": rule_name,
                "record_type": match.record_type, "record_id": match.record_id,
                "match_reason": match.match_reason, "notification_id": match.notification_id,
                "is_read": bool(is_read), "is_archived": bool(is_arch),
                "created_at": match.created_at,
            })
        return {"items": items, "total": total, "page": page, "size": size}


async def _own_notification(session, notif_id: int, user_id: int) -> Notification:
    n = (await session.execute(select(Notification).where(
        Notification.id == notif_id, Notification.user_id == user_id))).scalar_one_or_none()
    if not n:
        raise HTTPException(404, "notification not found")
    return n


@router.post("/{alert_id}/read")
async def mark_alert_read_by_match(alert_id: int, user: User = Depends(get_current_user)):
    """Mark the notification behind an alert match as read."""
    async with AsyncSessionLocal() as session:
        match = (await session.execute(select(AlertMatch).where(
            AlertMatch.id == alert_id, AlertMatch.user_id == user.id))).scalar_one_or_none()
        if not match or not match.notification_id:
            raise HTTPException(404, "alert notification not found")
        n = await _own_notification(session, match.notification_id, user.id)
        n.is_read = True
        n.read_at = datetime.now(timezone.utc)
        await session.commit()
        return {"id": match.id, "notification_id": n.id, "is_read": True}


@router.post("/read-all")
async def mark_all_alerts_read(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(Notification).where(
            Notification.user_id == user.id, Notification.type == "alert",
            Notification.is_read.is_(False)))).scalars().all()
        now = datetime.now(timezone.utc)
        for n in rows:
            n.is_read = True
            n.read_at = now
        await session.commit()
        return {"marked_read": len(rows)}


@router.post("/{alert_id}/archive")
async def archive_alert(alert_id: int, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        match = (await session.execute(select(AlertMatch).where(
            AlertMatch.id == alert_id, AlertMatch.user_id == user.id))).scalar_one_or_none()
        if not match or not match.notification_id:
            raise HTTPException(404, "alert notification not found")
        n = await _own_notification(session, match.notification_id, user.id)
        n.is_archived = True
        await session.commit()
        return {"id": match.id, "notification_id": n.id, "is_archived": True}


# ---------------- notification center ----------------

class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    message: str
    is_read: bool
    read_at: Optional[datetime] = None
    is_archived: bool
    related_id: Optional[int] = None
    related_type: Optional[str] = None
    payload: Optional[dict] = None
    created_at: datetime


@notif_router.get("")
async def list_notifications(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    type: Optional[str] = None,
    unread_only: bool = False, include_archived: bool = False,
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    user: User = Depends(get_current_user),
):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if type: stmt = stmt.where(Notification.type == type)
    if unread_only: stmt = stmt.where(Notification.is_read.is_(False))
    if not include_archived: stmt = stmt.where(Notification.is_archived.is_(False))
    if date_from: stmt = stmt.where(Notification.created_at >= date_from)
    if date_to: stmt = stmt.where(Notification.created_at <= date_to)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await session.execute(stmt.order_by(Notification.created_at.desc())
                                      .offset((page - 1) * size).limit(size))).scalars().all()
        return {"items": [NotificationRead.model_validate(r) for r in rows],
                "total": total, "page": page, "size": size}


@notif_router.get("/unread-count")
async def unread_count(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        n = (await session.execute(select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id, Notification.is_read.is_(False),
            Notification.is_archived.is_(False)))).scalar_one()
        return {"unread": int(n)}


@notif_router.post("/{notif_id}/read")
async def mark_notification_read(notif_id: int, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        n = await _own_notification(session, notif_id, user.id)
        n.is_read = True
        n.read_at = datetime.now(timezone.utc)
        await session.commit()
        return {"id": n.id, "is_read": True}


@notif_router.post("/read-all")
async def mark_all_notifications_read(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(Notification).where(
            Notification.user_id == user.id, Notification.is_read.is_(False)))).scalars().all()
        now = datetime.now(timezone.utc)
        for n in rows:
            n.is_read = True
            n.read_at = now
        await session.commit()
        return {"marked_read": len(rows)}


@notif_router.post("/{notif_id}/archive")
async def archive_notification(notif_id: int, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        n = await _own_notification(session, notif_id, user.id)
        n.is_archived = True
        await session.commit()
        return {"id": n.id, "is_archived": True}


class PreferenceInput(BaseModel):
    in_app_enabled: bool = True
    browser_enabled: bool = False
    email_enabled: bool = False
    email_address: Optional[str] = None


@notif_router.get("/preferences")
async def get_preferences(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        pref = (await session.execute(select(NotificationPreference).where(
            NotificationPreference.user_id == user.id))).scalar_one_or_none()
        if not pref:
            return {"user_id": user.id, "in_app_enabled": True, "browser_enabled": False,
                    "email_enabled": False, "email_address": None,
                    "email_status": "not_configured", "is_default": True}
        return {"user_id": user.id, "in_app_enabled": pref.in_app_enabled,
                "browser_enabled": pref.browser_enabled, "email_enabled": pref.email_enabled,
                "email_address": pref.email_address,
                "email_status": "not_configured", "is_default": False}


@notif_router.put("/preferences")
async def update_preferences(payload: PreferenceInput, request: Request,
                             user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        pref = (await session.execute(select(NotificationPreference).where(
            NotificationPreference.user_id == user.id))).scalar_one_or_none()
        if not pref:
            pref = NotificationPreference(user_id=user.id)
            session.add(pref)
        pref.in_app_enabled = payload.in_app_enabled
        pref.browser_enabled = payload.browser_enabled
        # Email stays disabled: no provider configured (never claim delivery).
        pref.email_enabled = False
        pref.email_address = payload.email_address
        await log_action(session, user_id=user.id, action="notification_preferences.update",
                         resource_type="notification_preference", resource_id=pref.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"user_id": user.id, "in_app_enabled": pref.in_app_enabled,
                "browser_enabled": pref.browser_enabled, "email_enabled": False,
                "email_status": "not_configured"}
