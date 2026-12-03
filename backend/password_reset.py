"""Forgot password: one-use, 1-hour links; identical answer for every email; rate limited; every other session signed out after a change."""
import asyncio
import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from notifications import notify

SAME_MESSAGE = "If an account exists for that email, we have sent a reset link. Check your inbox and your spam folder."
LINK_MINUTES = 60
MIN_SECONDS = 1.2
IST = timezone(timedelta(hours=5, minutes=30))
COMMON = set("""123456 1234567 12345678 123456789 1234567890 password password1 password123 passw0rd qwerty qwerty123 qwertyuiop 111111 000000 123123
abc123 abcd1234 iloveyou admin admin123 welcome welcome1 letmein monkey dragon sunshine football baseball master superman batman 654321 666666
121212 7777777 88888888 asdfghjk asdfasdf zaq12wsx 1q2w3e4r 1qaz2wsx princess trustno1 starwars whatever shadow michael jessica charlie
india123 india@123 password@123 pass@123 test1234 changeme computer internet login hello123 freedom secret11 crossmedia""".split())


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def password_problem(p: str) -> str:
    if len(p) < 8:
        return "Use at least 8 characters."
    if p.lower() in COMMON or len(set(p)) <= 2:
        return "That password is too common. Pick something harder to guess."
    return ""


def _ip(request: Request) -> str:
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    return hops[-1] if hops else (request.client.host if request.client else "unknown")


class ForgotIn(BaseModel):
    email: str
    origin_url: str


class ResetIn(BaseModel):
    token: str
    password: str


def build_password_reset_router(db, hash_password, create_token, clean, uid, now_iso, two_factor_challenge=None):
    r = APIRouter(prefix="/api")
    tasks: set = set()

    async def _send(email: str, ip: str, origin: str):
        user = await db.users.find_one({"email": email}, {"_id": 0})
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        n_email = await db.password_reset_requests.count_documents({"email_hash": _h(email), "at": {"$gte": since}})
        n_ip = await db.password_reset_requests.count_documents({"ip": ip, "at": {"$gte": since}})
        await db.password_reset_requests.insert_one({"email_hash": _h(email), "ip": ip, "at": now_iso(), "sent": bool(user) and n_email < 3 and n_ip < 10})
        if not user or n_email >= 3 or n_ip >= 10:
            return
        if not user.get("password_hash"):
            await notify(user, "password_reset_google", {"link": f"{origin}/login"})
            return
        token = secrets.token_urlsafe(32)
        await db.password_reset_tokens.update_many({"user_id": user["id"], "used_at": None}, {"$set": {"used_at": "superseded"}})
        await db.password_reset_tokens.insert_one({"id": uid(), "user_id": user["id"], "token_hash": _h(token), "used_at": None, "created_at": now_iso(), "ip": ip,
                                                   "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=LINK_MINUTES)).isoformat()})
        await notify(user, "password_reset", {"link": f"{origin}/reset-password?token={token}"})

    @r.post("/auth/forgot-password")
    async def forgot(data: ForgotIn, request: Request):
        start = time.monotonic()
        u = urlparse(data.origin_url)
        email = data.email.strip().lower()[:200]
        ip = _ip(request)
        if u.scheme in ("http", "https") and u.netloc and "@" in email:
            t = asyncio.create_task(_send(email, ip, f"{u.scheme}://{u.netloc}"))
            tasks.add(t)
            t.add_done_callback(tasks.discard)
        await asyncio.sleep(max(0, MIN_SECONDS - (time.monotonic() - start)))
        return {"message": SAME_MESSAGE}

    async def _valid(token: str):
        rec = await db.password_reset_tokens.find_one({"token_hash": _h(token)}, {"_id": 0})
        if not rec:
            return None, "This reset link is not valid."
        if rec.get("used_at"):
            return None, "This reset link has already been used or a newer one was sent."
        if rec["expires_at"] < datetime.now(timezone.utc).isoformat():
            return None, "This reset link has expired. Links work for 1 hour."
        return rec, ""

    @r.get("/auth/reset-password/{token}")
    async def check(token: str):
        rec, why = await _valid(token)
        return {"valid": bool(rec), "reason": why}

    @r.post("/auth/reset-password")
    async def reset(data: ResetIn, request: Request, response: Response):
        rec, why = await _valid(data.token)
        if not rec:
            raise HTTPException(400, why)
        bad = password_problem(data.password)
        if bad:
            raise HTTPException(400, bad)
        res = await db.password_reset_tokens.update_one({"id": rec["id"], "used_at": None}, {"$set": {"used_at": now_iso()}})
        if res.modified_count != 1:
            raise HTTPException(400, "This reset link has already been used.")
        user = await db.users.find_one({"id": rec["user_id"]}, {"_id": 0})
        if not user:
            raise HTTPException(400, "This reset link is not valid.")
        cut = int(time.time()) + 1
        await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(data.password), "sessions_cut_at": cut, "password_changed_at": now_iso()}})
        await db.admin_sessions.update_many({"user_id": user["id"]}, {"$set": {"ended": True}})
        ip = _ip(request)
        if user.get("role") == "admin":
            await db.admin_audit_log.insert_one({"id": uid(), "action": "admin_password_reset", "target": user["email"], "by": user["id"], "by_name": user.get("name"), "ip": ip, "at": now_iso()})
        when = datetime.now(IST)
        await notify(user, "password_changed", {"when": f"{when.day} {when.strftime('%b')} at {when.strftime('%I:%M %p').lstrip('0')}"})
        if user.get("totp_enabled") and two_factor_challenge:
            return two_factor_challenge(user)
        await asyncio.sleep(1.05)
        token = create_token(user["id"], user["role"])
        response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600 * 24 * 7, path="/")
        return {"access_token": token, "user": clean(user)}

    return r
