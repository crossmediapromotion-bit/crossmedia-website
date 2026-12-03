from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from phone_util import PHONE_TARGETS, classify_phone, get_path, require_phone

ALLOWED = {c: set(f) for c, f in PHONE_TARGETS}
LABELS = {
    "users": "User account", "enquiries": "Enquiry", "home_leads": "Home lead", "show_booking_leads": "Show booking lead",
    "talent": "Talent listing", "support_queries": "Support query", "mgmt_applications": "360 Management application",
    "show_bookings_campaigns": "Show bookings campaign", "brand_collabs": "Brand collab", "talent_enquiries": "Talent enquiry",
    "free_service_requests": "Free service request",
}


class ReviewKey(BaseModel):
    collection: str
    id: str
    field: str


class ReviewFix(ReviewKey):
    value: str


def _who(d: Dict) -> Dict:
    c = d.get("contact") or {}
    b = d.get("brand_contact") or {}
    return {
        "name": d.get("name") or d.get("user_name") or d.get("artist_name") or c.get("name") or b.get("name") or d.get("stage_name") or "",
        "email": d.get("email") or d.get("user_email") or d.get("artist_email") or c.get("email") or b.get("email") or "",
        "user_id": d.get("user_id") or d.get("artist_id") or "",
        "role": d.get("role") or "",
    }


def build_phone_review_router(db, require_role, now_iso):
    r = APIRouter(prefix="/api/admin/phone-review")

    async def _doc(k: ReviewKey) -> Dict:
        if k.field not in ALLOWED.get(k.collection, set()):
            raise HTTPException(400, "Unknown field")
        d = await db[k.collection].find_one({"id": k.id}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Record not found")
        return d

    @r.get("")
    async def list_review(user: Dict = Depends(require_role("admin"))):
        rows: List[Dict] = []
        user_cache: Dict[str, Dict] = {}
        for coll, fields in PHONE_TARGETS:
            async for d in db[coll].find({}, {"_id": 0}):
                reviewed = d.get("_phone_reviewed") or []
                for f in fields:
                    raw = get_path(d, f)
                    if f in reviewed or classify_phone(raw)[0] != "review":
                        continue
                    who = _who(d)
                    if who["user_id"] and not who["email"]:
                        if who["user_id"] not in user_cache:
                            user_cache[who["user_id"]] = await db.users.find_one({"id": who["user_id"]}, {"_id": 0, "name": 1, "email": 1, "role": 1}) or {}
                        u = user_cache[who["user_id"]]
                        who.update({"name": who["name"] or u.get("name", ""), "email": u.get("email", ""), "role": who["role"] or u.get("role", "")})
                    rows.append({"collection": coll, "record": LABELS.get(coll, coll), "id": d.get("id"), "field": f,
                                 "value": raw, "original": get_path(d, f + "_original") or raw, **who})
        return rows

    @r.post("/fix")
    async def fix(data: ReviewFix, user: Dict = Depends(require_role("admin"))):
        d = await _doc(data)
        e164, country = require_phone(data.value)
        sets = {data.field: e164}
        if get_path(d, data.field + "_original") is None:
            sets[data.field + "_original"] = get_path(d, data.field)
        if data.collection == "users" and data.field == "phone":
            sets["phone_country"] = country
        if data.collection in ("enquiries", "home_leads") and data.field in ("phone", "contact.phone"):
            sets["phone_digits"] = e164.lstrip("+")
        await db[data.collection].update_one({"id": data.id}, {"$set": sets, "$addToSet": {"_phone_reviewed": data.field}})
        return {"ok": True, "value": e164}

    @r.post("/mark-ok")
    async def mark_ok(data: ReviewKey, user: Dict = Depends(require_role("admin"))):
        await _doc(data)
        await db[data.collection].update_one({"id": data.id}, {"$addToSet": {"_phone_reviewed": data.field}, "$set": {"_phone_reviewed_at": now_iso()}})
        return {"ok": True}

    return r
