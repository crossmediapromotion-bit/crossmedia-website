"""Service records (button action, published, rupee cost → live credits) and the Call Requests inbox."""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import credit_rates as _cr
from admin_team_routes import require_admin_role

CALL_STATUSES = ["New", "Contacted", "Closed"]
ORDER_NOW_BLOCK = "This service can't use Order Now yet: it needs a published credit price. Add a rupee cost, switch Published on, save, then choose Order Now."


class ServiceRecordIn(BaseModel):
    name: str
    one_liner: str = ""
    what_you_get: List[str] = []
    cost_inr: Optional[float] = None
    button_action: str = "request_call"
    published: bool = True
    order: int = 0


class CallUpdateIn(BaseModel):
    call_status: Optional[str] = None
    assignee: Optional[str] = None
    note: Optional[str] = None


def public_service_page(d: Dict, rt: Dict) -> Dict:
    """What artists/visitors may see: never the rupee cost."""
    out = {k: v for k, v in d.items() if k not in ("cost_inr", "_id", "updated_by")}
    out["button_action"] = d.get("button_action") or "request_call"
    if out["button_action"] == "order_now":
        out["credits"] = _cr.cost_credits(d.get("cost_inr"), rt)
    return out


def build_service_admin_router(db, require_role, now_iso):
    r = APIRouter(prefix="/api/admin")
    team = require_admin_role(require_role, "owner", "manager")

    async def _record(d: Dict, rt: Dict) -> Dict:
        return {"slug": d["slug"], "name": d.get("name"), "category": d.get("category"), "one_liner": d.get("one_liner") or "",
                "what_you_get": d.get("what_you_get") or [], "cost_inr": d.get("cost_inr"), "credits": _cr.cost_credits(d.get("cost_inr"), rt),
                "button_action": d.get("button_action") or "request_call", "published": d.get("published", True) is not False, "order": d.get("order") or 0}

    @r.get("/service-records")
    async def list_records(user: Dict = Depends(require_role("admin"))):
        rt = await _cr.rates()
        docs = await db.service_pages.find({"is_free": {"$ne": True}}, {"_id": 0}).sort([("category", 1), ("order", 1)]).to_list(300)
        return [await _record(d, rt) for d in docs]

    @r.put("/service-records/{slug}")
    async def save_record(slug: str, data: ServiceRecordIn, user: Dict = Depends(team)):
        if not await db.service_pages.find_one({"slug": slug, "is_free": {"$ne": True}}, {"_id": 1}):
            raise HTTPException(404, "Service not found")
        if data.button_action not in ("request_call", "order_now"):
            raise HTTPException(400, "Button action must be Request a Call or Order Now")
        if not data.name.strip():
            raise HTTPException(400, "Name is required")
        cost = data.cost_inr if data.cost_inr and data.cost_inr > 0 else None
        if data.button_action == "order_now" and not (cost and data.published):
            raise HTTPException(400, ORDER_NOW_BLOCK)
        upd = {"name": data.name.strip()[:120], "one_liner": data.one_liner.strip()[:300],
               "what_you_get": [x.strip()[:200] for x in data.what_you_get if x.strip()][:20], "cost_inr": cost,
               "button_action": data.button_action, "published": data.published, "order": data.order, "updated_at": now_iso(), "updated_by": user["id"]}
        await db.service_pages.update_one({"slug": slug}, {"$set": upd})
        return await _record(await db.service_pages.find_one({"slug": slug}, {"_id": 0}), await _cr.rates())

    @r.get("/call-requests")
    async def call_requests(status: str = "", user: Dict = Depends(team)):
        q: Dict = {"entry_point": "Request a Call"}
        if status in CALL_STATUSES:
            q["call_status"] = status if status != "New" else {"$in": ["New", None]}
        items = await db.enquiries.find(q, {"_id": 0, "phone_digits": 0}).sort("created_at", -1).to_list(1000)
        for i in items:
            i["call_status"] = i.get("call_status") or "New"
        team_members = await db.users.find({"role": "admin", "admin_role": {"$exists": True}}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(100)
        return {"items": items, "team": team_members, "statuses": CALL_STATUSES}

    @r.patch("/call-requests/{rid}")
    async def update_call(rid: str, data: CallUpdateIn, user: Dict = Depends(team)):
        doc = await db.enquiries.find_one({"id": rid, "entry_point": "Request a Call"}, {"_id": 0, "id": 1})
        if not doc:
            raise HTTPException(404, "Call request not found")
        s: Dict = {"updated_at": now_iso()}
        if data.call_status is not None:
            if data.call_status not in CALL_STATUSES:
                raise HTTPException(400, "Status must be New, Contacted or Closed")
            s["call_status"] = data.call_status
        if data.assignee is not None:
            s["assignee"] = data.assignee[:120]
        op: Dict = {"$set": s}
        if data.note and data.note.strip():
            op["$push"] = {"notes": {"text": data.note.strip()[:2000], "by": user.get("name") or user.get("email"), "at": now_iso()}}
        await db.enquiries.update_one({"id": rid}, op)
        return {"ok": True}

    return r
