import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import HTTPException, Request

from referral_routes import client_ip, device_id, norm_email

logger = logging.getLogger(__name__)

WALLETS = ("earnings", "bonus")
CUR_BY_COUNTRY = {"IN": "INR", "AE": "AED", "GB": "GBP", "US": "USD", "CA": "CAD", "AU": "AUD", "NZ": "NZD"}
SYMBOL = {"INR": "₹", "AED": "AED ", "GBP": "£", "USD": "$", "CAD": "CA$", "AUD": "A$", "NZD": "NZ$"}
# key, label, detail, default INR magnitude, sign, auto-detectable later
RULES = [
    ("on_time", "Posted on time", "Per reel.", 100, 1, True),
    ("hd", "Delivered in clear HD (1080p+)", "Per reel.", 50, 1, True),
    ("brief", "Followed the brief and guidelines", "Correct audio, correct tags and mentions, correct hook. Per reel.", 100, 1, False),
    ("original", "Original concept, not a copy", "Awarded by our team, not automatic. Per reel.", 150, 1, False),
    ("kept_live", "Kept the post live for the full agreed period", "Per reel.", 100, 1, True),
    ("streak", "Five campaigns delivered on time in a row", "Streak bonus.", 500, 1, True),
    ("late", "Posted late", "Deduction.", 100, -1, True),
    ("deleted_early", "Deleted the post before the agreed period ended", "Deduction.", 250, -1, True),
    ("wrong_audio", "Wrong audio or missing tags", "Deduction.", 100, -1, False),
]
RULE_MAP = {r[0]: r for r in RULES}
DEFAULTS = {
    "enabled": True, "welcome_inr": 1000, "threshold_inr": 5000, "min_withdraw_inr": 500, "auto_credit_earnings": False, "max_bonus_inr": 50000,
    "rules": {r[0]: r[3] for r in RULES},
    "rates": {"USD": 0.0107, "GBP": 0.0084, "AED": 0.0392, "CAD": 0.0148, "AUD": 0.0164, "NZD": 0.0180},
}


def fmt(amount: float, cur: str) -> str:
    return f"{SYMBOL.get(cur, cur + ' ')}{round(amount):,}"


