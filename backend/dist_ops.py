"""Distribution operations: release-date rules, artwork checks, admin original-file downloads, deadline view."""
import asyncio
import base64
import hashlib
import hmac
import io
import os
import re
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from notifications import notify

IST = timezone(timedelta(hours=5, minutes=30))
LEAD_DAYS = 7
OPEN = ("submitted", "under_review", "approved", "needs_fixing")
TITLE_FIELDS = ("song_title", "primary_artist", "label_name", "p_line", "c_line", "producer_engineer")
LIST_FIELDS = ("featured_artists", "singers", "lyricists", "composers", "music_directors")
DL_TTL = 600


def today() -> date:
    return datetime.now(IST).date()


def fmt_date(v) -> str:
    if not v:
        return ""
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.replace("Z", "+00:00")) if "T" in v else date.fromisoformat(v[:10])
        except ValueError:
            return v
    if isinstance(v, datetime):
        v = (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(IST).date()
    return f"{v.day} {v.strftime('%b %Y')}"


def check_release_date(s: Optional[str]) -> str:
    try:
        d = date.fromisoformat((s or "")[:10])
    except ValueError:
        raise HTTPException(400, "Pick a release date")
    first = today() + timedelta(days=LEAD_DAYS)
    if d < first:
        raise HTTPException(400, f"Pick a date at least {LEAD_DAYS} days from today. The earliest is {fmt_date(first)}.")
    return d.isoformat()


def check_artwork(data: bytes) -> Dict:
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        fmt, (w, h), mode = im.format, im.size, im.mode
    except Exception:
        raise HTTPException(400, "We could not open this image. Upload a JPG or PNG.")
    if fmt not in ("JPEG", "PNG"):
        raise HTTPException(400, "Your cover must be a JPG or PNG file.")
    if mode == "CMYK":
        raise HTTPException(400, "Your cover is CMYK. Music stores need RGB. Export it again in RGB and upload that.")
    if mode == "RGBA" and im.getchannel("A").getextrema()[0] < 255:
        raise HTTPException(400, "Your cover has transparent areas. Music stores need a solid RGB image. Export it again without transparency.")
    if mode not in ("RGB", "RGBA"):
        raise HTTPException(400, f"Your cover is in {mode} colour mode. Music stores need RGB. Export it again in RGB and upload that.")
    if w < 3000 or h < 3000:
        raise HTTPException(400, f"Your cover is {w} × {h}. Music stores need at least 3000 × 3000. Please upload a larger version.")
    if w != h:
        raise HTTPException(400, f"Your cover is {w} × {h}. It must be perfectly square, for example 3000 × 3000.")
    return {"width": w, "height": h, "color_mode": mode, "format": fmt}


def _not_started(p: Dict) -> int:
    return sum(1 for x in (p.get("platforms") or []) if x.get("status") == "not_started" and not x.get("excluded"))


def tone(days: Optional[int], status: Optional[str]) -> str:
    if status == "live":
        return "live"
    if days is None:
        return "normal"
    if days < 0:
        return "overdue"
    return "red" if days < 3 else "amber" if days <= 7 else "normal"


def release_info(doc: Dict) -> Dict:
    p = doc.get("payload") or {}
    try:
        d = date.fromisoformat((p.get("release_date") or "")[:10])
    except ValueError:
        return {"days": None, "missed": False, "tone": "normal", "label": "", "early_live": False}
    days = (d - today()).days
    live = doc.get("dist_status") == "live"
    ld = (doc.get("live_date") or "")[:10]
    early = live and ((ld and ld < d.isoformat()) or (not ld and days > 0))
    return {"days": days, "missed": days < 0 and not live and doc.get("dist_status") != "rejected",
            "tone": tone(days, doc.get("dist_status")), "label": fmt_date(d), "early_live": bool(early),
            "early_confirmed": doc.get("live_early_confirmed") if early else None}


def _safe(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "", (s or "").strip()) or "Untitled"


def _base_name(p: Dict) -> str:
    return f"{_safe(p.get('primary_artist'))} - {_safe(p.get('song_title'))}"


def _secret() -> bytes:
    return (os.environ.get("WEBHOOK_CRON_SECRET") or os.environ["JWT_SECRET"]).encode()


def _sign(rid: str, what: str, admin_id: str, exp: int) -> str:
    raw = f"{rid}.{what}.{admin_id}.{exp}"
    sig = base64.urlsafe_b64encode(hmac.new(_secret(), raw.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return f"{base64.urlsafe_b64encode(raw.encode()).rstrip(b'=').decode()}.{sig}"


def _verify(t: str) -> Optional[Dict]:
    try:
        a, sig = t.split(".", 1)
        raw = base64.urlsafe_b64decode(a + "=" * (-len(a) % 4)).decode()
        good = base64.urlsafe_b64encode(hmac.new(_secret(), raw.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
        if not hmac.compare_digest(sig, good):
            return None
        rid, what, admin_id, exp = raw.split(".")
        return None if int(exp) < time.time() else {"rid": rid, "what": what, "admin_id": admin_id}
    except Exception:
        return None


class DateIn(BaseModel):
    release_date: str
    note: str = ""


class LinkIn(BaseModel):
    file: str


class FixIn(BaseModel):
    field: str
    value: str
    index: Optional[int] = None


def build_dist_ops_router(db, require_role, get_object, now_iso, uid, csv_text: Callable[[Dict], str]):
    r = APIRouter(prefix="/api")
    admin = require_role("admin")

    async def _doc(rid: str) -> Dict:
        d = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution"}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Release not found")
        return d

    @r.patch("/artist/distribution/requests/{rid}/release-date")
    async def artist_change_date(rid: str, data: DateIn, user: Dict = Depends(require_role("artist"))):
        d = await _doc(rid)
        if d.get("artist_id") != user["id"]:
            raise HTTPException(404, "Release not found")
        if d.get("dist_status") not in OPEN:
            raise HTTPException(400, "This release can no longer be rescheduled here. Contact our team.")
        new = check_release_date(data.release_date)
        p = d.get("payload") or {}
        started = any(x.get("status") != "not_started" for x in (p.get("platforms") or []))
        if started:
            req = {"release_date": new, "note": data.note.strip()[:500], "at": now_iso(), "status": "requested"}
            await db.free_service_requests.update_one({"id": rid}, {"$set": {"date_change_request": req, "updated_at": now_iso()}})
            await notify("admins", "admin_distribution_request", {"song": p.get("song_title"), "artist": user.get("name"), "release_type": "Date change request",
                                                                  "language": data.note.strip()[:200] or "—", "date": new})
            return {"ok": True, "requested": True}
        await db.free_service_requests.update_one({"id": rid}, {"$set": {"payload.release_date": new, "updated_at": now_iso()},
                                                                 "$push": {"status_history": {"status": d.get("dist_status"), "at": now_iso(), "by": user.get("name"), "note": f"release date changed to {new}"}}})
        return {"ok": True, "requested": False, "release_date": new}

    @r.post("/admin/distribution/requests/{rid}/date-request/{decision}")
    async def admin_date_request(rid: str, decision: str, user: Dict = Depends(admin)):
        d = await _doc(rid)
        if decision not in ("approve", "decline"):
            raise HTTPException(400, "Decision must be approve or decline")
        req = d.get("date_change_request") or {}
        if req.get("status") != "requested":
            raise HTTPException(404, "No date change request open")
        sets = {"date_change_request.status": "approved" if decision == "approve" else "declined", "date_change_request.decided_by": user.get("name"), "updated_at": now_iso()}
        if decision == "approve":
            sets["payload.release_date"] = check_release_date(req["release_date"])
        await db.free_service_requests.update_one({"id": rid}, {"$set": sets})
        await notify(d["artist_id"], "distribution_status", {"song": (d.get("payload") or {}).get("song_title", ""),
                     "status": f"Release date change {'approved — new date ' + req['release_date'] if decision == 'approve' else 'not possible — the original date stays'}"})
        return {"ok": True}

    @r.post("/admin/distribution/requests/{rid}/fix-text")
    async def admin_fix_text(rid: str, data: FixIn, user: Dict = Depends(admin)):
        d = await _doc(rid)
        v = data.value.strip()[:200]
        if not v:
            raise HTTPException(400, "Empty value")
        if data.field in TITLE_FIELDS:
            key = f"payload.{data.field}"
        elif data.field in LIST_FIELDS and data.index is not None and 0 <= data.index < len((d.get("payload") or {}).get(data.field) or []):
            key = f"payload.{data.field}.{data.index}"
        else:
            raise HTTPException(400, "This field can't be changed here")
        await db.free_service_requests.update_one({"id": rid}, {"$set": {key: v, "updated_at": now_iso()}})
        return {"ok": True}

    @r.post("/artist/distribution/artwork-check")
    async def artwork_precheck(file: UploadFile = File(...), user: Dict = Depends(require_role("artist"))):
        data = await file.read(25 * 1024 * 1024 + 1)
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(400, "Artwork is too large (max 25 MB)")
        return check_artwork(data)

    @r.post("/admin/distribution/requests/{rid}/download-link")
    async def download_link(rid: str, data: LinkIn, user: Dict = Depends(admin)):
        d = await _doc(rid)
        p = d.get("payload") or {}
        if data.file not in ("audio", "artwork", "all"):
            raise HTTPException(400, "Unknown file")
        if data.file != "all" and not (p.get(data.file) or {}).get("key"):
            raise HTTPException(404, f"No {data.file} uploaded")
        t = _sign(rid, data.file, user["id"], int(time.time()) + DL_TTL)
        return {"url": f"/api/admin/dist-download?t={t}", "expires_in": DL_TTL}

    @r.get("/admin/dist-download")
    async def download(t: str):
        tok = _verify(t)
        if not tok:
            raise HTTPException(403, "This download link has expired. Go back to the release and click Download again.")
        who = await db.users.find_one({"id": tok["admin_id"], "role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1})
        if not who:
            raise HTTPException(403, "Admins only")
        d = await _doc(tok["rid"])
        p = d.get("payload") or {}
        base = _base_name(p)

        async def orig(kind: str):
            meta = p.get(kind) or {}
            if not meta.get("key"):
                return None, None
            ext = (meta.get("name") or meta["key"]).rsplit(".", 1)[-1].lower()
            data, _ = await asyncio.to_thread(get_object, meta["key"])
            return data, f"{base}.{ext}"

        if tok["what"] == "all":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                for kind in ("audio", "artwork"):
                    data, name = await orig(kind)
                    if data is not None:
                        z.writestr(name, data)
                z.writestr(f"{base} - metadata.csv", csv_text(d))
            body, fname, ct = buf.getvalue(), f"{base}.zip", "application/zip"
        else:
            body, fname = await orig(tok["what"])
            if body is None:
                raise HTTPException(404, "File not found")
            ct = "audio/wav" if fname.endswith(".wav") else "audio/mpeg" if fname.endswith(".mp3") else "image/png" if fname.endswith(".png") else "image/jpeg"
        await db.dist_download_log.insert_one({"id": uid(), "release_id": d["id"], "file": tok["what"], "filename": fname, "by_id": who["id"],
                                              "by": who.get("name") or who.get("email"), "at": now_iso()})
        ascii_name = fname.encode("ascii", "ignore").decode().replace('"', "").strip() or "release"
        disp = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(fname)}"
        return StreamingResponse(iter([body]), media_type=ct, headers={"Content-Disposition": disp, "Cache-Control": "no-store"})

    @r.get("/admin/distribution/requests/{rid}/downloads")
    async def download_history(rid: str, user: Dict = Depends(admin)):
        return await db.dist_download_log.find({"release_id": rid}, {"_id": 0}).sort("at", -1).to_list(50)

    @r.get("/admin/distribution/deadlines")
    async def deadlines(user: Dict = Depends(admin)):
        rows = []
        for d in await db.free_service_requests.find({"request_type": "distribution", "dist_status": {"$nin": ["live", "rejected"]}}, {"_id": 0}).to_list(2000):
            p, info = d.get("payload") or {}, release_info(d)
            if info["days"] is None:
                continue
            ns = _not_started(p)
            days = info["days"]
            rows.append({"id": d["id"], "song": p.get("song_title"), "artist": p.get("primary_artist") or d.get("artist_name"), "release_date": p.get("release_date"),
                         "days": days, "not_started": ns, "total_platforms": len([x for x in (p.get("platforms") or []) if not x.get("excluded")]), "status": d.get("dist_status"),
                         "release_info": info,
                         "at_risk": days <= 3 and ns > 0, "bucket": "this_week" if days < 7 else "next_week" if days < 14 else "later",
                         "date_change_request": (d.get("date_change_request") or {}).get("status") == "requested"})
        rows.sort(key=lambda x: x["release_date"])
        red = sum(1 for x in rows if x["release_info"]["tone"] in ("red", "overdue"))
        amber = sum(1 for x in rows if x["release_info"]["tone"] == "amber")
        return {"rows": rows, "at_risk": sum(1 for x in rows if x["at_risk"]), "red": red, "amber": amber}

    @r.get("/artist/distribution/summary")
    async def artist_summary(user: Dict = Depends(require_role("artist"))):
        docs = await db.free_service_requests.find({"artist_id": user["id"], "request_type": "distribution"}, {"_id": 0, "dist_status": 1, "payload.release_date": 1, "payload.song_title": 1}).to_list(100)
        live = sum(1 for d in docs if d.get("dist_status") == "live")
        missed = sum(1 for d in docs if release_info(d)["missed"])
        up = sorted([d for d in docs if d.get("dist_status") not in ("live", "rejected") and release_info(d)["days"] is not None], key=lambda d: d["payload"]["release_date"])
        nxt = {"song": up[0]["payload"].get("song_title"), "release_date": up[0]["payload"]["release_date"], "release_info": release_info(up[0])} if up else None
        return {"total": len(docs), "live": live, "in_review": sum(1 for d in docs if d.get("dist_status") in OPEN), "missed": missed, "next": nxt}

    return r
