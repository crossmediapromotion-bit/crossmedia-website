"""Creator signup review: Instagram handle clean-up, currency by country, fixed admin FX (shared with creator bonuses)."""
import math
import re
from typing import Dict, Optional

from fastapi import HTTPException

from creator_wallet_core import CUR_BY_COUNTRY, SYMBOL, DEFAULTS as CW_DEFAULTS

_IG_OK = re.compile(r"^(?!.*\.\.)(?!\.)[A-Za-z0-9._]{1,30}(?<!\.)$")
_RESERVED = {"p", "reel", "reels", "explore", "stories", "accounts", "tv"}


def ig_strip(raw: Optional[str]) -> str:
    s = (raw or "").strip()
    m = re.search(r"instagram\.com/+([^/?#\s]+)", s, re.I)
    if m:
        s = m.group(1)
    s = s.split("?")[0].split("#")[0].strip().strip("/").lstrip("@").strip()
    return s


def ig_handle(raw: Optional[str]) -> str:
    h = ig_strip(raw)
    if not _IG_OK.match(h) or h.lower() in _RESERVED:
        raise HTTPException(400, "Enter your Instagram username, like hitesh_jain98 or a link to your profile")
    return h


def is_broken(v: Optional[str]) -> bool:
    return bool(v) and v != ig_strip(v)


def currency_for(country: Optional[str]) -> str:
    return CUR_BY_COUNTRY.get((country or "").upper(), "INR")


async def fx_table(db) -> Dict:
    d = await db.settings.find_one({"id": "creator_bonus"}, {"_id": 0, "rates": 1, "rates_updated_at": 1}) or {}
    rates = {**CW_DEFAULTS["rates"], **(d.get("rates") or {})}
    out = {c: round(1 / float(r), 4) for c, r in rates.items() if r}
    out["INR"] = 1.0
    return {"inr_per_unit": out, "updated_at": d.get("rates_updated_at")}


def money(amount: float, cur: str) -> str:
    return f"{SYMBOL.get(cur, cur + ' ')}{amount:,.0f}"


def credits_for_inr(inr: float, creator_value_inr: float) -> int:
    return int(math.ceil(inr / creator_value_inr - 1e-9))


async def start_signup_review(db, uid, now_iso, user: Dict):
    """New self-signed creator: pending approval plus one rate request (kind=signup) for the existing negotiation flow."""
    cur = (user.get("rate_currency") or "INR").upper()
    local = float(user.get("rate_amount") or 0)
    fx = (await fx_table(db))["inr_per_unit"].get(cur, 1.0)
    await db.users.update_one({"id": user["id"]}, {"$set": {"approval": "pending"}})
    if await db.rate_change_requests.find_one({"creator_id": user["id"], "kind": "signup"}, {"_id": 1}):
        return
    await db.rate_change_requests.insert_one({
        "id": uid(), "kind": "signup", "creator_id": user["id"], "creator_name": user.get("name"), "current_inr": None,
        "currency": cur, "requested_local": local, "fx_inr_per_unit": fx, "requested_inr": round(local * fx, 2),
        "reason": "Asking rate at signup", "status": "under_review", "created_at": now_iso()})


async def clean_instagram(db) -> Dict:
    """Normalise handles stored as URLs or with @; returns how many were broken before the fix."""
    done = await db.settings.find_one({"id": "ig_cleanup"}, {"_id": 0})
    if done:
        return done
    counts = {"users": 0, "influencers": 0}
    async for u in db.users.find({"instagram": {"$regex": r"[@/]|instagram\.com", "$options": "i"}}, {"_id": 0, "id": 1, "instagram": 1}):
        if is_broken(u["instagram"]):
            counts["users"] += 1
            await db.users.update_one({"id": u["id"]}, {"$set": {"instagram": ig_strip(u["instagram"])}})
    q = {"$or": [{f: {"$regex": r"[@/]|instagram\.com", "$options": "i"}} for f in ("instagram", "handle")]}
    async for d in db.influencers.find(q, {"_id": 0, "id": 1, "instagram": 1, "handle": 1, "platform": 1}):
        sets = {}
        for f in ("instagram", "handle"):
            if f == "handle" and (d.get("platform") or "Instagram") != "Instagram":
                continue
            if is_broken(d.get(f)):
                sets[f] = ig_strip(d[f])
        if sets:
            counts["influencers"] += 1
            h = sets.get("instagram") or sets.get("handle")
            sets["profile_url"] = f"https://instagram.com/{h}"
            await db.influencers.update_one({"id": d["id"]}, {"$set": sets})
    rec = {"id": "ig_cleanup", **counts}
    await db.settings.insert_one(dict(rec))
    rec.pop("_id", None)
    return rec
