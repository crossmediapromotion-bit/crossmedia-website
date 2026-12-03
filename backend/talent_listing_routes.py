"""Self-serve Talent Directory listing: one form, team review, published per role."""
import asyncio
from typing import Dict, List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from admin_team_routes import require_admin_role
from notifications import notify
from storage import get_object, put_object

ROLES = ["model", "female_vocalist", "male_vocalist", "vocalist", "lyricist", "music_director"]
CONTACT = ("never_share", "ask_each_time", "share_directly")
LIVE_STATES = {"approved"}


class ListingIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    roles: List[str] = []
    display_name: str = ""
    city: str = ""
    languages: List[str] = []
    about: str = ""
    links: List[str] = []
    contact_preference: str = ""
    accept_terms: bool = False


class DeclineIn(BaseModel):
    reason: str = ""


def public_status(d: Dict) -> str:
    if not d or d.get("status") in (None, "draft", "removed"):
        return "not_listed"
    return {"submitted": "under_review", "approved": "live", "declined": "needs_changes"}[d["status"]]


def build_talent_listing_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")
    artist = require_role("artist")

    async def _mine(user):
        return await db.talent_listings.find_one({"user_id": user["id"]}, {"_id": 0})

    def _view(d, user):
        d = d or {}
        return {"status": public_status(d), "is_live": bool(d.get("published_at")) and d.get("status") != "removed",
                "decline_reason": d.get("decline_reason") if d.get("status") == "declined" else None,
                "submitted_at": d.get("submitted_at"), "has_photo": bool(d.get("photo_key")),
                "form": {"roles": d.get("roles") or [], "display_name": d.get("display_name") or user.get("name") or "",
                         "city": d.get("city") or user.get("city") or "", "languages": d.get("languages") or user.get("languages") or [],
                         "about": d.get("about") or "", "links": d.get("links") or [],
                         "contact_preference": d.get("contact_preference") or "ask_each_time"}}

    @r.get("/artist/my-talent-listing")
    async def mine(user: Dict = Depends(artist)):
        return _view(await _mine(user), user)

    @r.put("/artist/my-talent-listing")
    async def submit(data: ListingIn, user: Dict = Depends(artist)):
        roles = [x for x in ROLES if x in data.roles]
        links = [x.strip() for x in data.links if x.strip()]
        if not roles:
            raise HTTPException(400, "Select at least one thing you do")
        if not data.display_name.strip() or not data.city.strip():
            raise HTTPException(400, "Display name and city are required")
        if len(links) > 5 or any(not x.lower().startswith(("http://", "https://")) for x in links):
            raise HTTPException(400, "Add up to 5 links, each starting with https://")
        if data.contact_preference not in CONTACT:
            raise HTTPException(400, "Choose how artists should reach you")
        if not data.accept_terms:
            raise HTTPException(400, "Please confirm you agree to be listed and are 18 or older")
        now = now_iso()
        sets = {"roles": roles, "display_name": data.display_name.strip()[:80], "city": data.city.strip()[:80],
                "languages": [x.strip() for x in data.languages if x.strip()][:10], "about": data.about.strip()[:600],
                "links": links, "contact_preference": data.contact_preference, "status": "submitted", "submitted_at": now,
                "decline_reason": None, "updated_at": now, "consent_at": now}
        await db.talent_listings.update_one({"user_id": user["id"]}, {"$set": sets, "$setOnInsert": {"id": uid(), "created_at": now}}, upsert=True)
        await notify("admins", "admin_talent_listing", {"name": sets["display_name"], "city": sets["city"]})
        return _view(await _mine(user), user)

    @r.post("/artist/my-talent-listing/photo")
    async def photo(file: UploadFile = File(...), user: Dict = Depends(artist)):
        ext = (file.filename or "").rsplit(".", 1)[-1].lower()
        if ext not in ("jpg", "jpeg", "png", "webp"):
            raise HTTPException(400, "Photo must be JPG, PNG or WEBP")
        body = await file.read()
        if len(body) > 5 * 1024 * 1024:
            raise HTTPException(400, "Photo must be under 5 MB")
        key = f"talent-listing-photos/{user['id']}/{uid()}.{ext}"
        await asyncio.to_thread(put_object, key, body, file.content_type or "image/jpeg")
        now = now_iso()
        await db.talent_listings.update_one({"user_id": user["id"]}, {"$set": {"photo_key": key, "updated_at": now},
                                            "$setOnInsert": {"id": uid(), "status": "draft", "created_at": now}}, upsert=True)
        return {"ok": True}

    @r.get("/artist/my-talent-listing/photo")
    async def my_photo(user: Dict = Depends(artist)):
        d = await _mine(user)
        if not d or not d.get("photo_key"):
            raise HTTPException(404, "No photo")
        data, ct = await asyncio.to_thread(get_object, d["photo_key"])
        return Response(content=data, media_type=ct or "image/jpeg")

    @r.post("/artist/my-talent-listing/remove")
    async def remove(user: Dict = Depends(artist)):
        d = await _mine(user)
        if not d:
            raise HTTPException(404, "You are not listed")
        await db.talent.delete_many({"listing_id": d["id"]})
        await db.talent_listings.update_one({"id": d["id"]}, {"$set": {"status": "removed", "published_at": None, "updated_at": now_iso()}})
        return _view(await _mine(user), user)

    @r.get("/admin/talent-listings")
    async def queue(status: str = "submitted", user: Dict = Depends(team)):
        q = {} if status == "all" else {"status": status}
        return await db.talent_listings.find(q, {"_id": 0}).sort("submitted_at", -1).to_list(500)

    @r.get("/admin/talent-listings/{lid}/photo")
    async def admin_photo(lid: str, user: Dict = Depends(team)):
        d = await db.talent_listings.find_one({"id": lid}, {"_id": 0, "photo_key": 1})
        if not d or not d.get("photo_key"):
            raise HTTPException(404, "No photo")
        data, ct = await asyncio.to_thread(get_object, d["photo_key"])
        return Response(content=data, media_type=ct or "image/jpeg")

    @r.post("/admin/talent-listings/{lid}/approve")
    async def approve(lid: str, user: Dict = Depends(team)):
        d = await db.talent_listings.find_one({"id": lid, "status": "submitted"}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Nothing to review")
        now = now_iso()
        insta = next((x for x in d["links"] if "instagram.com" in x.lower()), "")
        await db.talent.delete_many({"listing_id": lid, "category": {"$nin": d["roles"]}})
        await db.talent.delete_many({"user_id": d["user_id"], "listing_id": {"$exists": False}, "source": {"$ne": "admin_added"}})
        for role in d["roles"]:
            pub = {"name": d["display_name"], "category": role, "city": d["city"], "languages": d["languages"], "bio": d["about"],
                   "work_links": d["links"], "instagram": insta, "contact_preference": d["contact_preference"], "user_id": d["user_id"],
                   "status": "live", "active": True, "available": True, "consent_listed": True, "consent_18plus": True,
                   "source": "self_registered", "photo_storage_key": d.get("photo_key"), "reviewed_at": now, "reviewed_by": user.get("name"), "updated_at": now}
            ex = await db.talent.find_one({"listing_id": lid, "category": role}, {"_id": 0, "id": 1})
            tid = ex["id"] if ex else uid()
            pub["photo_url"] = f"/api/talent-photo/{tid}" if d.get("photo_key") else None
            await db.talent.update_one({"listing_id": lid, "category": role}, {"$set": pub, "$setOnInsert": {"id": tid, "listing_id": lid, "created_at": now}}, upsert=True)
        await db.talent_listings.update_one({"id": lid}, {"$set": {"status": "approved", "published_at": now, "reviewed_at": now,
                                                                   "reviewed_by": user.get("name"), "reviewed_by_id": user["id"]}})
        await notify(d["user_id"], "talent_profile_approved", {"category": "Talent Directory"})
        return {"ok": True}

    @r.post("/admin/talent-listings/{lid}/decline")
    async def decline(lid: str, data: DeclineIn, user: Dict = Depends(team)):
        reason = data.reason.strip()
        if not reason:
            raise HTTPException(400, "Give the artist a reason")
        d = await db.talent_listings.find_one({"id": lid, "status": "submitted"}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Nothing to review")
        now = now_iso()
        await db.talent_listings.update_one({"id": lid}, {"$set": {"status": "declined", "decline_reason": reason, "reviewed_at": now,
                                                                   "reviewed_by": user.get("name"), "reviewed_by_id": user["id"]}})
        await notify(d["user_id"], "talent_profile_rejected", {"category": "Talent Directory", "reason": reason})
        return {"ok": True}

    return r


async def ensure_indexes(db):
    await db.talent_listings.create_index("user_id", unique=True)
