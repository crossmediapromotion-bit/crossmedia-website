"""Promo lifecycle (draft review timer → live URL → team verification), creator withdrawal gate, 50% advances, rate change requests."""
import asyncio
import hmac
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from admin_team_routes import require_admin_role
import creator_onboarding as _onb
from notifications import notify
import draft_review as _drv
import catalogue as _cat

log = logging.getLogger(__name__)
DEFAULTS = {"review_hours": 24, "reminder_hours": [12, 2], "live_url_hours": 24, "verify_working_days": 2, "no_post_days": 3,
            "claim_hours": 24, "withdraw_promos": 5, "withdraw_inactive_days": 90, "advance_threshold_inr": 10000,
            "advance_pct": 50, "advance_final_days": 15, "rate_cooldown_days": 30, "cancel_after_days": 4, "draft_reminder_hour_ist": 12,
            "draft_deadline_hours": 72, "draft_deadline_reminders": [24, 6], "redraft_hours": 15, "redraft_reminders": [6, 2],
            "live_url_reminders": [12]}
REJECT_REASONS = ["Post does not match the approved draft", "Link does not work", "Wrong account",
                  "Already submitted for another campaign", "Other"]
INT_KEYS = {"withdraw_promos", "withdraw_inactive_days", "rate_cooldown_days", "advance_final_days", "no_post_days", "verify_working_days", "cancel_after_days", "draft_reminder_hour_ist"}
IST = timezone(timedelta(hours=5, minutes=30))
EXTRA_SWEEPS: list = []
CANCEL_REASON = "Not delivered within the agreed time"
DECLINE_REASONS = {"not_available": "Not available right now", "not_my_content": "Does not suit my content", "rate_too_low": "Rate too low",
                   "not_this_song": "I do not want to promote this song"}
PLATFORM_HOSTS = {"instagram": ("instagram.com",), "youtube": ("youtube.com", "youtu.be"), "facebook": ("facebook.com", "fb.watch"),
                  "snapchat": ("snapchat.com",)}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def norm_url(u: str) -> str:
    p = urlparse(u.strip())
    host = (p.netloc or "").lower().removeprefix("www.").removeprefix("m.")
    vid = parse_qs(p.query).get("v", [""])[0] if host.endswith("youtube.com") else ""
    return f"{host}{p.path.rstrip('/')}".lower() + (f"?v={vid}" if vid else "")


def working_days_between(a: datetime, b: datetime) -> int:
    n, d = 0, a.date()
    while d < b.date():
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def stage_of(d: Dict) -> str:
    live = d.get("live") or {}
    if live.get("status") == "verified":
        return "verified"
    if live.get("status") == "pending":
        return "posted"
    if d.get("status") == "approved":
        return "draft_approved"
    return "draft_submitted"


NEXT_STEP = {"draft_submitted": "Waiting for the artist to review your draft.",
             "draft_approved": "Post it, then paste the live post link here within 24 hours.",
             "posted": "Our team is checking your live post.",
             "verified": "Done. This promo counts as completed."}


class LiveIn(BaseModel):
    url: str
    posted_at: str


class IdsIn(BaseModel):
    ids: List[str]


class RejectIn(BaseModel):
    reason: str
    note: str = ""


class ReasonIn(BaseModel):
    reason: str = ""


class AdvanceIn(BaseModel):
    campaign_id: str


class AdvanceDecideIn(BaseModel):
    reference: str = ""
    reason: str = ""


class ToggleIn(BaseModel):
    on: bool


class RateReqIn(BaseModel):
    proposed_inr: Optional[float] = None
    proposed_local: Optional[float] = None
    reason: str


class CounterIn(BaseModel):
    counter_inr: Optional[float] = None
    counter_local: Optional[float] = None
    message: str = ""


class CounterReplyIn(BaseModel):
    accept: bool


class ReplaceIn(BaseModel):
    influencer_id: str
    channel_id: Optional[str] = None
    expected_total: Optional[int] = None


class ClaimDecideIn(BaseModel):
    upheld: bool
    note: str = ""


