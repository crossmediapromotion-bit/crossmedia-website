import asyncio
import hmac
import os
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from admin_team_routes import require_admin_role

REDRAFT_DEFAULTS = {"percent": 30.0, "creator_share": 100.0, "company_share": 0.0, "max_paid": 3, "window_days": 3}
OPEN = ("awaiting_creator", "accepted")


def rhu(x) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _now() -> datetime:
    return datetime.now(timezone.utc)


class RedraftSettingsIn(BaseModel):
    percent: float
    creator_share: float
    company_share: float
    max_paid: int
    window_days: int


class ReasonIn(BaseModel):
    reason: str = ""


class ExtendIn(BaseModel):
    days: int
    note: str


class Redrafts:
    def __init__(self, db, uid, now_iso, creator_wallet):
        self.db, self.uid, self.now_iso, self.cw = db, uid, now_iso, creator_wallet

    async def _get(self, sid, defaults):
        s = await self.db.settings.find_one({"id": sid}, {"_id": 0}) or {}
        return {**defaults, **{k: s[k] for k in defaults if k in s}}

    async def settings(self):
        return await self._get("redraft_settings", REDRAFT_DEFAULTS)

    async def quote(self, draft: Dict, artist_id: str) -> Dict:
        import credit_rates as cr
        s = await self.settings()
        orig = draft.get("original_credit_cost")
        if not orig:
            inf = await self.db.influencers.find_one({"id": draft.get("influencer_id")}, {"_id": 0, "cost_inr": 1}) or {}
            orig = cr.cost_credits(inf.get("cost_inr"), await cr.rates()) or 0
        if not orig:
            raise HTTPException(400, "This creator has no credit rate on file, so a paid re-draft can't be priced. Please contact us.")
        cost = max(1, rhu(orig * s["percent"] / 100))
        creator_credits = rhu(cost * s["creator_share"] / 100)
        w = await self.db.artist_wallets.find_one({"user_id": artist_id}, {"_id": 0}) or {}
        used = await self.db.redrafts.count_documents({"draft_id": draft["id"], "status": {"$nin": ["declined", "expired"]}})
        return {"original_credit_cost": orig, "cost": cost, "creator_credits": creator_credits, "company_credits": cost - creator_credits,
                "percent": s["percent"], "balance": int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0)),
                "paid_used": used, "max_paid": s["max_paid"]}

    async def _notify(self, user_id, event, rd, **extra):
        from notifications import notify
        await notify(user_id, event, {"campaign": rd["campaign_name"], "_ref": {"redraft_id": rd["id"]}, **extra})

    async def charge(self, draft: Dict, artist: Dict, feedback: str) -> Dict:
        q = await self.quote(draft, artist["id"])
        if q["paid_used"] >= q["max_paid"]:
            raise HTTPException(400, f"This draft has reached the limit of {q['max_paid']} paid re-drafts")
        cost = q["cost"]
        w = await self.db.artist_wallets.find_one({"user_id": artist["id"]}, {"_id": 0}) or {}
        bonus = min(int(w.get("bonus_credits", 0)), cost)
        purchased = cost - bonus
        res = await self.db.artist_wallets.update_one(
            {"user_id": artist["id"], "bonus_credits": {"$gte": bonus}, "purchased_credits": {"$gte": purchased}},
            {"$inc": {"bonus_credits": -bonus, "purchased_credits": -purchased}})
        if not res.modified_count:
            raise HTTPException(400, f"Not enough credits. This re-draft costs {cost} credits; your balance is {q['balance']}.")
        import credit_rates as cr
        rates = await cr.rates()
        rh = (await self._get("promo_rules", {"redraft_hours": 15}))["redraft_hours"]
        now = _now()
        label = f"Re-draft — {draft.get('campaign_name', '')}"
        rd = {"id": self.uid(), "draft_id": draft["id"], "campaign_id": draft.get("campaign_id"), "campaign_name": draft.get("campaign_name", ""),
              "artist_id": artist["id"], "creator_user_id": draft.get("creator_user_id"), "influencer_id": draft.get("influencer_id"),
              "original_credit_cost": q["original_credit_cost"], "percent": q["percent"], "credits": cost, "creator_credits": q["creator_credits"],
              "company_credits": q["company_credits"], "rates": cr.snapshot(rates), "creator_inr": cr.creator_rupees(q["creator_credits"], rates),
              "paid_from": {"bonus": bonus, "purchased": purchased}, "feedback": feedback, "status": "awaiting_creator",
              "notified_at": now.isoformat(), "deadline": (now + timedelta(hours=rh)).isoformat(), "reminders": [],
              "extended": False, "created_at": now.isoformat()}
        await self.db.redrafts.insert_one(dict(rd))
        await self.db.credit_transactions.insert_one({"id": self.uid(), "user_id": artist["id"], "type": "redraft", "reason": label,
                                                      "campaign_id": draft.get("campaign_id"), "redraft_id": rd["id"],
                                                      "purchased_credits_added": -purchased, "bonus_credits_added": -bonus,
                                                      "amount_inr": 0, "status": "held", "created_at": self.now_iso()})
        await self.db.campaign_drafts.update_one({"id": draft["id"]}, {"$set": {"original_credit_cost": q["original_credit_cost"]}})
        if rd["creator_user_id"]:
            await self._notify(rd["creator_user_id"], "redraft_requested", rd, amount=f"₹{rd['creator_inr']:,.0f}",
                               date=f"{now + timedelta(hours=rh):%d %b %Y, %H:%M}")
        return rd

    async def refund(self, rd: Dict, status: str, reason: str):
        res = await self.db.redrafts.update_one({"id": rd["id"], "status": {"$in": list(OPEN)}}, {"$set": {"status": status, "closed_reason": reason, "closed_at": self.now_iso()}})
        if not res.modified_count:
            return False
        pf = rd["paid_from"]
        await self.db.artist_wallets.update_one({"user_id": rd["artist_id"]}, {"$inc": {"bonus_credits": pf["bonus"], "purchased_credits": pf["purchased"]}})
        await self.db.credit_transactions.update_one({"redraft_id": rd["id"], "type": "redraft"}, {"$set": {"status": "refunded"}})
        await self.db.credit_transactions.insert_one({"id": self.uid(), "user_id": rd["artist_id"], "type": "redraft_refund", "reason": f"Re-draft refund — {rd['campaign_name']}",
                                                      "redraft_id": rd["id"], "purchased_credits_added": pf["purchased"], "bonus_credits_added": pf["bonus"],
                                                      "amount_inr": 0, "status": "completed", "created_at": self.now_iso()})
        await self.db.campaign_drafts.update_one({"id": rd["draft_id"], "status": "edit_requested"}, {"$set": {"status": "approved", "approved_at": self.now_iso(), "live_reminders_sent": [], "no_post_flagged_at": None, "review_due_at": None, "redraft_due_at": None, "updated_at": self.now_iso()}})
        return True

    async def on_delivered(self, draft_id: str):
        await self.db.redrafts.update_one({"draft_id": draft_id, "status": {"$in": list(OPEN)}}, {"$set": {"status": "delivered", "delivered_at": self.now_iso()}})

    async def on_approved(self, draft: Dict):
        rds = await self.db.redrafts.find({"draft_id": draft["id"], "status": "delivered"}, {"_id": 0}).to_list(10)
        for rd in rds:
            if not rd.get("creator_user_id"):
                await self.db.redrafts.update_one({"id": rd["id"]}, {"$set": {"status": "approved_no_account"}})
                continue
            res = await self.db.redrafts.update_one({"id": rd["id"], "status": "delivered"}, {"$set": {"status": "paid", "paid_at": self.now_iso()}})
            if res.modified_count:
                await self.cw.adjust(rd["creator_user_id"], "earnings", rd["creator_inr"], f"Re-draft — {rd['campaign_name']}",
                                     campaign_id=rd.get("campaign_id") or "", campaign_label=rd["campaign_name"], source="redraft",
                                     request_id=rd["id"])
                await self.db.credit_transactions.update_one({"redraft_id": rd["id"], "type": "redraft"}, {"$set": {"status": "completed"}})

    async def sweep(self):
        """Deadline reminders and missed flags live in the promo sweep; a missed paid re-draft is refunded only if the artist cancels."""
        return


