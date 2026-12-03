import asyncio
import csv
import io
import logging
import os
import secrets
from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from notifications import notify

logger = logging.getLogger(__name__)

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
DEFAULTS = {"enabled": True, "new_user_credits": 0, "referrer_credits": 50, "monthly_cap": 20,
            "blocked_services": ["influencer_marketing", "pages_network"], "expiry_enabled": False, "expiry_days": None}
SERVICE_KEYS = {"influencer_marketing": "Influencer Marketing", "pages_network": "Pages", "show_bookings": "Show Bookings"}
STATUSES = ["signed_up", "pending_review", "earned", "rejected", "reversed"]
FLAG_LABELS = {"same_ip": "Same IP as referrer", "same_device": "Same device as referrer", "monthly_cap": "Over monthly cap"}


def site_url() -> str:
    return os.environ["SITE_URL"].rstrip("/")


def norm_email(e: str) -> str:
    local, _, dom = (e or "").lower().strip().partition("@")
    local = local.split("+")[0]
    if dom in ("gmail.com", "googlemail.com"):
        local, dom = local.replace(".", ""), "gmail.com"
    return f"{local}@{dom}"


def client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    return xff.split(",")[0].strip() if xff else (request.client.host if request.client else "")


def device_id(request: Request) -> str:
    return (request.headers.get("x-device-id") or "")[:64]


def month_start() -> str:
    return datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()


def first_name(n: str) -> str:
    return ((n or "").strip().split(" ") or [""])[0][:40] or "Someone"


class SettingsIn(BaseModel):
    enabled: bool
    new_user_credits: int
    referrer_credits: int
    monthly_cap: int
    blocked_services: list = ["influencer_marketing", "pages_network"]
    expiry_enabled: bool = False
    expiry_days: Optional[int] = None

class AdjustIn(BaseModel):
    email: str
    amount: int
    note: str


class NoteIn(BaseModel):
    note: str = ""


class RefundIn(BaseModel):
    note: str
    kind: str = "refund"


