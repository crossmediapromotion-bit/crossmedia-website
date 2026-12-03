"""Creator self-service profile: free fields, channels with follower guard, availability, 90-day confirm, admin review."""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from admin_team_routes import require_admin_role
import avg_views as _av
import catalogue as _cat
from notifications import notify
from phone_util import optional_phone

CONTENT_TYPES = ["Music", "Comedy", "Lip-sync", "Dance", "Fashion / Lifestyle", "Vlogger", "Other"]
LEGACY_MAP = {"Music covers": "Music", "Lyrical page": "Music", "Dance / Choreography": "Dance", "Fashion": "Fashion / Lifestyle",
              "Lifestyle": "Fashion / Lifestyle", "Vlogs": "Vlogger", "Comedy": "Comedy", "Meme page": "Other", "Edit page": "Other",
              "Fan page": "Other", "Other": "Other", "Singer / Performer": "Music"}
AVAIL = ["available", "busy", "not_taking_work"]
PLATFORMS = ["Instagram", "YouTube", "Facebook", "Snapchat", "Moj", "Josh", "Other"]
FREE = ("name", "bio", "city", "state", "languages", "content_types", "contact_email", "phone")
DEFAULTS = {"follower_jump_pct": 25, "confirm_every_days": 90, "busy_reminder_days": 14, "confirm_email_after_days": 7}


def _now():
    return datetime.now(timezone.utc)


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


class ProfileIn(BaseModel):
    name: Optional[str] = None
    bio: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    languages: Optional[List[str]] = None
    content_types: Optional[List[str]] = None
    contact_email: Optional[str] = None
    phone: Optional[str] = None


class ChannelIn(BaseModel):
    id: Optional[str] = None
    platform: str
    handle: str
    url: str = ""
    followers: Optional[int] = None


class AvailIn(BaseModel):
    status: str
    until: Optional[str] = None
    reason: str = ""


class ChannelAdminIn(BaseModel):
    bookable: Optional[bool] = None
    rate_inr: Optional[float] = None


class ReviewIn(BaseModel):
    approve: bool


class AvgViewsIn(BaseModel):
    avg_views: int


