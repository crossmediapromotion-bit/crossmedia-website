"""Draft review add-on: one price per campaign, set by campaign-size band. Off until the owner switches it on."""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

import wallet_spend as _ws
from notifications import notify

NO_DRAFT_TEXT = ("Without draft review, creators post directly. You will not see the content before it goes live "
                 "and it cannot be changed afterwards.")
SEED_BANDS = [{"min": 1, "max": 5, "credits": 5}, {"min": 6, "max": 15, "credits": 15}, {"min": 16, "max": None, "credits": 25}]


async def settings(db) -> Dict:
    d = await db.settings.find_one({"id": "draft_review"}, {"_id": 0}) or {}
    return {"enabled": bool(d.get("enabled", False)), "bands": d.get("bands") or SEED_BANDS}


def band_for(bands: List[Dict], n: int) -> Optional[Dict]:
    return next((b for b in bands if n >= b["min"] and (b["max"] is None or n <= b["max"])), None)


def band_label(b: Dict) -> str:
    return f"{b['min']}–{b['max']} creators" if b.get("max") else f"{b['min']}+ creators"


def bands_text(bands: List[Dict]) -> str:
    return " · ".join(f"{band_label(b)}: {b['credits']}" for b in bands)


async def quote(db, n: int) -> Optional[Dict]:
    s = await settings(db)
    b = band_for(s["bands"], n) if s["enabled"] and n > 0 else None
    return {"creators": n, "credits": int(b["credits"]), "band": band_label(b)} if b else None


async def claim_slot(db, cid: str, owner: str, channel_id) -> bool:
    """Atomic first-come claim of a (campaign, creator, channel) slot so accept and decline can't both win."""
    try:
        await db.promo_slot_locks.insert_one({"_id": f"{cid}|{owner}|{channel_id or ''}"})
        return True
    except DuplicateKeyError:
        return False


async def release_slot(db, cid: str, owner: str, channel_id):
    await db.promo_slot_locks.delete_one({"_id": f"{cid}|{owner}|{channel_id or ''}"})


def required(camp: Dict) -> bool:
    """Campaigns made before the add-on existed keep draft review at no charge."""
    return camp.get("draft_review", True)


async def creator_states(db, camp: Dict) -> Dict[str, str]:
    """influencer id -> posted | cancelled | open, for every creator booked on the campaign."""
    ids = {li["ref_id"] for li in camp.get("line_items", []) if li.get("platform")}
    posted = {d["influencer_id"] for d in await db.campaign_drafts.find({"campaign_id": camp["id"]}, {"_id": 0, "influencer_id": 1}).to_list(2000)}
    cards = {i["creator_user_id"]: i["id"] for i in await db.influencers.find({"id": {"$in": list(ids)}, "creator_user_id": {"$ne": None}}, {"_id": 0, "id": 1, "creator_user_id": 1}).to_list(2000)}
    by_inf: Dict[str, List[str]] = {}
    for a in await db.campaign_assignments.find({"campaign_id": camp["id"]}, {"_id": 0, "influencer_id": 1, "creator_user_id": 1, "status": 1}).to_list(2000):
        k = a.get("influencer_id") or cards.get(a.get("creator_user_id"))
        if k:
            by_inf.setdefault(k, []).append(a.get("status"))
    out = {}
    for i in ids:
        sts = by_inf.get(i) or []
        out[i] = "posted" if i in posted else ("cancelled" if sts and all(s in ("cancelled", "declined") for s in sts) else "open")
    return out


