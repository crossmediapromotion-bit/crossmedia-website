"""Owner-only audit log listing with action, direction and month filters (months in IST)."""
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

IST = timezone(timedelta(hours=5, minutes=30))


def _month_bounds(month: str):
    try:
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=IST)
    except ValueError:
        raise HTTPException(400, "Month must look like 2026-10")
    nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start.astimezone(timezone.utc).isoformat(), nxt.astimezone(timezone.utc).isoformat()


def build_audit_log_router(db, require_role):
    r = APIRouter(prefix="/api")

    async def owner(user: Dict = Depends(require_role("admin"))):
        if (user.get("admin_role") or "owner") != "owner":
            raise HTTPException(403, "Only the Owner can view the audit log")
        return user

    @r.get("/admin/audit-log")
    async def audit_log(action: Optional[str] = None, direction: Optional[str] = None, month: Optional[str] = None, user: Dict = Depends(owner)):
        q: Dict = {}
        if action:
            q["action"] = action
        if direction in ("add", "remove"):
            q["direction"] = direction
        if month:
            a, b = _month_bounds(month)
            q["at"] = {"$gte": a, "$lt": b}
        items = await db.admin_audit_log.find(q, {"_id": 0}).sort("at", -1).to_list(2000)
        actions = sorted(await db.admin_audit_log.distinct("action"))
        return {"items": items, "actions": actions}

    return r