def build_creator_profile_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")

    async def cfg():
        d = await db.settings.find_one({"id": "creator_profile"}, {"_id": 0}) or {}
        return {k: d.get(k, v) for k, v in DEFAULTS.items()}

    async def log(cid, field, old, new, by):
        if (old or None) != (new or None):
            await db.creator_profile_log.insert_one({"id": uid(), "creator_id": cid, "field": field, "old": old, "new": new, "by": by, "at": now_iso()})

    def avail_of(u):
        a = u.get("availability") or {}
        return {"status": a.get("status") or "available", "until": a.get("until"), "changed_at": a.get("changed_at"), "changed_by": a.get("changed_by")}

    def channels_of(u):
        chs = u.get("channels")
        if chs is None and (u.get("instagram") or u.get("instagram_handle")):
            h = (u.get("instagram") or u.get("instagram_handle") or "").lstrip("@")
            chs = [{"id": "ig", "platform": "Instagram", "handle": h, "url": f"https://instagram.com/{h}", "followers": u.get("followers"),
                    "followers_updated_at": None, "bookable": True, "handle_history": []}]
        return chs or []

    async def sync_influencer(u):
        inf = await db.influencers.find_one({"creator_user_id": u["id"]}, {"_id": 0})
        if not inf:
            return
        chs = channels_of(u)
        main = next((c for c in chs if c.get("bookable") and c["platform"] == "Instagram"), None) or next((c for c in chs if c.get("bookable")), None)
        sets = {"name": u.get("name"), "availability": avail_of(u)["status"], "availability_changed_at": avail_of(u)["changed_at"],
                "location": ", ".join(x for x in (u.get("city"), u.get("state")) if x) or None,
                "primary_category": (u.get("content_types") or [None])[0], "content_types": u.get("content_types") or [],
                "channels": [{k: c.get(k) for k in ("id", "platform", "handle", "url", "followers", "followers_updated_at", "bookable", "rate_inr")} for c in chs]}
        if main:
            sets.update({"username": main["handle"], "handle": main["handle"], "followers": main.get("followers"), "followers_updated_at": main.get("followers_updated_at")})
        if _cat.live(inf):
            # Live: what artists see stays what we approved. Artist-facing edits wait for the team.
            pend = {}
            for f in ("followers", "content_types", "channels"):
                if f in sets and sets[f] is not None and sets[f] != inf.get(f):
                    pend[f"pending_changes.{f}"] = {"old": inf.get(f), "new": sets[f], "at": now_iso()}
            for f in ("followers", "followers_updated_at", "content_types", "primary_category", "channels", "username", "handle"):
                sets.pop(f, None)
            sets.update(pend)
        await db.influencers.update_one({"id": inf["id"]}, {"$set": {k: v for k, v in sets.items() if v is not None or k in ("location",)}})

    def completeness(u):
        checks = [("Profile photo", u.get("profile_photo")), ("Display name", u.get("name")), ("Bio", u.get("bio")), ("City", u.get("city")),
                  ("State", u.get("state")), ("Languages", u.get("languages")), ("Content type", u.get("content_types")),
                  ("At least one channel with followers", any(c.get("followers") for c in channels_of(u))), ("Contact email", u.get("contact_email") or u.get("email")),
                  ("Phone", u.get("phone"))]
        missing = [k for k, v in checks if not v]
        return {"pct": round(100 * (len(checks) - len(missing)) / len(checks)), "missing": missing}

    async def view(u):
        s = await cfg()
        conf = _dt(u.get("profile_confirmed_at") or u.get("created_at"))
        due = conf and _now() >= conf + timedelta(days=s["confirm_every_days"])
        inf = await db.influencers.find_one({"creator_user_id": u["id"]}, {"_id": 0, "cost_inr": 1, **{k: 1 for k in _av.FIELDS}})
        return {"avg_views": {k: (inf or {}).get(k) for k in _av.FIELDS} | {"listed": bool(inf)},
                **{k: u.get(k) for k in FREE}, "email": u.get("email"), "profile_photo": u.get("profile_photo"), "channels": channels_of(u),
                "availability": avail_of(u), "completeness": completeness(u), "confirm_due": bool(due), "content_type_options": CONTENT_TYPES,
                "platforms": PLATFORMS, "rate_inr": (inf or {}).get("cost_inr"), "profile_confirmed_at": u.get("profile_confirmed_at"), "phone_needs_update": bool(u.get("phone_needs_update"))}

    async def me(user):
        return await db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0})

    class PhoneIn(BaseModel):
        phone: str

    @r.put("/me/phone")
    async def put_my_phone(data: PhoneIn, user: Dict = Depends(require_role("artist", "creator", "enterprise"))):
        from phone_util import require_phone
        e164, region = require_phone(data.phone)
        u = await me(user)
        await log(u["id"], "phone", u.get("phone"), e164, u.get("role", "").title())
        await db.users.update_one({"id": u["id"]}, {"$set": {"phone": e164, "phone_country": region, "phone_needs_update": False}})
        return {"phone": e164}

    @r.get("/creator/my-profile")
    async def get_profile(user: Dict = Depends(require_role("creator"))):
        return await view(await me(user))

    @r.put("/creator/my-profile")
    async def put_profile(data: ProfileIn, user: Dict = Depends(require_role("creator"))):
        u = await me(user)
        sets = {}
        for k in FREE:
            v = getattr(data, k)
            if v is None:
                continue
            if k == "content_types":
                bad = [x for x in v if x not in CONTENT_TYPES]
                if bad:
                    raise HTTPException(400, f"Unknown content type: {bad[0]}")
            if k == "name" and not str(v).strip():
                raise HTTPException(400, "Display name can't be empty")
            if k == "phone":
                e164, region = optional_phone(v)
                if e164 == (u.get("phone") or ""):
                    continue
                await log(u["id"], k, u.get(k), e164, "Creator")
                sets.update({"phone": e164, "phone_country": region, "phone_needs_update": not e164})
                continue
            v = [str(x).strip()[:40] for x in v][:10] if isinstance(v, list) else str(v).strip()[:(1000 if k == "bio" else 160)]
            await log(u["id"], k, u.get(k), v, "Creator")
            sets[k] = v
        if sets:
            sets["details_updated_at"] = now_iso()
            await db.users.update_one({"id": u["id"]}, {"$set": sets})
            await sync_influencer({**u, **sets})
        return await view({**u, **sets})

    async def apply_channels(u, items: List[ChannelIn], by: str):
        s = await cfg()
        old = {c["id"]: c for c in channels_of(u)}
        kept = {it.id for it in items if it.id}
        if by == "Creator" and any(k not in kept for k in old):
            raise HTTPException(400, "Saved channels can't be removed here. Contact our team to remove one.")
        out = []
        for it in items[:10]:
            if it.platform not in PLATFORMS or not it.handle.strip():
                raise HTTPException(400, "Each channel needs a platform and a handle")
            prev = old.get(it.id) if it.id else None
            ch = dict(prev) if prev else {"id": uid(), "platform": it.platform, "bookable": False, "handle_history": [], "followers": None}
            h = it.handle.strip().lstrip("@")[:80]
            if prev and prev["handle"] != h:
                ch["handle_history"] = (prev.get("handle_history") or []) + [{"handle": prev["handle"], "until": now_iso()}]
                await log(u["id"], f"channel:{ch['platform']}:handle", prev["handle"], h, by)
            ch.update({"platform": it.platform, "handle": h, "url": it.url.strip()[:300]})
            if it.followers is not None and it.followers != ch.get("followers") and it.followers != ch.get("followers_pending"):
                n = max(0, int(it.followers))
                last = ch.get("followers")
                if by != "Creator" or (last and n <= last * (1 + s["follower_jump_pct"] / 100)):
                    ch.update({"followers": n, "followers_updated_at": now_iso(), "followers_pending": None})
                    await log(u["id"], f"channel:{ch['platform']}:followers", last, n, by)
                else:
                    ch.update({"followers_pending": n, "followers_pending_at": now_iso()})
                    await log(u["id"], f"channel:{ch['platform']}:followers (pending review)", last, n, by)
            out.append(ch)
        await db.users.update_one({"id": u["id"]}, {"$set": {"channels": out}})
        u["channels"] = out
        await sync_influencer(u)
        return out

    @r.put("/creator/my-profile/channels")
    async def put_channels(items: List[ChannelIn], user: Dict = Depends(require_role("creator"))):
        u = await me(user)
        await apply_channels(u, items, "Creator")
        return await view(u)

    async def set_avail(u, data: AvailIn, by: str):
        if data.status not in AVAIL:
            raise HTTPException(400, "Pick a status")
        until = data.until if data.status != "available" and data.until else None
        if until and until <= _now().date().isoformat():
            raise HTTPException(400, "Pick a date after today")
        old = avail_of(u)
        a = {"status": data.status, "until": until, "changed_at": now_iso(), "changed_by": by, "reason": data.reason[:300], "reminded_at": None}
        await db.users.update_one({"id": u["id"]}, {"$set": {"availability": a}})
        await log(u["id"], "availability", old["status"], data.status, by + (f" — {data.reason}" if data.reason else ""))
        u["availability"] = a
        await sync_influencer(u)

    @r.put("/creator/my-profile/availability")
    async def put_avail(data: AvailIn, user: Dict = Depends(require_role("creator"))):
        u = await me(user)
        await set_avail(u, data, "Creator")
        return await view(u)

    @r.post("/creator/my-profile/confirm")
    async def confirm(user: Dict = Depends(require_role("creator"))):
        await db.users.update_one({"id": user["id"]}, {"$set": {"profile_confirmed_at": now_iso(), "profile_confirm_email_at": None}})
        await db.influencers.update_one({"creator_user_id": user["id"]}, {"$set": {"self_confirmed_at": now_iso(), "self_confirmed_by": "Self-confirmed"}})
        await log(user["id"], "profile_confirmed", None, "Self-confirmed", "Creator")
        return {"ok": True}

    # ---------- average views ----------
    @r.put("/creator/my-profile/avg-views")
    async def set_avg_views(data: AvgViewsIn, user: Dict = Depends(require_role("creator"))):
        inf = await db.influencers.find_one({"creator_user_id": user["id"]}, {"_id": 0, "id": 1, "avg_views": 1, "catalogue_status": 1})
        if not inf:
            raise HTTPException(400, "Your profile is not in the creator directory yet")
        n, last = data.avg_views, inf.get("avg_views")
        if n <= 0:
            raise HTTPException(400, "Enter your average views per reel")
        s = await cfg()
        if not _cat.live(inf) and (not last or n <= last * (1 + s["follower_jump_pct"] / 100)):
            await db.influencers.update_one({"id": inf["id"]}, {"$set": {"avg_views": n, "avg_views_updated_at": now_iso(), "avg_views_pending": None}})
            await log(user["id"], "avg_views", last, n, "Creator")
            return {"status": "live"}
        await db.influencers.update_one({"id": inf["id"]}, {"$set": {"avg_views_pending": n, "avg_views_pending_at": now_iso()}})
        await log(user["id"], "avg_views", last, f"{n} (pending review)", "Creator")
        return {"status": "pending"}

    @r.get("/admin/avg-views-reviews")
    async def avg_reviews(user: Dict = Depends(team)):
        docs = await db.influencers.find({"avg_views_pending": {"$gt": 0}}, {"_id": 0, "id": 1, "name": 1, "handle": 1, "creator_user_id": 1, **{k: 1 for k in _av.FIELDS}}).to_list(500)
        return sorted(docs, key=lambda x: x.get("avg_views_pending_at") or "")

    @r.post("/admin/avg-views-reviews/{iid}")
    async def avg_review(iid: str, data: ReviewIn, user: Dict = Depends(team)):
        inf = await db.influencers.find_one({"id": iid, "avg_views_pending": {"$gt": 0}}, {"_id": 0})
        if not inf:
            raise HTTPException(404, "Nothing to review")
        sets = {"avg_views_pending": None}
        if data.approve:
            sets.update({"avg_views": inf["avg_views_pending"], "avg_views_updated_at": now_iso(), "avg_views_confirmed_by": user.get("name")})
            await log(inf.get("creator_user_id") or iid, "avg_views", inf.get("avg_views"), inf["avg_views_pending"], f"Team ({user.get('name')})")
        await db.influencers.update_one({"id": iid}, {"$set": sets})
        return {"ok": True}

    # ---------- admin ----------
    @r.get("/admin/follower-reviews")
    async def reviews(user: Dict = Depends(team)):
        out = []
        async for u in db.users.find({"role": "creator", "channels.followers_pending": {"$gt": 0}}, {"_id": 0, "id": 1, "name": 1, "channels": 1}):
            for c in u["channels"]:
                if c.get("followers_pending"):
                    out.append({"creator_id": u["id"], "creator": u.get("name"), "channel_id": c["id"], "platform": c["platform"], "handle": c["handle"],
                                "current": c.get("followers"), "requested": c["followers_pending"], "requested_at": c.get("followers_pending_at")})
        return sorted(out, key=lambda x: x["requested_at"] or "")

    @r.post("/admin/follower-reviews/{cid}/{chid}")
    async def review(cid: str, chid: str, data: ReviewIn, user: Dict = Depends(team)):
        u = await db.users.find_one({"id": cid}, {"_id": 0, "password_hash": 0})
        chs = channels_of(u or {})
        c = next((x for x in chs if x["id"] == chid and x.get("followers_pending")), None)
        if not c:
            raise HTTPException(404, "Nothing to review")
        if data.approve:
            await log(cid, f"channel:{c['platform']}:followers", c.get("followers"), c["followers_pending"], f"Team ({user.get('name')})")
            c.update({"followers": c["followers_pending"], "followers_updated_at": now_iso(), "followers_confirmed_by": user.get("name")})
        c["followers_pending"] = None
        await db.users.update_one({"id": cid}, {"$set": {"channels": chs}})
        u["channels"] = chs
        await sync_influencer(u)
        return {"ok": True}

    @r.put("/admin/creators/{cid}/channels/{chid}")
    async def admin_channel(cid: str, chid: str, data: ChannelAdminIn, user: Dict = Depends(team)):
        u = await db.users.find_one({"id": cid}, {"_id": 0, "password_hash": 0})
        chs = channels_of(u or {})
        c = next((x for x in chs if x["id"] == chid), None)
        if not c:
            raise HTTPException(404, "Channel not found")
        if data.bookable and not (data.rate_inr or c.get("rate_inr")) and c["platform"] != "Instagram":
            raise HTTPException(400, "Set a rate before making this channel bookable")
        for k in ("bookable", "rate_inr"):
            v = getattr(data, k)
            if v is not None:
                await log(cid, f"channel:{c['platform']}:{k}", c.get(k), v, f"Team ({user.get('name')})")
                c[k] = v
        await db.users.update_one({"id": cid}, {"$set": {"channels": chs}})
        u["channels"] = chs
        await sync_influencer(u)
        return {"ok": True, "channels": chs}

    @r.get("/admin/creators/{cid}/profile")
    async def admin_profile(cid: str, user: Dict = Depends(require_role("admin"))):
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "password_hash": 0})
        if not u:
            raise HTTPException(404, "Creator not found")
        logs = await db.creator_profile_log.find({"creator_id": cid}, {"_id": 0}).sort("at", -1).to_list(300)
        return {**(await view(u)), "log": logs}

    @r.put("/admin/creators/{cid}/profile")
    async def admin_edit(cid: str, data: ProfileIn, user: Dict = Depends(team)):
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "password_hash": 0})
        if not u:
            raise HTTPException(404, "Creator not found")
        sets = {k: getattr(data, k) for k in FREE if getattr(data, k) is not None}
        if any(x not in CONTENT_TYPES for x in sets.get("content_types", [])):
            raise HTTPException(400, "Unknown content type")
        for k, v in sets.items():
            await log(cid, k, u.get(k), v, f"Team ({user.get('name')})")
        await db.users.update_one({"id": cid}, {"$set": sets})
        await sync_influencer({**u, **sets})
        return {"ok": True}

    @r.post("/admin/creators/{cid}/availability")
    async def admin_avail(cid: str, data: AvailIn, user: Dict = Depends(team)):
        if not data.reason.strip():
            raise HTTPException(400, "Say why you are changing it")
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "password_hash": 0})
        if not u:
            raise HTTPException(404, "Creator not found")
        await set_avail(u, data, f"Team ({user.get('name')})")
        await db.admin_audit_log.insert_one({"id": uid(), "action": "creator_availability_override", "by": user["id"], "by_name": user.get("name"),
                                             "creator_id": cid, "status": data.status, "reason": data.reason, "at": now_iso()})
        return {"ok": True}

    @r.get("/admin/creator-availability")
    async def avail_list(user: Dict = Depends(require_role("admin"))):
        rows = []
        async for u in db.users.find({"role": "creator"}, {"_id": 0, "id": 1, "name": 1, "availability": 1}):
            rows.append({"id": u["id"], "name": u.get("name"), **avail_of(u)})
        inf = {i["creator_user_id"]: i["id"] for i in await db.influencers.find({"creator_user_id": {"$in": [x["id"] for x in rows]}}, {"_id": 0, "id": 1, "creator_user_id": 1}).to_list(5000)}
        for x in rows:
            x["influencer_id"] = inf.get(x["id"])
        return {"rows": rows, "not_taking_work": sum(1 for x in rows if x["status"] == "not_taking_work"), "busy": sum(1 for x in rows if x["status"] == "busy")}

    @r.get("/admin/creator-profile-settings")
    async def get_cfg(user: Dict = Depends(require_role("admin"))):
        return await cfg()

    @r.put("/admin/creator-profile-settings")
    async def put_cfg(data: Dict, user: Dict = Depends(team)):
        clean = {k: int(data[k]) for k in DEFAULTS if k in data and float(data[k]) > 0}
        await db.settings.update_one({"id": "creator_profile"}, {"$set": clean}, upsert=True)
        return await cfg()

    async def sweep():
        s = await cfg()
        now = _now()
        today = now.date().isoformat()
        async for u in db.users.find({"role": "creator", "availability.status": {"$in": ["busy", "not_taking_work"]}}, {"_id": 0, "password_hash": 0}):
            a = u["availability"]
            if a.get("until") and a["until"] <= today:
                await set_avail(u, AvailIn(status="available"), "System (end date reached)")
                await notify(u["id"], "availability_restored", {})
            elif not a.get("until"):
                ref = _dt(a.get("reminded_at") or a.get("changed_at"))
                if ref and now - ref >= timedelta(days=s["busy_reminder_days"]):
                    await db.users.update_one({"id": u["id"]}, {"$set": {"availability.reminded_at": now_iso()}})
                    await notify(u["id"], "availability_reminder", {"status": "Busy" if a["status"] == "busy" else "Not taking work"})
        cutoff = (now - timedelta(days=s["confirm_every_days"] + s["confirm_email_after_days"])).isoformat()
        async for u in db.users.find({"role": "creator", "profile_confirm_email_at": None, "$or": [{"profile_confirmed_at": {"$lte": cutoff}},
                                      {"profile_confirmed_at": None, "created_at": {"$lte": cutoff}}]}, {"_id": 0, "id": 1}):
            await db.users.update_one({"id": u["id"]}, {"$set": {"profile_confirm_email_at": now_iso()}})
            await notify(u["id"], "profile_confirm_prompt", {})

    r.sweep = sweep
    return r