def build_promo_router(db, require_role, uid, now_iso, cw):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")

    async def rules() -> Dict:
        d = await db.settings.find_one({"id": "promo_rules"}, {"_id": 0}) or {}
        return {k: d.get(k, v) for k, v in DEFAULTS.items()}

    async def audit(action: str, by: Dict, **kw):
        await db.admin_audit_log.insert_one({"id": uid(), "action": action, "by": by.get("id", "system"),
                                             "by_name": by.get("name") or by.get("email") or "System", **kw, "at": now_iso()})

    async def agreed_fee(campaign_id: str, influencer_id: str, channel_id: Optional[str] = None) -> Optional[float]:
        c = await db.campaigns.find_one({"id": campaign_id}, {"_id": 0, "line_items": 1})
        items = [x for x in (c or {}).get("line_items", []) if x.get("ref_id") == influencer_id]
        li = next((x for x in items if x.get("channel_id") == channel_id), None) or (items[0] if items and channel_id is None else None)
        return float(li["cost_inr"]) if li and li.get("cost_inr") else None

    # ---------- hooks called from server.py ----------
    async def on_draft_submitted(did: str):
        s = await rules()
        d = await db.campaign_drafts.find_one({"id": did}, {"_id": 0})
        due = (_now() + timedelta(hours=s["review_hours"])).isoformat()
        sets = {"review_started_at": now_iso(), "review_due_at": due, "reminders_sent": []}
        if d.get("agreed_fee_inr") is None:
            sets["agreed_fee_inr"] = await agreed_fee(d["campaign_id"], d["influencer_id"], d.get("channel_id"))
        await db.campaign_drafts.update_one({"id": did}, {"$set": sets})

    async def can_request_edit(d: Dict, kind: str):
        if d.get("status") != "approved":
            return
        if not d.get("auto_approved") or (d.get("live") or {}).get("url"):
            raise HTTPException(400, "This draft is already approved.")
        if kind != "different_take":
            raise HTTPException(400, "The free re-draft window has passed. A different take is a paid re-draft.")

    def decorate(d: Dict, role: str) -> Dict:
        d["stage"] = stage_of(d)
        live = d.get("live") or {}
        if role == "artist":
            for k in ("creator_user_id", "source", "uploaded_by_id", "uploaded_by_name", "on_behalf"):
                d.pop(k, None)
            for v in d.get("versions") or []:
                for k in ("uploaded_by_id", "uploaded_by_name", "on_behalf"):
                    v.pop(k, None)
            d["live"] = {"url": live.get("url"), "posted_at": live.get("posted_at")} if live.get("status") == "verified" else (
                {"posted_at": live.get("posted_at")} if live else None)
            for k in ("agreed_fee_inr", "advance", "final_available_at", "final_status"):
                d.pop(k, None)
            d["claim_open_until"] = live.get("claim_until")
            d["redraft_overdue"] = bool(d.get("redraft_missed_at")) and d.get("status") == "edit_requested"
        elif role == "creator":
            d["next_step"] = NEXT_STEP[d["stage"]]
            if live.get("status") == "rejected":
                d["next_step"] = f"Your live link was not accepted: {live.get('reject_reason')}. Fix it and submit again."
        return d

    # ---------- withdrawal gate ----------
    async def withdraw_gate(creator_id: str) -> Dict:
        s = await rules()
        u = await db.users.find_one({"id": creator_id}, {"_id": 0, "promo_counter_reset_at": 1, "created_at": 1})
        since = (u or {}).get("promo_counter_reset_at") or ""
        count = await db.campaign_drafts.count_documents({"creator_user_id": creator_id, "live.status": "verified", "live.verified_at": {"$gt": since}})
        last = await db.campaign_drafts.find({"creator_user_id": creator_id, "live.status": "verified"}, {"_id": 0, "live.verified_at": 1}).sort("live.verified_at", -1).to_list(1)
        ref = _dt(last[0]["live"]["verified_at"]) if last else _dt(since or (u or {}).get("created_at"))
        idle = bool(ref) and (_now() - ref).days >= s["withdraw_inactive_days"]
        return {"count": count, "needed": s["withdraw_promos"], "unlocked": count >= s["withdraw_promos"] or idle, "idle_unlock": idle and count < s["withdraw_promos"]}

    async def on_withdrawal(creator_id: str):
        await db.users.update_one({"id": creator_id}, {"$set": {"promo_counter_reset_at": now_iso()}})

    # ---------- earnings on verification ----------
    async def pay_amount(creator_id: str, amount: float, d: Dict, note: str):
        label = d.get("campaign_name") or "campaign"
        await cw.credit_earning(creator_id, amount, d["campaign_id"], label, note, "auto", {"name": "System"})
        u = await db.users.find_one({"id": creator_id}, {"_id": 0, "advance_outstanding_inr": 1})
        owed = float((u or {}).get("advance_outstanding_inr") or 0)
        if owed > 0:
            take = min(owed, amount)
            await cw.adjust(creator_id, "earnings", -take, f"Advance recovered — {label}", campaign_id=d["campaign_id"], campaign_label=label,
                            note="Outstanding advance taken from these earnings", source="auto", by_name="System", reason_key="advance_recovery")
            await db.users.update_one({"id": creator_id}, {"$inc": {"advance_outstanding_inr": -take}})
            await db.creator_advances.update_many({"creator_id": creator_id, "status": "outstanding"}, {"$inc": {"recovered_inr": take}})
            if owed - take <= 0.01:
                await db.creator_advances.update_many({"creator_id": creator_id, "status": "outstanding"}, {"$set": {"status": "recovered", "recovered_at": now_iso()}})

    async def on_verified(d: Dict):
        cid = d.get("creator_user_id")
        fee = d.get("agreed_fee_inr")
        if not cid or not fee or d.get("final_status") in ("paid", "scheduled", "withheld"):
            return
        adv = await db.creator_advances.find_one({"creator_id": cid, "campaign_id": d["campaign_id"], "status": "paid"}, {"_id": 0})
        if adv:
            final = round(float(fee) - float(adv["amount_inr"]), 2)
            due = _dt(d["final_available_at"])
            await db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"final_inr": final, "final_status": "scheduled", "advance_id": adv["id"]}})
            await db.creator_advances.update_one({"id": adv["id"]}, {"$set": {"final_inr": final, "final_available_at": d["final_available_at"], "draft_id": d["id"]}})
            if due <= _now():
                await release_final(d["id"])
        else:
            await pay_amount(cid, float(fee), d, "Added when our team verified your live post")
            await db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"final_status": "paid"}})

    async def release_final(did: str):
        d = await db.campaign_drafts.find_one_and_update({"id": did, "final_status": "scheduled", "final_hold": {"$ne": True}, "redo_pending": {"$ne": True}}, {"$set": {"final_status": "paid"}})
        if d:
            await pay_amount(d["creator_user_id"], float(d["final_inr"]), d, "Final payment after the 15-day live period")
            await db.creator_advances.update_one({"id": d.get("advance_id")}, {"$set": {"status": "settled", "final_paid_at": now_iso()}})

    # ---------- creator: live URL ----------
    async def check_link(url: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as c:
                res = await c.get(url)
            return res.status_code < 400
        except Exception:
            return False

    async def _save_live(d: Dict, data: LiveIn, extra: Dict):
        s = await rules()
        did = d["id"]
        if d.get("status") != "approved":
            raise HTTPException(400, "Wait until your draft is approved before posting.")
        if (d.get("live") or {}).get("status") in ("pending", "verified"):
            raise HTTPException(400, "You have already submitted the live link for this promo.")
        url = data.url.strip()
        if not re.match(r"^https://", url):
            raise HTTPException(400, "Paste the full link, starting with https://")
        posted = _dt(data.posted_at)
        if not posted or posted > _now() + timedelta(minutes=5):
            raise HTTPException(400, "Enter when you posted it.")
        if _now() - posted > timedelta(hours=s["live_url_hours"]):
            raise HTTPException(400, f"The live link must be submitted within {s['live_url_hours']} hours of posting. Please contact our team.")
        host = (urlparse(url).netloc or "").lower()
        plat = next((k for k in PLATFORM_HOSTS if k in (d.get("content_type") or "Instagram").lower()), None)
        if plat and not any(host.endswith(h) for h in PLATFORM_HOSTS[plat]):
            raise HTTPException(400, f"This link is not on {plat.title()}, which is where this promo should be posted.")
        n = norm_url(url)
        if await db.campaign_drafts.find_one({"$or": [{"live.url_norm": n}, {"previous_live.url_norm": n}], "id": {"$ne": did}}, {"_id": 1}) or n == norm_url((d.get("previous_live") or {}).get("url") or ""):
            raise HTTPException(400, "This exact link has already been submitted for another promo.")
        if not await check_link(url):
            raise HTTPException(400, "We couldn't open this link. Check it is public and try again.")
        final_at = d.get("final_available_at") or (posted + timedelta(days=s["advance_final_days"])).isoformat()
        await db.campaign_drafts.update_one({"id": did}, {"$set": {
            "live": {"url": url, "url_norm": n, "posted_at": posted.isoformat(), "submitted_at": now_iso(), "status": "pending",
                     "claim_until": (posted + timedelta(hours=s["claim_hours"])).isoformat(), **extra},
            "final_available_at": final_at, "no_post_flagged_at": None}})

    @r.post("/creator/promos/{did}/live")
    async def submit_live(did: str, data: LiveIn, user: Dict = Depends(require_role("creator"))):
        d = await db.campaign_drafts.find_one({"id": did, "creator_user_id": user["id"]}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Promo not found")
        await _save_live(d, data, {"submitted_by": "creator"})
        return {"ok": True, "stage": "posted"}

    @r.post("/admin/promos/{did}/live")
    async def admin_submit_live(did: str, data: LiveIn, user: Dict = Depends(team)):
        d = await db.campaign_drafts.find_one({"id": did}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Promo not found")
        who = user.get("name") or user.get("email") or "Team"
        await _save_live(d, data, {"submitted_by": "team", "on_behalf": True, "submitted_by_id": user["id"], "submitted_by_name": who})
        inf = await db.influencers.find_one({"id": d["influencer_id"]}, {"_id": 0, "name": 1})
        await db.people_log.insert_one({"id": uid(), "keys": [x for x in (d["influencer_id"], d.get("creator_user_id")) if x], "field": "live_link_on_behalf", "old": None,
                                        "new": f"Live link entered by team for {(inf or {}).get('name')} · {d.get('campaign_name', '')}: {data.url.strip()}", "by": who, "at": now_iso()})
        return {"ok": True, "stage": "posted"}

    async def post_direct(camp: Dict, inf: Dict, channel_id: Optional[str], data: LiveIn, extra: Dict, creator_user_id: Optional[str]):
        """No-draft campaign: the creator posts straight away; the live link starts the promo record."""
        if _drv.required(camp):
            raise HTTPException(400, "This campaign needs a draft first. Upload it in My Drafts.")
        lis = [x for x in camp.get("line_items", []) if x.get("ref_id") == inf["id"]]
        li = next((x for x in lis if x.get("channel_id") == channel_id), None) or (lis[0] if channel_id is None and len(lis) == 1 else None)
        if not li:
            raise HTTPException(400, "Not booked on that channel for this campaign.")
        ch = li.get("channel_id")
        aq = {"campaign_id": camp["id"], "channel_id": ch, **({"creator_user_id": creator_user_id} if creator_user_id else {"influencer_id": inf["id"]})}
        a = await db.campaign_assignments.find_one(aq, {"_id": 0})
        if not a:
            raise HTTPException(400, "Accept the brief first.")
        if await db.campaign_drafts.find_one({"campaign_id": camp["id"], "influencer_id": inf["id"], "channel_id": ch}, {"_id": 1}):
            raise HTTPException(400, "You have already submitted the live link for this promo.")
        res = await db.campaign_assignments.update_one({"id": a["id"], "status": {"$ne": "cancelled"}, "draft_submitted_at": None}, {"$set": {"draft_submitted_at": now_iso()}})
        if not res.modified_count:
            raise HTTPException(409, "This promo was cancelled." if a.get("status") == "cancelled" else "You have already submitted the live link for this promo.")
        now = now_iso()
        doc = {"id": uid(), "campaign_id": camp["id"], "artist_id": camp["artist_id"], "influencer_id": inf["id"], "channel_id": ch, "channel_platform": li.get("platform"),
               "campaign_name": (camp.get("brief") or {}).get("song_name", ""), "content_type": li.get("platform") or "Instagram", "current_version": 0,
               "status": "approved", "no_draft": True, "source": "creator" if creator_user_id else "team", "versions": [], "feedback_thread": [],
               "submitted_at": now, "updated_at": now, "approved_at": now, "agreed_fee_inr": float(li["cost_inr"]) if li.get("cost_inr") else None}
        if inf.get("creator_user_id"):
            doc["creator_user_id"] = inf["creator_user_id"]
        await db.campaign_drafts.insert_one(dict(doc))
        try:
            await _save_live(doc, data, extra)
        except Exception:
            await db.campaign_drafts.delete_one({"id": doc["id"]})
            await db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"draft_submitted_at": None}})
            raise
        return doc

    class DirectIn(LiveIn):
        channel_id: Optional[str] = None
        influencer_id: Optional[str] = None

    @r.post("/creator/campaigns/{cid}/post-direct")
    async def creator_post_direct(cid: str, data: DirectIn, user: Dict = Depends(require_role("creator"))):
        inf = await db.influencers.find_one({"creator_user_id": user["id"]}, {"_id": 0})
        camp = await db.campaigns.find_one({"id": cid, "line_items.ref_id": (inf or {}).get("id") or "__none__"}, {"_id": 0})
        if not camp:
            raise HTTPException(404, "Campaign not found")
        await post_direct(camp, inf, data.channel_id, data, {"submitted_by": "creator"}, user["id"])
        return {"ok": True, "stage": "posted"}

    @r.post("/admin/campaigns/{cid}/post-direct")
    async def admin_post_direct(cid: str, data: DirectIn, user: Dict = Depends(team)):
        camp = await db.campaigns.find_one({"id": cid}, {"_id": 0})
        inf = await db.influencers.find_one({"id": data.influencer_id or "__none__"}, {"_id": 0})
        if not camp or not inf:
            raise HTTPException(404, "Campaign or creator not found")
        if inf.get("creator_user_id"):
            raise HTTPException(400, "This creator has a login — they submit the live link themselves.")
        who = user.get("name") or user.get("email") or "Team"
        await post_direct(camp, inf, data.channel_id, data, {"submitted_by": "team", "on_behalf": True, "submitted_by_id": user["id"], "submitted_by_name": who}, None)
        await db.people_log.insert_one({"id": uid(), "keys": [inf["id"]], "field": "live_link_on_behalf", "old": None,
                                        "new": f"Live link entered by team for {inf.get('name')} · {(camp.get('brief') or {}).get('song_name', '')} (no draft): {data.url.strip()}", "by": who, "at": now_iso()})
        return {"ok": True, "stage": "posted"}

    class DeclineIn(BaseModel):
        reason: str
        campaign_id: Optional[str] = None
        influencer_id: Optional[str] = None

    async def decline_promo(camp: Dict, inf: Dict, creator_user_id: Optional[str], reason: str, by: Dict):
        """Before accepting only. Not a black mark: nothing is added to missed deliveries or reliability."""
        import wallet_spend as _ws
        if reason not in DECLINE_REASONS:
            raise HTTPException(400, "Pick a reason")
        lis = [li for li in camp.get("line_items", []) if li.get("ref_id") == inf["id"] and li.get("platform")]
        if not lis:
            raise HTTPException(404, "Campaign not found")
        owner = {"creator_user_id": creator_user_id} if creator_user_id else {"influencer_id": inf["id"]}
        mine = await db.campaign_assignments.find({"campaign_id": camp["id"], **owner}, {"_id": 0}).to_list(50)
        if any(a.get("status") == "declined" for a in mine):
            raise HTTPException(400, "Already declined.")
        if any(a.get("status") != "cancelled" for a in mine):
            raise HTTPException(400, "The brief is already accepted. To back out, contact our team.")
        if mine:
            raise HTTPException(409, "This promo was cancelled.")
        owner_key = creator_user_id or inf["id"]
        got = []
        for li in lis:
            if not await _drv.claim_slot(db, camp["id"], owner_key, li.get("channel_id")):
                for ch in got:
                    await _drv.release_slot(db, camp["id"], owner_key, ch)
                raise HTTPException(409, "This brief was just accepted or declined. Refresh the page.")
            got.append(li.get("channel_id"))
        now, who = now_iso(), by.get("name") or by.get("email") or "Creator"
        for li in lis:
            await db.campaign_assignments.insert_one({"id": uid(), "campaign_id": camp["id"], "creator_user_id": creator_user_id, "influencer_id": inf["id"], "managed": not creator_user_id,
                "channel_id": li.get("channel_id"), "platform": li.get("platform"), "artist_id": camp.get("artist_id"), "accepted_at": None, "status": "declined",
                "decline_reason": reason, "declined_at": now, "declined_by": by.get("id"), "declined_by_name": who, "draft_submitted_at": None, "replaced_by": None,
                "refund_credits": int(li.get("credits") or 0)})
        amount = sum(int(li.get("credits") or 0) for li in lis)
        back = {"referral": 0, "purchased": 0}
        if amount:
            split = camp.get("paid_split") or {"referral": 0, "purchased": int(camp.get("total_credits") or 0)}
            if not split.get("referral") or await _ws.is_blocked(db, "influencer_marketing"):
                back = {"referral": 0, "purchased": amount}
                await db.artist_wallets.update_one({"user_id": camp["artist_id"]}, {"$inc": {"purchased_credits": amount}})
            else:
                back = await _ws.refund(db, camp["artist_id"], split, amount, camp.get("refund_split"))
            await db.campaigns.update_one({"id": camp["id"]}, {"$set": {"refund_split": _ws.add_split(camp.get("refund_split"), back)}})
            await _ws.log_tx(db, uid, now_iso, camp["artist_id"], "creator_unavailable_refund", back, 1, f"Creator unavailable — {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=camp["id"])
        await db.campaigns.update_one({"id": camp["id"]}, {"$set": {"deliveries.$[d].status": "Creator unavailable"}, "$inc": {"total_credits": -amount}},
                                      array_filters=[{"d.ref_id": inf["id"], "d.type": "influencer"}])
        if reason == "rate_too_low":
            c = await db.influencers.find_one_and_update({"id": inf["id"]}, {"$inc": {"rate_decline_count": 1}, "$set": {"rate_decline_last_at": now}},
                                                       return_document=True, projection={"_id": 0, "rate_decline_count": 1, "rate_review": 1})
            if c and c.get("rate_decline_count", 0) >= 2 and not c.get("rate_review"):
                await db.influencers.update_one({"id": inf["id"]}, {"$set": {"rate_review": {"flagged_at": now, "campaign_id": camp["id"]}}})
        await db.people_log.insert_one({"id": uid(), "keys": [x for x in (inf["id"], creator_user_id) if x], "field": "promo_declined", "old": None,
                                        "new": f"Declined {(camp.get('brief') or {}).get('song_name', '')}: {DECLINE_REASONS[reason]}" + (" — rate flagged for review" if reason == "rate_too_low" else ""), "by": who, "at": now})
        await audit("promo_declined", by, campaign_id=camp["id"], influencer_id=inf["id"], reason=reason, refund=back)
        await notify(camp["artist_id"], "creator_unavailable_artist", {"creator": inf.get("name") or "A creator", "campaign": (camp.get("brief") or {}).get("song_name", ""),
                     "credits": amount, "cid": camp["id"], "_ref": {"campaign_id": camp["id"]}})
        await _drv.refund_if_all_out(db, camp["id"], uid, now_iso)
        return amount

    @r.post("/creator/campaigns/{cid}/decline")
    async def creator_decline(cid: str, data: DeclineIn, user: Dict = Depends(require_role("creator"))):
        inf = await db.influencers.find_one({"creator_user_id": user["id"]}, {"_id": 0})
        camp = await db.campaigns.find_one({"id": cid, "line_items.ref_id": (inf or {}).get("id") or "__none__"}, {"_id": 0})
        if not camp:
            raise HTTPException(404, "Campaign not found")
        await decline_promo(camp, inf, user["id"], data.reason, user)
        return {"ok": True}

    @r.post("/admin/promos/decline-for-creator")
    async def admin_decline(data: DeclineIn, user: Dict = Depends(team)):
        camp = await db.campaigns.find_one({"id": data.campaign_id or "__none__"}, {"_id": 0})
        inf = await db.influencers.find_one({"id": data.influencer_id or "__none__"}, {"_id": 0})
        if not camp or not inf:
            raise HTTPException(404, "Campaign or creator not found")
        if inf.get("creator_user_id"):
            raise HTTPException(400, "This creator has a login — they decline the brief themselves.")
        credits = await decline_promo(camp, inf, None, data.reason, user)
        return {"ok": True, "credits": credits}

    @r.post("/admin/people/creators/card/{card_id}/rate-review/checked")
    async def rate_checked(card_id: str, user: Dict = Depends(team)):
        """The only way to clear the flag without editing the rate: confirm it is correct, dated today."""
        now = now_iso()
        who = user.get("name") or user.get("email") or "Team"
        res = await db.influencers.update_one({"id": card_id, "rate_review": {"$ne": None}}, {"$set": {"rate_review": None, "rate_decline_count": 0,
                                              "rate_confirmed_at": now, "rate_confirmed_by": user["id"], "rate_confirmed_by_name": who, "rate_checked_at": now}})
        if not res.modified_count:
            raise HTTPException(404, "No rate review open for this creator")
        await db.people_log.insert_one({"id": uid(), "keys": [card_id], "field": "rate_review", "old": "flagged", "new": "Checked — rate is correct", "by": who, "at": now})
        return {"ok": True}

    @r.post("/admin/promos/accept-for-creator")
    async def accept_for_creator(data: Dict, user: Dict = Depends(team)):
        camp = await db.campaigns.find_one({"id": data.get("campaign_id")}, {"_id": 0})
        inf = await db.influencers.find_one({"id": data.get("influencer_id")}, {"_id": 0})
        if not camp or not inf:
            raise HTTPException(404, "Campaign or creator not found")
        if inf.get("creator_user_id"):
            raise HTTPException(400, "This creator has a login — they accept the brief themselves.")
        lines = [li for li in camp.get("line_items", []) if li.get("ref_id") == inf["id"]]
        if not lines:
            raise HTTPException(400, "This creator is not booked on this campaign.")
        who, made = user.get("name") or user.get("email") or "Team", 0
        if await db.campaign_assignments.find_one({"campaign_id": camp["id"], "influencer_id": inf["id"], "status": "declined"}, {"_id": 1}):
            raise HTTPException(409, "This creator declined the brief.")
        for li in lines:
            if await db.campaign_assignments.find_one({"campaign_id": camp["id"], "influencer_id": inf["id"], "channel_id": li.get("channel_id")}, {"_id": 1}):
                continue
            if not await _drv.claim_slot(db, camp["id"], inf["id"], li.get("channel_id")):
                raise HTTPException(409, "This brief was just accepted or declined. Refresh the page.")
            await db.campaign_assignments.insert_one({"id": uid(), "campaign_id": camp["id"], "creator_user_id": None, "influencer_id": inf["id"], "managed": True,
                "channel_id": li.get("channel_id"), "platform": li.get("platform"), "artist_id": camp.get("artist_id"), "accepted_at": now_iso(),
                "accepted_by_id": user["id"], "accepted_by_name": who, "status": "accepted", "draft_submitted_at": None, "cancel_notified_at": None, "replaced_by": None})
            made += 1
        if made:
            await db.people_log.insert_one({"id": uid(), "keys": [inf["id"]], "field": "brief_accepted_on_behalf", "old": None,
                                            "new": f"Brief accepted by team for {inf.get('name')} · {(camp.get('brief') or {}).get('song_name', '')}", "by": who, "at": now_iso()})
        return {"ok": True, "created": made}

    # ---------- artist: brief-violation claim ----------
    @r.post("/artist/campaign-drafts/{did}/claim")
    async def raise_claim(did: str, data: ReasonIn, user: Dict = Depends(require_role("artist"))):
        s = await rules()
        d = await db.campaign_drafts.find_one({"id": did, "artist_id": user["id"]}, {"_id": 0})
        posted = _dt(((d or {}).get("live") or {}).get("posted_at")) if d else None
        if not posted:
            raise HTTPException(400, "A claim can be raised once the post is live.")
        if _now() > posted + timedelta(hours=s["claim_hours"]):
            raise HTTPException(400, f"Claims must be raised within {s['claim_hours']} hours of the post going live.")
        if (d.get("claim") or {}).get("status"):
            raise HTTPException(400, "A claim has already been raised on this promo.")
        if not data.reason.strip():
            raise HTTPException(400, "Tell us how the brief was ignored.")
        await db.campaign_drafts.update_one({"id": did}, {"$set": {"claim": {"status": "open", "reason": data.reason.strip()[:2000], "raised_at": now_iso()}}})
        await notify("admins", "admin_promo_claim", {"campaign": d.get("campaign_name", "")})
        return {"ok": True}

    # ---------- admin: verification queue ----------
    async def _rows(q: Dict) -> List[Dict]:
        docs = await db.campaign_drafts.find(q, {"_id": 0}).sort("live.submitted_at", 1).to_list(1000)
        ids = {x for d in docs for x in (d.get("creator_user_id"), d.get("artist_id")) if x}
        names = {u["id"]: u.get("name") or u.get("email") for u in await db.users.find({"id": {"$in": list(ids)}}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(2000)}
        s = await rules()
        out = []
        for d in docs:
            v = next((x for x in d.get("versions", []) if x.get("version") == d.get("current_version")), (d.get("versions") or [{}])[-1])
            sub = _dt((d.get("live") or {}).get("submitted_at"))
            out.append({"id": d["id"], "creator": names.get(d.get("creator_user_id"), ""), "artist": names.get(d.get("artist_id"), ""),
                        "creator_user_id": d.get("creator_user_id"), "artist_id": d.get("artist_id"), "campaign_id": d.get("campaign_id"),
                        "song": d.get("campaign_name", ""), "content_type": d.get("content_type"), "live": d.get("live"),
                        "draft_media_url": v.get("media_url"), "draft_poster_url": v.get("poster_url"), "auto_approved": bool(d.get("auto_approved")),
                        "claim": d.get("claim"), "final_status": d.get("final_status"), "final_hold": bool(d.get("final_hold")),
                        "taken_down_at": d.get("taken_down_at"), "takedown_authorised": bool(d.get("takedown_authorised")),
                        "verify_overdue": bool(sub) and working_days_between(sub, _now()) >= s["verify_working_days"]})
        return out

    @r.get("/admin/promo-verification")
    async def queue(user: Dict = Depends(require_role("admin"))):
        return {"items": await _rows({"live.status": "pending"}), "reasons": REJECT_REASONS}

    @r.post("/admin/promo-verification/verify")
    async def verify(data: IdsIn, user: Dict = Depends(require_role("admin"))):
        done = []
        for did in data.ids[:200]:
            d = await db.campaign_drafts.find_one_and_update({"id": did, "live.status": "pending"}, {"$set": {
                "live.status": "verified", "live.verified_at": now_iso(), "live.verified_by": user["id"], "live.verified_by_name": user.get("name") or user.get("email")}},
                return_document=True, projection={"_id": 0})
            if not d:
                continue
            if d.get("redo_pending"):
                await db.campaign_drafts.update_one({"id": did}, {"$set": {"redo_pending": False, "takedown_authorised": False}})
                d["redo_pending"] = False
            await audit("promo_verified", user, draft_id=did, campaign_id=d["campaign_id"], creator_id=d.get("creator_user_id"), url=d["live"]["url"])
            try:
                await on_verified(d)
            except Exception:
                log.exception("promo earnings failed %s", did)
            if d.get("creator_user_id"):
                await notify(d["creator_user_id"], "promo_verified", {"campaign": d.get("campaign_name", "")})
            await notify(d["artist_id"], "promo_live_verified", {"campaign": d.get("campaign_name", ""), "_ref": {"campaign_id": d["campaign_id"]}})
            done.append(did)
        return {"verified": done}

    @r.post("/admin/promo-verification/{did}/reject")
    async def reject(did: str, data: RejectIn, user: Dict = Depends(require_role("admin"))):
        if data.reason not in REJECT_REASONS:
            raise HTTPException(400, "Pick a reason")
        if data.reason == "Other" and not data.note.strip():
            raise HTTPException(400, "Add a note")
        reason = data.reason + (f" — {data.note.strip()}" if data.note.strip() else "")
        d = await db.campaign_drafts.find_one_and_update({"id": did, "live.status": "pending"}, {"$set": {
            "live.status": "rejected", "live.reject_reason": reason, "live.url_norm": None, "live.rejected_at": now_iso()}}, projection={"_id": 0})
        if not d:
            raise HTTPException(404, "Not awaiting verification")
        await audit("promo_rejected", user, draft_id=did, reason=reason)
        if d.get("creator_user_id"):
            await notify(d["creator_user_id"], "promo_live_rejected", {"campaign": d.get("campaign_name", ""), "reason": reason})
        return {"ok": True}

    @r.get("/admin/promos")
    async def all_promos(user: Dict = Depends(require_role("admin"))):
        return {"items": await _rows({"live": {"$ne": None}, "live.status": {"$in": ["verified", "pending", "rejected"]}})}

    @r.post("/admin/promos/{did}/takedown")
    async def takedown(did: str, user: Dict = Depends(team)):
        d = await db.campaign_drafts.find_one({"id": did}, {"_id": 0})
        if not d or not ((d.get("live") or {}).get("url") or (d.get("previous_live") or {}).get("url")):
            raise HTTPException(404, "No live post on this promo")
        sets = {"taken_down_at": now_iso()}
        hold = False
        adv = await db.creator_advances.find_one({"creator_id": d.get("creator_user_id"), "campaign_id": d["campaign_id"], "status": "paid"}, {"_id": 1})
        if not d.get("takedown_authorised") and (d.get("final_status") == "scheduled" or (adv and d.get("final_status") != "paid")):
            sets["final_hold"] = True
            hold = True
        await db.campaign_drafts.update_one({"id": did}, {"$set": sets})
        await audit("promo_taken_down", user, draft_id=did, authorised=bool(d.get("takedown_authorised")), final_hold=hold)
        if hold and d.get("creator_user_id"):
            await notify(d["creator_user_id"], "promo_final_hold", {"campaign": d.get("campaign_name", "")})
        return {"ok": True, "final_hold": hold, "authorised": bool(d.get("takedown_authorised"))}

    @r.post("/admin/promos/{did}/final-hold")
    async def resolve_hold(did: str, data: ToggleIn, user: Dict = Depends(team)):
        d = await db.campaign_drafts.find_one({"id": did, "final_hold": True}, {"_id": 0})
        if not d:
            raise HTTPException(404, "No held final payment")
        if data.on:
            await db.campaign_drafts.update_one({"id": did}, {"$set": {"final_hold": False}})
            if _dt(d["final_available_at"]) <= _now():
                await release_final(did)
        else:
            await db.campaign_drafts.update_one({"id": did}, {"$set": {"final_hold": False, "final_status": "withheld"}})
        await audit("promo_final_hold_resolved", user, draft_id=did, released=data.on)
        return {"ok": True}

    @r.get("/admin/promo-claims")
    async def claims(user: Dict = Depends(team)):
        return {"items": await _rows({"claim.status": {"$exists": True}})}

    @r.post("/admin/promo-claims/{did}")
    async def decide_claim(did: str, data: ClaimDecideIn, user: Dict = Depends(team)):
        d = await db.campaign_drafts.find_one({"id": did, "claim.status": "open"}, {"_id": 0})
        if not d:
            raise HTTPException(404, "No open claim")
        claim = {**d["claim"], "status": "upheld" if data.upheld else "dismissed", "decided_by": user.get("name"), "decided_at": now_iso(), "note": data.note}
        sets: Dict = {"claim": claim}
        if data.upheld:
            sets.update({"takedown_authorised": True, "status": "edit_requested", "last_change_kind": "guidelines",
                         "previous_live": d.get("live"), "live": None, "redo_pending": True})
        await db.campaign_drafts.update_one({"id": did}, {"$set": sets, **({"$push": {"feedback_thread": {"version": d.get("current_version", 1), "from_role": "team",
                                            "message": f"Brief-violation claim upheld: {d['claim']['reason']}. Please delete the post and redo it.", "at": now_iso()}}} if data.upheld else {})})
        await audit("promo_claim_decided", user, draft_id=did, upheld=data.upheld)
        if data.upheld and d.get("creator_user_id"):
            await notify(d["creator_user_id"], "promo_redo", {"campaign": d.get("campaign_name", "")})
        return {"ok": True}

    # ---------- advances ----------
    async def creator_influencer(user_id: str) -> Optional[Dict]:
        return await db.influencers.find_one({"creator_user_id": user_id}, {"_id": 0})

    async def advance_options(user: Dict) -> List[Dict]:
        s = await rules()
        u = await db.users.find_one({"id": user["id"]}, {"_id": 0, "advance_eligible": 1})
        inf = await creator_influencer(user["id"])
        if not (u or {}).get("advance_eligible") or not inf:
            return []
        out = []
        for a in await db.campaign_assignments.find({"creator_user_id": user["id"]}, {"_id": 0}).to_list(500):
            fee = await agreed_fee(a["campaign_id"], inf["id"], a.get("channel_id"))
            if not fee or fee <= s["advance_threshold_inr"]:
                continue
            if await db.campaign_drafts.find_one({"campaign_id": a["campaign_id"], "creator_user_id": user["id"], "live.status": {"$in": ["pending", "verified"]}}, {"_id": 1}):
                continue
            c = await db.campaigns.find_one({"id": a["campaign_id"]}, {"_id": 0, "brief.song_name": 1})
            out.append({"campaign_id": a["campaign_id"], "song": (c or {}).get("brief", {}).get("song_name", ""), "amount_inr": round(fee * s["advance_pct"] / 100, 2),
                        "request": await db.creator_advances.find_one({"creator_id": user["id"], "campaign_id": a["campaign_id"]}, {"_id": 0})})
        return out

    @r.get("/creator/promo-summary")
    async def summary(user: Dict = Depends(require_role("creator"))):
        u = await db.users.find_one({"id": user["id"]}, {"_id": 0, "advance_outstanding_inr": 1})
        advances = await db.creator_advances.find({"creator_id": user["id"]}, {"_id": 0, "creator_id": 0}).sort("created_at", -1).to_list(200)
        for a in advances:
            if a.get("draft_id"):
                dd = await db.campaign_drafts.find_one({"id": a["draft_id"]}, {"_id": 0, "final_hold": 1})
                a["final_hold"] = bool((dd or {}).get("final_hold"))
        return {"withdraw": await withdraw_gate(user["id"]), "advance_options": await advance_options(user), "advances": advances,
                "advance_outstanding_inr": round(float((u or {}).get("advance_outstanding_inr") or 0), 2)}

    @r.post("/creator/advances")
    async def request_advance(data: AdvanceIn, user: Dict = Depends(require_role("creator"))):
        opt = next((o for o in await advance_options(user) if o["campaign_id"] == data.campaign_id), None)
        if not opt:
            raise HTTPException(404, "Not available")
        if opt["request"]:
            raise HTTPException(400, "You have already requested for this campaign.")
        doc = {"id": uid(), "creator_id": user["id"], "creator_name": user.get("name"), "campaign_id": data.campaign_id, "song": opt["song"],
               "amount_inr": opt["amount_inr"], "status": "requested", "created_at": now_iso()}
        await db.creator_advances.insert_one(dict(doc))
        await notify("admins", "admin_advance_request", {"creator": user.get("name") or "", "amount": f"₹{opt['amount_inr']:,.0f}", "song": opt["song"]})
        doc.pop("_id", None)
        return doc

    @r.get("/admin/advances")
    async def list_advances(user: Dict = Depends(team)):
        return await db.creator_advances.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)

    @r.post("/admin/advances/{aid}/approve")
    async def approve_advance(aid: str, data: AdvanceDecideIn, user: Dict = Depends(team)):
        if not data.reference.strip():
            raise HTTPException(400, "Add the payment reference")
        a = await db.creator_advances.find_one_and_update({"id": aid, "status": "requested"}, {"$set": {
            "status": "paid", "paid_at": now_iso(), "reference": data.reference.strip()[:120], "approved_by": user.get("name")}}, projection={"_id": 0})
        if not a:
            raise HTTPException(400, "Only requested advances can be approved")
        await audit("advance_approved", user, advance_id=aid, creator_id=a["creator_id"], amount_inr=a["amount_inr"])
        await notify(a["creator_id"], "advance_paid", {"amount": f"₹{a['amount_inr']:,.0f}", "song": a.get("song", "")})
        return {"ok": True}

    @r.post("/admin/advances/{aid}/decline")
    async def decline_advance(aid: str, data: AdvanceDecideIn, user: Dict = Depends(team)):
        a = await db.creator_advances.find_one_and_update({"id": aid, "status": "requested"}, {"$set": {
            "status": "declined", "declined_at": now_iso(), "decline_reason": data.reason.strip()[:500], "declined_by": user.get("name")}}, projection={"_id": 0})
        if not a:
            raise HTTPException(400, "Only requested advances can be declined")
        await audit("advance_declined", user, advance_id=aid, creator_id=a["creator_id"])
        await notify(a["creator_id"], "advance_declined", {"song": a.get("song", ""), "reason": data.reason.strip() or "—"})
        return {"ok": True}

    @r.post("/admin/advances/{aid}/not-delivered")
    async def not_delivered(aid: str, user: Dict = Depends(team)):
        a = await db.creator_advances.find_one_and_update({"id": aid, "status": "paid", "draft_id": {"$exists": False}}, {"$set": {
            "status": "outstanding", "outstanding_inr": None, "marked_at": now_iso(), "recovered_inr": 0}}, projection={"_id": 0})
        if not a:
            raise HTTPException(400, "Only a paid advance on a promo that was not verified can be marked not delivered")
        await db.creator_advances.update_one({"id": aid}, {"$set": {"outstanding_inr": a["amount_inr"]}})
        await db.users.update_one({"id": a["creator_id"]}, {"$inc": {"advance_outstanding_inr": a["amount_inr"]}, "$set": {"advance_eligible": False,
                                  "advance_eligible_changed_at": now_iso(), "advance_eligible_changed_by": "System (advance not delivered)"}})
        await audit("advance_not_delivered", user, advance_id=aid, creator_id=a["creator_id"], amount_inr=a["amount_inr"])
        await audit("advance_eligibility_off", {"name": "System"}, creator_id=a["creator_id"], reason="Advance not delivered")
        await notify(a["creator_id"], "advance_outstanding", {"amount": f"₹{a['amount_inr']:,.0f}", "song": a.get("song", "")})
        return {"ok": True}

    @r.post("/admin/creators/{cid}/advance-eligible")
    async def toggle_eligible(cid: str, data: ToggleIn, user: Dict = Depends(team)):
        res = await db.users.update_one({"id": cid, "role": "creator"}, {"$set": {"advance_eligible": data.on, "advance_eligible_changed_at": now_iso(),
                                                                                    "advance_eligible_changed_by": user.get("name") or user.get("email")}})
        if not res.matched_count:
            raise HTTPException(404, "Creator not found")
        await audit("advance_eligibility_on" if data.on else "advance_eligibility_off", user, creator_id=cid)
        return {"ok": True}

    @r.get("/admin/creators/{cid}/advance-status")
    async def eligible_status(cid: str, user: Dict = Depends(require_role("admin"))):
        u = await db.users.find_one({"id": cid}, {"_id": 0, "advance_eligible": 1, "advance_eligible_changed_at": 1, "advance_eligible_changed_by": 1, "advance_outstanding_inr": 1})
        return {"advance_eligible": bool((u or {}).get("advance_eligible")), "changed_at": (u or {}).get("advance_eligible_changed_at"),
                "changed_by": (u or {}).get("advance_eligible_changed_by"), "advance_outstanding_inr": float((u or {}).get("advance_outstanding_inr") or 0)}

    # ---------- rate change requests ----------
    async def current_rate(user_id: str) -> Optional[float]:
        inf = await creator_influencer(user_id)
        if inf and inf.get("cost_inr"):
            return float(inf["cost_inr"])
        u = await db.users.find_one({"id": user_id}, {"_id": 0, "rate_amount": 1})
        try:
            return float((u or {}).get("rate_amount") or 0) or None
        except ValueError:
            return None

    @r.get("/creator/rate-request")
    async def my_rate(user: Dict = Depends(require_role("creator"))):
        s = await rules()
        last = await db.rate_change_requests.find({"creator_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(1)
        last = last[0] if last else None
        block_until = None
        if last:
            ref = _dt(last.get("counter_declined_at") or last["created_at"])
            if last["status"] in ("under_review", "countered"):
                block_until = "open"
            elif ref + timedelta(days=s["rate_cooldown_days"]) > _now():
                block_until = (ref + timedelta(days=s["rate_cooldown_days"])).isoformat()
        cur, fx = await creator_fx(user["id"])
        return {"current_inr": await current_rate(user["id"]), "last": last, "blocked_until": block_until,
                "currency": cur, "fx_inr_per_unit": fx, "approval": (await db.users.find_one({"id": user["id"]}, {"_id": 0, "approval": 1}) or {}).get("approval")}

    async def creator_fx(user_id: str):
        u = await db.users.find_one({"id": user_id}, {"_id": 0, "rate_currency": 1, "country": 1})
        cur = ((u or {}).get("rate_currency") or _onb.currency_for((u or {}).get("country"))).upper()
        return cur, (await _onb.fx_table(db))["inr_per_unit"].get(cur, 1.0)

    @r.post("/creator/rate-request")
    async def new_rate(data: RateReqIn, user: Dict = Depends(require_role("creator"))):
        st = await my_rate(user)
        if st["blocked_until"]:
            raise HTTPException(400, "You can't send a new request yet.")
        if data.proposed_local:
            data.proposed_inr = data.proposed_local * st["fx_inr_per_unit"]
        if not data.proposed_inr or not 100 <= data.proposed_inr <= 10_000_000 or not data.reason.strip():
            raise HTTPException(400, "Enter your new rate and a short reason.")
        doc = {"id": uid(), "creator_id": user["id"], "creator_name": user.get("name"), "current_inr": st["current_inr"],
               "requested_inr": round(data.proposed_inr, 2), "reason": data.reason.strip()[:600], "status": "under_review", "created_at": now_iso()}
        await db.rate_change_requests.insert_one(dict(doc))
        await notify("admins", "admin_rate_request", {"creator": user.get("name") or "", "rate": f"₹{doc['requested_inr']:,.0f}"})
        doc.pop("_id", None)
        return doc

    async def apply_rate(req: Dict, new_inr: float, via: str, by: Dict):
        inf = await creator_influencer(req["creator_id"])
        old = await current_rate(req["creator_id"])
        now = now_iso()
        signup = req.get("kind") == "signup"
        if signup and not inf:
            u = await db.users.find_one({"id": req["creator_id"]}, {"_id": 0}) or {}
            h = u.get("instagram") or ""
            inf = {"id": uid(), "creator_user_id": req["creator_id"], "name": u.get("name") or "Creator", "handle": h, "instagram": h, "platform": "Instagram",
                   "followers": int(u.get("followers") or 0), "photo_url": u.get("profile_photo") if u.get("photo_status") != "removed" else None,
                   "profile_url": f"https://instagram.com/{h}" if h else "", "category": u.get("category", ""), "status": "active", "created_at": now,
                   "content_types": u.get("content_types") or [], "primary_category": (u.get("content_types") or [None])[0], "avg_views": u.get("avg_views"),
                   "availability": ((u.get("availability") or {}).get("status")) or "available", "catalogue_status": "pending", "rate_unconfirmed": True}
            await db.influencers.insert_one(dict(inf))
        if inf:
            await db.influencers.update_one({"id": inf["id"]}, {"$set": {"cost_inr": new_inr, "rate_unconfirmed": False, "rate_confirmed_at": now,
                                                                          "rate_confirmed_by": by.get("id", ""), "rate_confirmed_by_name": by.get("name", ""), "rate_updated_at": now,
                                                                          "rate_review": None, "rate_decline_count": 0}})
        cur, fx = await creator_fx(req["creator_id"])
        local = round(new_inr / fx, 2) if fx else new_inr
        await db.users.update_one({"id": req["creator_id"]}, {"$set": {"rate_amount": str(int(local)) if local == int(local) else str(local), "rate_currency": cur,
                                                                        "rate_changed_at": now, "rate_changed_by": by.get("name", "")}})
        await audit("rate_change", by, creator_id=req["creator_id"], request_id=req["id"], old_inr=old, new_inr=new_inr, via=via)
        if signup and inf:
            card = await db.influencers.find_one({"id": inf["id"]}, {"_id": 0})
            gaps = _cat.missing(card)
            if card.get("catalogue_status") != "live" and not gaps:
                await _cat.approve(db, card, by, now_iso)
                return "live"
            return _cat.blocked_msg(gaps) if gaps else "live"
        return None

    @r.post("/creator/rate-request/{rid}/counter")
    async def reply_counter(rid: str, data: CounterReplyIn, user: Dict = Depends(require_role("creator"))):
        req = await db.rate_change_requests.find_one_and_update({"id": rid, "creator_id": user["id"], "status": "countered"}, {"$set": {
            "status": "counter_accepted" if data.accept else "counter_declined", ("counter_accepted_at" if data.accept else "counter_declined_at"): now_iso()}}, projection={"_id": 0})
        if not req:
            raise HTTPException(404, "No counter-offer waiting")
        if data.accept:
            await apply_rate(req, req["counter_inr"], "negotiation", {"id": req.get("countered_by_id", ""), "name": req.get("countered_by", "")})
        return {"ok": True}

    @r.get("/admin/rate-requests")
    async def rate_requests(kind: Optional[str] = None, user: Dict = Depends(team)):
        import credit_rates as _cr
        cv = (await _cr.rates())["creator_value_inr"]
        fxt = await _onb.fx_table(db)
        out = []
        qf = {"kind": "signup", "status": {"$in": ["under_review", "countered", "counter_declined"]}} if kind == "signup" else {}
        for q in await db.rate_change_requests.find(qf, {"_id": 0}).sort("created_at", -1).to_list(500):
            u = await db.users.find_one({"id": q["creator_id"]}, {"_id": 0, "city": 1, "state": 1, "country": 1, "category": 1, "content_type": 1, "rate_changed_at": 1, "rate_changed_by": 1, "followers": 1,
                                                               "instagram": 1, "youtube": 1, "facebook": 1, "snapchat": 1, "follower_range": 1, "created_at": 1, "approval": 1, "avg_views": 1})
            inf = await creator_influencer(q["creator_id"]) or {}
            q["context"] = {"followers": inf.get("followers") or (u or {}).get("followers"), "followers_updated_at": inf.get("followers_updated_at"),
                            "content_type": inf.get("category") or (u or {}).get("category") or (u or {}).get("content_type"),
                            "location": ", ".join(x for x in [inf.get("location") or (u or {}).get("city"), (u or {}).get("state"), (u or {}).get("country")] if x),
                            "completed_promos": await db.campaign_drafts.count_documents({"creator_user_id": q["creator_id"], "live.status": "verified"}),
                            "rate_last_changed_at": (u or {}).get("rate_changed_at") or inf.get("rate_confirmed_at"),
                            "rate_last_changed_by": (u or {}).get("rate_changed_by") or inf.get("rate_confirmed_by_name"),
                            "current_inr": await current_rate(q["creator_id"])}
            cur = q.get("currency") or ((u or {}).get("country") and _onb.currency_for(u["country"])) or "INR"
            fx = fxt["inr_per_unit"].get(cur, 1.0)
            q["money"] = {"currency": cur, "fx_inr_per_unit": fx, "fx_updated_at": fxt["updated_at"], "creator_value_inr": cv,
                          "requested_local": q.get("requested_local") if q.get("requested_local") is not None else round(q["requested_inr"] / fx, 2),
                          "requested_credits": _onb.credits_for_inr(q["requested_inr"], cv),
                          "counter_credits": _onb.credits_for_inr(q["counter_inr"], cv) if q.get("counter_inr") else None}
            if q.get("kind") == "signup":
                q["signup"] = {k: (u or {}).get(k) for k in ("instagram", "youtube", "facebook", "snapchat", "follower_range", "created_at", "approval")}
                q["signup"]["followers"] = inf.get("followers") or None
                q["signup"]["avg_views"] = inf.get("avg_views") or (u or {}).get("avg_views")
            out.append(q)
        return out

    async def _pending(rid: str, reopen: bool = False) -> Dict:
        sts = ["under_review", "counter_declined"] if reopen else ["under_review"]
        q = await db.rate_change_requests.find_one({"id": rid, "status": {"$in": sts}}, {"_id": 0})
        if not q or (q["status"] == "counter_declined" and q.get("kind") != "signup"):
            raise HTTPException(400, "This request is no longer under review")
        return q

    @r.post("/admin/rate-requests/{rid}/accept")
    async def accept_rate(rid: str, user: Dict = Depends(team)):
        q = await _pending(rid, reopen=True)
        await db.rate_change_requests.update_one({"id": rid}, {"$set": {"status": "accepted", "decided_at": now_iso(), "decided_by": user.get("name")}})
        live_state = await apply_rate(q, q["requested_inr"], "accept", user)
        cur, fx = await creator_fx(q["creator_id"])
        await notify(q["creator_id"], "rate_request_update", {"outcome": f"accepted. Your rate is now {_onb.money(q['requested_inr'] / fx, cur)} per reel"})
        return {"ok": True, "catalogue": live_state}

    @r.post("/admin/rate-requests/{rid}/decline")
    async def decline_rate(rid: str, data: ReasonIn, user: Dict = Depends(team)):
        if not data.reason.strip():
            raise HTTPException(400, "Give a reason the creator will see")
        q0 = await _pending(rid, reopen=True)
        await db.rate_change_requests.update_one({"id": rid}, {"$set": {"status": "declined", "decline_reason": data.reason.strip()[:500], "decided_at": now_iso(), "decided_by": user.get("name")}})
        if q0.get("kind") == "signup":
            await db.users.update_one({"id": q0["creator_id"]}, {"$set": {"approval": "declined"}})
            await db.influencers.update_many({"creator_user_id": q0["creator_id"]}, {"$set": {"approval": "declined", "catalogue_status": "declined"}})
        q = await db.rate_change_requests.find_one({"id": rid}, {"_id": 0})
        await notify(q["creator_id"], "rate_request_update", {"outcome": f"declined: {data.reason.strip()}"})
        return {"ok": True}

    @r.post("/admin/rate-requests/{rid}/negotiate")
    async def negotiate(rid: str, data: CounterIn, user: Dict = Depends(team)):
        q = await _pending(rid)
        cur, fx = await creator_fx(q["creator_id"])
        if data.counter_local:
            data.counter_inr = data.counter_local * fx
        if not data.counter_inr or not 100 <= data.counter_inr <= 10_000_000:
            raise HTTPException(400, "Enter a counter-offer")
        local = round(data.counter_inr / fx, 2)
        msg = data.message.strip()[:300] or f"We can offer {_onb.money(local, cur)} per reel based on your reach and profile."
        await db.rate_change_requests.update_one({"id": rid}, {"$set": {"status": "countered", "counter_inr": round(data.counter_inr, 2), "counter_local": local, "counter_message": msg,
                                                                         "countered_at": now_iso(), "countered_by": user.get("name"), "countered_by_id": user["id"]}})
        await notify(q["creator_id"], "rate_request_update", {"outcome": f"answered with a counter-offer of {_onb.money(local, cur)}. Open your profile to accept or decline it"})
        return {"ok": True}

    # ---------- accepted promos: daily reminder, artist cancel after N days, replacement ----------
    async def creator_name(user_id: str) -> str:
        u = await db.users.find_one({"id": user_id}, {"_id": 0, "name": 1, "email": 1}) if user_id else None
        return (u or {}).get("name") or (u or {}).get("email") or "The creator"

    async def who_of(d: Dict) -> str:
        if d.get("creator_user_id"):
            return await creator_name(d["creator_user_id"])
        inf = await db.influencers.find_one({"id": d.get("influencer_id") or "__none__"}, {"_id": 0, "name": 1})
        return (inf or {}).get("name") or "The creator"

    async def nudge(d: Dict, event: str, data: Dict, what: str):
        """Creator-side reminder; for a creator without a login it goes to the assigned team member (or all admins)."""
        if d.get("creator_user_id"):
            return await notify(d["creator_user_id"], event, data)
        inf = await db.influencers.find_one({"id": d.get("influencer_id") or "__none__"}, {"_id": 0, "name": 1, "assigned_to_id": 1}) or {}
        target = inf.get("assigned_to_id") or "admins"
        return await notify(target, "team_managed_promo_reminder", {"creator": inf.get("name") or "A creator", "campaign": data.get("campaign", ""), "what": what})

    async def remind(coll: str, doc: Dict, due: datetime, marks: List[float], field: str, now: datetime, send):
        left_h = (due - now).total_seconds() / 3600
        hit = [h for h in marks if 0 < left_h <= h and h not in (doc.get(field) or [])]
        if hit:
            res = await db[coll].update_one({"id": doc["id"], field: {"$nin": hit}}, {"$addToSet": {field: {"$each": hit}}})
            if res.modified_count:
                await send(f"{min(hit):g}")

    async def managers() -> List[str]:
        ids = [u["id"] for u in await db.users.find({"role": "admin", "admin_role": "manager"}, {"_id": 0, "id": 1}).to_list(50)]
        return ids or ["admins"]

    async def song_of(cid: str) -> str:
        c = await db.campaigns.find_one({"id": cid}, {"_id": 0, "brief.song_name": 1})
        return ((c or {}).get("brief") or {}).get("song_name", "") or "your campaign"

    async def assignment_sweep(s: Dict, now: datetime):
        ist = now.astimezone(IST)
        today = ist.date().isoformat()
        open_q = {"status": {"$nin": ["cancelled", "declined"]}, "draft_submitted_at": None}
        need: Dict[str, bool] = {}

        async def drafts_on(cid: str) -> bool:
            if cid not in need:
                c = await db.campaigns.find_one({"id": cid}, {"_id": 0, "draft_review": 1})
                need[cid] = _drv.required(c or {})
            return need[cid]
        for a in await db.campaign_assignments.find({**open_q, "draft_missed_at": None, "accepted_at": {"$ne": None}}, {"_id": 0}).to_list(5000):
            d_on = await drafts_on(a["campaign_id"])
            due = max(_dt(a["accepted_at"]), _dt(a.get("draft_clock_from")) or _dt(a["accepted_at"])) + timedelta(hours=s["draft_deadline_hours"])
            song = await song_of(a["campaign_id"])
            ev, what = ("draft_due_reminder", "Draft due in {h} hours. Upload it on the creator's behalf.") if d_on else ("post_due_reminder", "Post due in {h} hours (no draft on this campaign). Enter the live link on the creator's behalf.")
            await remind("campaign_assignments", a, due, s["draft_deadline_reminders"], "deadline_reminders", now,
                         lambda h, a=a, song=song, ev=ev, what=what: nudge(a, ev, {"campaign": song, "hours": h}, what.format(h=h)))
            if now >= due and not a.get("draft_missed_at"):
                res = await db.campaign_assignments.update_one({"id": a["id"], "draft_missed_at": None}, {"$set": {"draft_missed_at": now_iso()}})
                if res.modified_count:
                    who = await who_of(a)
                    await notify("admins", "admin_draft_missed" if d_on else "admin_post_missed", {"creator": who, "campaign": song})
                    if a.get("artist_id"):
                        await notify(a["artist_id"], "draft_missed_artist" if d_on else "post_missed_artist", {"creator": who, "campaign": song, "day": s["cancel_after_days"], "_ref": {"campaign_id": a["campaign_id"]}})
        if ist.hour >= s["draft_reminder_hour_ist"]:
            for a in await db.campaign_assignments.find({**open_q, "last_draft_reminder_ist": {"$ne": today}}, {"_id": 0}).to_list(5000):
                if not await drafts_on(a["campaign_id"]):
                    continue
                res = await db.campaign_assignments.update_one({"id": a["id"], "last_draft_reminder_ist": {"$ne": today}}, {"$set": {"last_draft_reminder_ist": today}})
                if res.modified_count:
                    c = await db.campaigns.find_one({"id": a["campaign_id"]}, {"_id": 0, "brief.song_name": 1})
                    await nudge(a, "draft_daily_reminder", {"campaign": ((c or {}).get("brief") or {}).get("song_name", "")}, "Daily reminder: the draft has not been uploaded yet.")
        cutoff = (now - timedelta(days=s["cancel_after_days"])).isoformat()
        for a in await db.campaign_assignments.find({**open_q, "accepted_at": {"$lte": cutoff}, "cancel_notified_at": None}, {"_id": 0}).to_list(5000):
            res = await db.campaign_assignments.update_one({"id": a["id"], "cancel_notified_at": None}, {"$set": {"cancel_notified_at": now_iso()}})
            if res.modified_count and a.get("artist_id"):
                await notify(a["artist_id"], "promo_cancel_available", {"creator": await who_of(a), "_ref": {"campaign_id": a["campaign_id"]}})

    async def claim_for_draft(campaign_id: str, creator_id: str, channel_id: Optional[str] = None):
        """Called before a creator's first draft is stored. Wins or loses atomically against an artist cancel."""
        a = await db.campaign_assignments.find_one({"campaign_id": campaign_id, "creator_user_id": creator_id, "channel_id": channel_id}, {"_id": 0})
        if not a:
            return
        if a.get("status") == "declined":
            raise HTTPException(409, "You declined this promo.")
        if a.get("status") == "cancelled":
            raise HTTPException(409, "This promo was cancelled before your draft was submitted.")
        res = await db.campaign_assignments.update_one({"id": a["id"], "status": {"$ne": "cancelled"}}, {"$set": {"draft_submitted_at": a.get("draft_submitted_at") or now_iso()}})
        if not res.matched_count:
            raise HTTPException(409, "This promo was cancelled before your draft was submitted.")

    async def ensure_not_cancelled(campaign_id: str, creator_id: str):
        if await db.campaign_assignments.find_one({"campaign_id": campaign_id, "creator_user_id": creator_id, "status": {"$in": ["cancelled", "declined"]}}, {"_id": 1}):
            raise HTTPException(409, "This promo was cancelled or declined.")

    @r.get("/artist/campaigns/{cid}/creators")
    async def campaign_creators(cid: str, user: Dict = Depends(require_role("artist"))):
        s = await rules()
        camp = await db.campaigns.find_one({"id": cid, "artist_id": user["id"]}, {"_id": 1, "draft_review": 1})
        if not camp:
            raise HTTPException(404, "Campaign not found")
        done = "draft_submitted" if _drv.required(camp) else "posted"
        out = []
        for a in await db.campaign_assignments.find({"campaign_id": cid}, {"_id": 0}).sort("accepted_at", 1).to_list(500):
            if a.get("status") == "declined":
                out.append({"id": a["id"], "creator": await who_of(a), "platform": a.get("platform"), "accepted_at": None, "status": "unavailable",
                            "can_cancel": False, "replaced": bool(a.get("replaced_by")), "cancelled_at": a.get("declined_at")})
                continue
            opens = _dt(a["accepted_at"]) + timedelta(days=s["cancel_after_days"])
            out.append({"id": a["id"], "creator": await who_of(a), "platform": a.get("platform"), "accepted_at": a["accepted_at"],
                        "status": "cancelled" if a.get("status") == "cancelled" else (done if a.get("draft_submitted_at") else "accepted"),
                        "can_cancel": a.get("status") != "cancelled" and not a.get("draft_submitted_at") and _now() >= opens,
                        "replaced": bool(a.get("replaced_by")), "cancelled_at": a.get("cancelled_at")})
        return out

    @r.post("/artist/campaigns/{cid}/assignments/{aid}/cancel")
    async def artist_cancel(cid: str, aid: str, user: Dict = Depends(require_role("artist"))):
        import wallet_spend as _ws
        s = await rules()
        camp = await db.campaigns.find_one({"id": cid, "artist_id": user["id"]}, {"_id": 0})
        a = await db.campaign_assignments.find_one({"id": aid, "campaign_id": cid}, {"_id": 0})
        if not camp or not a:
            raise HTTPException(404, "Not found")
        if a.get("status") == "cancelled":
            raise HTTPException(400, "Already cancelled")
        if a.get("draft_submitted_at"):
            raise HTTPException(409, "The creator just submitted a draft — review it before cancelling.")
        if _now() < _dt(a["accepted_at"]) + timedelta(days=s["cancel_after_days"]):
            raise HTTPException(400, f"You can cancel {s['cancel_after_days']} days after the creator accepted.")
        res = await db.campaign_assignments.update_one({"id": aid, "status": {"$ne": "cancelled"}, "draft_submitted_at": None}, {"$set": {
            "status": "cancelled", "cancelled_at": now_iso(), "cancel_reason": CANCEL_REASON, "cancelled_by": user["id"]}})
        if not res.modified_count:
            raise HTTPException(409, "The creator just submitted a draft — review it before cancelling.")
        inf = await creator_influencer(a["creator_user_id"]) if a.get("creator_user_id") else await db.influencers.find_one({"id": a.get("influencer_id") or "__none__"}, {"_id": 0})
        li = next((x for x in camp.get("line_items", []) if inf and x.get("ref_id") == inf["id"] and x.get("channel_id") == a.get("channel_id")), None)
        amount = int((li or {}).get("credits") or 0)
        back = {"referral": 0, "purchased": 0}
        if amount:
            split = camp.get("paid_split") or {"referral": 0, "purchased": int(camp.get("total_credits") or 0)}
            if not split.get("referral") or await _ws.is_blocked(db, "influencer_marketing"):
                back = {"referral": 0, "purchased": amount}
                await db.artist_wallets.update_one({"user_id": user["id"]}, {"$inc": {"purchased_credits": amount}})
            else:
                back = await _ws.refund(db, user["id"], split, amount, camp.get("refund_split"))
            await db.campaigns.update_one({"id": cid}, {"$set": {"refund_split": _ws.add_split(camp.get("refund_split"), back)}})
            await _ws.log_tx(db, uid, now_iso, user["id"], "creator_cancel_refund", back, 1, f"Creator cancelled — {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=cid)
        await db.campaign_assignments.update_one({"id": aid}, {"$set": {"refund": back, "refund_credits": amount}})
        if inf:
            await db.campaigns.update_one({"id": cid, "deliveries": {"$elemMatch": {"ref_id": inf["id"], "channel_id": a.get("channel_id")}}}, {"$set": {"deliveries.$.status": "Cancelled"}, "$inc": {"total_credits": -amount}})
        rel_id = a.get("creator_user_id") or a.get("influencer_id")
        if a.get("creator_user_id"):
            await db.users.update_one({"id": a["creator_user_id"]}, {"$inc": {"missed_deliveries": 1, "cancellations": 1}})
        await db.creator_reliability.insert_one({"id": uid(), "creator_id": rel_id, "kind": "missed_delivery", "campaign_id": cid, "assignment_id": aid, "at": now_iso()})
        await audit("promo_cancelled_by_artist", user, campaign_id=cid, assignment_id=aid, creator_id=rel_id, refund=back)
        await _drv.refund_if_all_out(db, cid, uid, now_iso)
        await nudge(a, "promo_cancelled_creator", {"campaign": (camp.get("brief") or {}).get("song_name", "")}, "The artist cancelled this promo. Tell the creator not to post.")
        return {"ok": True, "refunded": back}

    async def replace_quote(cid: str, aid: str, data: ReplaceIn, user: Dict) -> Dict:
        """Everything the artist must see before a replacement is charged. The confirm call recomputes and must match."""
        import credit_rates as _cr
        import wallet_spend as _ws
        import channel_booking as _chb
        camp = await db.campaigns.find_one({"id": cid, "artist_id": user["id"]}, {"_id": 0})
        a = await db.campaign_assignments.find_one({"id": aid, "campaign_id": cid, "status": {"$in": ["cancelled", "declined"]}}, {"_id": 0})
        if not camp or not a:
            raise HTTPException(404, "Only a cancelled or unavailable creator can be replaced")
        if a.get("replaced_by"):
            raise HTTPException(400, "Already replaced")
        inf = await db.influencers.find_one({"id": data.influencer_id, **_cat.LIVE_Q}, {"_id": 0})
        rates = await _cr.rates()
        ch = (_chb.pick_lines(inf, [data.channel_id] if data.channel_id else None) or [None])[0] if inf else None
        credits = _cr.cost_credits(ch["cost_inr"], rates) if ch else None
        if not credits:
            raise HTTPException(400, "This creator can't be booked right now")
        if any(x.get("ref_id") == inf["id"] and x.get("channel_id") in (ch["id"], None) for x in camp.get("line_items", [])):
            raise HTTPException(400, "This creator is already on the campaign on that channel")
        old_ref = a.get("influencer_id") or (await db.influencers.find_one({"creator_user_id": a.get("creator_user_id") or "__none__"}, {"_id": 0, "id": 1}) or {}).get("id")
        old = next((x for x in camp.get("line_items", []) if x.get("ref_id") == old_ref and x.get("channel_id") == a.get("channel_id")), None)
        refunded = int((old or {}).get("credits") or 0)
        dr, p = None, camp.get("draft_review_purchase")
        if p and not p.get("refunded_at"):
            n_after = sum(1 for v in (await _drv.creator_states(db, camp)).values() if v != "cancelled") + 1
            q = await _drv.quote(db, n_after)
            if q and q["credits"] > int(p["credits"]):
                dr = {"from": int(p["credits"]), "to": q["credits"], "extra": q["credits"] - int(p["credits"]), "creators": n_after, "band": q["band"]}
        total = credits + (dr["extra"] if dr else 0)
        blocked = await _ws.is_blocked(db, "influencer_marketing")
        pv = await _ws.preview(db, user["id"], total if blocked else 0, 0 if blocked else total)
        bal = pv["balance"]["purchased"] + pv["balance"]["referral"]
        return {"camp": camp, "inf": inf, "ch": ch, "blocked": blocked, "quote": {
            "creator": inf.get("name"), "refunded": refunded, "replacement": credits, "difference": credits - refunded, "draft_review": dr,
            "total_charge": total, "balance": bal, "balance_after": bal - total, "short": pv["short"] if not pv["ok"] else 0}}

    @r.post("/artist/campaigns/{cid}/assignments/{aid}/replace-quote")
    async def artist_replace_quote(cid: str, aid: str, data: ReplaceIn, user: Dict = Depends(require_role("artist"))):
        return (await replace_quote(cid, aid, data, user))["quote"]

    @r.post("/artist/campaigns/{cid}/assignments/{aid}/replace")
    async def artist_replace(cid: str, aid: str, data: ReplaceIn, user: Dict = Depends(require_role("artist"))):
        import wallet_spend as _ws
        rq = await replace_quote(cid, aid, data, user)
        camp, inf, ch, q = rq["camp"], rq["inf"], rq["ch"], rq["quote"]
        credits, total, dr = q["replacement"], q["total_charge"], q["draft_review"]
        if data.expected_total is None or data.expected_total != total:
            raise HTTPException(409, f"The price changed: this replacement now costs {total} credits. Check it and confirm again.")
        if q["short"]:
            raise HTTPException(402, f"You need {q['short']} more credits.")
        res = await db.campaign_assignments.update_one({"id": aid, "replaced_by": None}, {"$set": {"replaced_by": inf["id"], "replaced_at": now_iso()}})
        if not res.modified_count:
            raise HTTPException(400, "Already replaced")
        blocked = rq["blocked"]
        try:
            split = await _ws.charge(db, user["id"], total if blocked else 0, 0 if blocked else total)
        except HTTPException:
            await db.campaign_assignments.update_one({"id": aid}, {"$set": {"replaced_by": None}})
            raise
        if dr:
            ex_p = min(dr["extra"], split["purchased"])
            ex = {"purchased": ex_p, "referral": dr["extra"] - ex_p}
            split = {"purchased": split["purchased"] - ex["purchased"], "referral": split["referral"] - ex["referral"]}
            p = camp["draft_review_purchase"]
            upd = {"draft_review_purchase.credits": dr["to"], "draft_review_purchase.creators": dr["creators"], "draft_review_purchase.band": dr["band"], "draft_review_purchase.upgraded_at": now_iso()}
            if p.get("split"):
                upd["draft_review_purchase.split"] = _ws.add_split(p["split"], ex)
                inc = {}
            else:
                inc = {"paid_split.referral": ex["referral"], "paid_split.purchased": ex["purchased"]}
            await db.campaigns.update_one({"id": cid}, {"$set": upd, "$inc": {"total_credits": dr["extra"], "addon_credits": dr["extra"], **inc}})
            await _ws.log_tx(db, uid, now_iso, user["id"], "draft_review_band_up", ex, -1, f"Draft review {dr['from']} → {dr['to']} credits ({dr['creators']} creators) — {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=cid)
        await db.campaigns.update_one({"id": cid}, {"$push": {
            "line_items": {"ref_id": inf["id"], "channel_id": ch["id"], "platform": ch["platform"], "cost_inr": ch["cost_inr"], "credits": credits, "replacement_for": aid},
            "deliveries": {"id": uid(), "type": "influencer", "ref_id": inf["id"], "channel_id": ch["id"], "platform": ch["platform"], "name": inf.get("name"), "handle": ch.get("handle") or inf.get("username"),
                           "status": "Awaiting Brief", "live_link": None, "date": None}},
            "$inc": {"total_credits": credits, "paid_split.referral": split["referral"], "paid_split.purchased": split["purchased"]}})
        await _ws.log_tx(db, uid, now_iso, user["id"], "creator_replacement", split, -1, f"Replacement creator — {(camp.get('brief') or {}).get('song_name', '')}", campaign_id=cid)
        await audit("promo_creator_replaced", user, campaign_id=cid, assignment_id=aid, influencer_id=inf["id"], credits=credits, draft_review=dr)
        return {"ok": True, "credits": credits, "total_charged": total}

    @r.get("/creator/cancelled-promos")
    async def creator_cancelled(user: Dict = Depends(require_role("creator"))):
        out = []
        for a in await db.campaign_assignments.find({"creator_user_id": user["id"], "status": "cancelled"}, {"_id": 0}).to_list(200):
            c = await db.campaigns.find_one({"id": a["campaign_id"]}, {"_id": 0, "brief.song_name": 1})
            out.append({"id": a["id"], "song": ((c or {}).get("brief") or {}).get("song_name", ""), "cancelled_at": a["cancelled_at"], "reason": a.get("cancel_reason") or CANCEL_REASON})
        return out

    @r.get("/admin/creators/{cid}/reliability")
    async def reliability(cid: str, user: Dict = Depends(require_role("admin"))):
        u = await db.users.find_one({"id": cid}, {"_id": 0, "missed_deliveries": 1, "cancellations": 1})
        return {"missed_deliveries": int((u or {}).get("missed_deliveries") or 0), "cancellations": int((u or {}).get("cancellations") or 0)}

    # ---------- settings ----------
    @r.get("/admin/promo-rules")
    async def get_rules(user: Dict = Depends(require_role("admin"))):
        return await rules()

    @r.put("/admin/promo-rules")
    async def put_rules(data: Dict, user: Dict = Depends(team)):
        clean = {}
        for k, v in DEFAULTS.items():
            if k not in data:
                continue
            if isinstance(v, list):
                vals = sorted({float(x) for x in data[k]}, reverse=True)
                if not vals or any(x <= 0 for x in vals):
                    raise HTTPException(400, f"{k.replace('_', ' ').capitalize()} needs positive numbers")
                clean[k] = vals
            else:
                x = float(data[k])
                if k == "draft_reminder_hour_ist":
                    if not (0 <= x <= 23):
                        raise HTTPException(400, "Reminder hour must be 0 to 23")
                elif x <= 0 or (k == "advance_pct" and x > 100):
                    raise HTTPException(400, f"{k.replace('_', ' ').capitalize()} is out of range")
                if k in INT_KEYS and not float(x).is_integer():
                    raise HTTPException(400, f"{k} must be a whole number")
                clean[k] = int(x) if float(x).is_integer() else x
        await db.settings.update_one({"id": "promo_rules"}, {"$set": clean}, upsert=True)
        await audit("promo_rules_updated", user, changes=clean)
        return await rules()

    # ---------- sweep (cron) ----------
    async def sweep():
        s = await rules()
        now = _now()
        for d in await db.campaign_drafts.find({"status": {"$in": ["pending_review", "revised"]}, "review_due_at": {"$ne": None}}, {"_id": 0}).to_list(2000):
            due = _dt(d["review_due_at"])
            left_h = (due - now).total_seconds() / 3600
            if left_h <= 0:
                res = await db.campaign_drafts.update_one({"id": d["id"], "status": d["status"]}, {"$set": {
                    "status": "approved", "approved_at": now_iso(), "auto_approved": True, "updated_at": now_iso()}})
                if res.modified_count:
                    await audit("draft_auto_approved", {"name": "System"}, draft_id=d["id"], reason="Auto-approved — no artist response")
                    await nudge(d, "draft_auto_cleared_creator", {"campaign": d.get("campaign_name", "")}, "Draft auto-approved. Post it and enter the live link.")
                    await notify(d["artist_id"], "draft_auto_approved_artist", {"campaign": d.get("campaign_name", ""), "_ref": {"campaign_id": d["campaign_id"]}})
                continue
            due_rem = [h for h in s["reminder_hours"] if left_h <= h and h not in (d.get("reminders_sent") or [])]
            if due_rem:
                h = min(due_rem)
                res = await db.campaign_drafts.update_one({"id": d["id"], "reminders_sent": {"$nin": due_rem}}, {"$addToSet": {"reminders_sent": {"$each": due_rem}}})
                if res.modified_count:
                    await notify(d["artist_id"], "draft_review_reminder", {"campaign": d.get("campaign_name", ""), "hours": f"{h:g}", "_ref": {"campaign_id": d["campaign_id"]}})
        for d in await db.campaign_drafts.find({"status": "approved", "approved_at": {"$ne": None}, "live.status": {"$nin": ["pending", "verified"]}, "no_post_flagged_at": None}, {"_id": 0}).to_list(2000):
            due = _dt(d["approved_at"]) + timedelta(hours=s["live_url_hours"])
            if now < due:
                await remind("campaign_drafts", d, due, s["live_url_reminders"], "live_reminders_sent", now,
                             lambda h, d=d: nudge(d, "live_url_reminder", {"campaign": d.get("campaign_name", ""), "hours": h}, f"Live link due in {h} hours. Enter it on the creator's behalf."))
                continue
            await db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"no_post_flagged_at": now_iso()}})
            await notify("admins", "admin_promo_no_post", {"campaign": d.get("campaign_name", ""), "hours": f"{s['live_url_hours']:g}"})
            await nudge(d, "promo_no_post", {"campaign": d.get("campaign_name", "")}, "Live link window has passed with no link.")
        for d in await db.campaign_drafts.find({"status": "edit_requested", "redraft_due_at": {"$ne": None}, "redraft_missed_at": None}, {"_id": 0}).to_list(2000):
            due = _dt(d["redraft_due_at"])
            if now < due:
                await remind("campaign_drafts", d, due, s["redraft_reminders"], "redraft_reminders", now,
                             lambda h, d=d: nudge(d, "redraft_due_reminder", {"campaign": d.get("campaign_name", ""), "hours": h}, f"Re-draft due in {h} hours. Upload it on the creator's behalf."))
                continue
            res = await db.campaign_drafts.update_one({"id": d["id"], "redraft_missed_at": None}, {"$set": {"redraft_missed_at": now_iso()}})
            if not res.modified_count:
                continue
            who = await who_of(d)
            await notify("admins", "admin_redraft_missed", {"creator": who, "campaign": d.get("campaign_name", "")})
            paid = await db.redrafts.find_one({"draft_id": d["id"], "status": {"$in": ["awaiting_creator", "accepted"]}}, {"_id": 0, "credits": 1})
            await notify(d["artist_id"], "redraft_missed_artist_paid" if paid else "redraft_missed_artist",
                         {"creator": who, "campaign": d.get("campaign_name", ""), "credits": (paid or {}).get("credits", ""), "_ref": {"campaign_id": d["campaign_id"]}})
        late = [d for d in await db.campaign_drafts.find({"live.status": "pending", "verify_overdue_flagged_at": None}, {"_id": 0}).to_list(2000)
                if working_days_between(_dt(d["live"]["submitted_at"]), now) >= s["verify_working_days"]]
        for d in late:
            await db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"verify_overdue_flagged_at": now_iso()}})
        if late:
            songs = ", ".join(sorted({d.get("campaign_name") or "Untitled" for d in late}))
            for m in await managers():
                await notify(m, "admin_promo_verify_overdue", {"count": len(late), "days": s["verify_working_days"], "songs": songs})
        for d in await db.campaign_drafts.find({"final_status": "scheduled", "final_hold": {"$ne": True}, "redo_pending": {"$ne": True}, "final_available_at": {"$lte": now.isoformat()}}, {"_id": 0, "id": 1}).to_list(2000):
            await release_final(d["id"])
        await assignment_sweep(s, now)
        for f in r.hooks["extra_sweeps"]:
            try:
                await f()
            except Exception:
                log.exception("extra sweep failed")

    @r.post("/cron/promos")
    async def cron(request: Request):
        # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or not hmac.compare_digest(auth[7:], os.environ["WEBHOOK_CRON_SECRET"]):
            raise HTTPException(401, "Unauthorized")
        asyncio.create_task(sweep())
        for extra in EXTRA_SWEEPS:
            asyncio.create_task(extra())
        return {"ok": True}

    r.hooks = {"on_draft_submitted": on_draft_submitted, "can_request_edit": can_request_edit, "decorate": decorate,
               "withdraw_gate": withdraw_gate, "on_withdrawal": on_withdrawal, "sweep": sweep, "rules": rules,
               "claim_for_draft": claim_for_draft, "ensure_not_cancelled": ensure_not_cancelled, "extra_sweeps": []}
    import creator_dash
    creator_dash.register(r, db, require_role, rules, cw, withdraw_gate, now_iso)
    return r
