"""Owner-only manual balance adjustments. Never an invoice, never a purchase."""
from datetime import datetime, timedelta, timezone
from typing import Dict, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from admin_team_routes import require_admin_role

IST = timezone(timedelta(hours=5, minutes=30))
ARTIST = {"purchased": ("purchased_credits", "purchased_credits_added", "Purchased credits"),
          "referral": ("bonus_credits", "bonus_credits_added", "Referral credits")}
CREATOR = {"earnings": "Earnings balance", "bonus": "Bonus balance"}


class AdjustIn(BaseModel):
    balance: str = ""
    direction: Literal["add", "deduct"]
    amount: float
    reason: str = ""
    confirm: bool = False
    idem_key: str = ""


def note_for(direction: str, reason: str) -> str:
    return f"{'Added' if direction == 'add' else 'Deducted'} by admin — {reason}"


def _artist_row(t: Dict) -> Dict:
    adj = t.get("type") == "adjustment"
    return {"id": t["id"], "at": t.get("created_at"), "type": "ADJUSTMENT" if adj else (t.get("type") or "").replace("_", " ").upper(),
            "details": t.get("note") or t.get("package_name") or t.get("reason") or "",
            "change": (t.get("purchased_credits_added") or 0) + (t.get("bonus_credits_added") or 0),
            "amount_inr": None if adj else t.get("amount_inr"), "status": None if adj else t.get("status")}


def _creator_row(x: Dict) -> Dict:
    adj = x.get("source") == "adjustment"
    return {"id": x["id"], "at": x.get("created_at"), "type": "ADJUSTMENT" if adj else f"{x.get('wallet', '')} {x.get('kind', '')}".upper(),
            "details": x.get("reason") or "", "change": x.get("amount_inr"), "wallet": x.get("wallet"), "amount_inr": None, "status": None}