async def refund_if_all_out(db, cid: str, uid, now_iso):
    """One campaign-level purchase: refunded only when every creator on the campaign has dropped out."""
    camp = await db.campaigns.find_one({"id": cid}, {"_id": 0})
    p = (camp or {}).get("draft_review_purchase")
    if not p or p.get("refunded_at"):
        return
    st = await creator_states(db, camp)
    if not st or any(v != "cancelled" for v in st.values()):
        return
    res = await db.campaigns.update_one({"id": cid, "draft_review_purchase.refunded_at": None}, {"$set": {"draft_review_purchase.refunded_at": now_iso()}})
    if not res.modified_count:
        return
    amount = int(p["credits"])
    if p.get("split"):
        back = p["split"]
        await db.artist_wallets.update_one({"user_id": camp["artist_id"]}, {"$inc": {"purchased_credits": back["purchased"], "bonus_credits": back["referral"]}})
    else:
        back = await _ws.refund(db, camp["artist_id"], camp.get("paid_split") or {"referral": 0, "purchased": amount}, amount, camp.get("refund_split"))
        await db.campaigns.update_one({"id": cid}, {"$set": {"refund_split": _ws.add_split(camp.get("refund_split"), back)}})
    await _ws.log_tx(db, uid, now_iso, camp["artist_id"], "draft_review_refund", back, 1,
                     f"Draft review refunded — every creator dropped out · {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=cid)


class BandIn(BaseModel):
    min: int
    max: Optional[int] = None
    credits: int


class SettingsIn(BaseModel):
    enabled: bool
    bands: List[BandIn]


class BuyIn(BaseModel):
    expected_credits: int


def _check_bands(bands: List[BandIn]) -> List[Dict]:
    out, nxt = [], 1
    for i, b in enumerate(bands):
        last = i == len(bands) - 1
        if b.min != nxt:
            raise HTTPException(400, f"Band {i + 1} must start at {nxt} creators")
        if last != (b.max is None):
            raise HTTPException(400, "Only the last band is open-ended (no upper limit)")
        if b.max is not None and b.max < b.min:
            raise HTTPException(400, f"Band {i + 1} ends before it starts")
        if b.credits <= 0:
            raise HTTPException(400, f"Band {i + 1} needs a price above zero")
        out.append({"min": b.min, "max": b.max, "credits": b.credits})
        nxt = (b.max or 0) + 1
    if not out:
        raise HTTPException(400, "Add at least one band")
    return out


def build_draft_review_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")

    async def status_of(camp: Dict, user_id: str) -> Dict:
        st = await creator_states(db, camp)
        n = sum(1 for v in st.values() if v == "open")
        q = await quote(db, n) if not required(camp) else None
        short = None
        if q:
            blocked = await _ws.is_blocked(db, "influencer_marketing")
            short = (await _ws.preview(db, user_id, q["credits"] if blocked else 0, 0 if blocked else q["credits"]))["short"]
        p = camp.get("draft_review_purchase")
        return {"active": required(camp), "included_free": "draft_review" not in camp, "purchase": p and {k: p.get(k) for k in ("credits", "creators", "band", "stage", "bought_at", "refunded_at")},
                "no_draft_ack": camp.get("no_draft_ack"), "awaiting": n, "can_buy": bool(q), "quote": q, "short": short}

    @r.get("/admin/draft-review-settings")
    async def get_settings(user: Dict = Depends(require_role("admin"))):
        return await settings(db)

    @r.put("/admin/draft-review-settings")
    async def put_settings(data: SettingsIn, user: Dict = Depends(require_role("admin"))):
        bands = _check_bands(data.bands)
        before = await settings(db)
        await db.settings.update_one({"id": "draft_review"}, {"$set": {"id": "draft_review", "enabled": data.enabled, "bands": bands, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        for field, old, new in (("draft_review_enabled", "On" if before["enabled"] else "Off", "On" if data.enabled else "Off"),
                                ("draft_review_bands", bands_text(before["bands"]), bands_text(bands))):
            if old != new:
                await db.addon_pricing_history.insert_one({"id": uid(), "field": field, "old_value": old, "new_value": new, "changed_by_id": user["id"],
                                                           "changed_by_name": user.get("name", ""), "changed_by_email": user.get("email", ""), "changed_at": now_iso()})
        return await settings(db)

    @r.get("/artist/campaigns/{cid}/draft-review")
    async def artist_status(cid: str, user: Dict = Depends(require_role("artist"))):
        camp = await db.campaigns.find_one({"id": cid, "artist_id": user["id"]}, {"_id": 0})
        if not camp:
            raise HTTPException(404, "Campaign not found")
        return await status_of(camp, user["id"])

    @r.post("/artist/campaigns/{cid}/draft-review")
    async def artist_buy(cid: str, data: BuyIn, user: Dict = Depends(require_role("artist"))):
        camp = await db.campaigns.find_one({"id": cid, "artist_id": user["id"]}, {"_id": 0})
        if not camp:
            raise HTTPException(404, "Campaign not found")
        if required(camp):
            raise HTTPException(400, "Draft review is already on for this campaign.")
        s = await status_of(camp, user["id"])
        if not s["awaiting"]:
            raise HTTPException(400, "Every creator has already posted, so draft review can no longer be added.")
        q = s["quote"]
        if not q:
            raise HTTPException(400, "Draft review isn't available right now.")
        if q["credits"] != data.expected_credits:
            raise HTTPException(409, f"The price changed: draft review for {q['creators']} creators is now {q['credits']} credits. Check it and try again.")
        blocked = await _ws.is_blocked(db, "influencer_marketing")
        split = await _ws.charge(db, user["id"], q["credits"] if blocked else 0, 0 if blocked else q["credits"])
        purchase = {**q, "stage": "after_submit", "bought_at": now_iso(), "split": split, "refunded_at": None}
        res = await db.campaigns.update_one({"id": cid, "draft_review": False}, {"$set": {"draft_review": True, "draft_review_purchase": purchase}})
        if not res.modified_count:
            await db.artist_wallets.update_one({"user_id": user["id"]}, {"$inc": {"purchased_credits": split["purchased"], "bonus_credits": split["referral"]}})
            await _ws.log_tx(db, uid, now_iso, user["id"], "draft_review_addon", split, 0, "Draft review not added (already on) — nothing charged", campaign_id=cid)
            raise HTTPException(409, "Draft review is already on for this campaign.")
        await _ws.log_tx(db, uid, now_iso, user["id"], "draft_review_addon", split, -1, f"Draft review — {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=cid)
        await db.campaign_assignments.update_many({"campaign_id": cid, "status": {"$ne": "cancelled"}, "draft_submitted_at": None},
                                                  {"$set": {"draft_clock_from": now_iso(), "deadline_reminders": [], "draft_missed_at": None}})
        song = (camp.get("brief") or {}).get("song_name", "")
        st = await creator_states(db, camp)
        for inf in await db.influencers.find({"id": {"$in": [k for k, v in st.items() if v == "open"]}}, {"_id": 0, "name": 1, "creator_user_id": 1, "assigned_to_id": 1}).to_list(2000):
            if inf.get("creator_user_id"):
                await notify(inf["creator_user_id"], "draft_review_added_creator", {"campaign": song})
            else:
                await notify(inf.get("assigned_to_id") or "admins", "team_managed_promo_reminder", {"creator": inf.get("name") or "A creator", "campaign": song,
                             "what": "The artist added draft review. A draft is now required before posting — upload it in Campaign Drafts."})
        return {"ok": True, **q}

    return r
