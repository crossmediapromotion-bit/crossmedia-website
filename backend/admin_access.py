"""Admin team access: roles + per-person sections, Owner-only actions, the Owner approval queue, sessions, and the per-record action trail."""
import asyncio
import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import jwt
from fastapi import HTTPException
from fastapi.responses import JSONResponse, Response

ROLES = ["owner", "manager", "team_member", "finance"]
ROLE_LABEL = {"owner": "Owner", "manager": "Manager", "team_member": "Team Member", "finance": "Finance"}
LEGACY = {"campaign_executive": "team_member", "content_editor": "team_member"}
SECTIONS = [
    ("people", "People records — creators, artists, businesses, talent"),
    ("creator_approval", "Approve creators"),
    ("campaigns", "Campaigns & campaign drafts"),
    ("promo", "Promo verification"),
    ("redrafts", "Re-drafts"),
    ("distribution", "Distribution"),
    ("show_bookings", "Show bookings"),
    ("expert_talk", "Expert talk & legal consultations"),
    ("leads", "All leads"),
    ("finance", "Finance, withdrawals, invoices & credit notes"),
]
TICKABLE = [k for k, _ in SECTIONS]
OWNER_SECTIONS = ("products", "site", "team")
ROLE_EDIT = {
    "manager": ["people", "creator_approval", "campaigns", "promo", "redrafts", "distribution", "show_bookings", "expert_talk", "leads"],
    "team_member": ["people", "campaigns", "promo", "redrafts", "distribution", "show_bookings", "expert_talk", "leads"],
    "finance": ["finance"],
}
IDLE_MINUTES = 60

PATH_SECTIONS = [(re.compile(p), s) for p, s in [
    (r"^(me/|approvals/mine|history)", "general"),
    (r"^(team|audit-log|approvals)", "team"),
    (r"^(creators/[^/]+/(verify|reject)|people/creators/card/[^/]+/(approve|decline))$", "creator_approval"),
    (r"^(payments/|finance|withdrawals|payout-requests|advances|accounts/|creator-wallets|creator-bonuses|referrals|invoices|credit-notes|creator-money)", "finance"),
    (r"^(pricing|packages|services|service-packages|service-groups|service-orders|pages-packages|calc|credit-calc|credit-rates|addon-pricing|draft-review-settings|creator-bonus/|settings|show-bookings/pricing|redraft-settings|promo-rules|creator-staleness|creator-profile-settings|distribution/(config|stores|report-rules)|free-services/config|expert-talk/config|cron/)", "products"),
    (r"^(site-settings|homepage|news|whats-on|legal/|legal$|legal-categories|free-services/legal-templates|portfolio|testimonials|success-stories|page-titles|service-pages|service-records|notifications/(templates|channels)|talent-terms|countries|home-lead-config|brand-collabs/config|mgmt-360/config|audit/settings|upload/video|creators/invite-template)", "site"),
    (r"^(campaigns|campaign-drafts|campaign-songs|brand-collabs|mgmt-360)", "campaigns"),
    (r"^promo", "promo"),
    (r"^redrafts", "redrafts"),
    (r"^(distribution|free-services)", "distribution"),
    (r"^show-bookings", "show_bookings"),
    (r"^(expert-talk|legal-consults|audit/)", "expert_talk"),
    (r"^(enquiries|call-requests|queries|support-queries|calculator-leads|home-enquiries|business-enquiries|talent-enquiries|requests)", "leads"),
    (r"^(people|creators|influencers|influencer-photo|users|talent|businesses|artists|photo|follower-reviews|avg-views|phone-review|rate-requests|rate-review)", "people"),
]]

