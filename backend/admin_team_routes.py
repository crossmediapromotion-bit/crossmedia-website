import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

import admin_access as _acc
from notifications import notify

ADMIN_ROLES = _acc.ROLES
INVITE_HOURS = 48
IST = timezone(timedelta(hours=5, minutes=30))


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def require_admin_role(require_role, *roles):
    # Fine-grained access is enforced centrally (admin_access); legacy "manager" gates also admit Team Members.
    allowed = set(roles) | ({"team_member"} if "manager" in roles else set())

    async def _dep(user: Dict = Depends(require_role("admin"))):
        if _acc.norm_role(user.get("admin_role")) not in allowed:
            raise HTTPException(403, "Your admin role does not allow this")
        return user
    return _dep


class InviteIn(BaseModel):
    email: str
    name: str
    admin_role: str = "team_member"
    origin_url: str


class AcceptIn(BaseModel):
    token: str
    password: str


class AccessIn(BaseModel):
    admin_role: Optional[str] = None
    sections: Optional[List[str]] = None


class DecideIn(BaseModel):
    approve: bool
    reason: str = ""


def _month_start() -> str:
    n = datetime.now(IST)
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


def build_admin_team_router(db, require_role, uid, now_iso, hash_password, app=None):
    r = APIRouter(prefix="/api")
    owner_only = require_admin_role(require_role, "owner")
    admin = require_role("admin")

    @r.get("/admin/me/role")
    async def my_role(user: Dict = Depends(admin)):
        return {"admin_role": _acc.norm_role(user.get("admin_role"))}

    @r.get("/admin/me/access")
    async def my_access(user: Dict = Depends(admin)):
        a = _acc.access(user)
        a["pending_approvals"] = await db.owner_approvals.count_documents({"status": "pending"}) if a["owner"] else 0
        return a

    @r.get("/admin/team")
    async def team(user: Dict = Depends(owner_only)):
        admins = await db.users.find({"role": "admin"}, {"_id": 0, "id": 1, "email": 1, "name": 1, "admin_role": 1, "admin_sections": 1, "created_at": 1,
                                                          "totp_enabled": 1, "last_login_at": 1, "suspended_at": 1, "suspended_by": 1}).to_list(200)
        ms = _month_start()
        counts = {x["_id"]: x["n"] for x in await db.admin_actions.aggregate([{"$match": {"kind": "action", "at": {"$gte": ms}}}, {"$group": {"_id": "$by", "n": {"$sum": 1}}}]).to_list(500)}
        for a in admins:
            a["admin_role"] = _acc.norm_role(a.get("admin_role"))
            a["access"] = _acc.access(a)
            a["actions_this_month"] = counts.get(a["id"], 0)
        invites = await db.admin_invites.find({"used_at": None}, {"_id": 0, "token_hash": 0}).sort("created_at", -1).to_list(100)
        nowi = datetime.now(timezone.utc).isoformat()
        for i in invites:
            i["expired"] = i["expires_at"] < nowi
        exports = await db.admin_actions.find({"kind": "export"}, {"_id": 0}).sort("at", -1).to_list(50)
        return {"admins": admins, "invites": invites, "exports": exports, "me": user["id"], "roles": _acc.ROLE_LABEL,
                "sections": _acc.SECTIONS, "role_defaults": _acc.ROLE_EDIT}

    @r.post("/admin/team/invite")
    async def invite(data: InviteIn, user: Dict = Depends(owner_only)):
        email = data.email.strip().lower()
        if "@" not in email or not data.name.strip():
            raise HTTPException(400, "Enter a name and a valid email")
        if data.admin_role not in ("manager", "team_member", "finance"):
            raise HTTPException(400, "Pick Manager, Team Member or Finance. There is only ever one Owner.")
        u = urlparse(data.origin_url)
        if u.scheme != "https" or not u.netloc:
            raise HTTPException(400, "Invalid origin")
        if await db.users.find_one({"email": email}):
            raise HTTPException(409, "An account with this email already exists. One account per person — use a different email.")
        token = secrets.token_urlsafe(32)
        exp = (datetime.now(timezone.utc) + timedelta(hours=INVITE_HOURS)).isoformat()
        await db.admin_invites.update_many({"email": email, "used_at": None}, {"$set": {"used_at": "superseded"}})
        rec = {"id": uid(), "email": email, "name": data.name.strip()[:120], "admin_role": data.admin_role,
               "token_hash": _hash(token), "expires_at": exp, "used_at": None, "invited_by": user["id"], "created_at": now_iso()}
        await db.admin_invites.insert_one(rec)
        link = f"{u.scheme}://{u.netloc}/admin/accept-invite?token={token}"
        res = await notify({"email": email, "name": data.name}, "admin_invite", {"role": _acc.ROLE_LABEL[data.admin_role], "hours": INVITE_HOURS, "link": link})
        return {"ok": True, "email_sent": res.get("email") == "sent", "expires_at": exp}

    async def _member(user_id: str) -> Dict:
        m = await db.users.find_one({"id": user_id, "role": "admin"}, {"_id": 0})
        if not m:
            raise HTTPException(404, "Team member not found")
        if _acc.norm_role(m.get("admin_role")) == "owner":
            raise HTTPException(400, "The Owner cannot be changed, suspended or removed")
        return m

    @r.put("/admin/team/{user_id}/access")
    async def set_access(user_id: str, data: AccessIn, user: Dict = Depends(owner_only)):
        await _member(user_id)
        sets: Dict = {}
        if data.admin_role is not None:
            if data.admin_role not in ("manager", "team_member", "finance"):
                raise HTTPException(400, "Pick Manager, Team Member or Finance")
            sets["admin_role"] = data.admin_role
            sets["admin_sections"] = None
        if data.sections is not None:
            sets["admin_sections"] = [s for s in data.sections if s in _acc.TICKABLE]
        await db.users.update_one({"id": user_id}, {"$set": sets})
        return {"ok": True}

    @r.post("/admin/team/{user_id}/suspend")
    async def suspend(user_id: str, user: Dict = Depends(owner_only)):
        await _member(user_id)
        await db.users.update_one({"id": user_id}, {"$set": {"suspended_at": now_iso(), "suspended_by": user.get("name")}})
        await _acc.end_sessions(db, user_id)
        return {"ok": True}

    @r.post("/admin/team/{user_id}/reactivate")
    async def reactivate(user_id: str, user: Dict = Depends(owner_only)):
        await _member(user_id)
        await db.users.update_one({"id": user_id}, {"$set": {"suspended_at": None, "reactivated_at": now_iso()}})
        return {"ok": True}

    @r.get("/admin/history")
    async def history(ids: str = Query(...), user: Dict = Depends(admin)):
        keys = [x for x in ids.split(",") if x][:10]
        return await db.admin_actions.find({"kind": "action", "record_ids": {"$in": keys}}, {"_id": 0}).sort("at", -1).to_list(100)

    @r.get("/admin/approvals")
    async def approvals(user: Dict = Depends(owner_only)):
        pending = await db.owner_approvals.find({"status": "pending"}, {"_id": 0}).sort("created_at", 1).to_list(500)
        recent = await db.owner_approvals.find({"status": {"$ne": "pending"}}, {"_id": 0}).sort("decided_at", -1).to_list(30)
        return {"pending": pending, "recent": recent}

    @r.get("/admin/approvals/mine")
    async def mine(user: Dict = Depends(admin)):
        return await db.owner_approvals.find({"requested_by": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(50)

    @r.post("/admin/approvals/{aid}/decide")
    async def decide(aid: str, data: DecideIn, request: Request, user: Dict = Depends(owner_only)):
        a = await db.owner_approvals.find_one({"id": aid, "status": "pending"}, {"_id": 0})
        if not a:
            raise HTTPException(404, "This request was already decided")
        reason = data.reason.strip()[:500]
        if not data.approve and not reason:
            raise HTTPException(400, "Give a reason for declining — the team member will see it")
        status, detail = "declined", ""
        if data.approve:
            hdrs = {"Authorization": request.headers.get("authorization", ""), "X-CM-Approval": aid, "Content-Type": "application/json"}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://internal") as c:
                resp = await c.request(a["method"], f"/api/admin/{a['path']}", json=a.get("body") or {}, headers=hdrs)
            if resp.status_code >= 400:
                try:
                    detail = str(resp.json().get("detail"))
                except Exception:
                    detail = resp.text[:200]
                raise HTTPException(400, f"The action could not be carried out: {detail}")
            status = "approved"
        await db.owner_approvals.update_one({"id": aid}, {"$set": {"status": status, "decided_by": user.get("name"), "decided_at": now_iso(), "reason": reason}})
        req = await db.users.find_one({"id": a["requested_by"]}, {"_id": 0})
        if req:
            await notify(req, "approval_decided", {"summary": a["summary"], "decision": "approved" if data.approve else "declined",
                                                   "reason": reason or "—", "owner": user.get("name") or "The Owner"})
        return {"ok": True, "status": status}

    @r.get("/team-invite/{token}")
    async def check(token: str):
        rec = await _valid(token)
        return {"email": rec["email"], "name": rec["name"], "admin_role": rec["admin_role"]}

    async def _valid(token: str) -> Dict:
        rec = await db.admin_invites.find_one({"token_hash": _hash(token), "used_at": None}, {"_id": 0})
        if not rec or rec["expires_at"] < datetime.now(timezone.utc).isoformat():
            raise HTTPException(400, "This invite link is invalid or has expired")
        return rec

    @r.post("/team-invite/accept")
    async def accept(data: AcceptIn):
        rec = await _valid(data.token)
        p = data.password
        if len(p) < 10 or not any(c.isdigit() for c in p) or not any(c.isalpha() for c in p):
            raise HTTPException(400, "Use at least 10 characters with letters and numbers")
        if await db.users.find_one({"email": rec["email"]}):
            raise HTTPException(409, "An account with this email already exists")
        res = await db.admin_invites.update_one({"id": rec["id"], "used_at": None}, {"$set": {"used_at": now_iso()}})
        if res.modified_count != 1:
            raise HTTPException(400, "This invite link has already been used")
        await db.users.insert_one({"id": uid(), "email": rec["email"], "email_norm": rec["email"], "password_hash": hash_password(p),
                                   "name": rec["name"] or "Cross Media Admin", "role": "admin", "admin_role": rec["admin_role"],
                                   "auth_provider": "password", "email_verified": True, "verification_status": "verified", "created_at": now_iso()})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "admin_invite_accepted", "target": rec["email"], "at": now_iso()})
        return {"ok": True, "email": rec["email"]}

    return r