class Referrals:
    def __init__(self, db, uid, now_iso):
        self.db, self.uid, self.now_iso = db, uid, now_iso

    async def settings(self) -> Dict:
        d = await self.db.settings.find_one({"id": "referral"}, {"_id": 0}) or {}
        return {k: d.get(k, v) for k, v in DEFAULTS.items()}

    async def _new_code(self) -> str:
        while True:
            c = "".join(secrets.choice(ALPHABET) for _ in range(8))
            if not await self.db.users.find_one({"referral_code": c}, {"_id": 1}):
                return c

    async def ensure_code(self, user_id: str) -> str:
        u = await self.db.users.find_one({"id": user_id}, {"_id": 0, "referral_code": 1, "role": 1})
        if not u or u.get("role") == "creator":
            return ""
        if u.get("referral_code"):
            return u["referral_code"]
        code = await self._new_code()
        await self.db.users.update_one({"id": user_id, "referral_code": {"$in": [None, ""]}}, {"$set": {"referral_code": code}})
        u = await self.db.users.find_one({"id": user_id}, {"_id": 0, "referral_code": 1})
        return (u or {}).get("referral_code") or code

    async def backfill(self):
        await self.db.users.create_index("referral_code", unique=True, partialFilterExpression={"referral_code": {"$type": "string"}})
        await self.db.users.update_many({"role": "creator", "referral_code": {"$exists": True}}, {"$unset": {"referral_code": ""}})
        async for u in self.db.users.find({"role": {"$ne": "creator"}, "$or": [{"referral_code": {"$exists": False}}, {"referral_code": None}]}, {"_id": 0, "id": 1}):
            await self.ensure_code(u["id"])
        async for u in self.db.users.find({"email_norm": {"$exists": False}, "email": {"$type": "string"}}, {"_id": 0, "id": 1, "email": 1}):
            await self.db.users.update_one({"id": u["id"]}, {"$set": {"email_norm": norm_email(u["email"])}})

    def signup_meta(self, email: str, request: Request) -> Dict:
        return {"email_norm": norm_email(email), "signup_ip": client_ip(request), "device_id": device_id(request)}

    async def validate(self, code: str, email: str, phone: str, exclude_id: str = ""):
        code = (code or "").strip().upper()
        if not code:
            return None
        s = await self.settings()
        if not s["enabled"]:
            raise HTTPException(400, "The referral program is paused right now. Remove the referral code to continue.")
        ref = await self.db.users.find_one({"referral_code": code, "role": {"$ne": "creator"}}, {"_id": 0, "password_hash": 0})
        if not ref:
            raise HTTPException(400, "That referral code doesn't exist. Check it, or leave the field empty.")
        en = norm_email(email)
        if ref["id"] == exclude_id or norm_email(ref.get("email", "")) == en or (phone and ref.get("phone") == phone):
            raise HTTPException(400, "You can't use your own referral code.")
        q = {"$or": [{"email_norm": en}] + ([{"phone": phone}, {"whatsapp": phone}] if phone else [])}
        if exclude_id:
            q["id"] = {"$ne": exclude_id}
        if await self.db.users.find_one(q, {"_id": 1}):
            raise HTTPException(400, "This phone number or email is already linked to another account, so a referral code can't be applied. Remove the code to continue.")
        prior = {"$or": [{"referred_email_norm": en}] + ([{"referred_phone": phone}] if phone else [])}
        if await self.db.referrals.find_one(prior, {"_id": 1}):
            raise HTTPException(400, "This person has already been referred once. Remove the referral code to continue.")
        return ref, s

    async def attach(self, user: Dict, ref: Dict, s: Dict, request: Request):
        ip, dev = client_ip(request), device_id(request)
        flags = []
        if ip and ip in {ref.get("signup_ip"), ref.get("last_ip")}:
            flags.append("same_ip")
        if dev and dev in {ref.get("device_id"), ref.get("last_device_id")}:
            flags.append("same_device")
        doc = {
            "id": self.uid(), "code": ref["referral_code"],
            "referrer_id": ref["id"], "referrer_name": ref.get("name") or "", "referrer_email": ref.get("email") or "",
            "referred_id": user["id"], "referred_name": user.get("name") or "", "referred_first_name": first_name(user.get("name")),
            "referred_email": user["email"], "referred_email_norm": norm_email(user["email"]), "referred_phone": user.get("phone") or "",
            "status": "pending_review" if flags else "signed_up", "flags": flags,
            "welcome_credits": s["new_user_credits"], "referrer_credits": s["referrer_credits"],
            "welcome_paid": False, "referrer_paid": False, "purchased": False,
            "signup_ip": ip, "device_id": dev, "created_at": self.now_iso(),
        }
        await self.db.referrals.insert_one(doc)
        await self.db.users.update_one({"id": user["id"]}, {"$set": {"referred_by": ref["id"], "referred_by_code": doc["code"]}})
        if ref.get("email"):
            asyncio.create_task(notify(ref["id"], "referral_signup", {"friend": doc["referred_first_name"], "code": doc["code"], "credits": doc["referrer_credits"]}))
        if user.get("email_verified"):
            await self.on_verified(user["id"])

    async def _credit(self, user_id: str, amount: int, kind: str, note: str, rid: str = "") -> int:
        await self.db.artist_wallets.update_one({"user_id": user_id}, {"$inc": {"bonus_credits": amount}}, upsert=True)
        await self.db.credit_transactions.insert_one({
            "id": self.uid(), "user_id": user_id, "type": kind, "package_name": note,
            "purchased_credits_added": 0, "bonus_credits_added": amount, "status": "paid",
            "referral_id": rid, "note": note, "created_at": self.now_iso()})
        w = await self.db.artist_wallets.find_one({"user_id": user_id}, {"_id": 0}) or {}
        return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))

    async def on_verified(self, user_id: str):
        r = await self.db.referrals.find_one({"referred_id": user_id}, {"_id": 0})
        if not r:
            return
        res = await self.db.referrals.update_one({"id": r["id"], "welcome_paid": False, "status": {"$in": ["signed_up", "earned"]}},
                                                 {"$set": {"welcome_paid": True, "welcome_paid_at": self.now_iso()}})
        if not res.modified_count:
            return
        n = r["welcome_credits"]
        if not n:
            return
        bal = await self._credit(user_id, n, "referral_welcome", f"Welcome credits (referred by {r['code']})", r["id"])
        await notify(user_id, "referral_welcome_credits", {"credits": n, "code": r["code"], "balance": bal})

    async def on_purchase(self, user_id: str, session_id: str):
        r = await self.db.referrals.find_one({"referred_id": user_id, "purchased": False}, {"_id": 0})
        if not r:
            return
        res = await self.db.referrals.update_one({"id": r["id"], "purchased": False},
                                                 {"$set": {"purchased": True, "purchase_session_id": session_id, "purchased_at": self.now_iso()}})
        if not res.modified_count or r["status"] != "signed_up":
            return
        s = await self.settings()
        paid = await self.db.referrals.count_documents({"referrer_id": r["referrer_id"], "referrer_paid": True, "referrer_paid_at": {"$gte": month_start()}})
        if paid >= s["monthly_cap"]:
            await self.db.referrals.update_one({"id": r["id"]}, {"$set": {"status": "pending_review"}, "$addToSet": {"flags": "monthly_cap"}})
            return
        await self._pay_referrer(r["id"])

    async def _pay_referrer(self, rid: str):
        res = await self.db.referrals.update_one({"id": rid, "referrer_paid": False},
                                                 {"$set": {"referrer_paid": True, "status": "earned", "referrer_paid_at": self.now_iso()}})
        if not res.modified_count:
            return
        r = await self.db.referrals.find_one({"id": rid}, {"_id": 0})
        n = r["referrer_credits"]
        bal = await self._credit(r["referrer_id"], n, "referral_reward", f"Referral reward — {r['referred_first_name']}", rid)
        await notify(r["referrer_id"], "referral_credits_earned", {"friend": r["referred_first_name"], "credits": n, "balance": bal})

    async def reverse(self, rid: str, admin_id: str, note: str, kind: str):
        r = await self.db.referrals.find_one({"id": rid}, {"_id": 0})
        if not r:
            raise HTTPException(404, "Referral not found")
        if r.get("purchase_session_id"):
            await self.db.payment_transactions.update_one({"session_id": r["purchase_session_id"]}, {"$set": {"status": kind, "refunded_at": self.now_iso(), "refund_note": note}})
        res = await self.db.referrals.update_one({"id": rid, "referrer_paid": True, "status": "earned"},
                                                 {"$set": {"status": "reversed", "reversed_at": self.now_iso(), "reversed_by": admin_id, "reverse_note": note, "reverse_kind": kind}})
        if res.modified_count:
            await self._credit(r["referrer_id"], -r["referrer_credits"], "referral_reversal", f"Referral reversed ({kind}) — {note}", rid)
        else:
            await self.db.referrals.update_one({"id": rid, "status": {"$ne": "reversed"}}, {"$set": {"status": "rejected", "reverse_note": note, "reverse_kind": kind, "reviewed_by": admin_id, "reviewed_at": self.now_iso()}})
        await self.db.referral_log.insert_one({"id": self.uid(), "action": kind, "referral_id": rid, "admin_id": admin_id, "note": note,
                                               "amount": -r["referrer_credits"] if res.modified_count else 0, "created_at": self.now_iso()})