RATE_KEYS = ("cost_inr", "rate_inr", "rate", "credits", "price_inr")
QUEUE = [
    ("POST", re.compile(r"^payout-requests/([^/]+)/(approve|paid)$"), "withdrawals", None),
    ("POST", re.compile(r"^withdrawals/([^/]+)/status$"), "withdrawals", lambda b: str(b.get("status", "")).lower() in ("approved", "paid", "completed", "processed")),
    ("POST", re.compile(r"^advances/([^/]+)/approve$"), "advances", None),
    ("POST", re.compile(r"^(campaigns/([^/]+)/refund|finance/refunds|show-bookings/campaigns/([^/]+)/refund|free-services/requests/([^/]+)/refund|legal-consults/([^/]+)/cancel-refund)$"), "refunds", None),
    ("POST", re.compile(r"^(accounts/([^/]+)/adjust|referrals/adjust|creator-wallets/([^/]+)/(bonus|earnings))$"), "adjustments", lambda b: b.get("confirm", True) is not False),
    ("POST", re.compile(r"^(rate-requests/([^/]+)/accept|rate-review/([^/]+)/confirm|people/creators/card/([^/]+)/rate-review/checked|people/creators/card/([^/]+)/approve-at)$"), "rates", None),
    ("POST", re.compile(r"^people/creators/card/([^/]+)/changes/[^/]*(rate|cost)[^/]*$"), "rates", None),
    ("PUT", re.compile(r"^(people/creators/card/([^/]+)|creators/records/([^/]+)|influencers/([^/]+))$"), "rates", "rate_changed"),
    ("POST", re.compile(r"^creator-bonuses/([^/]+)/approve$"), "bonuses", None),
]
KIND_LABEL = {"withdrawals": ("withdrawal", "withdrawals"), "advances": ("50% advance", "50% advances"), "refunds": ("refund", "refunds"),
              "adjustments": ("credit adjustment", "credit adjustments"), "rates": ("creator rate", "creator rates"), "bonuses": ("bonus", "bonuses")}

DIFF_COLLS = ["users", "influencers", "campaigns", "campaign_drafts", "campaign_assignments", "free_service_requests", "payout_requests", "withdrawals",
              "creator_advances", "creator_bonuses", "redrafts", "talent", "talent_listings", "rate_change_requests", "show_bookings_campaigns",
              "legal_consultations", "enquiries", "call_requests", "queries", "support_queries", "business_enquiries", "home_enquiries",
              "talent_enquiries", "calculator_leads", "service_orders", "referrals", "invoices", "credit_notes", "mgmt_applications", "proposals"]
SKIP = re.compile(r"(^|\.)(_id|updated_at|status_history|password_hash|token_hash|totp\w*|recovery_codes)$|secret|password|token", re.I)
ID_SEG = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F-]{20,}$|^[A-Za-z0-9_-]{20,}$")
VERBS = {"approve": "Approved", "reject": "Rejected", "verify": "Verified", "decline": "Declined", "refund": "Refund issued", "drafts": "Draft uploaded on behalf of the creator",
         "revised": "Revised draft uploaded on behalf of the creator", "mark-live": "Release marked live", "status": "Status changed", "bulk": "All stores set",
         "store-links": "Store links pasted", "adjust": "Credit adjustment", "pause": "Paused", "resume": "Resumed", "live": "Marked live", "takedown": "Taken down",
         "extend": "Deadline extended", "paid": "Marked paid", "hold": "Put on hold", "assign": "Assigned", "platform": "Store updated", "suspend": "Suspended",
         "reactivate": "Reactivated", "invite": "Invite sent", "post-direct": "Posted on behalf of the creator", "confirm": "Confirmed", "complete": "Completed"}

_S: Dict = {"coll_cache": {}}


def norm_role(r: Optional[str]) -> str:
    r = LEGACY.get(r or "owner", r or "owner")
    return r if r in ROLES else "team_member"


def access(user: Dict) -> Dict:
    role = norm_role(user.get("admin_role"))
    if role == "owner":
        allk = TICKABLE + list(OWNER_SECTIONS)
        return {"role": role, "owner": True, "edit": allk, "view": allk}
    edit = [s for s in (user.get("admin_sections") if user.get("admin_sections") is not None else ROLE_EDIT[role]) if s in TICKABLE]
    view = (TICKABLE + ["products", "site"]) if role == "finance" else list(edit)
    if "creator_approval" in edit and "people" not in view:
        view.append("people")
    return {"role": role, "owner": False, "edit": edit, "view": view}


def section_of(rel: str) -> str:
    return next((s for rx, s in PATH_SECTIONS if rx.search(rel)), "general")


def _secrets() -> List[str]:
    if "secrets" not in _S:
        _S["secrets"] = [v for k, v in os.environ.items() if re.search(r"SECRET|KEY|TOKEN|PASSWORD|PRIVATE", k) and not k.startswith("REACT_") and v and len(v) >= 8]
    return _S["secrets"]