def build_balance_adjust_router(db, require_role, uid, now_iso, cw):
    r = APIRouter(prefix="/api")
    owner = require_admin_role(require_role, "owner")

    async def _account(aid: str) -> Dict:
        u = await db.users.find_one({"id": aid}, {"_id": 0, "id": 1, "name": 1, "email": 1, "role": 1})
        if not u or u.get("role") not in ("artist", "enterprise", "creator"):
            raise HTTPException(404, "Account not found")
        return u

    async def _balances(u: Dict) -> Dict:
        if u["role"] == "creator":
            w = await cw.wallet(u["id"])
            return {k: round(float(w.get(f"{k}_inr", 0)), 2) for k in CREATOR}
        w = await db.artist_wallets.find_one({"user_id": u["id"]}, {"_id": 0}) or {}
        return {k: int(w.get(v[0], 0)) for k, v in ARTIST.items()}

    @r.get("/admin/accounts/{aid}/balances")
    async def balances(aid: str, user: Dict = Depends(owner)):
        u = await _account(aid)
        creator = u["role"] == "creator"
        if creator:
            rows = [_creator_row(x) for x in await db.creator_wallet_ledger.find({"creator_id": aid}, {"_id": 0}).sort("created_at", -1).to_list(50)]
        else:
            rows = [_artist_row(t) for t in await db.credit_transactions.find({"user_id": aid}, {"_id": 0, "rates": 0}).sort("created_at", -1).to_list(50)]
        return {"account": u, "unit": "inr" if creator else "credits", "balances": await _balances(u),
                "labels": CREATOR if creator else {k: v[2] for k, v in ARTIST.items()}, "history": rows}

    @r.post("/admin/accounts/{aid}/adjust")
    async def adjust(aid: str, data: AdjustIn, user: Dict = Depends(owner)):
        u = await _account(aid)
        creator = u["role"] == "creator"
        reason = data.reason.strip()[:500]
        if not reason:
            raise HTTPException(400, "Type a reason for this adjustment")
        if data.balance not in (CREATOR if creator else ARTIST):
            raise HTTPException(400, "Choose which balance to adjust")
        amt = round(float(data.amount), 2)
        if not creator:
            if amt != int(amt):
                raise HTTPException(400, "Credits must be a whole number")
            amt = int(amt)
        if amt <= 0:
            raise HTTPException(400, "Enter an amount above zero")
        sign = 1 if data.direction == "add" else -1
        before = (await _balances(u))[data.balance]
        after = round(before + sign * amt, 2) if creator else before + sign * amt
        if after < 0:
            raise HTTPException(400, f"Cannot deduct more than the current balance ({before:,})")
        if creator and data.balance == "bonus" and sign > 0:
            room = float((await cw.settings())["max_bonus_inr"]) - await cw.bonus_earned_inr(aid)
            if amt > room:
                raise HTTPException(409, f"The bonus cap leaves room for ₹{max(0, room):,.2f} only")
        preview = {"account_id": aid, "account_name": u.get("name"), "account_email": u.get("email"), "account_role": u["role"],
                   "balance": data.balance, "balance_label": (CREATOR[data.balance] if creator else ARTIST[data.balance][2]),
                   "direction": data.direction, "amount": amt, "unit": "inr" if creator else "credits",
                   "before": before, "after": after, "reason": reason}
        if not data.confirm:
            return preview
        key = data.idem_key.strip()[:80]
        if not key:
            raise HTTPException(400, "Missing confirmation key")
        now = now_iso()
        rec = {"id": uid(), "idem_key": key, **preview, "by_id": user["id"], "by_name": user.get("name"), "by_email": user.get("email"),
               "at": now, "status": "processing"}
        try:
            await db.balance_adjustments.insert_one(dict(rec))
        except DuplicateKeyError:
            return await db.balance_adjustments.find_one({"idem_key": key}, {"_id": 0, "idem_key": 0})
        note = note_for(data.direction, reason)
        try:
            if creator:
                row = await cw.adjust(aid, data.balance, sign * amt, note, reason_key="admin_adjustment", source="adjustment",
                                      by_id=user["id"], by_name="Cross Media", adjustment_id=rec["id"])
                after = round(before + row["amount_inr"], 2)
            else:
                field, txfield, _ = ARTIST[data.balance]
                await db.artist_wallets.update_one({"user_id": aid}, {"$setOnInsert": {"purchased_credits": 0, "bonus_credits": 0}}, upsert=True)
                await db.artist_wallets.update_one({"user_id": aid, field: {"$exists": False}}, {"$set": {field: 0}})
                res = await db.artist_wallets.update_one({"user_id": aid, field: before}, {"$inc": {field: sign * amt}})
                if not res.modified_count:
                    raise HTTPException(409, "The balance changed. Please review the adjustment again.")
                other = "bonus_credits_added" if txfield == "purchased_credits_added" else "purchased_credits_added"
                await db.credit_transactions.insert_one({"id": uid(), "user_id": aid, "type": "adjustment", txfield: sign * amt, other: 0,
                                                         "amount_inr": None, "status": None, "note": note, "package_name": note,
                                                         "adjustment_id": rec["id"], "created_at": now})
        except Exception:
            await db.balance_adjustments.delete_one({"id": rec["id"], "status": "processing"})
            raise
        await db.balance_adjustments.update_one({"id": rec["id"]}, {"$set": {"status": "done", "after": after}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "balance_adjustment", "by": user["id"], "by_email": user.get("email"),
                                             "account_id": aid, "account_name": u.get("name"), "balance": data.balance, "direction": data.direction,
                                             "amount": amt, "unit": preview["unit"], "reason": reason, "before": before, "after": after,
                                             "adjustment_id": rec["id"], "at": now})
        return {**preview, "after": after, "id": rec["id"], "status": "done", "at": now}

    @r.get("/admin/adjustments/summary")
    async def summary(user: Dict = Depends(owner)):
        n = datetime.now(IST)
        start = n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
        rows = await db.balance_adjustments.find({"status": "done", "direction": "add", "at": {"$gte": start}},
                                                 {"_id": 0, "unit": 1, "amount": 1, "account_id": 1}).to_list(10000)
        cr = [x for x in rows if x["unit"] == "credits"]
        inr = [x for x in rows if x["unit"] == "inr"]
        return {"month": n.strftime("%B %Y"), "credits": sum(x["amount"] for x in cr), "credit_accounts": len({x["account_id"] for x in cr}),
                "creator_inr": round(sum(x["amount"] for x in inr), 2), "creator_accounts": len({x["account_id"] for x in inr})}

    return r


async def ensure_indexes(db):
    await db.balance_adjustments.create_index("idem_key", unique=True)
