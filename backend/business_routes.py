"""Business accounts: Talk to Us / Custom Proposal enquiries (one form, two entry points) + admin queue."""
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from admin_team_routes import require_admin_role
from notifications import notify
from phone_util import require_phone

PLANS = ["Multi-artist campaign", "Film or series promotion", "Brand collaboration", "Long-term retainer", "Something else"]
PROPOSAL_PLAN = "Custom proposal"
BUDGETS = ["Under ₹1 lakh", "₹1–5 lakh", "₹5–10 lakh", "₹10–25 lakh", "Above ₹25 lakh"]
STATUSES = ["New", "Contacted", "Proposal Sent", "Closed"]


def is_business(u: Dict) -> bool:
    return u.get("role") == "enterprise" or u.get("describes") == "business" or u.get("signup_path") == "business"


class EnquiryIn(BaseModel):
    company_name: str
    contact_person: str
    phone: str
    email: str
    planning: str
    details: str
    budget: str = ""
    live_date: str = ""
    source: str = "talk_to_us"


class UpdateIn(BaseModel):
    status: Optional[str] = None
    assignee_id: Optional[str] = None
    note: Optional[str] = None


def build_business_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")

    @r.get("/business/enquiry-options")
    async def options(user: Dict = Depends(require_role("artist", "enterprise"))):
        return {"plans": PLANS, "proposal_plan": PROPOSAL_PLAN, "budgets": BUDGETS}

    @r.post("/business/enquiries")
    async def create(data: EnquiryIn, user: Dict = Depends(require_role("artist", "enterprise"))):
        if not is_business(user):
            raise HTTPException(403, "This form is for business accounts")
        source = "custom_proposal" if data.source == "custom_proposal" else "talk_to_us"
        allowed = PLANS + ([PROPOSAL_PLAN] if source == "custom_proposal" else [])
        if data.planning not in allowed:
            raise HTTPException(400, "Tell us what you are planning")
        if data.budget and data.budget not in BUDGETS:
            raise HTTPException(400, "Pick a budget range")
        for k in ("company_name", "contact_person", "email", "details"):
            if not getattr(data, k).strip():
                raise HTTPException(400, "Please fill in every required field")
        doc = {"id": uid(), "user_id": user["id"], "source": source, "is_proposal": source == "custom_proposal",
               "company_name": data.company_name.strip()[:160], "contact_person": data.contact_person.strip()[:120],
               "phone": require_phone(data.phone)[0], "email": data.email.strip()[:160], "planning": data.planning,
               "details": data.details.strip()[:4000], "budget": data.budget, "live_date": data.live_date[:10],
               "status": "New", "assignee_id": "", "assignee_name": "", "notes": [], "created_at": now_iso(), "updated_at": now_iso()}
        await db.business_enquiries.insert_one(dict(doc))
        await notify("admins", "admin_business_enquiry", {"company": doc["company_name"], "kind": "Proposal request" if doc["is_proposal"] else "Talk to Us",
                                                           "planning": doc["planning"], "contact": doc["contact_person"], "phone": doc["phone"]})
        return {"ok": True, "id": doc["id"]}

    @r.get("/admin/business-enquiries")
    async def admin_list(status: str = "", kind: str = "", user: Dict = Depends(team)):
        q: Dict = {}
        if status in STATUSES:
            q["status"] = status
        if kind in ("proposal", "talk"):
            q["is_proposal"] = kind == "proposal"
        items = await db.business_enquiries.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)
        members = await db.users.find({"role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(100)
        return {"items": items, "team": members, "statuses": STATUSES}

    @r.patch("/admin/business-enquiries/{eid}")
    async def admin_update(eid: str, data: UpdateIn, user: Dict = Depends(team)):
        if not await db.business_enquiries.find_one({"id": eid}, {"_id": 1}):
            raise HTTPException(404, "Enquiry not found")
        op: Dict = {"$set": {"updated_at": now_iso()}}
        if data.status is not None:
            if data.status not in STATUSES:
                raise HTTPException(400, "Invalid status")
            op["$set"]["status"] = data.status
        if data.assignee_id is not None:
            m = await db.users.find_one({"id": data.assignee_id, "role": "admin"}, {"_id": 0, "name": 1, "email": 1}) if data.assignee_id else {}
            if m is None:
                raise HTTPException(400, "Pick a team member")
            op["$set"].update({"assignee_id": data.assignee_id, "assignee_name": (m or {}).get("name") or (m or {}).get("email") or ""})
        if data.note and data.note.strip():
            op["$push"] = {"notes": {"text": data.note.strip()[:2000], "by": user.get("name") or user.get("email"), "at": now_iso()}}
        await db.business_enquiries.update_one({"id": eid}, op)
        return {"ok": True}

    return r
