import asyncio
import io
import logging
import os
from html import escape
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel

from storage import put_object, get_object
from notifications import notify

logger = logging.getLogger(__name__)

SECTIONS = [
    ("profile", "Profile"),
    ("content", "Content"),
    ("engagement", "Engagement"),
    ("release_strategy", "Release Strategy"),
    ("streaming", "Streaming"),
]
IMG_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
MAX_IMG = 10 * 1024 * 1024
MAX_SHOTS = 8
LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "logo-icon.png")


class Release(BaseModel):
    title: str = ""
    date: str = ""
    link: str = ""


class Shot(BaseModel):
    key: str
    name: str = ""


class AuditIntakeIn(BaseModel):
    stage_name: str
    city: str = ""
    genre: str = ""
    career_stage: str = ""
    years_active: str = ""
    instagram: str
    youtube: str = ""
    spotify: str = ""
    apple_music: str = ""
    other_links: str = ""
    spotify_monthly_listeners: str = ""
    instagram_followers: str = ""
    youtube_subscribers: str = ""
    releases: List[Release] = []
    goals: List[str] = []
    goal_note: str = ""
    pain_point: str = ""
    budget: str = ""
    screenshots: List[Shot] = []


class SectionIn(BaseModel):
    score: Optional[int] = None
    findings: str = ""
    recommendations: str = ""


class ReportIn(BaseModel):
    summary: str = ""
    sections: Dict[str, SectionIn] = {}


class AuditSettingsIn(BaseModel):
    enabled: bool = False
    tester_emails: List[str] = []


def _overall(sections: Dict[str, Any]) -> Optional[float]:
    scores = [s.get("score") for s in sections.values() if isinstance(s.get("score"), int)]
    return round(sum(scores) / len(scores), 1) if scores else None


def _para(text: str) -> str:
    return escape(text or "").replace("\n", "<br/>")


def build_report_pdf(req: Dict[str, Any], report: Dict[str, Any]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

    pink, ink, muted, line = HexColor("#db2777"), HexColor("#0f172a"), HexColor("#64748b"), HexColor("#e2e8f0")
    p = req.get("payload") or {}
    artist = p.get("stage_name") or req.get("artist_name") or "Artist"
    published = (report.get("published_at") or report.get("updated_at") or "")[:10]

    def header(c, doc):
        w, h = A4
        c.saveState()
        if os.path.exists(LOGO_PATH):
            c.drawImage(LOGO_PATH, 18 * mm, h - 26 * mm, 13 * mm, 13 * mm, mask="auto", preserveAspectRatio=True)
        c.setFillColor(ink)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(35 * mm, h - 19 * mm, "Audit Report")
        c.setFont("Helvetica", 9)
        c.setFillColor(muted)
        c.drawString(35 * mm, h - 24 * mm, "Cross Media — Free Artist Audit")
        c.drawRightString(w - 18 * mm, h - 19 * mm, artist)
        if published:
            c.drawRightString(w - 18 * mm, h - 24 * mm, published)
        c.setStrokeColor(pink)
        c.setLineWidth(1.2)
        c.line(18 * mm, h - 30 * mm, w - 18 * mm, h - 30 * mm)
        c.setFont("Helvetica", 8)
        c.drawString(18 * mm, 12 * mm, "Cross Media · Confidential report prepared for " + artist)
        c.drawRightString(w - 18 * mm, 12 * mm, f"Page {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=38 * mm, bottomMargin=20 * mm)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13, textColor=ink, spaceAfter=4)
    lbl = ParagraphStyle("lbl", fontName="Helvetica-Bold", fontSize=8, textColor=pink, spaceBefore=6, spaceAfter=2)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=ink)
    big = ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=28, textColor=pink, leading=32)

    sections = report.get("sections") or {}
    overall = _overall(sections)
    story: List[Any] = []
    story.append(Paragraph(f"{overall if overall is not None else '—'} <font size=12 color='#64748b'>/ 10 overall</font>", big))
    story.append(Spacer(1, 4))
    if report.get("summary"):
        story.append(Paragraph(_para(report["summary"]), body))
    story.append(Spacer(1, 8))

    rows = [[name, f"{(sections.get(k) or {}).get('score') or '—'} / 10"] for k, name in SECTIONS]
    t = Table(rows, colWidths=[120 * mm, 54 * mm])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 10),
        ("FONT", (1, 0), (1, -1), "Helvetica-Bold", 10),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [t, Spacer(1, 14)]

    for k, name in SECTIONS:
        s = sections.get(k) or {}
        block = [Paragraph(f"{name} <font color='#db2777'>{s.get('score') or '—'}/10</font>", h2)]
        if s.get("findings"):
            block += [Paragraph("FINDINGS", lbl), Paragraph(_para(s["findings"]), body)]
        if s.get("recommendations"):
            block += [Paragraph("RECOMMENDATIONS", lbl), Paragraph(_para(s["recommendations"]), body)]
        block.append(Spacer(1, 12))
        story.append(KeepTogether(block))

    doc.build(story, onFirstPage=header, onLaterPages=header)
    return buf.getvalue()


