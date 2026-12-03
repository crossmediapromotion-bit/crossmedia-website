"""Two-bucket artist wallet: purchased credits (usable everywhere) and referral credits (bonus_credits, blocked on some services)."""
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import HTTPException

DEFAULT_BLOCKED = ["influencer_marketing", "pages_network"]
LABELS = {"influencer_marketing": "Influencer Marketing", "pages_network": "Pages", "show_bookings": "Show Bookings", "legal_consultation": "Connect to a Lawyer"}
REFERRAL_TYPES = ["referral_welcome", "referral_reward", "referral_manual", "referral_reversal", "referral_expired"]
BLOCK_MSG = "Referral credits cannot be used for Influencer Marketing or Pages."


def labels(keys) -> list:
    return [LABELS.get(k, k.replace("_", " ").title()) for k in keys]


async def block_message(db) -> str:
    names = labels((await settings(db))["blocked_services"])
    return f"Referral credits cannot be used for {' or '.join(names)}." if names else ""


async def settings(db) -> Dict:
    d = await db.settings.find_one({"id": "referral"}, {"_id": 0}) or {}
    return {"blocked_services": d.get("blocked_services", DEFAULT_BLOCKED), "expiry_enabled": bool(d.get("expiry_enabled", False)),
            "expiry_days": d.get("expiry_days")}


async def is_blocked(db, service: str) -> bool:
    return service in (await settings(db))["blocked_services"]


async def balances(db, user_id: str) -> Dict:
    w = await db.artist_wallets.find_one({"user_id": user_id}, {"_id": 0}) or {}
    return {"purchased": int(w.get("purchased_credits", 0)), "referral": int(w.get("bonus_credits", 0))}


def plan(bal: Dict, restricted: int, flexible: int) -> Dict:
    ref = min(bal["referral"], flexible)
    purchased = restricted + flexible - ref
    return {"restricted": restricted, "flexible": flexible, "referral": ref, "purchased": purchased,
            "ok": purchased <= bal["purchased"], "short": max(0, purchased - bal["purchased"])}


async def preview(db, user_id: str, restricted: int, flexible: int) -> Dict:
    bal = await balances(db, user_id)
    return {**plan(bal, restricted, flexible), "balance": bal}


async def charge(db, user_id: str, restricted: int, flexible: int) -> Dict:
    """Atomically take referral credits first on the flexible part, purchased credits for the rest."""
    for _ in range(6):
        w = await db.artist_wallets.find_one({"user_id": user_id}, {"_id": 0}) or {}
        bal = {"purchased": int(w.get("purchased_credits", 0)), "referral": int(w.get("bonus_credits", 0))}
        p = plan(bal, restricted, flexible)
        if not p["ok"]:
            if restricted and bal["referral"]:
                raise HTTPException(402, f"{await block_message(db)} You need {p['short']} more purchased credits.")
            raise HTTPException(402, f"You need {p['short']} more credits.")
        res = await db.artist_wallets.update_one(
            {"user_id": user_id, "purchased_credits": w.get("purchased_credits", 0), "bonus_credits": w.get("bonus_credits", 0)},
            {"$inc": {"purchased_credits": -p["purchased"], "bonus_credits": -p["referral"]}})
        if res.modified_count:
            return {"referral": p["referral"], "purchased": p["purchased"]}
    raise HTTPException(409, "Your wallet changed while paying. Please try again.")


async def refund(db, user_id: str, split: Optional[Dict], amount: int, already: Optional[Dict] = None) -> Dict:
    """Return credits to the bucket they came from. Partial refunds return the referral part first."""
    split = split or {"referral": 0, "purchased": amount}
    already = already or {"referral": 0, "purchased": 0}
    ref_left = max(0, int(split.get("referral", 0)) - int(already.get("referral", 0)))
    pur_left = max(0, int(split.get("purchased", 0)) - int(already.get("purchased", 0)))
    if amount > ref_left + pur_left:
        raise HTTPException(400, "Refund is larger than what is left on this order")
    ref = min(ref_left, amount)
    back = {"referral": ref, "purchased": amount - ref}
    await db.artist_wallets.update_one({"user_id": user_id}, {"$inc": {"bonus_credits": back["referral"], "purchased_credits": back["purchased"]}})
    return back


def add_split(a: Optional[Dict], b: Dict) -> Dict:
    a = a or {"referral": 0, "purchased": 0}
    return {"referral": int(a.get("referral", 0)) + b["referral"], "purchased": int(a.get("purchased", 0)) + b["purchased"]}


async def log_tx(db, uid, now_iso, user_id: str, kind: str, split: Dict, sign: int, note: str, **ref):
    await db.credit_transactions.insert_one({"id": uid(), "user_id": user_id, "type": kind, "purchased_credits_added": sign * int(split.get("purchased", 0)),
                                             "bonus_credits_added": sign * int(split.get("referral", 0)), "status": "completed",
                                             "note": note, "package_name": note, "created_at": now_iso(), **ref})


async def expire_referral(db, uid, now_iso):
    """When expiry is switched on: oldest referral credits are spent first, so anything above the unexpired grants has expired."""
    s = await settings(db)
    if not s["expiry_enabled"] or not s["expiry_days"]:
        return 0
    cutoff = (datetime.now(timezone.utc) - timedelta(days=int(s["expiry_days"]))).isoformat()
    n = 0
    async for w in db.artist_wallets.find({"bonus_credits": {"$gt": 0}}, {"_id": 0, "user_id": 1, "bonus_credits": 1}):
        fresh = await db.credit_transactions.aggregate([
            {"$match": {"user_id": w["user_id"], "type": {"$in": ["referral_welcome", "referral_reward", "referral_manual"]},
                        "bonus_credits_added": {"$gt": 0}, "created_at": {"$gte": cutoff}}},
            {"$group": {"_id": None, "t": {"$sum": "$bonus_credits_added"}}}]).to_list(1)
        over = int(w["bonus_credits"]) - (fresh[0]["t"] if fresh else 0)
        if over > 0:
            res = await db.artist_wallets.update_one({"user_id": w["user_id"], "bonus_credits": w["bonus_credits"]}, {"$inc": {"bonus_credits": -over}})
            if res.modified_count:
                n += 1
                await db.credit_transactions.insert_one({"id": uid(), "user_id": w["user_id"], "type": "referral_expired", "purchased_credits_added": 0,
                                                         "bonus_credits_added": -over, "status": "completed", "note": f"Referral credits expired after {s['expiry_days']} days",
                                                         "created_at": now_iso()})
    return n