async def check_session(db, user: Dict, token: str, payload: Dict):
    if user.get("suspended_at"):
        raise HTTPException(401, "This account is suspended. Ask the Owner if you think this is a mistake.")
    if user.get("sessions_cut_at") and int(payload.get("iat") or 0) < int(user["sessions_cut_at"]):
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    sid = hashlib.sha256(token.encode()).hexdigest()[:40]
    now = datetime.now(timezone.utc)
    s = await db.admin_sessions.find_one({"sid": sid}, {"_id": 0})
    if not s:
        await db.admin_sessions.insert_one({"sid": sid, "user_id": user["id"], "created_at": now.isoformat(), "last_seen": now.isoformat()})
        await db.users.update_one({"id": user["id"]}, {"$set": {"last_login_at": now.isoformat()}})
        return
    if s.get("ended") or now - datetime.fromisoformat(s["last_seen"]) > timedelta(minutes=IDLE_MINUTES):
        await db.admin_sessions.update_one({"sid": sid}, {"$set": {"ended": True}})
        raise HTTPException(401, f"Signed out after {IDLE_MINUTES} minutes without activity. Please sign in again.")
    if now - datetime.fromisoformat(s["last_seen"]) > timedelta(seconds=60):
        await db.admin_sessions.update_one({"sid": sid}, {"$set": {"last_seen": now.isoformat()}})


async def end_sessions(db, user_id: str):
    await db.users.update_one({"id": user_id}, {"$set": {"sessions_cut_at": int(time.time()) + 1}})
    await db.admin_sessions.update_many({"user_id": user_id}, {"$set": {"ended": True}})


async def _find(db, rid: str) -> (Optional[str], Optional[Dict]):
    c = _S["coll_cache"].get(rid)
    if c:
        return c, await db[c].find_one({"id": rid}, {"_id": 0})
    docs = await asyncio.gather(*[db[c].find_one({"id": rid}, {"_id": 0}) for c in DIFF_COLLS])
    for c, d in zip(DIFF_COLLS, docs):
        if d:
            _S["coll_cache"][rid] = c
            return c, d
    return None, None


