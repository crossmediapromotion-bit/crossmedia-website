"""Remove permanently (no history, Owner only, 7-day recycle bin) or archive (has history). Both free email, phone and Instagram handle."""
import math
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import admin_access as _acc

BIN_DAYS = 7
BIN_COLLS = ("influencers", "users", "people_log", "creator_discussion", "rate_change_requests", "creator_rejections", "creator_dup_dismissals", "creator_wallets", "notifications")


class KeysIn(BaseModel):
    keys: List[str]


class ApplyIn(BaseModel):
    keys: List[str]
    mode: str
    confirm: str = ""


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def build_creator_removal_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api/admin/people/creators/removal")
    admin = require_role("admin")

    def is_owner(user: Dict) -> bool:
        return _acc.norm_role(user.get("admin_role")) == "owner"

    async def resolve(key: str):
        kind, _, rid = key.partition(":")
        c = u = None
        if kind == "card":
            c = await db.influencers.find_one({"id": rid}, {"_id": 0})
            if c and c.get("creator_user_id"):
                u = await db.users.find_one({"id": c["creator_user_id"]}, {"_id": 0})
        elif kind == "acct":
            u = await db.users.find_one({"id": rid, "role": "creator"}, {"_id": 0})
            if u:
                c = await db.influencers.find_one({"creator_user_id": u["id"]}, {"_id": 0})
        if not (c or u) or (c or {}).get("archived") or (u or {}).get("archived"):
            raise HTTPException(404, "Creator not found")
        return c, u

    def ident(c, u) -> Dict:
        c, u = c or {}, u or {}
        h = (c.get("handle") or c.get("instagram") or u.get("instagram") or "").lstrip("@").strip()
        return {"name": c.get("name") or u.get("name") or "", "handle": h.lower(), "email": u.get("email") or c.get("contact_email") or "",
                "phone": u.get("phone") or c.get("contact_phone") or ""}

    async def history(c, u) -> Dict:
        ids = [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x]
        who = {"$or": [{"influencer_id": {"$in": ids}}, {"creator_user_id": {"$in": ids}}, {"creator_id": {"$in": ids}}]}
        uid_ = (u or {}).get("id") or "__none__"
        paid = 0.0
        for p in await db.creator_payments.find({"card_id": (c or {}).get("id") or "__none__"}, {"_id": 0, "amount": 1}).to_list(5000):
            paid += float(p.get("amount") or 0)
        for p in await db.payout_requests.find({"creator_id": uid_, "status": "paid"}, {"_id": 0, "amount_inr": 1}).to_list(5000):
            paid += float(p.get("amount_inr") or 0)
        for p in await db.creator_advances.find({"creator_id": uid_, "status": {"$in": ["paid", "recovered"]}}, {"_id": 0, "amount_inr": 1}).to_list(5000):
            paid += float(p.get("amount_inr") or 0)
        h = {"completed_promos": await db.campaign_drafts.count_documents({**who, "live.status": "verified"}),
             "promos": await db.campaign_drafts.count_documents(who),
             "campaigns": await db.campaign_assignments.count_documents(who),
             "earnings": await db.creator_wallet_ledger.count_documents({"creator_id": uid_}),
             "payments": await db.creator_payments.count_documents({"card_id": (c or {}).get("id") or "__none__"}),
             "advances": await db.creator_advances.count_documents({"creator_id": uid_}),
             "bonuses": await db.creator_bonuses.count_documents({"$or": [{"user_id": uid_}, {"creator_id": uid_}]}),
             "withdrawals": await db.payout_requests.count_documents({"creator_id": uid_}) + await db.withdrawals.count_documents({"creator_id": uid_}),
             "paid_inr": round(paid)}
        h["any"] = any(v for k, v in h.items() if k != "paid_inr") or paid > 0
        return h

    def why(h: Dict) -> str:
        parts = []
        if h["completed_promos"]:
            parts.append(f"{_plural(h['completed_promos'], 'completed promo')}")
        elif h["promos"]:
            parts.append(_plural(h["promos"], "promo"))
        if h["paid_inr"]:
            parts.append(f"₹{h['paid_inr']:,} paid")
        for k, w in (("campaigns", "campaign booking"), ("earnings", "earnings entry"), ("payments", "payment record"), ("advances", "advance"), ("bonuses", "bonus"), ("withdrawals", "withdrawal")):
            if h[k] and not (k == "payments" and h["paid_inr"]):
                parts.append(_plural(h[k], w).replace("entrys", "entries").replace("bonuss", "bonuses"))
        txt = ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]
        money = h["paid_inr"] or h["earnings"] or h["payments"] or h["advances"] or h["bonuses"] or h["withdrawals"]
        return f"This creator has {txt}. Archive instead — the {'payment' if money else 'promo'} records have to stay for our accounts."

    def queries(c, u, idn) -> Dict[str, Dict]:
        ids = [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x]
        keys = [f"card:{c['id']}" if c else "", f"acct:{u['id']}" if u else ""]
        rej = [{"card_id": {"$in": ids}}] + ([{"handle": {"$regex": f"^@?{re.escape(idn['handle'])}$", "$options": "i"}}] if idn["handle"] else [])
        return {"influencers": {"id": (c or {}).get("id") or "__none__"}, "users": {"id": (u or {}).get("id") or "__none__"},
                "people_log": {"keys": {"$in": ids}}, "creator_discussion": {"card_id": (c or {}).get("id") or "__none__"},
                "rate_change_requests": {"creator_id": (u or {}).get("id") or "__none__"}, "creator_rejections": {"$or": rej},
                "creator_dup_dismissals": {"pair": {"$regex": "|".join(re.escape(k) for k in keys if k)}},
                "creator_wallets": {"user_id": (u or {}).get("id") or "__none__"}, "notifications": {"user_id": (u or {}).get("id") or "__none__"}}

    async def deletes(c, u, idn) -> List[str]:
        q = queries(c, u, idn)
        out = ["Creator card — name, photo, Instagram, followers, rate, bio" if c else None,
               f"Sign-in account {idn['email']}" if u else None]
        for coll, label in (("people_log", "change-history entry"), ("creator_discussion", "rate discussion message"), ("rate_change_requests", "rate request"),
                            ("creator_rejections", "rejected-creator note")):
            n = await db[coll].count_documents(q[coll])
            if n:
                out.append(_plural(n, label).replace("entrys", "entries"))
        return [x for x in out if x]

    def confirm_text(items: List[Dict]) -> str:
        rm = [x for x in items if x["action"] == "remove"]
        if len(rm) == 1:
            return f"@{rm[0]['handle']}" if rm[0]["handle"] else rm[0]["name"]
        return f"REMOVE {len(rm)}" if rm else ""

    async def plan(keys: List[str], mode: str) -> List[Dict]:
        items = []
        for k in dict.fromkeys(keys):
            c, u = await resolve(k)
            idn, h = ident(c, u), await history(c, u)
            act = "archive" if (mode == "archive" or h["any"]) else "remove"
            items.append({"key": k, **idn, "action": act, "has_history": h["any"], "history": h, "why": why(h) if h["any"] else "",
                          "deletes": await deletes(c, u, idn) if not h["any"] else []})
        return items

    async def audit(user, action: str, c, u, extra: Dict):
        snap = {k: v for k, v in {**(u or {}), **(c or {})}.items() if k not in ("password_hash", "claim_token", "totp_secret", "recovery_codes")}
        idn = ident(c, u)
        await db.admin_actions.insert_one({"id": uid(), "kind": "action", "at": now_iso(), "by": user["id"], "by_name": user.get("name") or user.get("email"),
                                           "by_role": _acc.norm_role(user.get("admin_role")), "method": "POST", "path": "people/creators/removal", "section": "people",
                                           "action": action, "record_ids": [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x], "record_label": idn["name"],
                                           "changes": [{"field": f, "old": idn[f] or None, "new": None} for f in ("name", "handle", "email", "phone")]
                                           + [{"field": "followers", "old": (c or {}).get("followers") or (c or {}).get("imported_followers"), "new": None},
                                              {"field": "rate (₹)", "old": (c or {}).get("cost_inr"), "new": None}, {"field": "status", "old": (c or {}).get("catalogue_status"), "new": action}],
                                           "snapshot": snap, **extra})

    async def remove_one(user, key: str):
        c, u = await resolve(key)
        idn = ident(c, u)
        docs = {coll: await db[coll].find(q, {"_id": 0}).to_list(5000) for coll, q in queries(c, u, idn).items()}
        now = datetime.now(timezone.utc)
        bid = uid()
        await db.creator_bin.insert_one({"id": bid, **idn, "removed_at": now.isoformat(), "removed_by": user.get("name") or user.get("email"), "removed_by_id": user["id"],
                                         "purge_after": (now + timedelta(days=BIN_DAYS)).isoformat(), "docs": docs})
        for coll, q in queries(c, u, idn).items():
            await db[coll].delete_many(q)
        await audit(user, "Creator removed permanently", c, u, {"bin_id": bid})
        return idn["name"]

    async def archive_one(user, key: str):
        c, u = await resolve(key)
        idn = ident(c, u)
        now = now_iso()
        meta = {"at": now, "by": user.get("name") or user.get("email"), "by_id": user["id"]}
        if c:
            await db.influencers.update_one({"id": c["id"]}, {"$set": {"archived": {**meta, "identity": {k: c.get(k) for k in ("handle", "instagram", "contact_phone", "contact_email")}},
                                                                     "catalogue_status": "archived", "status": "archived", "handle": None, "instagram": None,
                                                                     "contact_phone": None, "contact_email": None}})
        if u:
            await db.users.update_one({"id": u["id"]}, {"$set": {"archived": {**meta, "identity": {k: u.get(k) for k in ("email", "phone", "whatsapp", "instagram")}},
                                                               "email": f"archived+{u['id']}@archived.invalid", "phone": None, "whatsapp": None, "instagram": None,
                                                               "sessions_cut_at": int(time.time()) + 1}})
        await db.creator_rejections.delete_many(queries(c, u, idn)["creator_rejections"])
        ids = [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x]
        await db.people_log.insert_one({"id": uid(), "keys": ids, "field": "archived", "old": None, "new": "Archived — sign-up details released, history kept", "by": meta["by"], "at": now})
        await audit(user, "Creator archived", c, u, {})
        return idn["name"]

    async def purge():
        await db.creator_bin.delete_many({"purge_after": {"$lte": datetime.now(timezone.utc).isoformat()}})

    @r.post("/plan")
    async def get_plan(data: KeysIn, mode: str = "remove", user: Dict = Depends(admin)):
        items = await plan(data.keys, mode)
        return {"owner": is_owner(user), "items": items, "remove_count": sum(x["action"] == "remove" for x in items),
                "archive_count": sum(x["action"] == "archive" for x in items), "confirm_text": confirm_text(items)}

    @r.post("/apply")
    async def apply(data: ApplyIn, user: Dict = Depends(admin)):
        if data.mode not in ("remove", "archive") or not data.keys:
            raise HTTPException(400, "Pick creators and an action")
        items = await plan(data.keys, data.mode)
        if any(x["action"] == "remove" for x in items):
            if not is_owner(user):
                raise HTTPException(403, "Only the Owner can remove a creator permanently. You can archive instead.")
            if data.confirm.strip().lower() != confirm_text(items).lower():
                raise HTTPException(400, f"Type {confirm_text(items)} to confirm permanent removal.")
        removed, archived = [], []
        for x in items:
            (removed if x["action"] == "remove" else archived).append(await (remove_one if x["action"] == "remove" else archive_one)(user, x["key"]))
        return {"removed": removed, "archived": archived}

    @r.get("/bin")
    async def bin_list(user: Dict = Depends(admin)):
        await purge()
        now = datetime.now(timezone.utc)
        rows = await db.creator_bin.find({}, {"_id": 0, "docs": 0}).sort("removed_at", -1).to_list(1000)
        for x in rows:
            x["days_left"] = max(0, math.ceil((datetime.fromisoformat(x["purge_after"]) - now).total_seconds() / 86400))
        return rows

    @r.post("/bin/{bid}/restore")
    async def restore(bid: str, user: Dict = Depends(admin)):
        if not is_owner(user):
            raise HTTPException(403, "Only the Owner can restore a removed creator.")
        await purge()
        b = await db.creator_bin.find_one({"id": bid}, {"_id": 0})
        if not b:
            raise HTTPException(404, "Not in the recycle bin — it may have passed 7 days and been deleted for good.")
        clash: Optional[str] = None
        if b["email"] and await db.users.find_one({"email": b["email"]}):
            clash = f"email {b['email']}"
        elif b["phone"] and await db.users.find_one({"$or": [{"phone": b["phone"]}, {"whatsapp": b["phone"]}]}):
            clash = f"phone {b['phone']}"
        elif b["handle"] and await db.influencers.find_one({"$or": [{"handle": {"$regex": f"^@?{re.escape(b['handle'])}$", "$options": "i"}},
                                                                    {"instagram": {"$regex": f"^@?{re.escape(b['handle'])}$", "$options": "i"}}]}):
            clash = f"Instagram @{b['handle']}"
        if clash:
            raise HTTPException(409, f"Cannot restore: someone has already signed up again with the same {clash}.")
        for coll, docs in (b.get("docs") or {}).items():
            if coll in BIN_COLLS and docs:
                await db[coll].insert_many([dict(d) for d in docs])
        await db.creator_bin.delete_one({"id": bid})
        u = (b["docs"].get("users") or [None])[0]
        c = (b["docs"].get("influencers") or [None])[0]
        await db.people_log.insert_one({"id": uid(), "keys": [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x], "field": "restored", "old": None,
                                        "new": "Restored from the recycle bin", "by": user.get("name") or user.get("email"), "at": now_iso()})
        await audit(user, "Creator restored from recycle bin", c, u, {})
        return {"ok": True, "card_id": (c or {}).get("id"), "account_id": (u or {}).get("id")}

    r.purge = purge
    return r