class CreatorWallet:
    def __init__(self, db, uid, now_iso, admin_email: str = ""):
        self.db, self.uid, self.now_iso, self.admin_email = db, uid, now_iso, admin_email

    async def settings(self) -> Dict:
        d = await self.db.settings.find_one({"id": "creator_bonus"}, {"_id": 0}) or {}
        out = {k: d.get(k, v) for k, v in DEFAULTS.items()}
        out["rules"] = {**DEFAULTS["rules"], **(d.get("rules") or {})}
        out["rates"] = {**DEFAULTS["rates"], **(d.get("rates") or {})}
        out["rates_updated_at"] = d.get("rates_updated_at")
        return out

    def rules_view(self, s: Dict):
        return [{"key": k, "label": label, "detail": detail, "amount_inr": s["rules"][k] * sign, "auto_capable": auto}
                for k, label, detail, _, sign, auto in RULES]

    async def wallet(self, creator_id: str) -> Dict:
        w = await self.db.creator_wallets.find_one({"user_id": creator_id}, {"_id": 0})
        if not w or "currency" not in w:
            u = await self.db.users.find_one({"id": creator_id}, {"_id": 0, "country": 1})
            cur = CUR_BY_COUNTRY.get((u or {}).get("country") or "", "INR")
            base = {f"{x}_{y}": 0 for x in WALLETS for y in ("inr", "local", "processing_inr", "processing_local")}
            await self.db.creator_wallets.update_one({"user_id": creator_id}, {"$set": {"currency": cur, **base, "available": 0, "pending": 0, "total_earned": 0},
                                                                              "$setOnInsert": {"id": self.uid(), "created_at": self.now_iso()}}, upsert=True)
            w = await self.db.creator_wallets.find_one({"user_id": creator_id}, {"_id": 0})
        return w

    async def rate_for(self, cur: str, s: Optional[Dict] = None) -> float:
        if cur == "INR":
            return 1.0
        s = s or await self.settings()
        return float(s["rates"].get(cur) or 0) or 1.0

    async def _log(self, creator_id, wallet, kind, amount_inr, amount_local, cur, rate, reason, **kw):
        w = await self.db.creator_wallets.find_one({"user_id": creator_id}, {"_id": 0})
        row = {"id": self.uid(), "creator_id": creator_id, "wallet": wallet, "kind": kind,
               "amount_inr": round(amount_inr, 4), "amount_local": round(amount_local, 4), "currency": cur, "rate": rate,
               "reason": reason, "reason_key": kw.get("reason_key", ""), "campaign_id": kw.get("campaign_id", ""),
               "campaign_label": kw.get("campaign_label", ""), "note": kw.get("note", ""), "source": kw.get("source", "manual"),
               "by_id": kw.get("by_id", ""), "by_name": kw.get("by_name", ""), "request_id": kw.get("request_id", ""), "adjustment_id": kw.get("adjustment_id", ""),
               "balance_after_local": round(w.get(f"{wallet}_local", 0), 4), "processing_after_local": round(w.get(f"{wallet}_processing_local", 0), 4),
               "created_at": self.now_iso()}
        await self.db.creator_wallet_ledger.insert_one(dict(row))
        return row

    async def bonus_earned_inr(self, creator_id: str) -> float:
        rows = await self.db.creator_wallet_ledger.aggregate([{"$match": {"creator_id": creator_id, "wallet": "bonus", "kind": "credit"}},
                                                              {"$group": {"_id": None, "t": {"$sum": "$amount_inr"}}}]).to_list(1)
        return float(rows[0]["t"]) if rows else 0.0

    async def adjust(self, creator_id: str, wallet: str, amount_inr: float, reason: str, **kw) -> Dict:
        """Credit/debit a wallet by an INR amount, converted at today's locked rate. Never goes below zero."""
        if wallet not in WALLETS or not reason:
            raise HTTPException(400, "Every balance change needs a reason")
        if wallet == "bonus" and amount_inr > 0:
            room = float((await self.settings())["max_bonus_inr"]) - await self.bonus_earned_inr(creator_id)
            if room <= 0:
                raise HTTPException(409, "This creator has reached the maximum bonus")
            amount_inr = min(amount_inr, room)
        w = await self.wallet(creator_id)
        cur = w["currency"]
        rate = await self.rate_for(cur)
        local = amount_inr * rate
        for _ in range(5):
            bal_l, bal_i = w.get(f"{wallet}_local", 0), w.get(f"{wallet}_inr", 0)
            if local < 0 and -local > bal_l:
                local, amount_inr = -bal_l, -bal_i
            if local == 0 and amount_inr == 0:
                raise HTTPException(400, "Balance is already zero — nothing to deduct")
            inc = {f"{wallet}_local": local, f"{wallet}_inr": amount_inr}
            if wallet == "earnings" and amount_inr > 0:
                inc["total_earned"] = local
            res = await self.db.creator_wallets.update_one({"user_id": creator_id, f"{wallet}_local": bal_l}, {"$inc": inc})
            if res.modified_count:
                await self._sync_legacy(creator_id)
                return await self._log(creator_id, wallet, "credit" if amount_inr > 0 else "debit", amount_inr, local, cur, rate, reason, **kw)
            w = await self.wallet(creator_id)
        raise HTTPException(409, "Balance changed, please retry")

    async def _sync_legacy(self, creator_id: str):
        w = await self.db.creator_wallets.find_one({"user_id": creator_id}, {"_id": 0})
        await self.db.creator_wallets.update_one({"user_id": creator_id}, {"$set": {"available": round(w.get("earnings_local", 0), 2), "pending": round(w.get("earnings_processing_local", 0), 2)}})

    async def hold(self, creator_id: str, wallet: str, amount_local: float, request_id: str) -> float:
        w = await self.wallet(creator_id)
        bal_l, bal_i = w.get(f"{wallet}_local", 0), w.get(f"{wallet}_inr", 0)
        inr = bal_i * (amount_local / bal_l) if bal_l else 0
        res = await self.db.creator_wallets.update_one(
            {"user_id": creator_id, f"{wallet}_local": {"$gte": amount_local - 1e-6}},
            {"$inc": {f"{wallet}_local": -amount_local, f"{wallet}_inr": -inr, f"{wallet}_processing_local": amount_local, f"{wallet}_processing_inr": inr}})
        if not res.modified_count:
            raise HTTPException(400, "Amount is more than your available balance")
        await self._sync_legacy(creator_id)
        await self._log(creator_id, wallet, "hold", -inr, -amount_local, w["currency"], 0, "Withdrawal requested — moved to Processing", source="system", request_id=request_id)
        return inr

    async def release(self, req: Dict, reason: str, by: Dict):
        await self.db.creator_wallets.update_one({"user_id": req["creator_id"]}, {"$inc": {
            f"{req['wallet']}_local": req["amount_local"], f"{req['wallet']}_inr": req["amount_inr"],
            f"{req['wallet']}_processing_local": -req["amount_local"], f"{req['wallet']}_processing_inr": -req["amount_inr"]}})
        await self._sync_legacy(req["creator_id"])
        await self._log(req["creator_id"], req["wallet"], "release", req["amount_inr"], req["amount_local"], req["currency"], 0, reason,
                        source="system", request_id=req["id"], by_id=by.get("id", ""), by_name=by.get("name", ""))

    async def settle(self, req: Dict, by: Dict):
        await self.db.creator_wallets.update_one({"user_id": req["creator_id"]}, {"$inc": {
            f"{req['wallet']}_processing_local": -req["amount_local"], f"{req['wallet']}_processing_inr": -req["amount_inr"]}})
        await self._sync_legacy(req["creator_id"])
        await self._log(req["creator_id"], req["wallet"], "paid", 0, 0, req["currency"], 0, f"Paid out — ref {req.get('reference', '')}",
                        source="system", request_id=req["id"], by_id=by.get("id", ""), by_name=by.get("name", ""))

    async def notify(self, user_id: str, event: str, data: Optional[Dict] = None):
        from notifications import notify
        await notify(user_id, event, data)

    # ---- earnings ----
    async def credit_earning(self, creator_id: str, amount_inr: float, campaign_id: str, campaign_label: str, note: str, source: str, by: Dict, earned_on: str = ""):
        row = await self.adjust(creator_id, "earnings", amount_inr, f"Campaign earnings — {campaign_label or 'campaign'}", campaign_id=campaign_id,
                                campaign_label=campaign_label, note=note, source=source, by_id=by.get("id", ""), by_name=by.get("name", ""), reason_key="earning")
        if earned_on:
            await self.db.creator_wallet_ledger.update_one({"id": row["id"]}, {"$set": {"earned_on": earned_on}})
        return row

    async def on_deliverable_approved(self, draft: Dict):
        s = await self.settings()
        creator_id = draft.get("creator_user_id")
        fee = draft.get("agreed_fee") or draft.get("fee") or 0
        if not s["auto_credit_earnings"] or not creator_id or not fee:
            return
        if await self.db.creator_wallet_ledger.find_one({"campaign_id": draft.get("campaign_id") or draft["id"], "creator_id": creator_id, "reason_key": "earning", "source": "auto"}):
            return
        await self.credit_earning(creator_id, float(fee), draft.get("campaign_id") or draft["id"], draft.get("song_name") or draft.get("title") or "", "Added automatically on approval", "auto", {"name": "System"})

    # ---- welcome bonus (signup hooks) ----
    async def check_signup(self, email: str, phone: str, request: Request, exclude_id: str = "") -> Dict:
        en = norm_email(email)
        dup = {"$or": [{"email_norm": en}] + ([{"phone": phone}, {"whatsapp": phone}] if phone else [])}
        if exclude_id:
            dup["id"] = {"$ne": exclude_id}
        prior = {"$or": [{"email_norm": en}] + ([{"phone": phone}] if phone else [])}
        if await self.db.users.find_one(dup, {"_id": 1}) or await self.db.creator_bonuses.find_one(prior, {"_id": 1}):
            return {"blocked": "Phone number or email matches an existing account"}
        ip, dev = client_ip(request), device_id(request)
        ors = ([{"signup_ip": ip}, {"last_ip": ip}] if ip else []) + ([{"device_id": dev}, {"last_device_id": dev}] if dev else [])
        flags = []
        if ors:
            q = {"role": "creator", "$or": ors}
            if exclude_id:
                q["id"] = {"$ne": exclude_id}
            o = await self.db.users.find_one(q, {"_id": 0, "signup_ip": 1, "last_ip": 1, "device_id": 1, "last_device_id": 1})
            if o:
                if ip and ip in {o.get("signup_ip"), o.get("last_ip")}:
                    flags.append("Same IP as another creator")
                if dev and dev in {o.get("device_id"), o.get("last_device_id")}:
                    flags.append("Same device as another creator")
        return {"flags": flags}

    async def on_verified(self, user_id: str):
        u = await self.db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
        if not u or u.get("role") != "creator" or "bonus_check" not in u:
            return
        s = await self.settings()
        if not s["enabled"] or await self.db.creator_bonuses.find_one({"user_id": user_id}, {"_id": 1}):
            return
        chk = u["bonus_check"] or {}
        status = "blocked" if chk.get("blocked") else ("pending_review" if chk.get("flags") else "credited")
        doc = {"id": self.uid(), "user_id": user_id, "name": u.get("name") or "", "email": u.get("email") or "",
               "email_norm": norm_email(u.get("email") or ""), "phone": u.get("phone") or "", "amount_inr": s["welcome_inr"],
               "status": status, "flags": chk.get("flags") or ([chk["blocked"]] if chk.get("blocked") else []), "created_at": self.now_iso()}
        await self.db.creator_bonuses.insert_one(doc)
        if status == "credited":
            await self.pay_welcome(doc)

    async def pay_welcome(self, b: Dict):
        row = await self.adjust(b["user_id"], "bonus", b["amount_inr"], "Welcome bonus", reason_key="welcome", source="system", by_name="System")
        await self.db.creator_bonuses.update_one({"id": b["id"]}, {"$set": {"status": "credited", "ledger_id": row["id"], "credited_at": self.now_iso()}})
        await self.notify(b["user_id"], "welcome_bonus_added", {"amount": fmt(row["amount_local"], row["currency"])})

    async def admin_alert(self, event: str, data: Dict):
        if self.admin_email:
            from notifications import notify
            await notify({"email": self.admin_email, "name": "Team"}, event, data)


def hours_since(iso: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 3600


def in_hours(h: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=h)).isoformat()
