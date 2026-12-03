"""Connect to a Lawyer — paid consultation bookings (artist side + admin queue + cron)."""
import asyncio
import hmac
import io
import logging
import os
import zipfile
from datetime import datetime, timedelta, timezone, date
from typing import Dict, Optional

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

import credit_rates as _cr
import wallet_spend as _ws
from admin_team_routes import require_admin_role
from notifications import notify
from phone_util import require_phone
from storage import get_object, put_object

log = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
DISCLAIMER = "We connect you with an independent lawyer. Cross Media Networks does not provide legal advice itself."
TOPICS = ["Contract review", "Royalties / IPRS / ISAMRA", "Label or distribution agreement", "Copyright or takedown issue", "NDA", "Something else"]
TIMES = ["Morning", "Afternoon", "Evening"]
LANGUAGES = ["Punjabi", "Hindi", "English"]
STATUSES = ["requested", "confirmed", "completed", "cancelled_refunded"]
INCLUDE_KEYS = ("legal_consult_duration", "legal_consult_call_type", "legal_consult_follow_up")
MAX_DOC = 10 * 1024 * 1024
DOC_RETENTION_DAYS = 90
WINDOW_DAYS = 14
DEFAULT_CREDITS = 17
OVERDUE_WORKING_DAYS = 3
ARTIST_FIELDS = ("id", "topic", "description", "preferred_date", "preferred_time", "alternate_date", "language", "phone",
                 "credits_charged", "status", "confirmed_date", "confirmed_time", "cancel_reason", "created_at", "updated_at")
DOCX_CORE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties '
             'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
             'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"></cp:coreProperties>')
DOCX_APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties '
            'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"></Properties>')
DOCX_CUSTOM = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties '
               'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"></Properties>')


def _strip_pdf(body: bytes) -> bytes:
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(io.BytesIO(body))
    if reader.is_encrypted and not reader.decrypt(""):
        raise HTTPException(400, "This PDF is password-protected. Please remove the password and attach it again.")
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)
    writer.add_metadata({"/Producer": ""})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _strip_docx(body: bytes) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(body))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "docProps/core.xml":
                data = DOCX_CORE.encode()
            elif item.filename == "docProps/app.xml":
                data = DOCX_APP.encode()
            elif item.filename == "docProps/custom.xml":
                data = DOCX_CUSTOM.encode()
            info = zipfile.ZipInfo(item.filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(info, data)
    return out.getvalue()


def _clean_document(name: str, body: bytes):
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ("pdf", "docx"):
        raise HTTPException(400, "Attach a PDF or DOCX file.")
    if len(body) > MAX_DOC:
        raise HTTPException(400, "The document is larger than 10 MB.")
    try:
        if ext == "pdf":
            if not body.startswith(b"%PDF"):
                raise ValueError
            return _strip_pdf(body), "application/pdf", ext
        if not body.startswith(b"PK"):
            raise ValueError
        return _strip_docx(body), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ext
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, f"We couldn't read this {ext.upper()} file. Please check it opens and attach it again.")


def _working_days_since(iso: str, now: datetime) -> int:
    start = datetime.fromisoformat(iso).astimezone(IST).date()
    today, n, d = now.astimezone(IST).date(), 0, start
    while d < today:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def _date_ok(s: str, today: date) -> bool:
    try:
        d = date.fromisoformat(s)
    except ValueError:
        return False
    return today < d <= today + timedelta(days=WINDOW_DAYS)


class ConfirmIn(BaseModel):
    date: str
    time: str


class CancelIn(BaseModel):
    reason: str


class UpdateIn(BaseModel):
    assignee_id: Optional[str] = None
    note: Optional[str] = None


def offer_credits(pricing: Dict) -> int:
    return int(pricing.get("legal_consult_credits") or DEFAULT_CREDITS)


