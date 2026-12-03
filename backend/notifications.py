"""Single notification service: notify(user, event, data). Channels: in-app, email, WhatsApp (not connected yet)."""
import csv
import io
import logging
import os
import re
from html import escape
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from email_util import EMAIL_KEY, _wrap, send_email
from notification_templates import DEFAULTS

logger = logging.getLogger(__name__)
VAR = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}")
TEXT_FIELDS = ("title", "subject", "body", "whatsapp_body", "cta_label", "cta_url")
EDITABLE = TEXT_FIELDS + ("email", "whatsapp", "whatsapp_template_id", "whatsapp_language")
PROJ = {"_id": 0, "id": 1, "email": 1, "name": 1, "phone": 1, "whatsapp": 1, "role": 1, "notification_prefs": 1, "email_prefs": 1}
WA_CONSENT_VERSION = "2026-10-15"
WA_CONSENT_TEXT = ("I agree that Cross Media Networks may send me account, campaign and payment updates on WhatsApp "
                   "at the number on my account. I can switch this off at any time.")

# WhatsApp provider adapters register here: name -> async send(to, template_id, language, params, button_param) -> message id
WHATSAPP_PROVIDERS: Dict[str, Any] = {}
_S: Dict[str, Any] = {}


def init(db, uid, now_iso):
    _S.update(db=db, uid=uid, now_iso=now_iso)


def variables_of(t: Dict) -> List[str]:
    seen: List[str] = []
    for f in TEXT_FIELDS:
        for v in VAR.findall(t.get(f) or ""):
            if v not in seen:
                seen.append(v)
    return seen


def render(text: str, data: Dict, html: bool = False) -> str:
    def rep(m):
        v = data.get(m.group(1))
        s = "" if v is None else str(v)
        return escape(s) if html else s
    return VAR.sub(rep, text or "").strip()


def _abs(url: str) -> str:
    return f"{os.environ['SITE_URL'].rstrip('/')}{url}" if url.startswith("/") else url


def whatsapp_body(t: Dict) -> str:
    return t.get("whatsapp_body") or t.get("body") or ""


def meta_format(t: Dict) -> Dict:
    """Named variables -> Meta's positional {{1}}, {{2}} with the ordered parameter list."""
    body, order = whatsapp_body(t), []
    for v in VAR.findall(body):
        if v not in order:
            order.append(v)
    positional = VAR.sub(lambda m: "{{%d}}" % (order.index(m.group(1)) + 1), body)
    issues = []
    s = body.strip()
    if VAR.match(s) or re.search(r"\{\{\s*[a-z0-9_]+\s*\}\}[.!?]?$", s):
        issues.append("Starts or ends with a variable (Meta rejects this)")
    if re.search(r"\}\}\s*\{\{", s):
        issues.append("Two variables side by side")
    if len(s) > 1024:
        issues.append("Longer than 1,024 characters")
    return {"body": positional, "params": order, "issues": issues}


async def get_template(key: str) -> Dict:
    d = DEFAULTS.get(key)
    if not d:
        raise KeyError(f"Unknown notification event {key}")
    doc = await _S["db"].notification_templates.find_one({"key": key}, {"_id": 0}) or {}
    return {**d, "subject": "", "whatsapp_body": "", "whatsapp_template_id": "", "whatsapp_language": "en", "version": 1, **doc, "key": key}


async def seed_templates():
    db = _S["db"]
    for k in DEFAULTS:
        await db.notification_templates.update_one({"key": k}, {"$setOnInsert": {"key": k, "version": 1, "created_at": _S["now_iso"]()}}, upsert=True)


async def channel_settings() -> Dict:
    s = await _S["db"].settings.find_one({"id": "notification_channels"}, {"_id": 0}) or {}
    provider = os.environ.get("WHATSAPP_PROVIDER", "")
    return {"whatsapp_enabled": bool(s.get("whatsapp_enabled")), "whatsapp_provider": provider,
            "whatsapp_provider_ready": provider in WHATSAPP_PROVIDERS}


async def whatsapp_live() -> bool:
    s = await channel_settings()
    return s["whatsapp_enabled"] and s["whatsapp_provider_ready"]


async def _recipients(user) -> List[Dict]:
    db = _S["db"]
    if user == "admins":
        return await db.users.find({"role": "admin"}, PROJ).to_list(50)
    if isinstance(user, str):
        u = await db.users.find_one({"id": user}, PROJ)
        return [u] if u else []
    if user and user.get("id"):
        return [await db.users.find_one({"id": user["id"]}, PROJ) or user]
    return [user] if user and user.get("email") else []


