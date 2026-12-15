"""Monitoring rules: build platform connectors from rules and run due rules."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.connectors import ConnectorRegistry
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.ws import news_hub
from app.db.models import MonitoringRule
from app.services.collector import build_platform_connector, collect_with_connector

logger = get_logger(__name__)

SOCIAL_PLATFORMS = ["x", "reddit", "youtube", "telegram", "meta", "tiktok"]


def rule_platform_config(rule: MonitoringRule, platform: str) -> dict:
    keywords = [str(k) for k in (rule.keywords or [])]
    hashtags = [str(h).lstrip("#") for h in (rule.hashtags or [])]
    language = (rule.languages or [None])[0]
    cfg: dict = {"language": language} if language else {}
    extra = rule.config or {}

    if platform in ("x", "twitter"):
        parts = keywords + [f"#{h}" for h in hashtags]
        cfg["query"] = extra.get("query") or " OR ".join(parts)
        cfg["max_results"] = int(extra.get("max_results", 25))
    elif platform == "reddit":
        if extra.get("subreddit"):
            cfg["subreddit"] = extra["subreddit"]
        else:
            cfg["query"] = " ".join(keywords + hashtags)
            cfg["sort"] = extra.get("sort", "new")
        cfg["limit"] = int(extra.get("limit", 25))
    elif platform == "youtube":
        cfg["query"] = extra.get("query") or " ".join(keywords + hashtags)
        if extra.get("channel_id"):
            cfg["channel_id"] = extra["channel_id"]
        cfg["max_results"] = int(extra.get("max_results", 25))
    elif platform == "telegram":
        cfg["limit"] = int(extra.get("limit", 100))
    # meta / tiktok: connector itself reports NOT CONFIGURED / PERMISSION REQUIRED.
    return cfg


async def run_rule(rule: MonitoringRule, job_type: str = "rule") -> dict:
    """Collect for every platform in the rule. Returns aggregate summary."""
    platforms = [p for p in (rule.platforms or []) if ConnectorRegistry.get(p)]
    results = []
    for platform in platforms:
        cfg = rule_platform_config(rule, platform)
        try:
            connector = build_platform_connector(platform, cfg, name=rule.name)
        except ValueError as exc:
            results.append({"platform": platform, "status": "failed", "error": str(exc),
                            "inserted": 0, "skipped": 0, "media_inserted": 0})
            continue
        summary = await collect_with_connector(
            connector, rule=rule, job_type=job_type, config=cfg)
        results.append(summary)

    overall_inserted = sum(r.get("inserted", 0) for r in results)
    overall_status = "completed" if results and all(r["status"] == "completed" for r in results) else (
        "failed" if results else "failed")
    if not results:
        overall_status = "failed"

    async with AsyncSessionLocal() as session:
        row = (await session.execute(select(MonitoringRule).where(
            MonitoringRule.id == rule.id))).scalar_one()
        row.last_run_at = datetime.now(timezone.utc)
        row.last_run_status = overall_status
        await session.commit()

    await news_hub.broadcast({
        "type": "monitoring_rule_completed", "monitoring_rule_id": rule.id,
        "rule_name": rule.name, "status": overall_status, "inserted": overall_inserted,
        "platforms": platforms,
    })
    return {"monitoring_rule_id": rule.id, "status": overall_status,
            "inserted": overall_inserted, "results": results}


async def is_rule_due(rule: MonitoringRule, now: datetime | None = None) -> bool:
    if not rule.is_enabled:
        return False
    if rule.last_run_at is None:
        return True
    now = now or datetime.now(timezone.utc)
    last = rule.last_run_at if rule.last_run_at.tzinfo else rule.last_run_at.replace(tzinfo=timezone.utc)
    return (now - last) >= timedelta(minutes=max(int(rule.interval_minutes or 60), 5))


async def run_due_rules() -> list[dict]:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        rules = (await session.execute(select(MonitoringRule).where(
            MonitoringRule.is_enabled.is_(True)))).scalars().all()
        due = []
        for r in rules:
            if await is_rule_due(r, now):
                due.append((r.id, r.name))
    summaries = []
    for rule_id, _name in due:
        async with AsyncSessionLocal() as session:
            rule = (await session.execute(select(MonitoringRule).where(
                MonitoringRule.id == rule_id))).scalar_one()
            detached = MonitoringRule(
                id=rule.id, owner_id=rule.owner_id, name=rule.name,
                keywords=rule.keywords, hashtags=rule.hashtags,
                platforms=rule.platforms, languages=rule.languages,
                config=rule.config, interval_minutes=rule.interval_minutes,
                is_enabled=rule.is_enabled)
        summaries.append(await run_rule(detached, job_type="rule_scheduled"))
    return summaries
