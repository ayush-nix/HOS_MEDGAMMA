from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from db.session import get_db
from api.v1.auth.dependencies import admin_required, get_current_active_user
from api.v1.auth.models import User
from typing import Optional
from datetime import datetime, timedelta, timezone, date
import logging
import pytz
from sqlalchemy import text, func, cast, Date

logger = logging.getLogger(__name__)
router = APIRouter()

IST = pytz.timezone("Asia/Kolkata")

@router.get("")
@router.get("/")
async def get_analytics_dashboard_data(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    """
    Returns aggregated system analytics across all EKAM microservices and user bases.
    Requires ADMIN privileges.
    """
    try:
        user_growth = []
        total_queries = 0
        service_popularity = []
        latest_feedback = []
        uptime_stats = []

        # Get total queries from logs table (excluding ingest/upload/create operations)
        try:
            total_q_res = await db.execute(text("""
                SELECT COUNT(*) FROM logs 
                WHERE service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
            """))
            total_queries = int(total_q_res.scalar() or 0)
        except Exception as log_err:
            logger.warning(f"Could not fetch total queries: {log_err}")

        # Get service popularity summary (excluding ingest/upload/create operations)
        try:
            svc_res = await db.execute(text("""
                SELECT service_name, COUNT(*) as count 
                FROM logs 
                WHERE service_name IS NOT NULL AND service_name != ''
                AND service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
                GROUP BY service_name 
                ORDER BY count DESC 
                LIMIT 5
            """))
            service_popularity = [{"service": row[0], "requests": int(row[1])} for row in svc_res.fetchall()]
        except Exception as svc_err:
            logger.warning(f"Could not fetch service popularity: {svc_err}")

        # Return standardized JSON packet consumed by frontend dashboard
        return {
            "user_growth": user_growth,
            "service_popularity": service_popularity,
            "total_queries": total_queries,
            # "inference_speed": inference_speed,
            # "latest_feedback": latest_feedback,
            #"top_users": top_users,
            "uptime_stats": uptime_stats
        }

    except Exception as e:
        logger.error(f"Failed to aggregate system analytics: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Database aggregation failed: {str(e)}")



def get_time_range(filter: Optional[str], start_date: Optional[str] = None, end_date: Optional[str] = None):
    # Current time in IST for boundary calculation
    now_ist = datetime.now(IST)
    
    if filter == "custom" and start_date and end_date:
        start_ist = IST.localize(datetime.fromisoformat(start_date).replace(hour=0, minute=0, second=0, microsecond=0))
        end_ist = IST.localize(datetime.fromisoformat(end_date).replace(hour=23, minute=59, second=59, microsecond=999999))
    elif filter == "current_week":
        weekday = now_ist.weekday()
        start_ist = (now_ist - timedelta(days=weekday)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_ist = now_ist
    elif filter == "last_week":
        current_monday = (now_ist - timedelta(days=now_ist.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        start_ist = current_monday - timedelta(days=7)
        end_ist = current_monday - timedelta(microseconds=1)
    elif filter == "current_month":
        start_ist = now_ist.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end_ist = now_ist
    elif filter == "last_month":
        first_of_this_month = now_ist.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end_ist = first_of_this_month - timedelta(microseconds=1)
        start_ist = end_ist.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif filter == "today":
        start_ist = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
        end_ist = now_ist.replace(hour=23, minute=59, second=59, microsecond=999999)
    else:
        start_ist = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
        end_ist = now_ist

    # Convert IST boundaries to naive UTC for Postgres filtering
    start_utc = start_ist.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_ist.astimezone(timezone.utc).replace(tzinfo=None)
    
    # Naive IST for series generation (X-axis)
    start_ist_naive = start_ist.replace(tzinfo=None)
    end_ist_naive = end_ist.replace(tzinfo=None)
    
    return start_utc, end_utc, start_ist_naive, end_ist_naive

@router.get("/top-active-users")
async def get_top_active_users(
    filter: Optional[str] = Query("current_week"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sort_by: Optional[str] = Query("queries"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    """Returns top 5 users based on cumulative session duration or query count within the period."""
    try:
        start_dt, end_dt, _, _ = get_time_range(filter, start_date, end_date)
        
        if sort_by == "time":
            query = text("""
                SELECT ush.user_id,
                       SUM(GREATEST(0, EXTRACT(EPOCH FROM (
                           LEAST(COALESCE(ush.logout_time AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata', NOW() AT TIME ZONE 'Asia/Kolkata'), :end) - 
                           GREATEST(ush.login_time AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata', :start)
                       )))) as active_seconds
                FROM user_session_history ush
                WHERE ush.login_time AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata' <= :end 
                  AND COALESCE(ush.logout_time AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata', NOW() AT TIME ZONE 'Asia/Kolkata') >= :start
                GROUP BY ush.user_id
                ORDER BY active_seconds DESC
                LIMIT 5;
            """)
            res = await db.execute(query, {"start": start_dt, "end": end_dt})
            
            data = []
            for row in res.fetchall():
                total_seconds = int(row[1] or 0)

                hrs = total_seconds // 3600
                mins = (total_seconds % 3600) // 60

                if total_seconds > 0:
                    data.append({
                        "user_id": row[0],
                        "value": round(total_seconds / 3600.0, 2),
                        "display_value": f"{hrs} hour{'s' if hrs != 1 else ''} {mins} minute{'s' if mins != 1 else ''}",
                        "metric": "time"
                    })
        else:
            # Default: sort by queries (from logs table, excluding ingest/upload operations)
            query = text("""
                SELECT l.user_id,
                       COUNT(*) as query_count
                FROM logs l
                WHERE (l.timestamp AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata') >= :start 
                  AND (l.timestamp AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata') <= :end
                    AND l.user_id IS NOT NULL
                    AND l.service_name IS NOT NULL AND l.service_name != ''
                    AND l.service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
                GROUP BY l.user_id
                ORDER BY query_count DESC
                LIMIT 5;
            """)
            res = await db.execute(query, {"start": start_dt, "end": end_dt})
            
            data = []
            for row in res.fetchall():
                query_count = int(row[1] or 0)
                if query_count > 0:
                    data.append({
                        "user_id": row[0],
                        "value": query_count,
                        "display_value": f"{query_count} quer{'ies' if query_count != 1 else 'y'}",
                        "metric": "queries"
                    })

        return {"data": data}
    except Exception as e:
        logger.error(f"Top Active Users API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")

@router.get("/user-growth")
async def get_user_growth_trend(
    filter: Optional[str] = Query("current_week"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    """Returns registration trend data (growth) for a specific period."""
    try:
        start_dt, end_dt, start_ist, end_ist = get_time_range(filter, start_date, end_date)
        
        query = text("""
            WITH date_series AS (
                SELECT generate_series(CAST(:start_ist AS timestamp), CAST(:end_ist AS timestamp), CAST('1 day' AS interval))::date AS gs_date
            )
            SELECT to_char(d.gs_date, 'YYYY-MM-DD') as date, 
                   COUNT(u.id) as user_count,
                   SUM(COUNT(u.id)) OVER (ORDER BY d.gs_date) as cumulative_total
            FROM date_series d
            LEFT JOIN users u ON (u.created_at AT TIME ZONE 'Asia/Kolkata')::date = d.gs_date
            GROUP BY d.gs_date
            ORDER BY d.gs_date ASC;
        """)
        
        base_count_q = text("SELECT COUNT(*) FROM users WHERE created_at < :start")
        base_res = await db.execute(base_count_q, {"start": start_dt})
        base_count = base_res.scalar() or 0
        
        res = await db.execute(query, {"start_ist": start_ist, "end_ist": end_ist})
        rows = res.fetchall()
        
        graphical_data = []
        for row in rows:
            graphical_data.append({
                "date": row[0],
                "user": int(row[1] or 0),
                "cumulative": int(base_count + (row[2] or 0))
            })
            
        return {"data": graphical_data}
    except Exception as e:
        logger.error(f"User Growth API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")

@router.get("/hits")
async def get_analytics_hits(
    filter: Optional[str] = Query("today"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    try:
        start_dt, end_dt, start_ist, end_ist = get_time_range(filter, start_date, end_date)
        
        # Numerical total (all hits in range)
        total_q = text("SELECT COUNT(*) FROM login_events WHERE created_at >= :start AND created_at <= :end")
        total_res = await db.execute(total_q, {"start": start_dt, "end": end_dt})
        total = total_res.scalar() or 0
        
        # Graphical data - group by IST date for display, match using IST conversion
        # Use same UTC bounds as numerical query to ensure exact match
        graph_q = text("""
            WITH date_series AS (
            SELECT generate_series(
                CAST(:start_ist AS timestamp),
                CAST(:end_ist AS timestamp),
                interval '1 day'
            )::date AS gs_date
            )
            SELECT 
                to_char(d.gs_date, 'YYYY-MM-DD') as date,
                COUNT(l.id) as count
            FROM date_series d
            LEFT JOIN login_events l 
                ON (l.created_at AT TIME ZONE 'Asia/Kolkata')::date = d.gs_date
                AND l.created_at >= :start_utc
                AND l.created_at <= :end_utc
            GROUP BY d.gs_date
            ORDER BY d.gs_date;
        """)
        
        graph_res = await db.execute(
            graph_q,
            {
                "start_ist": start_ist,
                "end_ist": end_ist,
                "start_utc": start_dt,
                "end_utc": end_dt
            }
        )

        graphical_data = [{"date": row[0], "count": int(row[1])} for row in graph_res.fetchall()]
        
        return {"numerical_total": int(total), "graphical_data": graphical_data}
    except Exception as e:
        logger.error(f"Hits API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")

@router.get("/registrations")
async def get_analytics_users(
    filter: Optional[str] = Query("today"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    try:
        start_dt, end_dt, start_ist, end_ist = get_time_range(filter, start_date, end_date)
        total_q = text("SELECT COUNT(*) FROM users WHERE created_at >= :start AND created_at <= :end")
        total_res = await db.execute(total_q, {"start": start_dt, "end": end_dt})
        total = total_res.scalar() or 0
        
        graph_q = text("""
            WITH date_series AS (
                SELECT generate_series(CAST(:start_ist AS timestamp), CAST(:end_ist AS timestamp), CAST('1 day' AS interval))::date AS gs_date
            )
            SELECT to_char(d.gs_date, 'YYYY-MM-DD') as date, COUNT(u.id) as count
            FROM date_series d
            LEFT JOIN users u ON (u.created_at AT TIME ZONE 'Asia/Kolkata')::date = d.gs_date
            GROUP BY d.gs_date
            ORDER BY d.gs_date ASC;
        """)
        graph_res = await db.execute(graph_q, {"start_ist": start_ist, "end_ist": end_ist})
        graphical_data = [{"date": row[0], "count": int(row[1])} for row in graph_res.fetchall()]
        
        return {"numerical_total": int(total), "graphical_data": graphical_data}
    except Exception as e:
        logger.error(f"Users API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")

@router.get("/services")
async def get_analytics_services(
    filter: Optional[str] = Query("today"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    try:
        start_dt, end_dt, start_ist, end_ist = get_time_range(filter, start_date, end_date)
        
        # Numerical data - aggregated by service (excluding ingest/upload/create operations)
        numerical_q = text("""
            SELECT service_name, COUNT(*) as requests, AVG(execution_time) as avg_response_time
            FROM logs
            WHERE timestamp >= :start AND timestamp <= :end AND service_name IS NOT NULL AND service_name != ''
            AND service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
            GROUP BY service_name
            ORDER BY requests DESC
        """)
        res = await db.execute(numerical_q, {"start": start_dt, "end": end_dt})
        numerical_data = [
            {
                "service": row[0], 
                "requests": int(row[1]), 
                "avg_response_time": round(float(row[2] or 0), 3)
            } for row in res.fetchall()
        ]
        
        # Graphical data - daily breakdown by service (excluding ingest/upload/create operations)
        # First get all services that have data in the period
        services_q = text("""
            SELECT DISTINCT service_name 
            FROM logs 
            WHERE timestamp >= :start AND timestamp <= :end AND service_name IS NOT NULL AND service_name != ''
            AND service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
        """)
        services_res = await db.execute(services_q, {"start": start_dt, "end": end_dt})
        unique_services = [row[0] for row in services_res.fetchall()]
        
        graphical_dict = {}
        if unique_services:
            # Get daily data for each service (excluding ingest/upload/create operations)
            daily_q = text("""
                SELECT 
                    to_char((timestamp AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata')::date, 'YYYY-MM-DD') as date,
                    service_name,
                    COUNT(*) as requests,
                    AVG(execution_time) as avg_response_time
                FROM logs
                WHERE timestamp >= :start AND timestamp <= :end 
                    AND service_name IS NOT NULL 
                    AND service_name != ''
                    AND service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
                GROUP BY 
                    (timestamp AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Kolkata')::date,
                    service_name
                ORDER BY date ASC
            """)
            daily_res = await db.execute(daily_q, {"start": start_dt, "end": end_dt})
            
            # Initialize all dates in range with empty service data
            current_date = start_ist.date()
            end_date_obj = end_ist.date()
            while current_date <= end_date_obj:
                date_str = current_date.strftime('%Y-%m-%d')
                graphical_dict[date_str] = {}
                current_date += timedelta(days=1)
            
            # Fill in actual data
            for row in daily_res.fetchall():
                date_str, service, requests, avg_time = row[0], row[1], int(row[2]), round(float(row[3] or 0), 3)
                if date_str in graphical_dict:
                    graphical_dict[date_str][service] = {
                        "requests": requests, 
                        "avg_response_time": avg_time
                    }
            
        return {"numerical_data": numerical_data, "graphical_data": graphical_dict}
    except Exception as e:
        logger.error(f"Services API Error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Database error occurred: {str(e)}")

@router.get("/personal")
async def get_personal_analytics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    try:
        user_id = current_user.id
        # Get personal service usage (excluding ingest/upload/create operations)
        services_q = text("""
            SELECT service_name, COUNT(*) as requests
            FROM logs
            WHERE user_id = :user_id AND service_name IS NOT NULL
            AND service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
            GROUP BY service_name
        """)
        s_res = await db.execute(services_q, {"user_id": user_id})
        services_pie = [{"service": row[0], "requests": int(row[1])} for row in s_res.fetchall()]
        
        active_q = text("""
            SELECT SUM(EXTRACT(EPOCH FROM (COALESCE(logout_time, (NOW() AT TIME ZONE 'UTC')) - login_time))) 
            FROM user_session_history 
            WHERE user_id = :user_id
        """)
        a_res = await db.execute(active_q, {"user_id": user_id})
        total_active_seconds = a_res.scalar() or 0
        
        return {"services_pie": services_pie, "total_active_seconds": float(total_active_seconds)}
    except Exception as e:
        logger.error(f"Personal API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")

@router.get("/currently-active-users")
async def get_currently_active_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required)
):
    """Returns a list of currently active users with their email and lifetime query count."""
    try:
        # Get active users with their lifetime query counts
        query = text("""
            SELECT u.id, COUNT(l.id) as total_queries
            FROM users u
            LEFT JOIN logs l ON u.id = l.user_id
                AND l.service_name NOT IN ('doc_query_ingest', 'sop_compendium_create', 'sop_compendium_upload', 'sop_compendium_upload_published', 'milbot_publish')
            WHERE u.current_session_id IS NOT NULL AND u.is_active = True
            GROUP BY u.id
            ORDER BY total_queries DESC
        """)
        res = await db.execute(query)
        active_users = [{"email": row[0], "queries": int(row[1] or 0)} for row in res.fetchall()]
        return {"active_users": active_users}
    except Exception as e:
        logger.error(f"Active Users API Error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error occurred.")