async def _log(event: str, r: Dict, channel: str, status: str, detail: str = ""):
    await _S["db"].notification_log.insert_one({"id": _S["uid"](), "event": event, "user_id": r.get("id") or "", "to": r.get("email") or "",
                                                "channel": channel, "status": status, "detail": detail[:300], "at": _S["now_iso"]()})


def email_html(t: Dict, v: Dict, extra_html: str = "") -> str:
    paras = "".join(f'<p style="color:#334155;line-height:1.6;margin:0 0 12px">{render(p, v, True)}</p>'
                    for p in (t.get("body") or "").split("\n") if p.strip())
    url, label = _abs(render(t.get("cta_url"), v)), render(t.get("cta_label"), v, True)
    cta = (f'<p style="margin:20px 0"><a href="{escape(url)}" style="display:inline-block;background:#E0245E;color:#ffffff;'
           f'padding:12px 22px;border-radius:999px;text-decoration:none;font-weight:700">{label}</a></p>') if url.startswith("https://") and label else ""
    return _wrap(f'<h2 style="color:#0f172a;font-size:20px;margin:0 0 12px">{render(t["title"], v, True)}</h2>{paras}{extra_html}{cta}')


async def _email(r: Dict, t: Dict, v: Dict, data: Dict) -> str:
    if "email" in (data.get("_skip") or ()) or not t.get("email"):
        return "template_off"
    if not r.get("email"):
        return "no_address"
    if not t.get("essential"):
        if (r.get("notification_prefs") or {}).get("email") is False:
            return "user_off"
        if t.get("topic") and (r.get("email_prefs") or {}).get(t["topic"]) is False:
            return "topic_off"
    subject = render(t.get("subject") or t["title"], v)
    html = email_html(t, v, data.get("_extra_html", ""))
    if data.get("_attachment"):
        from invoicing import send_email_with_pdf
        pdf, fname = data["_attachment"]
        sent = await send_email_with_pdf(to=r["email"], subject=subject, html=html, pdf_bytes=pdf, pdf_filename=fname)
    else:
        sent = await send_email(to=r["email"], subject=subject, html=html)
    return "sent" if sent else "failed"


async def _whatsapp(r: Dict, t: Dict, v: Dict, data: Dict) -> str:
    if "whatsapp" in (data.get("_skip") or ()) or not t.get("whatsapp"):
        return "template_off"
    p = r.get("notification_prefs") or {}
    if not r.get("id") or not p.get("whatsapp") or not (p.get("whatsapp_consent") or {}).get("given"):
        return "user_off"
    if not await whatsapp_live():
        return "not_connected"
    if not t.get("whatsapp_template_id"):
        return "no_meta_template"
    phone = r.get("whatsapp") or r.get("phone") or ""
    if not phone:
        return "no_number"
    m = meta_format(t)
    url = render(t.get("cta_url"), v)
    send = WHATSAPP_PROVIDERS[os.environ["WHATSAPP_PROVIDER"]]
    mid = await send(phone, t["whatsapp_template_id"], t.get("whatsapp_language") or "en", [str(v.get(k, "")) for k in m["params"]], url or None)
    return "sent" if mid else "failed"


async def _one(r: Dict, t: Dict, event: str, data: Dict) -> Dict[str, str]:
    v = {"name": (r.get("name") or "").split(" ")[0] or "there", **{k: x for k, x in data.items() if not k.startswith("_")}}
    out: Dict[str, str] = {}
    if r.get("id") and "in_app" not in (data.get("_skip") or ()):
        msg = render(t.get("body"), v)
        doc = {"id": _S["uid"](), "user_id": r["id"], "event": event, "type": t.get("type", "general"), "title": render(t["title"], v),
               "message": msg, "body": msg, "read": False, "created_at": _S["now_iso"]()}
        link = render(t.get("cta_url"), v)
        if link.startswith("/"):
            doc["link"] = link
        doc.update(data.get("_ref") or {})
        await _S["db"].notifications.insert_one(doc)
        out["in_app"] = "sent"
    for ch, fn in (("email", _email), ("whatsapp", _whatsapp)):
        try:
            out[ch] = await fn(r, t, v, data)
        except Exception as e:
            logger.exception("notify %s %s failed", event, ch)
            out[ch] = "failed"
            await _log(event, r, ch, "failed", str(e))
            continue
        if out[ch] in ("sent", "failed", "not_connected", "no_meta_template", "no_number") or (ch == "email" and out[ch] in ("user_off", "topic_off")):
            await _log(event, r, ch, out[ch])
    return out


async def notify(user, event: str, data: Optional[Dict] = None):
    """user: user dict / user id / {"email","name"} for people without an account / "admins"."""
    t = await get_template(event)
    data = dict(data or {})
    res = []
    for r in await _recipients(user):
        try:
            res.append(await _one(r, t, event, data))
        except Exception:
            logger.exception("notify %s failed", event)
            res.append({"error": "failed"})
    return res if user == "admins" else (res[0] if res else {})


