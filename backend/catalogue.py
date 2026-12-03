"""Influencer Marketing catalogue: the creator card is the single record; catalogue_status decides who artists can see."""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from notifications import notify

LIVE_Q = {"catalogue_status": "live", "status": "active", "availability": {"$ne": "not_taking_work"},
          "rate_unconfirmed": {"$ne": True}, "cost_inr": {"$gt": 0}}
INTERNAL_FIELDS = ("catalogue_status", "approval", "pending_reason", "pending_set_at", "approved_at", "approved_by", "approved_by_name",
                   "decline", "pause", "pending_changes", "rate_review", "rate_decline_count", "rate_decline_last_at", "assigned_to_id",
                   "rate_checked_at", "rate_updated_at", "photo_source", "removed_photo_url")
DECLINE_MESSAGES = {
    "photo": ("Photo missing or unusable", "We need a clear photo of you, face visible, not a logo or a group picture. Upload one and resubmit."),
    "instagram": ("Instagram handle not working", "We could not open your Instagram profile. Check the handle is correct and the account is public, then resubmit."),
    "figures": ("Follower or view figures do not match your profile", "The numbers on your profile do not match what we see on your account. Update them and resubmit."),
    "rate": ("Rate not agreed", "We could not agree a rate. Send us the rate you want and we will look again."),
    "content": ("Content does not suit our artists right now", "Your content is not a fit for the campaigns we run at the moment. We will keep your profile on file."),
    "duplicate": ("Duplicate profile", "You already have a profile with us. Sign in to that one instead of creating a new account."),
}
REVIEWED_FIELDS = ("photo", "followers", "content_types", "channels")


def live(card: Optional[Dict]) -> bool:
    """Approved for the catalogue (live or paused): artist-facing edits must go through review."""
    return bool(card) and card.get("catalogue_status") in ("live", "paused")


def approve_missing(card: Dict) -> List[str]:
    checks = [("photo", card.get("photo_url") or card.get("profile_image")), ("Instagram link", card.get("instagram") or card.get("handle")),
              ("followers", (card.get("followers") or card.get("imported_followers") or 0) > 0), ("a rate", bool(card.get("cost_inr")) and not card.get("rate_unconfirmed"))]
    return [k for k, ok in checks if not ok]


def missing(card: Dict, rate_ok: Optional[bool] = None) -> List[str]:
    rate = rate_ok if rate_ok is not None else (bool(card.get("cost_inr")) and not card.get("rate_unconfirmed"))
    checks = [("no photo", card.get("photo_url") or card.get("profile_image")), ("no name", card.get("name")),
              ("no Instagram handle", card.get("instagram") or card.get("handle")), ("no followers", (card.get("followers") or 0) > 0),
              ("no average views", (card.get("avg_views") or 0) > 0), ("no content type", card.get("content_types") or card.get("primary_category")),
              ("rate not confirmed", rate), ("no availability", card.get("availability"))]
    return [k for k, ok in checks if not ok]


def blocked_msg(gaps: List[str]) -> str:
    return "Cannot approve: " + ", ".join(gaps)


async def migrate(db, now_iso):
    """One-time: give every existing card an explicit catalogue status. Incomplete or unconfirmed cards go to pending."""
    if await db.settings.find_one({"id": "catalogue_migrated"}):
        return
    for c in await db.influencers.find({"catalogue_status": {"$exists": False}}, {"_id": 0}).to_list(10000):
        st = "declined" if c.get("approval") == "declined" else ("live" if c.get("approval") != "pending" and not missing(c) else "pending")
        sets = {"catalogue_status": st}
        if st == "pending":
            sets.update({"approval": "pending", "pending_reason": "rate_unconfirmed" if c.get("rate_unconfirmed") else "profile_incomplete", "pending_set_at": now_iso()})
        await db.influencers.update_one({"id": c["id"]}, {"$set": sets})
    await db.settings.insert_one({"id": "catalogue_migrated", "at": now_iso()})


async def approve(db, card: Dict, by: Dict, now_iso, rate_ok: Optional[bool] = None):
    gaps = approve_missing(card) if rate_ok is None else missing(card, rate_ok)
    if gaps:
        raise HTTPException(400, "Cannot approve yet — missing: " + ", ".join(gaps))
    now = now_iso()
    await db.influencers.update_one({"id": card["id"]}, {"$set": {"catalogue_status": "live", "approval": "approved", "approved_at": now, "approved_by": by.get("id"),
                                                                    "approved_by_name": by.get("name") or by.get("email"), "decline": None, "pause": None, "pending_reason": None}})
    if card.get("creator_user_id"):
        await db.users.update_one({"id": card["creator_user_id"]}, {"$set": {"approval": "approved", "approved_at": now, "verification_status": "verified", "verified_at": now}})
        await notify(card["creator_user_id"], "creator_live", {"name": card.get("name") or ""})


class DeclineIn(BaseModel):
    reason_key: str
    note: str = ""
    internal_reason: str = ""


class PauseIn(BaseModel):
    reason: str


