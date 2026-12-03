from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from creator_wallet_core import RULE_MAP, CreatorWallet, fmt

OPEN = ["requested", "under_review", "approved"]


class SettingsIn(BaseModel):
    enabled: bool
    welcome_inr: float
    threshold_inr: float
    min_withdraw_inr: float
    auto_credit_earnings: bool
    rules: Dict[str, float]
    rates: Dict[str, float]
    max_bonus_inr: float = 50000


class BonusIn(BaseModel):
    rule_key: str
    amount_inr: float
    campaign_id: str = ""
    campaign_label: str = ""
    note: str = ""


class EarningIn(BaseModel):
    amount_inr: float
    campaign_id: str = ""
    campaign_label: str
    earned_on: str
    note: str


class NoteIn(BaseModel):
    note: str = ""


def _public_row(r: Dict) -> Dict:
    keep = ("id", "wallet", "kind", "amount_local", "currency", "reason", "campaign_label", "note", "source", "by_name", "created_at", "earned_on", "balance_after_local")
    return {k: r.get(k) for k in keep}


def build_creator_wallet_router(db, require_role, cw: CreatorWallet, now_iso):
    r = APIRouter(prefix="/api")

    async def _summary(creator_id: str) -> Dict:
        s = await cw.settings()
        w = await cw.wallet(creator_id)
        rate = await cw.rate_for(w["currency"], s)
        open_reqs = {x["wallet"]: x["id"] for x in await db.payout_requests.find({"creator_id": creator_id, "status": {"$in": OPEN}}, {"_id": 0, "wallet": 1, "id": 1}).to_list(10)}
        return {"currency": w["currency"], "rate": rate,
                "earnings": {"balance": w.get("earnings_local", 0), "processing": w.get("earnings_processing_local", 0), "open_request": open_reqs.get("earnings")},
                "bonus": {"balance": w.get("bonus_local", 0), "processing": w.get("bonus_processing_local", 0), "open_request": open_reqs.get("bonus")},
                "threshold": s["threshold_inr"] * rate, "min_withdraw": s["min_withdraw_inr"] * rate,
                "available": w.get("available", 0), "pending": w.get("pending", 0), "total_earned": w.get("total_earned", 0)}

    @r.get("/creator-bonus/program")
    async def program():
        s = await cw.settings()
        return {"enabled": s["enabled"], "welcome_inr": s["welcome_inr"], "threshold_inr": s["threshold_inr"], "rates": s["rates"]}

    @r.get("/creator/wallet")
    async def wallet(user: Dict = Depends(require_role("creator"))):
        return await _summary(user["id"])

    @r.get("/creator/ledger")
    async def ledger(wallet: Optional[str] = None, user: Dict = Depends(require_role("creator"))):
        q = {"creator_id": user["id"], "reason": {"$nin": ["", None]}}
        if wallet:
            q["wallet"] = wallet
        return [_public_row(x) for x in await db.creator_wallet_ledger.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)]

    @r.get("/creator/bonus-rules")
    async def bonus_rules(user: Dict = Depends(require_role("creator"))):
        s = await cw.settings()
        w = await cw.wallet(user["id"])
        rate = await cw.rate_for(w["currency"], s)
        earned = await cw.bonus_earned_inr(user["id"])
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        counts: Dict[str, int] = {}
        async for x in db.creator_wallet_ledger.find({"creator_id": user["id"], "wallet": "bonus", "kind": "credit", "created_at": {"$regex": f"^{month}"}}, {"_id": 0, "reason_key": 1}):
            k = x.get("reason_key") or ""
            if k in RULE_MAP:
                counts[k] = counts.get(k, 0) + 1
        progress = [{"key": k, "label": RULE_MAP[k][1], "count": n} for k, n in counts.items()]
        return {"currency": w["currency"], "enabled": s["enabled"], "welcome": s["welcome_inr"] * rate, "threshold": s["threshold_inr"] * rate,
                "min_withdraw": s["min_withdraw_inr"] * rate, "max_bonus": s["max_bonus_inr"] * rate,
                "earned_total": earned * rate, "cap_reached": earned >= s["max_bonus_inr"], "month_progress": progress}

    # ---- admin ----
    @r.get("/admin/creator-bonus/settings")
    async def get_settings(user: Dict = Depends(require_role("admin"))):
        s = await cw.settings()
        return {**s, "rule_list": cw.rules_view(s)}

    @r.put("/admin/creator-bonus/settings")
    async def put_settings(data: SettingsIn, user: Dict = Depends(require_role("admin"))):
        if min(data.welcome_inr, data.threshold_inr, data.min_withdraw_inr) < 0 or any(v < 0 for v in data.rules.values()):
            raise HTTPException(400, "Amounts can't be negative")
        if any(v <= 0 for v in data.rates.values()):
            raise HTTPException(400, "Every currency rate must be above zero")
        prev = await cw.settings()
        doc = {"id": "creator_bonus", **data.model_dump(), "rules": {k: v for k, v in data.rules.items() if k in RULE_MAP},
               "updated_at": now_iso(), "updated_by": user["id"]}
        doc["rates_updated_at"] = now_iso() if data.rates != prev["rates"] else prev.get("rates_updated_at")
        await db.settings.update_one({"id": "creator_bonus"}, {"$set": doc}, upsert=True)
        return await get_settings(user)

    @r.get("/admin/creator-wallets")
    async def creators(crossed: bool = False, q: str = "", user: Dict = Depends(require_role("admin"))):
        s = await cw.settings()
        uq: Dict = {"role": "creator"}
        if q:
            uq["$or"] = [{"name": {"$regex": q, "$options": "i"}}, {"email": {"$regex": q, "$options": "i"}}]
        users = await db.users.find(uq, {"_id": 0, "id": 1, "name": 1, "email": 1, "phone": 1, "country": 1, "profile_photo": 1, "photo_status": 1, "photo_removed_reason": 1}).sort("created_at", -1).to_list(2000)
        wallets = {w["user_id"]: w for w in await db.creator_wallets.find({"user_id": {"$in": [u["id"] for u in users]}}, {"_id": 0}).to_list(5000)}
        out = []
        for u in users:
            w = wallets.get(u["id"]) or {}
            cur = w.get("currency") or "INR"
            th = s["threshold_inr"] * (1.0 if cur == "INR" else s["rates"].get(cur, 1))
            row = {**u, "currency": cur, "earnings": w.get("earnings_local", 0), "earnings_processing": w.get("earnings_processing_local", 0),
                   "bonus": w.get("bonus_local", 0), "bonus_processing": w.get("bonus_processing_local", 0), "threshold": th}
            row["crossed"] = row["bonus"] >= th > 0
            if not crossed or row["crossed"]:
                out.append(row)
        return out

    @r.get("/admin/creator-wallets/{cid}/ledger")
    async def admin_ledger(cid: str, user: Dict = Depends(require_role("admin"))):
        return await db.creator_wallet_ledger.find({"creator_id": cid}, {"_id": 0}).sort("created_at", -1).to_list(1000)

    async def _creator(cid: str) -> Dict:
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "id": 1})
        if not u:
            raise HTTPException(404, "Creator not found")
        return u

    @r.post("/admin/creator-wallets/{cid}/bonus")
    async def award(cid: str, data: BonusIn, user: Dict = Depends(require_role("admin"))):
        await _creator(cid)
        if data.amount_inr <= 0:
            raise HTTPException(400, "Enter an amount above zero")
        if data.rule_key in RULE_MAP:
            _, label, _, _, sign, _ = RULE_MAP[data.rule_key]
        elif data.rule_key in ("other_award", "other_deduct"):
            if not data.note.strip():
                raise HTTPException(400, "Describe the reason in the note")
            label, sign = data.note.strip(), (1 if data.rule_key == "other_award" else -1)
        else:
            raise HTTPException(400, "Choose a reason")
        row = await cw.adjust(cid, "bonus", sign * data.amount_inr, label, reason_key=data.rule_key, campaign_id=data.campaign_id,
                              campaign_label=data.campaign_label.strip(), note=data.note.strip(), source="manual", by_id=user["id"], by_name=user.get("name") or "Admin")
        amt = fmt(abs(row["amount_local"]), row["currency"])
        word = "added to" if sign > 0 else "deducted from"
        await cw.notify(cid, "bonus_updated", {"amount": amt, "direction": word, "reason": label})
        return row

    @r.post("/admin/creator-wallets/{cid}/earnings")
    async def add_earning(cid: str, data: EarningIn, user: Dict = Depends(require_role("admin"))):
        await _creator(cid)
        if data.amount_inr <= 0:
            raise HTTPException(400, "Enter an amount above zero")
        if not data.campaign_label.strip() or not data.note.strip() or not data.earned_on:
            raise HTTPException(400, "Campaign, date and note are required")
        row = await cw.credit_earning(cid, data.amount_inr, data.campaign_id, data.campaign_label.strip(), data.note.strip(), "manual",
                                      {"id": user["id"], "name": user.get("name") or "Admin"}, data.earned_on)
        await cw.notify(cid, "earnings_added", {"amount": fmt(row['amount_local'], row['currency']), "campaign": data.campaign_label.strip()})
        return row

    @r.get("/admin/creator-bonuses")
    async def welcome_list(status: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        q = {"status": status} if status else {}
        return await db.creator_bonuses.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)

    @r.post("/admin/creator-bonuses/{bid}/approve")
    async def approve(bid: str, user: Dict = Depends(require_role("admin"))):
        b = await db.creator_bonuses.find_one({"id": bid, "status": "pending_review"}, {"_id": 0})
        if not b:
            raise HTTPException(400, "Only bonuses pending review can be approved")
        await cw.pay_welcome(b)
        return {"ok": True}

    @r.post("/admin/creator-bonuses/{bid}/revoke")
    async def revoke(bid: str, data: NoteIn, user: Dict = Depends(require_role("admin"))):
        note = data.note.strip()
        if not note:
            raise HTTPException(400, "A note is required")
        b = await db.creator_bonuses.find_one({"id": bid}, {"_id": 0})
        if not b or b["status"] not in ("credited", "pending_review"):
            raise HTTPException(400, "This bonus can't be revoked")
        if b["status"] == "credited":
            if await db.payout_requests.find_one({"creator_id": b["user_id"], "wallet": "bonus", "status": {"$nin": ["rejected", "cancelled"]}}, {"_id": 1}):
                raise HTTPException(400, "The bonus balance has already been withdrawn — it can't be revoked")
            await cw.adjust(b["user_id"], "bonus", -b["amount_inr"], f"Welcome bonus revoked — {note}", reason_key="welcome_revoked",
                            note=note, source="manual", by_id=user["id"], by_name=user.get("name") or "Admin")
            await cw.notify(b["user_id"], "welcome_bonus_revoked", {"reason": note})
        await db.creator_bonuses.update_one({"id": bid}, {"$set": {"status": "revoked", "revoke_note": note, "revoked_by": user["id"], "revoked_at": now_iso()}})
        return {"ok": True}

    return r