def _short(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = v if isinstance(v, str) else json.dumps(v, default=str)
    return s[:200]


def _flat(d, pre="", depth=0) -> Dict:
    out = {}
    for k, v in (d or {}).items():
        key = f"{pre}{k}"
        if SKIP.search(key):
            continue
        if isinstance(v, dict) and depth < 2:
            out.update(_flat(v, key + ".", depth + 1))
        elif isinstance(v, list) and v and all(isinstance(x, dict) and (x.get("key") or x.get("id")) for x in v) and depth < 2:
            for x in v:
                out.update(_flat({kk: vv for kk, vv in x.items() if kk not in ("key", "id")}, f"{key}.{x.get('name') or x.get('key') or x.get('id')}.", depth + 2))
        elif isinstance(v, list):
            out[key] = f"{len(v)} items" if len(v) > 4 or any(isinstance(x, (dict, list)) for x in v) else ", ".join(map(str, v))
        else:
            out[key] = v
    return out


def diff(a: Optional[Dict], b: Optional[Dict]) -> List[Dict]:
    fa, fb = _flat(a), _flat(b)
    keys = [k for k in dict.fromkeys(list(fa) + list(fb)) if fa.get(k) != fb.get(k) and not k.endswith("_at")]
    return [{"field": k, "old": None if fa.get(k) is None else _short(fa.get(k)), "new": None if fb.get(k) is None else _short(fb.get(k))} for k in keys[:25]]


def _label(doc: Optional[Dict]) -> str:
    d = doc or {}
    return str(d.get("name") or (d.get("payload") or {}).get("song_title") or (d.get("brief") or {}).get("song_name") or d.get("creator_name") or d.get("title") or d.get("email") or "")[:120]


def action_label(method: str, rel: str) -> str:
    segs = [s for s in rel.split("/") if s and not ID_SEG.match(s)]
    last = segs[-1] if segs else rel
    if method == "DELETE":
        return f"Deleted {last.replace('-', ' ')}"
    if last == "include":
        return "Store changed on release"
    return VERBS.get(last) or ("Updated" if method in ("PUT", "PATCH") else last.replace("-", " ").capitalize())


async def _rate_changed(db, rel: str, body: Dict) -> bool:
    if not any(k in body for k in RATE_KEYS):
        return False
    ids = [s for s in rel.split("/") if ID_SEG.match(s) or len(s) >= 8]
    doc = None
    for i in ids:
        doc = await db.influencers.find_one({"$or": [{"id": i}, {"creator_user_id": i}]}, {"_id": 0})
        if doc:
            break
    if not doc:
        return any(body.get(k) not in (None, "", 0) for k in RATE_KEYS)
    return any(k in body and body[k] not in (None, "") and float(body[k] or 0) != float(doc.get(k) or 0) for k in RATE_KEYS if isinstance(body.get(k), (int, float, str)) and str(body.get(k)).replace(".", "", 1).isdigit())


async def queue_kind(db, method: str, rel: str, body: Dict) -> Optional[str]:
    for m, rx, kind, pred in QUEUE:
        if m != method or not rx.search(rel):
            continue
        if pred == "rate_changed":
            if await _rate_changed(db, rel, body):
                return kind
            continue
        if pred is None or pred(body):
            return kind
    return None


def summary(kind: str, body: Dict, label: str) -> str:
    bits = [f"{k.replace('_', ' ')} {body[k]}" for k in ("amount", "credits", "cost_inr", "rate", "status", "direction") if body.get(k) not in (None, "")]
    reason = body.get("reason") or body.get("note")
    one = KIND_LABEL.get(kind, (kind, kind))[0]
    return f"{one.capitalize()}{' for ' + label if label else ''}{' · ' + ', '.join(bits) if bits else ''}{' · “' + str(reason)[:120] + '”' if reason else ''}"


class AccessMiddleware:
    """Pure ASGI wrapper so request bodies are read once and replayed to the route."""

    def __init__(self, app, db, jwt_secret: str, jwt_alg: str, clean, notify, uid, now_iso):
        self.app, self.db, self.secret, self.alg = app, db, jwt_secret, jwt_alg
        self.clean, self.notify, self.uid, self.now_iso = clean, notify, uid, now_iso

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/admin/"):
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        auth = headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else None
        if not token:
            m = re.search(r"(?:^|;\s*)access_token=([^;]+)", headers.get("cookie", ""))
            token = m.group(1) if m else None
        user = payload = None
        if token:
            try:
                payload = jwt.decode(token, self.secret, algorithms=[self.alg])
                user = await self.db.users.find_one({"id": payload["sub"]}, {"_id": 0})
            except Exception:
                user = None
        if not user or user.get("role") != "admin":
            return await self.app(scope, receive, send)
        try:
            await check_session(self.db, user, token, payload)
        except HTTPException as e:
            return await JSONResponse({"detail": e.detail}, status_code=e.status_code)(scope, receive, send)
        method, rel = scope["method"], scope["path"][len("/api/admin/"):]
        body_bytes = b""
        is_json = "application/json" in headers.get("content-type", "")
        if method in ("POST", "PUT", "PATCH", "DELETE") and is_json:
            more = True
            while more:
                msg = await receive()
                body_bytes += msg.get("body", b"")
                more = msg.get("more_body", False)
        try:
            body = json.loads(body_bytes or b"{}") if is_json else {}
            body = body if isinstance(body, dict) else {}
        except ValueError:
            body = {}
        acc = access(user)
        sec = section_of(rel)
        deny = None
        if method in ("GET", "HEAD", "OPTIONS"):
            if sec not in ("general",) and sec not in acc["view"] and not (sec == "team" and acc["owner"]):
                deny = "You do not have access to this section. Ask the Owner to add it to your account."
        elif not acc["owner"]:
            kind = await queue_kind(self.db, method, rel, body)
            if kind:
                return await self._queue(scope, receive, send, user, kind, method, rel, body)
            if method == "DELETE" or sec in OWNER_SECTIONS:
                deny = "Only the Owner can do this."
            elif sec != "general" and sec not in acc["edit"]:
                deny = "Read-only for Finance." if acc["role"] == "finance" else "Your account cannot change this section. Ask the Owner to add it."
        if deny:
            return await JSONResponse({"detail": deny}, status_code=403)(scope, receive, send)
        scope.setdefault("state", {})["cm_user"] = self.clean(dict(user))
        replay = [{"type": "http.request", "body": body_bytes, "more_body": False}] if is_json else []

        async def rcv():
            return replay.pop(0) if replay else await receive()

        mutating = method in ("POST", "PUT", "PATCH", "DELETE") and not rel.startswith(("me/", "approvals"))
        ids = [s for s in rel.split("/") if ID_SEG.match(s)]
        before = {}
        if mutating:
            for i in ids[:3]:
                c, d = await _find(self.db, i)
                if d:
                    before[i] = (c, d)
        status = {"code": 500, "ctype": ""}
        chunks: List[bytes] = []
        start_msg = {}
        inspect = True

        async def snd(msg):
            if msg["type"] == "http.response.start":
                status["code"] = msg["status"]
                h = {k.decode().lower(): v.decode() for k, v in msg.get("headers", [])}
                status["ctype"] = h.get("content-type", "")
                if inspect and ("json" in status["ctype"] or ("csv" in status["ctype"] and method == "GET")):
                    start_msg.update(msg)
                    return
                return await send(msg)
            if start_msg and msg["type"] == "http.response.body":
                chunks.append(msg.get("body", b""))
                if msg.get("more_body"):
                    return
                return await self._flush(send, start_msg, b"".join(chunks), user, rel)
            return await send(msg)

        await self.app(scope, rcv, snd)
        if mutating and status["code"] < 400:
            await self._audit(user, method, rel, body, ids, before, headers.get("x-cm-approval"))

    async def _flush(self, send, start, body: bytes, user: Dict, rel: str):
        ctype = {k.decode().lower(): v.decode() for k, v in start.get("headers", [])}.get("content-type", "")
        if "json" in ctype:
            txt = body.decode("utf-8", "ignore")
            hit = [s for s in _secrets() if s in txt]
            if hit:
                for s in hit:
                    txt = txt.replace(s, "[hidden]")
                body = txt.encode()
        if "csv" in ctype and start.get("status", 200) < 400:
            rows = 1 if body.startswith(b"field,value") else max(0, body.count(b"\n") - 1)
            label = ""
            for i in [s for s in rel.split("/") if ID_SEG.match(s)][:1]:
                label = _label((await _find(self.db, i))[1])
            what = label or rel.split("/")[0].replace("-", " ")
            await self.db.admin_actions.insert_one({"id": self.uid(), "kind": "export", "at": self.now_iso(), "by": user["id"], "by_name": user.get("name") or user.get("email"),
                                                    "path": rel, "what": what, "records": rows, "action": f"Exported {rows} record{'s' if rows != 1 else ''}", "record_ids": []})
        hdrs = [(k, v) for k, v in start.get("headers", []) if k.decode().lower() != "content-length"] + [(b"content-length", str(len(body)).encode())]
        await send({"type": "http.response.start", "status": start["status"], "headers": hdrs})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def _audit(self, user, method, rel, body, ids, before, approval_id):
        try:
            changes, rec_ids, label = [], list(ids), ""
            for i in ids[:3]:
                c, b = before.get(i, (None, None))
                if not c:
                    c, _ = await _find(self.db, i)
                after = await self.db[c].find_one({"id": i}, {"_id": 0}) if c else None
                changes += diff(b, after) if (b or after) else []
                label = label or _label(after or b)
                for k in ("creator_user_id", "artist_id", "influencer_id", "campaign_id", "creator_id", "user_id"):
                    v = (after or b or {}).get(k)
                    if isinstance(v, str) and v not in rec_ids:
                        rec_ids.append(v)
            if not changes and body:
                changes = [{"field": k, "old": None, "new": _short(v)} for k, v in list(body.items())[:12] if not SKIP.search(k) and not isinstance(v, (dict, list))]
            appr = await self.db.owner_approvals.find_one({"id": approval_id}, {"_id": 0, "requested_by_name": 1}) if approval_id else None
            await self.db.admin_actions.insert_one({"id": self.uid(), "kind": "action", "at": self.now_iso(), "by": user["id"], "by_name": user.get("name") or user.get("email"),
                                                    "by_role": norm_role(user.get("admin_role")), "method": method, "path": rel, "section": section_of(rel),
                                                    "action": action_label(method, rel), "record_ids": rec_ids, "record_label": label, "changes": changes,
                                                    "raised_by_name": (appr or {}).get("requested_by_name")})
        except Exception:
            import logging
            logging.exception("admin action audit failed")

    async def _queue(self, scope, receive, send, user, kind, method, rel, body):
        label = ""
        for i in [s for s in rel.split("/") if ID_SEG.match(s)][:1]:
            _, d = await _find(self.db, i)
            if not d or ("free-services/requests" in rel and d.get("request_type") != "legal_consultation"):
                return await JSONResponse({"detail": "Record not found"}, status_code=404)(scope, receive, send)
            label = _label(d)
        dup = await self.db.owner_approvals.find_one({"status": "pending", "method": method, "path": rel, "body": body}, {"_id": 0, "id": 1})
        if not dup:
            rec = {"id": self.uid(), "kind": kind, "method": method, "path": rel, "body": body, "status": "pending", "record_label": label,
                   "summary": summary(kind, body, label), "requested_by": user["id"], "requested_by_name": user.get("name") or user.get("email"), "created_at": self.now_iso()}
            await self.db.owner_approvals.insert_one(rec)
            for o in await self.db.users.find({"role": "admin", "admin_role": "owner", "suspended_at": None}, {"_id": 0}).to_list(5):
                await self.notify(o, "owner_approval_needed", {"requester": rec["requested_by_name"], "summary": rec["summary"]})
        resp = JSONResponse({"queued": True, "detail": "Sent to the Owner for approval. You will be told when they decide."}, status_code=202)
        return await resp(scope, receive, send)