def build_redraft_router(db, require_role, uid, now_iso, rd: Redrafts):
    r = APIRouter(prefix="/api")
    creator = require_role("creator")
    finance = require_admin_role(require_role, "owner", "finance")
    ops = require_admin_role(require_role, "owner", "manager")
    seen_runs = set()

    async def _mine(rid: str, user: Dict) -> Dict:
        d = await db.redrafts.find_one({"id": rid, "creator_user_id": user["id"]}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Re-draft not found")
        return d

    @r.get("/creator/redrafts")
    async def my_redrafts(user: Dict = Depends(creator)):
        return await db.redrafts.find({"creator_user_id": user["id"]}, {"_id": 0, "paid_from": 0, "company_credits": 0, "credits": 0, "creator_credits": 0,
                                                                       "original_credit_cost": 0, "rates": 0, "inr_per_credit": 0}).sort("created_at", -1).to_list(100)

    @r.post("/creator/redrafts/{rid}/accept")
    async def accept(rid: str, user: Dict = Depends(creator)):
        d = await _mine(rid, user)
        res = await db.redrafts.update_one({"id": d["id"], "status": "awaiting_creator"}, {"$set": {"status": "accepted", "accepted_at": now_iso()}})
        if not res.modified_count:
            raise HTTPException(400, "This re-draft can't be accepted now")
        return {"ok": True}

    @r.post("/creator/redrafts/{rid}/decline")
    async def decline(rid: str, data: ReasonIn, user: Dict = Depends(creator)):
        d = await _mine(rid, user)
        if not await rd.refund(d, "declined", data.reason.strip()[:300] or "Declined by creator"):
            raise HTTPException(400, "This re-draft can't be declined now")
        await rd._notify(d["artist_id"], "redraft_declined_artist", d, credits=d["credits"])
        await db.admin_alerts.insert_one({"id": uid(), "type": "redraft_declined_replacement", "redraft_id": d["id"], "campaign_id": d.get("campaign_id"), "at": now_iso()})
        return {"ok": True}

    @r.post("/creator/redrafts/{rid}/more-time")
    async def more_time(rid: str, data: ReasonIn, user: Dict = Depends(creator)):
        d = await _mine(rid, user)
        if d["status"] not in OPEN or d.get("extended") or d.get("extension_request"):
            raise HTTPException(400, "More time can only be asked for once")
        if not data.reason.strip():
            raise HTTPException(400, "Please give a reason")
        await db.redrafts.update_one({"id": rid}, {"$set": {"extension_request": {"reason": data.reason.strip()[:300], "at": now_iso()}}})
        return {"ok": True}

    @r.get("/admin/redrafts")
    async def queue(user: Dict = Depends(require_role("admin"))):
        rows = await db.redrafts.find({}, {"_id": 0}).sort("deadline", 1).to_list(500)
        now = _now()
        for x in rows:
            x["hours_left"] = round((datetime.fromisoformat(x["deadline"]) - now).total_seconds() / 3600, 1) if x["status"] in OPEN else None
        return rows

    @r.post("/admin/redrafts/{rid}/extend")
    async def extend(rid: str, data: ExtendIn, user: Dict = Depends(ops)):
        d = await db.redrafts.find_one({"id": rid}, {"_id": 0})
        if not d or d["status"] not in OPEN:
            raise HTTPException(400, "Only open re-drafts can be extended")
        if d.get("extended"):
            raise HTTPException(400, "This re-draft has already been extended once")
        if not (1 <= data.days <= 14) or not data.note.strip():
            raise HTTPException(400, "Give 1–14 days and a note")
        new = (datetime.fromisoformat(d["deadline"]) + timedelta(days=data.days)).isoformat()
        await db.redrafts.update_one({"id": rid}, {"$set": {"deadline": new, "extended": True, "extension": {"days": data.days, "note": data.note.strip()[:300], "by": user["id"], "at": now_iso()}, "reminders": []}})
        await db.campaign_drafts.update_one({"id": d["draft_id"]}, {"$set": {"redraft_due_at": new, "redraft_reminders": [], "redraft_missed_at": None}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "redraft_extended", "by": user["id"], "redraft_id": rid, "days": data.days, "note": data.note, "at": now_iso()})
        await rd._notify(d["artist_id"], "redraft_extended_artist", d, date=new[:16].replace("T", " "))
        if d.get("creator_user_id"):
            await rd._notify(d["creator_user_id"], "redraft_extended_creator", d, date=new[:16].replace("T", " "))
        return {"ok": True, "deadline": new}

    @r.post("/artist/campaign-drafts/{did}/cancel-redraft")
    async def artist_cancel_redraft(did: str, user: Dict = Depends(require_role("artist"))):
        dr = await db.campaign_drafts.find_one({"id": did, "artist_id": user["id"]}, {"_id": 0, "redraft_missed_at": 1})
        d = await db.redrafts.find_one({"draft_id": did, "artist_id": user["id"], "status": {"$in": list(OPEN)}}, {"_id": 0})
        if not dr or not d:
            raise HTTPException(404, "No open paid re-draft on this draft")
        if not dr.get("redraft_missed_at"):
            raise HTTPException(400, "You can cancel once the re-draft deadline has passed.")
        if not await rd.refund(d, "cancelled_by_artist", "Missed the re-draft deadline"):
            raise HTTPException(400, "This re-draft can't be cancelled now")
        await db.creator_reliability.insert_one({"id": uid(), "creator_id": d.get("creator_user_id"), "kind": "redraft_missed", "redraft_id": d["id"], "at": now_iso()})
        await db.campaign_drafts.update_one({"id": did}, {"$set": {"redraft_due_at": None}})
        if d.get("creator_user_id"):
            await rd._notify(d["creator_user_id"], "redraft_expired_creator", d)
        return {"ok": True, "credits": d["credits"]}

    @r.get("/admin/redraft-settings")
    async def get_settings(user: Dict = Depends(require_role("admin"))):
        return {"redraft": await rd.settings()}

    @r.put("/admin/redraft-settings")
    async def put_settings(data: RedraftSettingsIn, user: Dict = Depends(finance)):
        if not (0 < data.percent <= 100) or abs(data.creator_share + data.company_share - 100) > 0.001 or not (0 <= data.max_paid <= 10) or not (1 <= data.window_days <= 30):
            raise HTTPException(400, "Percent 1–100, creator + company share must equal 100, max 0–10, window 1–30 days")
        await db.settings.update_one({"id": "redraft_settings"}, {"$set": data.model_dump()}, upsert=True)
        await db.admin_audit_log.insert_one({"id": uid(), "action": "redraft_settings_changed", "by": user["id"], **data.model_dump(), "at": now_iso()})
        return await rd.settings()

    @r.post("/cron/redrafts")
    async def cron(request: Request):
        # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or not hmac.compare_digest(auth[7:], os.environ["WEBHOOK_CRON_SECRET"]):
            raise HTTPException(401, "Unauthorized")
        run = request.headers.get("X-Webhook-Id", "")
        if run and run in seen_runs:
            return {"ok": True, "duplicate": True}
        if run:
            seen_runs.add(run)
        asyncio.create_task(rd.sweep())
        return {"ok": True}

    return r
