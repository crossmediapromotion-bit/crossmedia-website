import base64
import hashlib
import io
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict

import jwt
import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from admin_team_routes import require_admin_role

ISSUER = "Cross Media Networks"
MAX_FAILS, LOCK_MIN = 5, 15


class CodeIn(BaseModel):
    code: str


class VerifyIn(BaseModel):
    challenge_token: str
    code: str


def _h(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").replace(" ", "").upper().encode()).hexdigest()


def _new_codes():
    codes = [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(10)]
    return codes, [_h(c) for c in codes]


def _qr(uri: str) -> str:
    buf = io.BytesIO()
    qrcode.make(uri, box_size=6, border=2).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def build_two_factor_router(db, require_role, uid, now_iso, create_token, clean, jwt_secret, jwt_alg):
    r = APIRouter(prefix="/api")
    admin = require_role("admin")
    owner = require_admin_role(require_role, "owner")

    def challenge_for(user: Dict) -> Dict:
        tok = jwt.encode({"sub": user["id"], "type": "2fa", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, jwt_secret, algorithm=jwt_alg)
        return {"two_factor_required": True, "challenge_token": tok}

    def _totp_ok(user: Dict, secret: str, code: str) -> int:
        code = code.strip().replace(" ", "")
        if not (code.isdigit() and len(code) == 6):
            return 0
        t = pyotp.TOTP(secret)
        now = datetime.now(timezone.utc)
        for off in (0, -1, 1):
            step = int(now.timestamp() // 30) + off
            if t.at(now + timedelta(seconds=30 * off)) == code and step > (user.get("totp_last_step") or 0):
                return step
        return 0

    async def _check_lock(user_id: str):
        since = (datetime.now(timezone.utc) - timedelta(minutes=LOCK_MIN)).isoformat()
        if await db.twofa_attempts.count_documents({"user_id": user_id, "at": {"$gte": since}}) >= MAX_FAILS:
            raise HTTPException(429, f"Too many wrong codes. Try again in {LOCK_MIN} minutes.")

    async def _fail(user_id: str):
        await db.twofa_attempts.insert_one({"user_id": user_id, "at": datetime.now(timezone.utc).isoformat()})

    async def _verify_any(user: Dict, code: str, allow_recovery: bool) -> str:
        await _check_lock(user["id"])
        step = _totp_ok(user, user.get("totp_secret") or "", code)
        if step:
            await db.users.update_one({"id": user["id"]}, {"$set": {"totp_last_step": step}})
            return "totp"
        if allow_recovery:
            res = await db.users.update_one({"id": user["id"], "recovery_codes": _h(code)}, {"$pull": {"recovery_codes": _h(code)}})
            if res.modified_count:
                await db.admin_audit_log.insert_one({"id": uid(), "action": "2fa_recovery_code_used", "by": user["id"], "at": now_iso()})
                return "recovery"
        await _fail(user["id"])
        raise HTTPException(400, "That code didn't work")

    async def _full(user: Dict) -> Dict:
        return await db.users.find_one({"id": user["id"]}, {"_id": 0})

    @r.get("/auth/2fa/status")
    async def status(user: Dict = Depends(admin)):
        u = await _full(user)
        return {"enabled": bool(u.get("totp_enabled")), "codes_left": len(u.get("recovery_codes") or [])}

    @r.post("/auth/2fa/setup")
    async def setup(user: Dict = Depends(admin)):
        u = await _full(user)
        if u.get("totp_enabled"):
            raise HTTPException(400, "Two-factor is already on")
        secret = pyotp.random_base32()
        await db.users.update_one({"id": user["id"]}, {"$set": {"totp_pending_secret": secret}})
        uri = pyotp.TOTP(secret).provisioning_uri(name=u["email"], issuer_name=ISSUER)
        return {"secret": secret, "otpauth_uri": uri, "qr": _qr(uri)}

    @r.post("/auth/2fa/enable")
    async def enable(data: CodeIn, user: Dict = Depends(admin)):
        u = await _full(user)
        if u.get("totp_enabled") or not u.get("totp_pending_secret"):
            raise HTTPException(400, "Start setup first")
        await _check_lock(u["id"])
        step = _totp_ok(u, u["totp_pending_secret"], data.code)
        if not step:
            await _fail(u["id"])
            raise HTTPException(400, "That code didn't work. Check your phone's clock and try the newest code.")
        codes, hashes = _new_codes()
        await db.users.update_one({"id": u["id"]}, {"$set": {"totp_enabled": True, "totp_secret": u["totp_pending_secret"], "totp_last_step": step,
                                                            "recovery_codes": hashes, "totp_enabled_at": now_iso()}, "$unset": {"totp_pending_secret": ""}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "2fa_enabled", "by": u["id"], "at": now_iso()})
        return {"recovery_codes": codes}

    @r.post("/auth/2fa/recovery-codes")
    async def regenerate(data: CodeIn, user: Dict = Depends(admin)):
        u = await _full(user)
        if not u.get("totp_enabled"):
            raise HTTPException(400, "Two-factor is off")
        await _verify_any(u, data.code, allow_recovery=False)
        codes, hashes = _new_codes()
        await db.users.update_one({"id": u["id"]}, {"$set": {"recovery_codes": hashes}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "2fa_recovery_codes_regenerated", "by": u["id"], "at": now_iso()})
        return {"recovery_codes": codes}

    @r.post("/auth/2fa/disable")
    async def disable(data: CodeIn, user: Dict = Depends(admin)):
        u = await _full(user)
        if not u.get("totp_enabled"):
            raise HTTPException(400, "Two-factor is off")
        await _verify_any(u, data.code, allow_recovery=False)
        await db.users.update_one({"id": u["id"]}, {"$set": {"totp_enabled": False}, "$unset": {"totp_secret": "", "recovery_codes": "", "totp_last_step": ""}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "2fa_disabled", "by": u["id"], "at": now_iso()})
        return {"ok": True}

    @r.post("/auth/2fa/verify")
    async def verify(data: VerifyIn, response: Response):
        try:
            p = jwt.decode(data.challenge_token, jwt_secret, algorithms=[jwt_alg])
        except jwt.PyJWTError:
            raise HTTPException(401, "Your sign-in timed out. Enter your password again.")
        if p.get("type") != "2fa":
            raise HTTPException(401, "Invalid sign-in step")
        u = await db.users.find_one({"id": p["sub"]}, {"_id": 0})
        if not u or not u.get("totp_enabled"):
            raise HTTPException(401, "Invalid sign-in step")
        method = await _verify_any(u, data.code, allow_recovery=True)
        token = create_token(u["id"], u["role"])
        response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600 * 24 * 7, path="/")
        left = len(u.get("recovery_codes") or []) - (1 if method == "recovery" else 0)
        return {"access_token": token, "user": clean(dict(u)), "method": method, "recovery_codes_left": left}

    @r.post("/admin/team/{user_id}/reset-2fa")
    async def owner_reset(user_id: str, user: Dict = Depends(owner)):
        if user_id == user["id"]:
            raise HTTPException(400, "Use your own recovery codes or turn two-factor off in Security")
        res = await db.users.update_one({"id": user_id, "role": "admin"}, {"$set": {"totp_enabled": False}, "$unset": {"totp_secret": "", "recovery_codes": "", "totp_last_step": "", "totp_pending_secret": ""}})
        if not res.matched_count:
            raise HTTPException(404, "Admin not found")
        await db.admin_audit_log.insert_one({"id": uid(), "action": "2fa_reset_by_owner", "by": user["id"], "target": user_id, "at": now_iso()})
        return {"ok": True}

    return r, challenge_for