def build_catalogue_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_role("admin")

    async def card_of(cid: str) -> Dict:
        c = await db.influencers.find_one({"id": cid}, {"_id": 0})
        if not c:
            raise HTTPException(404, "Creator not found")
        return c

    async def log(card: Dict, what: str, by: Dict):
        await db.people_log.insert_one({"id": uid(), "keys": [x for x in (card["id"], card.get("creator_user_id")) if x], "field": "catalogue", "old": card.get("catalogue_status"),
                                        "new": what, "by": by.get("name") or by.get("email") or "Team", "at": now_iso()})

    @r.get("/admin/catalogue/decline-reasons")
    async def reasons(user: Dict = Depends(team)):
        return [{"key": k, "label": v[0], "message": v[1]} for k, v in DECLINE_MESSAGES.items()]

    @r.post("/admin/people/creators/card/{cid}/approve")
    async def approve_card(cid: str, user: Dict = Depends(team)):
        c = await card_of(cid)
        if c.get("catalogue_status") in ("live", "paused"):
            raise HTTPException(400, "Already approved. Use Put back in catalogue for a paused creator.")
        await approve(db, c, user, now_iso)
        await log(c, "Approved — live in catalogue", user)
        return {"ok": True, "catalogue_status": "live"}

    @r.post("/admin/people/creators/card/{cid}/decline")
    async def decline_card(cid: str, data: DeclineIn, user: Dict = Depends(team)):
        if data.reason_key not in DECLINE_MESSAGES:
            raise HTTPException(400, "Pick a reason")
        c = await card_of(cid)
        label, msg = DECLINE_MESSAGES[data.reason_key]
        note = data.note.strip()[:600]
        sent = msg + (f"\n\n{note}" if note else "")
        rec = {"reason_key": data.reason_key, "message_sent": sent, "internal_reason": data.internal_reason.strip()[:600] or label,
               "by": user.get("name") or user.get("email"), "by_id": user["id"], "at": now_iso()}
        await db.influencers.update_one({"id": cid}, {"$set": {"catalogue_status": "declined", "approval": "declined", "decline": rec,
                                                              "photo_url": None, "profile_image": None, "followers": None, "avg_views": None, "cost_inr": None,
                                                              "bio": None, "content_types": [], "rate_unconfirmed": True}})
        await db.creator_rejections.insert_one({"handle": (c.get("handle") or c.get("instagram") or "").lower(), "card_id": cid, "name": c.get("name"),
                                                "reason": rec["internal_reason"], "by": rec["by"], "at": rec["at"]})
        if c.get("creator_user_id"):
            await db.users.update_one({"id": c["creator_user_id"]}, {"$set": {"approval": "declined", "decline_message": sent, "declined_at": rec["at"]}})
            await notify(c["creator_user_id"], "creator_profile_declined", {"message": sent})
        await log(c, f"Declined — {label}", user)
        return {"ok": True, "message_sent": sent}

    @r.post("/admin/people/creators/card/{cid}/pause")
    async def pause_card(cid: str, data: PauseIn, user: Dict = Depends(team)):
        if not data.reason.strip():
            raise HTTPException(400, "Give a reason for pausing")
        c = await card_of(cid)
        if c.get("catalogue_status") != "live":
            raise HTTPException(400, "Only a live creator can be paused")
        await db.influencers.update_one({"id": cid}, {"$set": {"catalogue_status": "paused", "pause": {"reason": data.reason.strip()[:300], "by": user.get("name") or user.get("email"), "at": now_iso()}}})
        await log(c, f"Paused in catalogue — {data.reason.strip()[:300]}", user)
        return {"ok": True, "catalogue_status": "paused"}

    @r.post("/admin/people/creators/card/{cid}/resume")
    async def resume_card(cid: str, user: Dict = Depends(team)):
        c = await card_of(cid)
        if c.get("catalogue_status") != "paused":
            raise HTTPException(400, "This creator is not paused")
        gaps = missing(c)
        if gaps:
            raise HTTPException(400, "Cannot put back in the catalogue: " + ", ".join(gaps))
        await db.influencers.update_one({"id": cid}, {"$set": {"catalogue_status": "live", "pause": None}})
        await log(c, "Back in catalogue", user)
        return {"ok": True, "catalogue_status": "live"}

    @r.post("/admin/people/creators/card/{cid}/changes/{field}")
    async def review_change(cid: str, field: str, approve_it: bool, user: Dict = Depends(team)):
        c = await card_of(cid)
        ch = (c.get("pending_changes") or {}).get(field)
        if field not in REVIEWED_FIELDS or not ch:
            raise HTTPException(404, "Nothing pending for this field")
        sets: Dict = {f"pending_changes.{field}": None}
        if approve_it:
            v = ch["new"]
            if field == "photo":
                sets.update({"photo_url": v, "profile_image": v, "photo_updated_at": now_iso()})
            elif field == "followers":
                sets.update({"followers": v, "followers_updated_at": now_iso()})
            elif field == "content_types":
                sets.update({"content_types": v, "primary_category": (v or [None])[0]})
            else:
                sets["channels"] = v
        await db.influencers.update_one({"id": cid}, {"$set": sets})
        await log(c, f"{'Approved' if approve_it else 'Rejected'} {field} change", user)
        return {"ok": True}

    return r