# ================= API =================
class TemplateIn(BaseModel):
    title: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    whatsapp_body: Optional[str] = None
    cta_label: Optional[str] = None
    cta_url: Optional[str] = None
    email: Optional[bool] = None
    whatsapp: Optional[bool] = None
    whatsapp_template_id: Optional[str] = None
    whatsapp_language: Optional[str] = None


class PrefsIn(BaseModel):
    email: Optional[bool] = None
    whatsapp: Optional[bool] = None
    whatsapp_consent: Optional[bool] = None


class ChannelsIn(BaseModel):
    whatsapp_enabled: bool


def _public(t: Dict) -> Dict:
    return {**{k: t.get(k) for k in ("key", "name", "group", "audience", "category", "essential", "topic", "version", "updated_at", "updated_by_name")},
            **{k: t.get(k) for k in EDITABLE}, "variables": variables_of(DEFAULTS[t["key"]]) + (["name"] if "name" not in variables_of(DEFAULTS[t["key"]]) else []),
            "meta": meta_format(t)}


def _sample(t: Dict) -> Dict:
    return {v: f"[{v}]" for v in variables_of(t)}


def build_notifications_router(db, require_role, get_current_user, now_iso, uid):
    from admin_team_routes import require_admin_role
    r = APIRouter(prefix="/api")
    editors = require_admin_role(require_role, "owner", "manager")

    @r.get("/me/notification-preferences")
    async def my_prefs(user: Dict = Depends(get_current_user)):
        p = user.get("notification_prefs") or {}
        return {"email": p.get("email", True), "whatsapp": bool(p.get("whatsapp")), "in_app": True,
                "whatsapp_available": await whatsapp_live(), "whatsapp_consent": p.get("whatsapp_consent"),
                "whatsapp_number": user.get("whatsapp") or user.get("phone") or "", "consent_text": WA_CONSENT_TEXT}

    @r.put("/me/notification-preferences")
    async def save_prefs(data: PrefsIn, request: Request, user: Dict = Depends(get_current_user)):
        p = dict(user.get("notification_prefs") or {})
        if data.email is not None:
            p["email"] = data.email
        if data.whatsapp is not None and data.whatsapp != bool(p.get("whatsapp")):
            number = user.get("whatsapp") or user.get("phone") or ""
            rec = {"id": uid(), "user_id": user["id"], "user_email": user.get("email"), "number": number, "text": WA_CONSENT_TEXT,
                   "version": WA_CONSENT_VERSION, "ip": request.client.host if request.client else "", "user_agent": request.headers.get("user-agent", "")[:300],
                   "at": now_iso()}
            if data.whatsapp:
                if not await whatsapp_live():
                    raise HTTPException(409, "WhatsApp notifications are coming soon")
                if not data.whatsapp_consent:
                    raise HTTPException(400, "Please tick the consent box to receive WhatsApp messages")
                if not number:
                    raise HTTPException(400, "Add a WhatsApp number to your account first")
                await db.whatsapp_consents.insert_one({**rec, "action": "given"})
                p["whatsapp_consent"] = {"given": True, "at": rec["at"], "version": WA_CONSENT_VERSION, "number": number, "record_id": rec["id"]}
            else:
                await db.whatsapp_consents.insert_one({**rec, "action": "withdrawn"})
                p["whatsapp_consent"] = {"given": False, "withdrawn_at": rec["at"], "record_id": rec["id"]}
            p["whatsapp"] = data.whatsapp
        p["updated_at"] = now_iso()
        await db.users.update_one({"id": user["id"]}, {"$set": {"notification_prefs": p}})
        return {"ok": True}

    @r.get("/admin/notifications/templates")
    async def list_templates(user: Dict = Depends(require_role("admin"))):
        return [_public(await get_template(k)) for k in DEFAULTS]

    @r.put("/admin/notifications/templates/{key}")
    async def save_template(key: str, data: TemplateIn, user: Dict = Depends(editors)):
        if key not in DEFAULTS:
            raise HTTPException(404, "Template not found")
        cur = await get_template(key)
        upd = {k: v for k, v in data.model_dump().items() if v is not None}
        for k in TEXT_FIELDS:
            if k in upd:
                upd[k] = upd[k].strip()
        if "title" in upd and not upd["title"] or "body" in upd and not upd["body"]:
            raise HTTPException(400, "Title and message can't be empty")
        allowed = set(variables_of(DEFAULTS[key])) | {"name"}
        bad = [v for v in variables_of({**cur, **upd}) if v not in allowed]
        if bad:
            raise HTTPException(400, f"Unknown variable(s): {', '.join('{{' + b + '}}' for b in bad)}. Allowed: {', '.join(sorted(allowed))}")
        if DEFAULTS[key]["essential"] and upd.get("email") is False:
            raise HTTPException(400, "This message is essential and must stay on email")
        upd.update(version=int(cur.get("version") or 1) + 1, updated_at=now_iso(), updated_by=user["id"], updated_by_name=user.get("name") or user.get("email"))
        await db.notification_template_history.insert_one({"id": uid(), "key": key, "before": {k: cur.get(k) for k in EDITABLE}, "after": upd, "by": user["id"], "at": now_iso()})
        await db.notification_templates.update_one({"key": key}, {"$set": upd}, upsert=True)
        return _public(await get_template(key))

    @r.post("/admin/notifications/templates/{key}/reset")
    async def reset_template(key: str, user: Dict = Depends(editors)):
        if key not in DEFAULTS:
            raise HTTPException(404, "Template not found")
        cur = await get_template(key)
        await db.notification_templates.update_one({"key": key}, {"$unset": {k: "" for k in TEXT_FIELDS + ("email", "whatsapp")},
                                                                  "$set": {"version": int(cur.get("version") or 1) + 1, "updated_at": now_iso(), "updated_by_name": user.get("name") or user.get("email")}})
        return _public(await get_template(key))

    @r.post("/admin/notifications/templates/{key}/preview")
    async def preview(key: str, data: TemplateIn, user: Dict = Depends(require_role("admin"))):
        if key not in DEFAULTS:
            raise HTTPException(404, "Template not found")
        t = {**await get_template(key), **{k: v for k, v in data.model_dump().items() if v is not None}}
        v = _sample(t)
        return {"subject": render(t.get("subject") or t["title"], v), "in_app_title": render(t["title"], v), "in_app_body": render(t["body"], v),
                "email_html": email_html(t, v), "whatsapp_text": render(whatsapp_body(t), v), "meta": meta_format(t)}

    @r.get("/admin/notifications/templates.csv")
    async def export(user: Dict = Depends(require_role("admin"))):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["key", "name", "category", "language", "whatsapp_on", "meta_template_id", "meta_body", "parameters_in_order", "button_label", "button_url", "issues"])
        for k in DEFAULTS:
            t = await get_template(k)
            m = meta_format(t)
            w.writerow([k, t["name"], t["category"].upper(), t.get("whatsapp_language") or "en", "yes" if t.get("whatsapp") else "no", t.get("whatsapp_template_id") or "",
                        m["body"], " | ".join(m["params"]), t.get("cta_label") or "", t.get("cta_url") or "", "; ".join(m["issues"])])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=notification-templates.csv"})

    @r.get("/admin/notifications/channels")
    async def channels(user: Dict = Depends(require_role("admin"))):
        s = await channel_settings()
        mapped = await db.notification_templates.count_documents({"whatsapp_template_id": {"$nin": ["", None]}})
        wa_on = sum(1 for k in DEFAULTS if DEFAULTS[k]["whatsapp"])
        consents = await db.users.count_documents({"notification_prefs.whatsapp_consent.given": True})
        return {"email": {"connected": bool(EMAIL_KEY)}, "in_app": {"connected": True},
                "whatsapp": {**s, "live": s["whatsapp_enabled"] and s["whatsapp_provider_ready"], "templates_mapped": mapped,
                             "templates_whatsapp_on": wa_on, "consents": consents}}

    @r.put("/admin/notifications/channels")
    async def save_channels(data: ChannelsIn, user: Dict = Depends(require_admin_role(require_role, "owner"))):
        if data.whatsapp_enabled and not (await channel_settings())["whatsapp_provider_ready"]:
            raise HTTPException(409, "WhatsApp provider isn't connected yet")
        await db.settings.update_one({"id": "notification_channels"}, {"$set": {"id": "notification_channels", "whatsapp_enabled": data.whatsapp_enabled,
                                                                                "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        return await channel_settings()

    @r.get("/admin/notifications/log")
    async def log(event: str = "", user: Dict = Depends(require_role("admin"))):
        q = {"event": event} if event else {}
        return await db.notification_log.find(q, {"_id": 0}).sort("at", -1).to_list(300)

    @r.get("/admin/notifications/whatsapp-consents.csv")
    async def consents_csv(user: Dict = Depends(require_role("admin"))):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["at", "action", "user_email", "number", "version", "ip", "user_agent", "text"])
        for c in await db.whatsapp_consents.find({}, {"_id": 0}).sort("at", -1).to_list(10000):
            w.writerow([c.get("at"), c.get("action"), c.get("user_email"), c.get("number"), c.get("version"), c.get("ip"), c.get("user_agent"), c.get("text")])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=whatsapp-consents.csv"})

    return r