def _public(r: Dict) -> Dict:
    label = {"earned": "Earned", "reversed": "Reversed", "rejected": "Not eligible"}.get(r["status"])
    if not label:
        label = "Being checked" if r.get("purchased") else "Pending — your friend has not bought credits yet"
    return {"id": r["id"], "first_name": r["referred_first_name"], "signed_up_at": r["created_at"], "status": label}


def build_referral_router(db, require_role, get_current_user, refs: Referrals, now_iso, uid):
    r = APIRouter(prefix="/api")

    @r.get("/referrals/program")
    async def program():
        s = await refs.settings()
        return {k: s[k] for k in ("enabled", "new_user_credits", "referrer_credits", "blocked_services")}

    @r.get("/referrals/check")
    async def check(code: str = ""):
        s = await refs.settings()
        code = code.strip().upper()
        if not s["enabled"]:
            return {"valid": False, "message": "The referral program is paused right now."}
        ok = bool(code) and bool(await db.users.find_one({"referral_code": code, "role": {"$ne": "creator"}}, {"_id": 1}))
        return {"valid": ok, "code": code, "new_user_credits": s["new_user_credits"],
                "message": "" if ok else "That referral code doesn't exist."}

    @r.get("/referrals/me")
    async def me(request: Request, user: Dict = Depends(get_current_user)):
        if user.get("role") == "creator":
            raise HTTPException(403, "Not available for creator accounts")
        code = await refs.ensure_code(user["id"])
        await db.users.update_one({"id": user["id"]}, {"$set": {"last_ip": client_ip(request), "last_device_id": device_id(request)}})
        s = await refs.settings()
        rows = await db.referrals.find({"referrer_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(1000)
        earned = sum(x["referrer_credits"] for x in rows if x["status"] == "earned")
        return {"code": code, "settings": {k: s[k] for k in ("enabled", "new_user_credits", "referrer_credits", "blocked_services")},
                "blocked_labels": [SERVICE_KEYS.get(k, k.replace("_", " ").title()) for k in s["blocked_services"]],
                "stats": {"signed_up": len(rows), "bought": sum(1 for x in rows if x.get("purchased")), "credits_earned": earned},
                "referrals": [_public(x) for x in rows]}

    @r.get("/admin/referrals")
    async def admin_list(status: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                         user: Dict = Depends(require_role("admin"))):
        q: Dict = {}
        if status in STATUSES:
            q["status"] = status
        if date_from or date_to:
            q["created_at"] = {**({"$gte": date_from} if date_from else {}), **({"$lte": date_to + "T23:59:59.999999+00:00"} if date_to else {})}
        rows = await db.referrals.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)
        ms = month_start()
        given = await db.credit_transactions.aggregate([
            {"$match": {"type": {"$in": ["referral_welcome", "referral_reward", "referral_manual"]}, "created_at": {"$gte": ms}, "bonus_credits_added": {"$gt": 0}}},
            {"$group": {"_id": None, "t": {"$sum": "$bonus_credits_added"}}}]).to_list(1)
        log = await db.referral_log.find({}, {"_id": 0}).sort("created_at", -1).to_list(50)
        for x in rows:
            x["flag_labels"] = [FLAG_LABELS.get(f, f) for f in x.get("flags", [])]
            x["credits_paid"] = (x["welcome_credits"] if x.get("welcome_paid") else 0) + (x["referrer_credits"] if x["status"] == "earned" else 0)
        return {"referrals": rows, "log": log,
                "totals": {"referrals_this_month": await db.referrals.count_documents({"created_at": {"$gte": ms}}),
                           "credits_this_month": given[0]["t"] if given else 0,
                           "pending_review": await db.referrals.count_documents({"status": "pending_review"})}}

    async def _leaderboard(month: str):
        try:
            start = datetime.strptime(month, "%Y-%m").replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(400, "Month must look like 2026-10")
        end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
        s, e = start.isoformat(), end.isoformat()
        rows = await db.referrals.find({"$or": [{"created_at": {"$gte": s, "$lt": e}}, {"purchased_at": {"$gte": s, "$lt": e}},
                                                {"referrer_paid_at": {"$gte": s, "$lt": e}}]}, {"_id": 0}).to_list(10000)
        agg: Dict[str, Dict] = {}
        for x in rows:
            a = agg.setdefault(x["referrer_id"], {"referrer_id": x["referrer_id"], "signed_up": 0, "bought": 0, "credits_earned": 0})
            a["signed_up"] += s <= x["created_at"] < e
            a["bought"] += bool(x.get("purchased_at")) and s <= x["purchased_at"] < e
            if x["status"] == "earned" and x.get("referrer_paid_at") and s <= x["referrer_paid_at"] < e:
                a["credits_earned"] += x["referrer_credits"]
        users = {u["id"]: u for u in await db.users.find({"id": {"$in": list(agg)}}, {"_id": 0, "id": 1, "name": 1, "email": 1, "signup_path": 1, "describes": 1, "artist_roles": 1}).to_list(10000)}
        out = []
        for rid, a in agg.items():
            u = users.get(rid, {})
            biz = u.get("signup_path") == "business" or u.get("describes") == "business" or "label" in (u.get("artist_roles") or [])
            out.append({**a, "name": u.get("name") or "(deleted account)", "email": u.get("email") or "", "account_type": "Label / Business" if biz else "Artist"})
        out.sort(key=lambda r: (-r["credits_earned"], -r["bought"], -r["signed_up"]))
        return out

    @r.get("/admin/referrals/leaderboard")
    async def leaderboard(month: str, user: Dict = Depends(require_role("admin"))):
        return await _leaderboard(month)

    @r.get("/admin/referrals/leaderboard.csv")
    async def leaderboard_csv(month: str, user: Dict = Depends(require_role("admin"))):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Rank", "Name", "Email", "Account type", "Referrals signed up", "Referrals who bought", "Credits earned"])
        for i, x in enumerate(await _leaderboard(month), 1):
            w.writerow([i, x["name"], x["email"], x["account_type"], x["signed_up"], x["bought"], x["credits_earned"]])
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="referral-leaderboard-{month}.csv"'})

    @r.get("/admin/referrals/settings")
    async def get_settings(user: Dict = Depends(require_role("admin"))):
        return await refs.settings()

    @r.put("/admin/referrals/settings")
    async def put_settings(data: SettingsIn, user: Dict = Depends(require_role("admin"))):
        if not (0 <= data.new_user_credits <= 10000 and 0 <= data.referrer_credits <= 10000):
            raise HTTPException(400, "Credits must be between 0 and 10000")
        if not 1 <= data.monthly_cap <= 1000:
            raise HTTPException(400, "Monthly cap must be between 1 and 1000")
        if data.expiry_enabled and not (data.expiry_days and 1 <= data.expiry_days <= 3650):
            raise HTTPException(400, "Set the expiry in days (1 to 3650) before switching it on")
        data.blocked_services = [str(x).strip() for x in data.blocked_services if str(x).strip()][:30]
        await db.settings.update_one({"id": "referral"}, {"$set": {"id": "referral", **data.model_dump(), "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        return await refs.settings()

    @r.post("/admin/referrals/{rid}/approve")
    async def approve(rid: str, data: NoteIn, user: Dict = Depends(require_role("admin"))):
        res = await db.referrals.update_one({"id": rid, "status": "pending_review"},
                                            {"$set": {"status": "signed_up", "reviewed_by": user["id"], "reviewed_at": now_iso(), "review_note": data.note}})
        if not res.modified_count:
            raise HTTPException(400, "Only referrals pending review can be approved")
        x = await db.referrals.find_one({"id": rid}, {"_id": 0})
        u = await db.users.find_one({"id": x["referred_id"]}, {"_id": 0, "email_verified": 1})
        if u and u.get("email_verified") is not False:
            await refs.on_verified(x["referred_id"])
        if x.get("purchased"):
            await refs._pay_referrer(rid)
        await db.referral_log.insert_one({"id": uid(), "action": "approve", "referral_id": rid, "admin_id": user["id"], "note": data.note, "amount": 0, "created_at": now_iso()})
        return {"ok": True}

    @r.post("/admin/referrals/{rid}/reject")
    async def reject(rid: str, data: NoteIn, user: Dict = Depends(require_role("admin"))):
        res = await db.referrals.update_one({"id": rid, "status": "pending_review"},
                                            {"$set": {"status": "rejected", "reviewed_by": user["id"], "reviewed_at": now_iso(), "review_note": data.note}})
        if not res.modified_count:
            raise HTTPException(400, "Only referrals pending review can be rejected")
        await db.referral_log.insert_one({"id": uid(), "action": "reject", "referral_id": rid, "admin_id": user["id"], "note": data.note, "amount": 0, "created_at": now_iso()})
        return {"ok": True}

    @r.post("/admin/referrals/{rid}/payment-refunded")
    async def refunded(rid: str, data: RefundIn, user: Dict = Depends(require_role("admin"))):
        if not data.note.strip():
            raise HTTPException(400, "A note is required")
        if data.kind not in ("refund", "chargeback"):
            raise HTTPException(400, "Invalid type")
        await refs.reverse(rid, user["id"], data.note.strip(), data.kind)
        return {"ok": True}

    @r.get("/admin/referrals/account")
    async def account(email: str = "", user_id: str = "", user: Dict = Depends(require_role("admin"))):
        q = {"id": user_id} if user_id else {"email": email.strip().lower()}
        target = await db.users.find_one(q, {"_id": 0, "id": 1, "name": 1, "email": 1})
        if not target:
            raise HTTPException(404, "No account with that email")
        w = await db.artist_wallets.find_one({"user_id": target["id"]}, {"_id": 0}) or {}
        tx = await db.credit_transactions.find({"user_id": target["id"], "bonus_credits_added": {"$nin": [0, None]}},
                                               {"_id": 0, "type": 1, "note": 1, "package_name": 1, "bonus_credits_added": 1, "purchased_credits_added": 1,
                                                "referral_id": 1, "campaign_id": 1, "order_id": 1, "created_at": 1}).sort("created_at", -1).to_list(500)
        return {"user": target, "purchased_credits": int(w.get("purchased_credits", 0)), "referral_credits": int(w.get("bonus_credits", 0)), "history": tx}

    @r.post("/admin/referrals/adjust")
    async def adjust(data: AdjustIn, user: Dict = Depends(require_role("admin"))):
        note = data.note.strip()
        if not note:
            raise HTTPException(400, "A note is required")
        if data.amount == 0 or abs(data.amount) > 10000:
            raise HTTPException(400, "Enter a non-zero amount up to 10000")
        target = await db.users.find_one({"email": data.email.strip().lower()}, {"_id": 0, "id": 1})
        if not target:
            raise HTTPException(404, "No account with that email")
        kind = "referral_manual" if data.amount > 0 else "referral_manual_reversal"
        bal = await refs._credit(target["id"], data.amount, kind, f"Manual referral adjustment — {note}")
        await db.referral_log.insert_one({"id": uid(), "action": "manual_credit" if data.amount > 0 else "manual_reversal", "user_email": data.email.strip().lower(),
                                          "admin_id": user["id"], "note": note, "amount": data.amount, "created_at": now_iso()})
        return {"ok": True, "balance": bal}

    return r
