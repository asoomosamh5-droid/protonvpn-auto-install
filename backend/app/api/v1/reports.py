"""Reports API (Phase 6, Parts 7-10): generate, list, detail, PDF/CSV
export (auth + ownership enforced), templates, schedules."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.deps import get_current_user, require_permission
from app.core.database import AsyncSessionLocal
from app.db.models import Report, ReportSchedule, User
from app.services.audit import log_action
from app.services.reports import (REPORT_TEMPLATES, build_report_payload,
                                  next_run_for, report_to_csv, report_to_pdf,
                                  report_to_xlsx)

router = APIRouter(prefix="/reports", tags=["reports"],
                   dependencies=[Depends(require_permission("reports:read"))])


class GenerateRequest(BaseModel):
    template_key: str
    title: Optional[str] = None
    filters: dict = Field(default_factory=dict)


class ScheduleInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    template_key: str
    filters: dict = Field(default_factory=dict)
    frequency: str = Field("daily", pattern="^(daily|weekly|monthly)$")
    is_enabled: bool = True


def _report_brief(r: Report) -> dict:
    return {"id": r.id, "template_key": r.template_key, "title": r.title,
            "status": r.status, "filters": r.filters,
            "period_start": r.period_start, "period_end": r.period_end,
            "generated_at": r.generated_at or r.created_at, "created_at": r.created_at}


@router.get("/templates")
async def list_templates():
    return {"templates": [{"key": k, "title_en": v["title_en"], "title_ar": v["title_ar"],
                            "default_days": v["default_days"]}
                           for k, v in REPORT_TEMPLATES.items()]}


@router.post("/generate", status_code=201)
async def generate_report(payload: GenerateRequest, request: Request,
                          user: User = Depends(get_current_user)):
    if payload.template_key not in REPORT_TEMPLATES:
        raise HTTPException(422, f"unknown template '{payload.template_key}'")
    async with AsyncSessionLocal() as session:
        try:
            data = await build_report_payload(session, payload.template_key, payload.filters)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        spec = REPORT_TEMPLATES[payload.template_key]
        from datetime import timezone
        report = Report(
            owner_id=user.id, template_key=payload.template_key,
            title=payload.title or spec["title_en"], filters=data["filters_echo"],
            payload=data, status="completed",
            period_start=datetime.fromisoformat(data["period"]["start"]),
            period_end=datetime.fromisoformat(data["period"]["end"]),
            generated_at=datetime.now(timezone.utc),
        )
        session.add(report)
        await session.flush()
        await log_action(session, user_id=user.id, action="report.generate",
                         resource_type="report", resource_id=report.id,
                         details={"template": payload.template_key},
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(report)
        return {**_report_brief(report), "summary": data["summary"], "payload": data}


@router.get("")
async def list_reports(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                       template_key: Optional[str] = None,
                       user: User = Depends(get_current_user)):
    stmt = select(Report).where(Report.owner_id == user.id)
    if template_key:
        stmt = stmt.where(Report.template_key == template_key)
    async with AsyncSessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await session.execute(stmt.order_by(Report.created_at.desc())
                                      .offset((page - 1) * size).limit(size))).scalars().all()
        return {"items": [_report_brief(r) for r in rows], "total": total, "page": page, "size": size}


async def _own_report(session, report_id: int, user_id: int) -> Report:
    r = (await session.execute(select(Report).where(
        Report.id == report_id, Report.owner_id == user_id))).scalar_one_or_none()
    if not r:
        raise HTTPException(404, "report not found")
    return r


@router.get("/{report_id:int}")
async def get_report(report_id: int, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        r = await _own_report(session, report_id, user.id)
        return {**_report_brief(r), "payload": r.payload, "error_message": r.error_message}


@router.get("/{report_id:int}/export/pdf")
async def export_pdf(report_id: int, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        r = await _own_report(session, report_id, user.id)
        if not r.payload:
            raise HTTPException(404, "report has no data")
        pdf = report_to_pdf(r.payload)
        await log_action(session, user_id=user.id, action="report.export_pdf",
                         resource_type="report", resource_id=report_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="newsintel-report-{report_id}.pdf"'})


@router.get("/{report_id:int}/export/csv")
async def export_csv(report_id: int, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        r = await _own_report(session, report_id, user.id)
        if not r.payload:
            raise HTTPException(404, "report has no data")
        csv_bytes = report_to_csv(r.payload)
        await log_action(session, user_id=user.id, action="report.export_csv",
                         resource_type="report", resource_id=report_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
    return Response(content=csv_bytes, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="newsintel-report-{report_id}.csv"'})


@router.get("/{report_id:int}/export/xlsx")
async def export_xlsx(report_id: int, request: Request, user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        r = await _own_report(session, report_id, user.id)
        if not r.payload:
            raise HTTPException(404, "report has no data")
        xlsx_bytes = report_to_xlsx(r.payload)
        await log_action(session, user_id=user.id, action="report.export_xlsx",
                         resource_type="report", resource_id=report_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
    return Response(content=xlsx_bytes,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="abbad-report-{report_id}.xlsx"'})


# ---------------- schedules ----------------

class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    template_key: str
    filters: Optional[dict] = None
    frequency: str
    is_enabled: bool
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    last_error: Optional[str] = None
    created_at: datetime


@router.get("/schedules")
async def list_schedules(user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(ReportSchedule).where(
            ReportSchedule.owner_id == user.id).order_by(ReportSchedule.created_at.desc()))).scalars().all()
        out = []
        for s in rows:
            from app.db.models import ReportExecution
            last_exec = (await session.execute(select(ReportExecution).where(
                ReportExecution.schedule_id == s.id).order_by(ReportExecution.created_at.desc()).limit(1))).scalar_one_or_none()
            item = ScheduleRead.model_validate(s).model_dump()
            item["last_execution"] = ({"id": last_exec.id, "status": last_exec.status,
                                       "report_id": last_exec.report_id,
                                       "error_message": last_exec.error_message,
                                       "finished_at": last_exec.finished_at} if last_exec else None)
            out.append(item)
        return out


@router.post("/schedules", response_model=ScheduleRead, status_code=201)
async def create_schedule(payload: ScheduleInput, request: Request,
                          user: User = Depends(get_current_user)):
    if payload.template_key not in REPORT_TEMPLATES:
        raise HTTPException(422, f"unknown template '{payload.template_key}'")
    async with AsyncSessionLocal() as session:
        schedule = ReportSchedule(
            owner_id=user.id, name=payload.name, template_key=payload.template_key,
            filters=payload.filters, frequency=payload.frequency,
            is_enabled=payload.is_enabled,
            next_run_at=next_run_for(payload.frequency),
        )
        session.add(schedule)
        await session.flush()
        await log_action(session, user_id=user.id, action="report_schedule.create",
                         resource_type="report_schedule", resource_id=schedule.id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(schedule)
        return ScheduleRead.model_validate(schedule)


async def _own_schedule(session, schedule_id: int, user_id: int) -> ReportSchedule:
    s = (await session.execute(select(ReportSchedule).where(
        ReportSchedule.id == schedule_id, ReportSchedule.owner_id == user_id))).scalar_one_or_none()
    if not s:
        raise HTTPException(404, "schedule not found")
    return s


@router.patch("/schedules/{schedule_id}", response_model=ScheduleRead)
async def update_schedule(schedule_id: int, payload: ScheduleInput, request: Request,
                          user: User = Depends(get_current_user)):
    if payload.template_key not in REPORT_TEMPLATES:
        raise HTTPException(422, f"unknown template '{payload.template_key}'")
    async with AsyncSessionLocal() as session:
        s = await _own_schedule(session, schedule_id, user.id)
        for k, v in payload.model_dump().items():
            setattr(s, k, v)
        if payload.is_enabled and (s.next_run_at is None):
            s.next_run_at = next_run_for(payload.frequency)
        await log_action(session, user_id=user.id, action="report_schedule.update",
                         resource_type="report_schedule", resource_id=schedule_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        await session.refresh(s)
        return ScheduleRead.model_validate(s)


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(schedule_id: int, request: Request,
                          user: User = Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        s = await _own_schedule(session, schedule_id, user.id)
        await session.delete(s)
        await log_action(session, user_id=user.id, action="report_schedule.delete",
                         resource_type="report_schedule", resource_id=schedule_id,
                         user_agent=request.headers.get("user-agent"))
        await session.commit()
        return {"id": schedule_id, "deleted": True}
