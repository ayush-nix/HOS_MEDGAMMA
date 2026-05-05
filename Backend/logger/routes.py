from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import desc, func, text
from db import get_db        
from models import LogEntry  
from schemas import LogCreate
import pandas as pd
from fastapi.responses import StreamingResponse
from io import StringIO, BytesIO
from datetime import timezone, timedelta, datetime
from typing import List

router = APIRouter()

IST = timezone(timedelta(hours=5, minutes=30))


@router.post("/log")
async def create_log(log: LogCreate, db: AsyncSession = Depends(get_db)):
    entry = LogEntry(
        user_id=log.user_id,
        service_name=log.service_name,
        request=log.request,
        response=log.response,
        execution_time=log.execution_time
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {"status": "ok", "log_id": entry.id}


@router.get("/export-to-csv")
async def export_logs(db: AsyncSession = Depends(get_db)):
    EXCLUDED_SERVICES = ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
    result = await db.execute(select(LogEntry).where(LogEntry.service_name.notin_(EXCLUDED_SERVICES)))
    logs = result.scalars().all()
    df = pd.DataFrame([
        {
            "id": log.id,
            "user_id": log.user_id,
            "service_name": log.service_name,
            "request": log.request,
            "response": log.response,
            "execution_time": log.execution_time,
            "timestamp": log.timestamp.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")
        }
        for log in logs
    ])
    stream = BytesIO()
    df.to_csv(stream, index=False, encoding="utf-8-sig")
    stream.seek(0)
    return StreamingResponse(
        stream,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=logs.csv"}
    )


@router.get("/get-all-logs")
async def show_all_logs(limit: int = 20, offset: int = 0, db: AsyncSession = Depends(get_db)):
    EXCLUDED_SERVICES = ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
    result = await db.execute(select(LogEntry).where(LogEntry.service_name.notin_(EXCLUDED_SERVICES)).order_by(desc(LogEntry.timestamp)).limit(limit).offset(offset))
    logs = result.scalars().all()
    formatted_logs = [
        {
            "id": log.id,
            "user_id": log.user_id,
            "service_name": log.service_name,
            "request": log.request,
            "response": log.response,
            "execution_time": log.execution_time,
            "timestamp": log.timestamp.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")
        }
        for log in logs
    ]
    return {"logs": formatted_logs}


@router.get("/filtered-logs")
async def filtered_logs(
    days: int = 5, 
    service: List[str] = Query(default=[]),
    users: List[str] = Query(default=[]), 
    limit: int = 20,           
    offset: int = 0,
    paginate: bool = True,
    db: AsyncSession = Depends(get_db)
):
    now = datetime.now(IST)
    start_date = now - timedelta(days=days)
    # Convert IST to UTC before stripping tzinfo, since logs.timestamp stores naive UTC
    start_date_utc = start_date.astimezone(timezone.utc).replace(tzinfo=None)

    EXCLUDED_SERVICES = ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
    query = select(LogEntry).where(LogEntry.timestamp >= start_date_utc, LogEntry.service_name.notin_(EXCLUDED_SERVICES))

    if service:
        query = query.where(LogEntry.service_name.in_(service))
    if users:
        query = query.where(LogEntry.user_id.in_(users))

    query = query.order_by(LogEntry.timestamp.desc())
    
    if paginate:
        query = query.limit(limit).offset(offset)

    result = await db.execute(query)
    logs = result.scalars().all()

    formatted_logs = [
        {
            "id": log.id,
            "user_id": log.user_id,
            "service_name": log.service_name,
            "request": log.request,
            "response": log.response,
            "execution_time": log.execution_time,
            "timestamp": log.timestamp.replace(tzinfo=timezone.utc).astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")
        }
        for log in logs
    ]

    return {"logs": formatted_logs}


@router.get("/get-all-users")
async def get_all_users(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LogEntry.user_id).distinct())
    users = [row[0] for row in result.all()]
    
    return {"users": users}



@router.get("/get-active-users")
async def get_active_users(db: AsyncSession = Depends(get_db)):
    stmt = select(
        func.count(func.distinct(LogEntry.user_id))
    ).where(
        text("logs.timestamp >= CURRENT_TIMESTAMP - INTERVAL '24 hours'")
    )

    result = await db.execute(stmt)
    return {"count": result.scalar() or 0}
