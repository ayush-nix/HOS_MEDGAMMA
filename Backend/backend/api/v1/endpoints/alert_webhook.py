import logging
from collections import defaultdict
from fastapi import APIRouter, Request
from sqlalchemy.future import select

from core.kafka_producer import kafka_producer, NOTIFICATION_TOPIC
from api.v1.auth.models import User
from db.session import SessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])

_SEVERITY_PREFIX: dict[str, str] = {
    "critical": "[CRITICAL]",
    "warning":  "[WARNING]",
    "info":     "[INFO]",
}


async def _admin_user_ids() -> list[str]:
    """Return IDs of all currently active admin users."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(User.id).where(User.role == "admin")
        )
        return [row[0] for row in result.fetchall()]


def _build_notification(alert_name: str, severity: str, status: str, group: list[dict]) -> dict:
    """Collapse a list of alerts with the same alertname+status into a single
    notification payload suitable for the Kafka notifications topic.

    Single alert  → use its own summary + description verbatim.
    Multiple alerts → build a compact bullet-list summary.
    """
    n = len(group)

    # ── Title ──────────────────────────────────────────────────────────────────
    if status == "resolved":
        event_type = "infrastructure_alert_resolved"
        title = f"[RESOLVED] {alert_name}" if n == 1 else f"[RESOLVED] {alert_name} ({n} instances)"
    else:
        event_type = "infrastructure_alert"
        prefix = _SEVERITY_PREFIX.get(severity, "[ALERT]")
        title = f"{prefix} {alert_name}" if n == 1 else f"{prefix} {alert_name} ({n} instances)"

    # ── Message ────────────────────────────────────────────────────────────────
    if n == 1:
        a = group[0]
        ann = a.get("annotations", {})
        summary = ann.get("summary", alert_name)
        description = ann.get("description", "")
        message = f"{summary}\n\n{description}".strip() if description else summary
    else:
        # Collect one-line summaries; fall back to label values when no annotation
        lines: list[str] = []
        for a in group:
            ann = a.get("annotations", {})
            lbl = a.get("labels", {})
            summary = ann.get("summary") or lbl.get("name") or lbl.get("instance") or alert_name
            lines.append(f"• {summary}")
        message = f"{n} instances:\n" + "\n".join(lines)

    # ── Meta ───────────────────────────────────────────────────────────────────
    meta = {
        "alert_name": alert_name,
        "severity": severity,
        "status": status,
        "count": n,
        "alerts": [
            {
                "labels": a.get("labels", {}),
                "starts_at": a.get("startsAt", ""),
                "fingerprint": a.get("fingerprint", ""),
            }
            for a in group
        ],
    }

    return {"event_type": event_type, "title": title, "message": message, "meta": meta}


@router.post("/webhook")
async def alertmanager_webhook(request: Request):
    """Receive an Alertmanager webhook payload and push at most 2 in-app
    notifications per admin (one for firing, one for resolved) regardless of
    how many individual alert instances are in the batch.
    """
    try:
        payload = await request.json()
    except Exception:
        logger.warning("Alert webhook received non-JSON body")
        return {"received": 0}

    alerts: list[dict] = payload.get("alerts", [])
    if not alerts:
        return {"received": 0, "notifications_queued": 0}

    admin_ids = await _admin_user_ids()
    if not admin_ids:
        logger.warning("Alert webhook: no active admin users — notifications dropped")
        return {"received": len(alerts), "notifications_queued": 0}

    # ── Group by (alertname, severity, status) ─────────────────────────────────
    # Alertmanager already groups by alertname+severity, so typically every
    # alert here has the same alertname.  We split further by status so that
    # a mix of firing+resolved in one batch produces two distinct notifications.
    groups: defaultdict[tuple, list] = defaultdict(list)
    for alert in alerts:
        lbl = alert.get("labels", {})
        key = (
            lbl.get("alertname", "Alert"),
            lbl.get("severity", "info").lower(),
            alert.get("status", "firing"),
        )
        groups[key].append(alert)

    # ── Fan out one notification per group per admin ───────────────────────────
    queued = 0
    for (alert_name, severity, status), group in groups.items():
        notif = _build_notification(alert_name, severity, status, group)
        for admin_id in admin_ids:
            await kafka_producer.send(
                NOTIFICATION_TOPIC,
                {
                    "recipient_user_id": admin_id,
                    "event_type": notif["event_type"],
                    "title": notif["title"],
                    "message": notif["message"],
                    "meta": notif["meta"],
                },
            )
            queued += 1

    logger.info(
        "Alert webhook processed: alerts=%d groups=%d admins=%d queued=%d",
        len(alerts), len(groups), len(admin_ids), queued,
    )
    return {
        "received": len(alerts),
        "groups": len(groups),
        "notified_admins": len(admin_ids),
        "notifications_queued": queued,
    }
