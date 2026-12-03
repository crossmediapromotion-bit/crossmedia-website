"""Creator record desk: asked vs agreed rate, approve at a rate, counter offers, append-only discussion, working figures."""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import catalogue as _cat
import credit_rates as _cr
from notifications import notify


class AtIn(BaseModel):
    inr: float


class OfferIn(BaseModel):
    inr: float
    note: str = ""


def build_creator_desk_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api/admin/people/creators/card")
    admin = require_role("admin")

    async def card(cid: str) -> Dict:
        c = await db.influencers.find_one({"id": cid}, {"_id": 0})
        if not c:
            raise HTTPException(404, "Creator not found")
        return c

    async def asked(c: Dict) -> Optional[float]:
        if c.get("asked_inr"):
            return float(c["asked_inr"])
        if c.get("creator_user_id"):
            q = await db.rate_change_requests.find_one({"creator_id": c["creator_user_id"]}, {"_id": 0, "requested_inr": 1}, sort=[("created_at", 1)])
            if q and q.get("requested_inr"):
                return float(q["requested_inr"])
        return float(c.get("imported_rate_inr") or c.get("cost_inr") or 0) or None

    async def discussion(c: Dict) -> List[Dict]:
        out = [dict(x) for x in await db.creator_discussion.find({"card_id": c["id"]}, {"_id": 0}).to_list(500)]
        if c.get("creator_user_id"):
            for q in await db.rate_change_requests.find({"creator_id": c["creator_user_id"]}, {"_id": 0}).to_list(100):
                if q.get("requested_inr"):
                    out.append({"at": q["created_at"], "side": "creator", "who": "Creator", "text": f"They asked ₹{q['requested_inr']:,.0f}"})
                if q.get("counter_inr") and q.get("countered_at"):
                    out.append({"at": q["countered_at"], "side": "team", "who": q.get("countered_by") or "Team", "text": f"We offered ₹{q['counter_inr']:,.0f}"})
                if q.get("decided_at") and q.get("status") in ("counter_accepted", "counter_declined"):
                    out.append({"at": q["decided_at"], "side": "creator", "who": "Creator", "text": "They accepted our offer" if q["status"] == "counter_accepted" else "They turned down our offer"})
        return sorted(out, key=lambda x: x["at"], reverse=True)

    async def working(c: Dict) -> Dict:
        ids = [x for x in (c["id"], c.get("creator_user_id")) if x]
        rows = await db.campaign_assignments.find({"$or": [{"influencer_id": {"$in": ids}}, {"creator_id": {"$in": ids}}, {"creator_user_id": {"$in": ids}}]}, {"_id": 0, "status": 1, "late": 1, "posted_late": 1}).to_list(5000)
        st = [str(x.get("status") or "").lower() for x in rows]
        done = [x for x in rows if str(x.get("status") or "").lower() in ("verified", "paid", "completed")]
        br = {"declined": sum("declin" in s for s in st), "expired": sum("expir" in s for s in st),
              "cancelled by artist": sum("cancel" in s for s in st), "post removed early": sum("removed" in s or "held" in s for s in st)}
        w = await db.creator_wallets.find_one({"user_id": c.get("creator_user_id")}, {"_id": 0}) if c.get("creator_user_id") else None
        w = w or {}
        return {"done": len(done), "on_time": sum(1 for x in done if not (x.get("late") or x.get("posted_late"))), "not_completed": sum(br.values()), "breakdown": br,
                "earned": w.get("total_earned", 0), "withdrawn": w.get("withdrawn", w.get("total_withdrawn", 0)), "available": w.get("available", 0),
                "on_hold": w.get("pending", w.get("held", 0)), "has_wallet": bool(c.get("creator_user_id"))}

    @r.get("/{cid}/desk")
    async def desk(cid: str, user: Dict = Depends(admin)):
        c = await card(cid)
        a = await asked(c)
        rates = await _cr.rates()
        return {"asked_inr": a, "agreed_inr": c.get("cost_inr") if not c.get("rate_unconfirmed") else None, "credits_asked": _cr.cost_credits(a, rates) if a else None,
                "missing": _cat.approve_missing(c), "waiting_on": c.get("waiting_on"), "discussion": await discussion(c), "working": await working(c),
                "rejected_before": await db.creator_rejections.find({"handle": (c.get("handle") or c.get("instagram") or "").lower(), "card_id": {"$ne": cid}}, {"_id": 0}).sort("at", -1).to_list(5) if (c.get("handle") or c.get("instagram")) else []}

    @r.get("/quote-credits")
    async def quote(inr: float, user: Dict = Depends(admin)):
        return {"credits": _cr.cost_credits(inr, await _cr.rates()) if inr > 0 else None}

    @r.post("/{cid}/approve-at")
    async def approve_at(cid: str, data: AtIn, user: Dict = Depends(admin)):
        c = await card(cid)
        if data.inr <= 0:
            raise HTTPException(400, "Enter the rate we pay")
        a = await asked(c)
        c.update({"cost_inr": data.inr, "rate_unconfirmed": False})
        miss = _cat.approve_missing(c)
        if miss:
            raise HTTPException(400, f"Cannot approve yet: {', '.join(miss)}")
        if c.get("catalogue_status") in ("live", "paused"):
            raise HTTPException(400, "Already approved")
        await db.influencers.update_one({"id": cid}, {"$set": {"cost_inr": data.inr, "rate_unconfirmed": False, "asked_inr": a, "waiting_on": None,
                                                              "rate_confirmed_at": now_iso(), "rate_confirmed_by": user.get("name")}})
        if c.get("creator_user_id"):
            await db.rate_change_requests.update_many({"creator_id": c["creator_user_id"], "status": {"$in": ["under_review", "countered"]}},
                                                      {"$set": {"status": "accepted", "decided_at": now_iso(), "decided_by": user.get("name"), "accepted_inr": data.inr}})
        await db.creator_discussion.insert_one({"id": uid(), "card_id": cid, "at": now_iso(), "side": "team", "who": user.get("name") or "Team", "text": f"Approved at ₹{data.inr:,.0f}"})
        await _cat.approve(db, await card(cid), user, now_iso)
        return {"ok": True}

    @r.post("/{cid}/offer")
    async def offer(cid: str, data: OfferIn, user: Dict = Depends(admin)):
        c = await card(cid)
        if data.inr <= 0:
            raise HTTPException(400, "Enter our counter figure")
        note = data.note.strip()[:600]
        await db.creator_discussion.insert_one({"id": uid(), "card_id": cid, "at": now_iso(), "side": "team", "who": user.get("name") or "Team",
                                                "text": f"We offered ₹{data.inr:,.0f}" + (f" — “{note}”" if note else ""), "inr": data.inr})
        await db.influencers.update_one({"id": cid}, {"$set": {"waiting_on": "creator", "asked_inr": await asked(c)}})
        if c.get("creator_user_id"):
            await db.rate_change_requests.update_many({"creator_id": c["creator_user_id"], "status": "under_review"},
                                                      {"$set": {"status": "countered", "counter_inr": data.inr, "counter_message": note, "countered_at": now_iso(), "countered_by": user.get("name")}})
            await notify(c["creator_user_id"], "creator_rate_offer", {"amount": f"₹{data.inr:,.0f}", "note": note or "—"})
        return {"ok": True, "notified": bool(c.get("creator_user_id"))}

    return r