def build_audit_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")

    async def _settings() -> Dict[str, Any]:
        d = await db.settings.find_one({"id": "audit_v2"}, {"_id": 0}) or {}
        return {"enabled": bool(d.get("enabled")), "tester_emails": d.get("tester_emails") or []}

    async def _v2_on(user: Dict) -> bool:
        s = await _settings()
        return s["enabled"] or (user.get("email") or "").lower() in [e.lower() for e in s["tester_emails"]]

    async def _get_v2(rid: str, artist_id: Optional[str] = None) -> Dict[str, Any]:
        q: Dict[str, Any] = {"id": rid, "request_type": "artist_audit", "audit_v2": True}
        if artist_id:
            q["artist_id"] = artist_id
        doc = await db.free_service_requests.find_one(q, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Audit not found")
        return doc

    def _pdf_response(req, report):
        data = build_report_pdf(req, report)
        name = ((req.get("payload") or {}).get("stage_name") or "artist").replace(" ", "-").lower()
        return Response(content=data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="audit-report-{name}.pdf"'})

    @r.get("/audit/flag")
    async def audit_flag(user: Dict = Depends(require_role("artist"))):
        return {"v2": await _v2_on(user)}

    @r.post("/audit/uploads")
    async def audit_upload(file: UploadFile = File(...), user: Dict = Depends(require_role("artist"))):
        if not await _v2_on(user):
            raise HTTPException(403, "Not available")
        fname = file.filename or "screenshot.png"
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in IMG_EXT:
            raise HTTPException(400, "Only PNG, JPG or WEBP images are supported")
        data = await file.read(MAX_IMG + 1)
        if len(data) > MAX_IMG:
            raise HTTPException(400, "Image too large (max 10 MB)")
        key = f"audit-uploads/{user['id']}/{uid()}.{ext}"
        try:
            await asyncio.to_thread(put_object, key, data, IMG_EXT[ext])
        except Exception:
            logger.exception("audit screenshot upload failed")
            raise HTTPException(500, "Upload failed")
        return {"key": key, "name": fname}

    @r.post("/audit/requests")
    async def audit_create(data: AuditIntakeIn, user: Dict = Depends(require_role("artist"))):
        raise HTTPException(410, "This service is no longer offered")
        if not await _v2_on(user):
            raise HTTPException(403, "Not available")
        if not data.stage_name.strip() or not data.instagram.strip():
            raise HTTPException(400, "Artist name and Instagram are required")
        if len(data.screenshots) > MAX_SHOTS:
            raise HTTPException(400, f"Up to {MAX_SHOTS} screenshots")
        prefix = f"audit-uploads/{user['id']}/"
        if any(not s.key.startswith(prefix) for s in data.screenshots):
            raise HTTPException(400, "Invalid screenshot")
        dup = await db.free_service_requests.find_one({
            "artist_id": user["id"], "request_type": "artist_audit", "status": {"$in": ["new", "in_progress"]},
        })
        if dup:
            raise HTTPException(409, "Your audit is already in progress. We will follow up soon.")
        now = now_iso()
        payload = data.model_dump()
        payload["releases"] = [x for x in payload["releases"] if x.get("title")][:3]
        doc = {
            "id": uid(), "artist_id": user["id"], "artist_name": user.get("name"),
            "artist_email": user.get("email"), "artist_phone": user.get("phone") or user.get("whatsapp"),
            "request_type": "artist_audit", "audit_v2": True, "status": "new", "payload": payload,
            "credits_paid": 0, "documents": [], "admin_notes": "", "assignee": "", "close_reason": "",
            "report_key": "", "report_file_name": "", "report_draft": None, "report": None,
            "created_at": now, "updated_at": now,
            "status_history": [{"status": "new", "at": now, "by": user["id"]}],
        }
        await db.free_service_requests.insert_one(doc)
        await notify(user, "service_request_received", {"service": "Free Artist Audit", "_ref": {"link": "/artist/services/free-artist-audit"}})
        doc.pop("_id", None)
        return doc

    @r.get("/audit/requests")
    async def audit_mine(user: Dict = Depends(require_role("artist"))):
        rows = await db.free_service_requests.find(
            {"artist_id": user["id"], "request_type": "artist_audit", "audit_v2": True},
            {"_id": 0, "report_draft": 0},
        ).sort("created_at", -1).to_list(100)
        return rows

    @r.get("/audit/requests/{rid}/report")
    async def audit_report(rid: str, user: Dict = Depends(require_role("artist"))):
        doc = await _get_v2(rid, user["id"])
        if not doc.get("report"):
            raise HTTPException(404, "Report not published yet")
        doc.pop("report_draft", None)
        return doc

    @r.get("/audit/requests/{rid}/report.pdf")
    async def audit_report_pdf(rid: str, user: Dict = Depends(require_role("artist"))):
        doc = await _get_v2(rid, user["id"])
        if not doc.get("report"):
            raise HTTPException(404, "Report not published yet")
        return _pdf_response(doc, doc["report"])

    @r.get("/admin/audit/settings")
    async def admin_audit_settings(user: Dict = Depends(require_role("admin"))):
        return await _settings()

    @r.put("/admin/audit/settings")
    async def admin_audit_settings_save(data: AuditSettingsIn, user: Dict = Depends(require_role("admin"))):
        emails = sorted({e.strip().lower() for e in data.tester_emails if e.strip()})
        await db.settings.update_one({"id": "audit_v2"}, {"$set": {
            "id": "audit_v2", "enabled": data.enabled, "tester_emails": emails,
            "updated_at": now_iso(), "updated_by": user["id"],
        }}, upsert=True)
        return await _settings()

    @r.get("/admin/audit/requests")
    async def admin_audit_list(user: Dict = Depends(require_role("admin"))):
        return await db.free_service_requests.find(
            {"request_type": "artist_audit", "audit_v2": True}, {"_id": 0},
        ).sort("created_at", -1).to_list(1000)

    @r.get("/admin/audit/requests/{rid}")
    async def admin_audit_get(rid: str, user: Dict = Depends(require_role("admin"))):
        return await _get_v2(rid)

    @r.get("/admin/audit/requests/{rid}/screenshots/{idx}")
    async def admin_audit_shot(rid: str, idx: int, user: Dict = Depends(require_role("admin"))):
        doc = await _get_v2(rid)
        shots = (doc.get("payload") or {}).get("screenshots") or []
        if idx < 0 or idx >= len(shots):
            raise HTTPException(404, "Screenshot not found")
        try:
            data, ct = await asyncio.to_thread(get_object, shots[idx]["key"])
        except Exception:
            logger.exception("audit screenshot fetch failed")
            raise HTTPException(500, "Fetch failed")
        return Response(content=data, media_type=ct or "image/png")

    @r.put("/admin/audit/requests/{rid}/report")
    async def admin_audit_save(rid: str, data: ReportIn, user: Dict = Depends(require_role("admin"))):
        doc = await _get_v2(rid)
        sections = {}
        for k, _ in SECTIONS:
            s = data.sections.get(k) or SectionIn()
            if s.score is not None and not 1 <= s.score <= 10:
                raise HTTPException(400, "Scores must be between 1 and 10")
            sections[k] = s.model_dump()
        draft = {"summary": data.summary, "sections": sections, "overall": _overall(sections),
                 "updated_at": now_iso(), "updated_by": user["id"]}
        updates: Dict[str, Any] = {"report_draft": draft, "updated_at": now_iso()}
        if doc.get("status") == "new":
            updates["status"] = "in_progress"
            updates["status_history"] = (doc.get("status_history") or []) + [{"status": "in_progress", "at": now_iso(), "by": user["id"]}]
        await db.free_service_requests.update_one({"id": rid}, {"$set": updates})
        return await _get_v2(rid)

    @r.get("/admin/audit/requests/{rid}/report.pdf")
    async def admin_audit_pdf(rid: str, user: Dict = Depends(require_role("admin"))):
        doc = await _get_v2(rid)
        rep = doc.get("report_draft") or doc.get("report")
        if not rep:
            raise HTTPException(404, "Save the report first")
        return _pdf_response(doc, rep)

    @r.post("/admin/audit/requests/{rid}/publish")
    async def admin_audit_publish(rid: str, request: Request, user: Dict = Depends(require_role("admin"))):
        doc = await _get_v2(rid)
        draft = doc.get("report_draft")
        if not draft:
            raise HTTPException(400, "Save the report first")
        missing = [name for k, name in SECTIONS
                   if not (draft["sections"].get(k) or {}).get("score") or not (draft["sections"].get(k) or {}).get("findings", "").strip()]
        if missing:
            raise HTTPException(400, f"Add a score and findings for: {', '.join(missing)}")
        now = now_iso()
        first = not doc.get("report")
        report = {**draft, "published_at": now if first else doc["report"].get("published_at", now), "republished_at": None if first else now}
        updates: Dict[str, Any] = {"report": report, "status": "completed", "updated_at": now}
        if doc.get("status") != "completed":
            updates["status_history"] = (doc.get("status_history") or []) + [{"status": "completed", "at": now, "by": user["id"]}]
        await db.free_service_requests.update_one({"id": rid}, {"$set": updates})
        overall = report.get("overall")
        await notify(doc["artist_id"], "audit_report_ready" if first else "audit_report_updated", {
            "link": f"/artist/audit-report/{rid}", "score_line": f"Overall score: {overall}/10." if overall is not None else ""})
        return await _get_v2(rid)

    return r
