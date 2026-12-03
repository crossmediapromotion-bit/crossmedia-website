import asyncio
import logging
import time
from datetime import datetime, timezone, timedelta
from html import escape
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from storage import put_object, get_object
from notifications import notify

logger = logging.getLogger(__name__)

TOPICS = ["My campaign", "Credits and payment", "Influencer or pages selection", "AI music video", "Show bookings", "Something else"]
CONTACT = ["Phone call", "WhatsApp", "Email"]
STATUSES = ["new", "contacted", "closed"]
FILE_EXT = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "pdf": "application/pdf"}
MAX_FILE = 10 * 1024 * 1024
MAX_FILES = 3
RATE_MAX, RATE_WINDOW = 5, 3600


class StatusIn(BaseModel):
    status: str


def _email_html(q: Dict) -> str:
    rows = [("Name", q["user_name"]), ("Phone", q["user_phone"] or "—"), ("Email", q["user_email"]),
            ("Prefers", q["contact_method"]), ("Topic", q["topic"])]
    if q.get("campaign_name"):
        rows.append(("Campaign", q["campaign_name"]))
    table = "".join(f"<tr><td style='padding:4px 12px 4px 0;color:#64748b'>{k}</td><td style='padding:4px 0;color:#0f172a'><b>{escape(str(v))}</b></td></tr>" for k, v in rows)
    files = f"<p style='color:#64748b;font-size:13px'>{len(q['attachments'])} attachment(s) — view them in Admin → Queries.</p>" if q["attachments"] else ""
    return f"<table>{table}</table><p style='white-space:pre-wrap;color:#0f172a;border-left:3px solid #db2777;padding-left:12px'>{escape(q['message'])}</p>{files}"


def build_support_query_router(db, require_role, get_current_user, uid, now_iso, admin_email: str):
    r = APIRouter(prefix="/api")

    @r.post("/support-queries")
    async def create_query(
        topic: str = Form(...),
        message: str = Form(...),
        contact_method: str = Form("WhatsApp"),
        campaign_id: str = Form(""),
        website: str = Form(""),
        started_at: int = Form(0),
        files: List[UploadFile] = File(default=[]),
        user: Dict = Depends(get_current_user),
    ):
        if website:
            raise HTTPException(400, "Invalid submission")
        if not started_at or time.time() * 1000 - started_at < 3000:
            raise HTTPException(400, "Please take a moment before sending.")
        if topic not in TOPICS:
            raise HTTPException(400, "Choose what this is about")
        if contact_method not in CONTACT:
            raise HTTPException(400, "Choose how we should reach you")
        message = message.strip()
        if len(message) < 20:
            raise HTTPException(400, "Message must be at least 20 characters")
        files = [f for f in files if f and f.filename]
        if len(files) > MAX_FILES:
            raise HTTPException(400, f"Up to {MAX_FILES} files")
        since = (datetime.now(timezone.utc) - timedelta(seconds=RATE_WINDOW)).isoformat()
        if await db.support_queries.count_documents({"user_id": user["id"], "created_at": {"$gte": since}}) >= RATE_MAX:
            raise HTTPException(429, "You've sent several queries in the last hour. Please try again later.")
        campaign_name = ""
        if campaign_id and topic == "My campaign":
            camp = await db.campaigns.find_one({"id": campaign_id, "artist_id": user["id"]}, {"_id": 0, "brief": 1})
            if not camp:
                raise HTTPException(400, "Campaign not found")
            campaign_name = (camp.get("brief") or {}).get("song_name") or ""
        else:
            campaign_id = ""
        qid = uid()
        attachments = []
        for f in files:
            ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
            if ext not in FILE_EXT:
                raise HTTPException(400, "Only images or PDF files are allowed")
            data = await f.read(MAX_FILE + 1)
            if len(data) > MAX_FILE:
                raise HTTPException(400, f"{f.filename} is larger than 10 MB")
            key = f"support-queries/{qid}/{uid()}.{ext}"
            try:
                await asyncio.to_thread(put_object, key, data, FILE_EXT[ext])
            except Exception:
                logger.exception("query upload failed")
                raise HTTPException(500, "Upload failed")
            attachments.append({"key": key, "name": f.filename, "content_type": FILE_EXT[ext], "size": len(data)})
        doc = {
            "id": qid, "user_id": user["id"], "user_name": user.get("name") or (user.get("email") or "").split("@")[0],
            "user_email": user.get("email") or "", "user_phone": user.get("phone") or user.get("whatsapp") or "",
            "user_role": user.get("role"), "topic": topic, "campaign_id": campaign_id, "campaign_name": campaign_name,
            "message": message, "contact_method": contact_method, "attachments": attachments,
            "status": "new", "created_at": now_iso(),
        }
        await db.support_queries.insert_one(doc)
        if admin_email:
            asyncio.create_task(notify({"email": admin_email, "name": "Team"}, "admin_support_query", {"topic": topic, "user": doc["user_name"], "_extra_html": _email_html(doc)}))
        return {"ok": True}

    @r.get("/admin/support-queries")
    async def admin_list(status: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        q = {"status": status} if status in STATUSES else {"status": {"$in": ["new", "contacted"]}} if status == "open" else {}
        return await db.support_queries.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)

    @r.patch("/admin/support-queries/{qid}")
    async def admin_status(qid: str, data: StatusIn, user: Dict = Depends(require_role("admin"))):
        if data.status not in STATUSES:
            raise HTTPException(400, "Invalid status")
        res = await db.support_queries.update_one({"id": qid}, {"$set": {"status": data.status, "status_at": now_iso(), "status_by": user["id"]}})
        if not res.matched_count:
            raise HTTPException(404, "Query not found")
        return {"ok": True}

    @r.get("/admin/support-queries/{qid}/files/{idx}")
    async def admin_file(qid: str, idx: int, user: Dict = Depends(require_role("admin"))):
        doc = await db.support_queries.find_one({"id": qid}, {"_id": 0, "attachments": 1})
        atts = (doc or {}).get("attachments") or []
        if idx < 0 or idx >= len(atts):
            raise HTTPException(404, "File not found")
        data, ct = await asyncio.to_thread(get_object, atts[idx]["key"])
        return Response(content=data, media_type=atts[idx].get("content_type") or ct,
                        headers={"Content-Disposition": f'inline; filename="{atts[idx]["name"]}"'})

    return r