def build_legal_consult_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")
    seen_runs: set = set()

    async def _offer() -> Dict:
        p = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
        credits = offer_credits(p)
        return {"available": True, "credits": credits, "bookable": True, "disclaimer": DISCLAIMER,
                "referral_ok": not await _ws.is_blocked(db, "legal_consultation"),
                "topics": TOPICS, "times": TIMES, "languages": LANGUAGES, "window_days": WINDOW_DAYS}

    def _artist_view(d: Dict) -> Dict:
        out = {k: d.get(k) for k in ARTIST_FIELDS}
        out["document_name"] = (d.get("document") or {}).get("name") if not (d.get("document") or {}).get("deleted_at") else None
        return out

    async def _admin_view(d: Dict, now: datetime) -> Dict:
        out = {k: v for k, v in d.items() if k not in ("_id", "document", "idem_key")}
        doc = d.get("document") or {}
        out["document"] = {"name": doc.get("name"), "size": doc.get("size"), "deleted_at": doc.get("deleted_at"),
                           "delete_after": d.get("document_delete_after")} if doc else None
        out["overdue"] = d.get("status") == "requested" and _working_days_since(d["created_at"], now) >= OVERDUE_WORKING_DAYS
        return out

    @r.get("/legal-consult/offer")
    async def offer(user: Dict = Depends(require_role("artist"))):
        return await _offer()

    @r.get("/legal-consult/bookings")
    async def my_bookings(user: Dict = Depends(require_role("artist"))):
        docs = await db.legal_consultations.find({"artist_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
        return [_artist_view(d) for d in docs]

    @r.post("/legal-consult/bookings")
    async def book(topic: str = Form(...), description: str = Form(...), preferred_date: str = Form(...),
                   preferred_time: str = Form(...), language: str = Form(...), phone: str = Form(...),
                   idem_key: str = Form(...), alternate_date: str = Form(""), file: Optional[UploadFile] = File(None),
                   user: Dict = Depends(require_role("artist"))):
        o = await _offer()
        if not o["bookable"]:
            raise HTTPException(409, "Booking for Connect to a Lawyer isn't open yet.")
        idem_key = idem_key.strip()[:80]
        if not idem_key:
            raise HTTPException(400, "Missing booking key")
        existing = await db.legal_consultations.find_one({"artist_id": user["id"], "idem_key": idem_key}, {"_id": 0})
        if existing:
            if existing.get("status") == "processing":
                raise HTTPException(409, "This booking is already being submitted.")
            return _artist_view(existing)
        today = datetime.now(IST).date()
        if topic not in TOPICS:
            raise HTTPException(400, "Choose what you need help with.")
        if not description.strip():
            raise HTTPException(400, "Tell us briefly about it.")
        if not _date_ok(preferred_date, today):
            raise HTTPException(400, f"Pick a preferred date within the next {WINDOW_DAYS} days.")
        if alternate_date and not _date_ok(alternate_date, today):
            raise HTTPException(400, f"Pick an alternate date within the next {WINDOW_DAYS} days.")
        if preferred_time not in TIMES:
            raise HTTPException(400, "Choose a preferred time.")
        if language not in LANGUAGES:
            raise HTTPException(400, "Choose a preferred language.")
        e164 = require_phone(phone)[0]
        clean = None
        if file is not None and file.filename:
            body = await file.read(MAX_DOC + 1)
            clean = _clean_document(file.filename, body)
        credits = o["credits"]
        p = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
        now = now_iso()
        doc = {"id": uid(), "idem_key": idem_key, "artist_id": user["id"], "artist_name": user.get("name"), "artist_email": user.get("email"),
               "topic": topic, "description": description.strip()[:3000], "preferred_date": preferred_date, "preferred_time": preferred_time,
               "alternate_date": alternate_date or "", "language": language, "phone": e164, "credits_charged": credits,
               "cost_inr": p.get("legal_consult_cost_inr"), "rates": _cr.snapshot(await _cr.rates()), "status": "processing",
               "assignee_id": "", "assignee_name": "", "notes": [], "confirmed_date": "", "confirmed_time": "", "cancel_reason": "",
               "document": None, "created_at": now, "updated_at": now, "status_history": []}
        try:
            await db.legal_consultations.insert_one(doc)
        except DuplicateKeyError:
            raise HTTPException(409, "This booking is already being submitted.")
        blocked = await _ws.is_blocked(db, "legal_consultation")
        try:
            split = await _ws.charge(db, user["id"], credits if blocked else 0, 0 if blocked else credits)
        except HTTPException:
            await db.legal_consultations.delete_one({"id": doc["id"]})
            raise
        await db.legal_consultations.update_one({"id": doc["id"]}, {"$set": {"paid_split": split}})
        await _ws.log_tx(db, uid, now_iso, user["id"], "legal_consult", split, -1, "Connect to a Lawyer", legal_consult_id=doc["id"])
        doc["paid_split"] = split
        await db.wallet_transactions.insert_one({"id": uid(), "user_id": user["id"], "type": "debit", "amount": credits,
                                                 "reason": "Connect to a Lawyer", "legal_consult_id": doc["id"], "at": now})
        sets = {"status": "requested", "status_history": [{"status": "requested", "at": now, "by": user["id"]}]}
        if clean:
            data, ct, ext = clean
            key = Fernet.generate_key()
            path = f"legal-consults/{doc['id']}/{uid()}.bin"
            try:
                await asyncio.to_thread(put_object, path, Fernet(key).encrypt(data), "application/octet-stream")
                sets["document"] = {"path": path, "key": key.decode(), "name": file.filename[:200], "content_type": ct,
                                    "size": len(data), "uploaded_at": now}
            except Exception:
                log.exception("legal consult upload failed")
                sets["upload_failed"] = True
        await db.legal_consultations.update_one({"id": doc["id"]}, {"$set": sets})
        doc.update(sets)
        await notify(user, "legal_consult_requested", {"credits": credits, "date": preferred_date, "time": preferred_time})
        await notify("admins", "admin_legal_consult_new", {"artist": user.get("name") or user.get("email"), "topic": topic,
                                                          "date": preferred_date, "time": preferred_time, "language": language})
        out = _artist_view(doc)
        if sets.get("upload_failed"):
            out["warning"] = "Your booking is in, but the document didn't upload. Our team will ask you for it."
        return out

    # ---- admin ----
    async def _get(cid: str) -> Dict:
        d = await db.legal_consultations.find_one({"id": cid, "status": {"$ne": "processing"}}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Consultation not found")
        return d

    async def _move(d: Dict, frm, to: str, user: Dict, extra: Dict) -> bool:
        now = now_iso()
        res = await db.legal_consultations.update_one({"id": d["id"], "status": {"$in": frm}}, {
            "$set": {"status": to, "updated_at": now, **extra},
            "$push": {"status_history": {"status": to, "at": now, "by": user.get("name") or user.get("email")}}})
        return bool(res.modified_count)

    @r.get("/admin/legal-consults")
    async def admin_list(status: str = "", user: Dict = Depends(team)):
        q: Dict = {"status": status if status in STATUSES else {"$ne": "processing"}}
        now = datetime.now(timezone.utc)
        items = [await _admin_view(d, now) for d in await db.legal_consultations.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)]
        members = await db.users.find({"role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1, "admin_role": 1}).to_list(100)
        counts = {s: await db.legal_consultations.count_documents({"status": s}) for s in STATUSES}
        return {"items": items, "team": members, "counts": counts, "statuses": STATUSES, "me": user["id"],
                "my_role": user.get("admin_role") or "owner"}

    @r.patch("/admin/legal-consults/{cid}")
    async def admin_update(cid: str, data: UpdateIn, user: Dict = Depends(team)):
        await _get(cid)
        op: Dict = {"$set": {"updated_at": now_iso()}}
        if data.assignee_id is not None:
            m = await db.users.find_one({"id": data.assignee_id, "role": "admin"}, {"_id": 0, "name": 1, "email": 1}) if data.assignee_id else {}
            if m is None:
                raise HTTPException(400, "Pick a team member")
            op["$set"].update({"assignee_id": data.assignee_id, "assignee_name": (m or {}).get("name") or (m or {}).get("email") or ""})
        if data.note and data.note.strip():
            op["$push"] = {"notes": {"text": data.note.strip()[:2000], "by": user.get("name") or user.get("email"), "at": now_iso()}}
        await db.legal_consultations.update_one({"id": cid}, op)
        return {"ok": True}

    @r.post("/admin/legal-consults/{cid}/confirm")
    async def admin_confirm(cid: str, data: ConfirmIn, user: Dict = Depends(team)):
        d = await _get(cid)
        try:
            date.fromisoformat(data.date)
        except ValueError:
            raise HTTPException(400, "Enter the confirmed date")
        if not data.time.strip():
            raise HTTPException(400, "Enter the confirmed time")
        if not await _move(d, ["requested", "confirmed"], "confirmed", user, {"confirmed_date": data.date, "confirmed_time": data.time.strip()[:40]}):
            raise HTTPException(409, "Only requested or confirmed bookings can be (re)confirmed")
        await notify(d["artist_id"], "legal_consult_confirmed", {"date": data.date, "time": data.time.strip()})
        return {"ok": True}

    @r.post("/admin/legal-consults/{cid}/complete")
    async def admin_complete(cid: str, user: Dict = Depends(team)):
        d = await _get(cid)
        after = (datetime.now(timezone.utc) + timedelta(days=DOC_RETENTION_DAYS)).isoformat()
        if not await _move(d, ["confirmed"], "completed", user, {"completed_at": now_iso(), "document_delete_after": after}):
            raise HTTPException(409, "Only confirmed bookings can be marked completed")
        await notify(d["artist_id"], "legal_consult_completed", {})
        return {"ok": True}

    @r.post("/admin/legal-consults/{cid}/cancel-refund")
    async def admin_cancel(cid: str, data: CancelIn, user: Dict = Depends(team)):
        d = await _get(cid)
        reason = data.reason.strip()[:500]
        if not reason:
            raise HTTPException(400, "Tell the artist why")
        if not await _move(d, ["requested", "confirmed"], "cancelled_refunded", user, {"cancel_reason": reason, "refunded_at": now_iso()}):
            raise HTTPException(409, "This booking can't be cancelled now")
        amount = int(d.get("credits_charged") or 0)
        back = await _ws.refund(db, d["artist_id"], d.get("paid_split"), amount)
        await db.legal_consultations.update_one({"id": cid}, {"$set": {"refund_split": back}})
        await _ws.log_tx(db, uid, now_iso, d["artist_id"], "legal_consult_refund", back, 1, "Connect to a Lawyer — refund", legal_consult_id=cid)
        await db.wallet_transactions.insert_one({"id": uid(), "user_id": d["artist_id"], "type": "credit", "amount": amount, "split": back,
                                                 "reason": "Connect to a Lawyer — refund", "legal_consult_id": cid, "at": now_iso()})
        await notify(d["artist_id"], "legal_consult_refunded", {"credits": amount, "reason": reason})
        return {"ok": True, "refunded": amount}

    @r.get("/admin/legal-consults/{cid}/document")
    async def admin_document(cid: str, user: Dict = Depends(require_role("admin"))):
        d = await _get(cid)
        if (user.get("admin_role") or "owner") != "owner" and user["id"] != d.get("assignee_id"):
            raise HTTPException(403, "Only the Owner and the assigned team member can open this document")
        doc = d.get("document") or {}
        if not doc or doc.get("deleted_at"):
            raise HTTPException(404, "No document on this booking")
        blob, _ = await asyncio.to_thread(get_object, doc["path"])
        await db.legal_consultations.update_one({"id": cid}, {"$push": {"document_access": {"by": user["id"], "at": now_iso()}}})
        safe = "".join(c for c in doc["name"] if c.isalnum() or c in "._- ") or "document"
        return Response(Fernet(doc["key"].encode()).decrypt(blob), media_type=doc["content_type"],
                        headers={"Content-Disposition": f'attachment; filename="{safe}"', "Cache-Control": "no-store"})

    async def sweep():
        now = datetime.now(timezone.utc)
        for d in await db.legal_consultations.find({"status": "completed", "document.path": {"$exists": True},
                                                    "document.deleted_at": {"$exists": False},
                                                    "document_delete_after": {"$lte": now.isoformat()}}, {"_id": 0}).to_list(500):
            try:
                await asyncio.to_thread(put_object, d["document"]["path"], b"", "application/octet-stream")
            except Exception:
                log.exception("legal doc overwrite failed %s", d["id"])
            await db.legal_consultations.update_one({"id": d["id"]}, {"$set": {"document.deleted_at": now_iso(), "document.key": "", "document.path": ""}})
        late = []
        for d in await db.legal_consultations.find({"status": "requested", "overdue_flagged_at": {"$exists": False}}, {"_id": 0}).to_list(500):
            if _working_days_since(d["created_at"], now) >= OVERDUE_WORKING_DAYS:
                late.append(d)
                await db.legal_consultations.update_one({"id": d["id"]}, {"$set": {"overdue_flagged_at": now_iso()}})
        if late:
            await notify("admins", "admin_legal_consult_overdue", {"count": len(late), "artists": ", ".join(x.get("artist_name") or "" for x in late)})
        return {"deleted": True, "flagged": len(late)}

    @r.post("/cron/referral-expiry")
    async def cron_expiry(request: Request):
        # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or not hmac.compare_digest(auth[7:], os.environ["WEBHOOK_CRON_SECRET"]):
            raise HTTPException(401, "Unauthorized")
        asyncio.create_task(_ws.expire_referral(db, uid, now_iso))
        return {"ok": True}

    @r.post("/cron/legal-consults")
    async def cron(request: Request):
        # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or not hmac.compare_digest(auth[7:], os.environ["WEBHOOK_CRON_SECRET"]):
            raise HTTPException(401, "Unauthorized")
        run = request.headers.get("X-Webhook-Id", "")
        if run and run in seen_runs:
            return {"ok": True, "duplicate": True}
        if run:
            seen_runs.add(run)
        asyncio.create_task(sweep())
        return {"ok": True}

    r.sweep = sweep
    return r


async def ensure_indexes(db):
    await db.legal_consultations.create_index([("artist_id", 1), ("idem_key", 1)], unique=True)
