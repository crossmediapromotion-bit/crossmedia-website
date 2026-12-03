import asyncio
import base64
import io
from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from notifications import notify
from referral_routes import client_ip
from storage import put_object

PHOTO_PREFIX = "/api/files/profile-photos/"
EXTS = {"jpg", "jpeg", "png", "webp", "heic", "heif"}
MAX = 5 * 1024 * 1024
TOO_BIG = "That photo is over 5 MB. Try a smaller one."
BAD_TYPE = "Use a JPG, PNG, HEIC or WEBP photo."


class RemoveIn(BaseModel):
    reason: str


class RateIn(BaseModel):
    rate_amount: str = ""
    rate_currency: str = ""


def _open(data: bytes):
    import pillow_heif
    from PIL import Image, ImageOps
    pillow_heif.register_heif_opener()
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")


def _final(data: bytes) -> bytes:
    from PIL import Image
    im = _open(data)
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width - s) // 2 + s, (im.height - s) // 2 + s)).resize((800, 800), Image.LANCZOS)
    clean = Image.new("RGB", im.size)
    clean.paste(im)
    out = io.BytesIO()
    clean.save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue()


def _preview(data: bytes) -> str:
    im = _open(data)
    im.thumbnail((1600, 1600))
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


async def _read(file: UploadFile) -> bytes:
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in EXTS:
        raise HTTPException(400, BAD_TYPE)
    data = await file.read(MAX + 1)
    if len(data) > MAX:
        raise HTTPException(400, TOO_BIG)
    return data


def make_store(db, uid, now_iso):
    async def store(data: bytes, request: Request, owner_id: str = "") -> str:
        try:
            jpg = await asyncio.to_thread(_final, data)
        except Exception:
            raise HTTPException(400, BAD_TYPE)
        if len(data) > MAX:
            raise HTTPException(400, TOO_BIG)
        path = f"profile-photos/{uid()}.jpg"
        await asyncio.to_thread(put_object, path, jpg, "image/jpeg")
        await db.uploads.insert_one({"id": uid(), "storage_path": path, "content_type": "image/jpeg", "size": len(jpg), "kind": "profile_photo",
                                     "owner_id": owner_id, "uploader_ip": client_ip(request), "is_deleted": False, "created_at": now_iso()})
        return "/api/files/" + path
    return store


def build_photo_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    _store = make_store(db, uid, now_iso)

    async def _limit(request: Request):
        ip = client_ip(request)
        since = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        if ip and await db.uploads.count_documents({"kind": "profile_photo", "uploader_ip": ip, "created_at": {"$gte": since}}) >= 20:
            raise HTTPException(429, "Too many uploads. Please wait a few minutes and try again.")

    @r.post("/uploads/photo-preview")
    async def preview(request: Request, file: UploadFile = File(...)):
        await _limit(request)
        data = await _read(file)
        try:
            return {"data_url": await asyncio.to_thread(_preview, data)}
        except Exception:
            raise HTTPException(400, BAD_TYPE)

    @r.post("/uploads/profile-photo")
    async def upload_public(request: Request, file: UploadFile = File(...)):
        await _limit(request)
        return {"url": await _store(await _read(file), request)}

    async def _set_photo(user_id: str, url: str):
        await db.users.update_one({"id": user_id}, {"$set": {"profile_photo": url, "photo_status": "ok", "photo_updated_at": now_iso(), "details_updated_at": now_iso(), "details_updated_by": "Creator"}, "$unset": {"photo_removed_reason": ""}})
        await db.talent.update_many({"user_id": user_id}, {"$set": {"photo_url": url}})
        for c in await db.influencers.find({"creator_user_id": user_id, "catalogue_status": {"$in": ["live", "paused"]}}, {"_id": 0, "id": 1, "photo_url": 1, "profile_image": 1}).to_list(10):
            await db.influencers.update_one({"id": c["id"]}, {"$set": {"pending_changes.photo": {"old": c.get("photo_url") or c.get("profile_image"), "new": url, "at": now_iso()}}})
        await db.influencers.update_many({"creator_user_id": user_id, "catalogue_status": {"$nin": ["live", "paused"]}}, {"$set": {"photo_url": url, "profile_image": url, "photo_source": "creator", "photo_updated_at": now_iso()}})

    @r.post("/creator/profile-photo")
    async def upload_mine(request: Request, file: UploadFile = File(...), user: Dict = Depends(require_role("creator"))):
        url = await _store(await _read(file), request, user["id"])
        old = (await db.users.find_one({"id": user["id"]}, {"_id": 0, "profile_photo": 1}) or {}).get("profile_photo")
        await _set_photo(user["id"], url)
        await db.creator_profile_log.insert_one({"id": uid(), "creator_id": user["id"], "field": "profile_photo", "old": old, "new": url, "by": "Creator", "at": now_iso()})
        return {"url": url}

    @r.get("/creator/profile")
    async def profile(user: Dict = Depends(require_role("creator"))):
        ok = bool(user.get("profile_photo")) and user.get("photo_status") != "removed"
        return {"name": user.get("name"), "instagram": user.get("instagram"), "rate_amount": user.get("rate_amount") or "", "rate_currency": user.get("rate_currency") or "", "country": user.get("country"), "profile_photo": user.get("profile_photo") if ok else None,
                "photo_status": "ok" if ok else ("removed" if user.get("photo_status") == "removed" else "missing"),
                "photo_removed_reason": user.get("photo_removed_reason") or "", "directory_visible": ok}

    @r.put("/creator/profile/rate")
    async def set_rate(data: RateIn, user: Dict = Depends(require_role("creator"))):
        raise HTTPException(403, "Your rate can't be edited directly. Use Request a rate change.")

    @r.post("/admin/creators/{cid}/remove-photo")
    async def remove(cid: str, data: RemoveIn, user: Dict = Depends(require_role("admin"))):
        reason = data.reason.strip()
        if not reason:
            raise HTTPException(400, "A reason is required")
        c = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "email": 1, "name": 1, "profile_photo": 1})
        if not c:
            raise HTTPException(404, "Creator not found")
        await db.users.update_one({"id": cid}, {"$set": {"profile_photo": None, "photo_status": "removed", "photo_removed_reason": reason,
                                                         "photo_removed_by": user["id"], "photo_removed_at": now_iso()}})
        await db.talent.update_many({"user_id": cid}, {"$set": {"photo_url": ""}})
        await db.influencers.update_many({"creator_user_id": cid}, {"$set": {"photo_url": None, "profile_image": None}})
        await notify(cid, "photo_removed", {"reason": reason})
        return {"ok": True}

    # Creator photos come only from team or creator uploads; never fetched from social platforms.
    @r.post("/admin/influencer-photo")
    async def admin_new_photo(request: Request, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
        return {"url": await _store(await _read(file), request, user["id"])}

    @r.post("/admin/influencers/{iid}/photo")
    async def admin_set_photo(iid: str, request: Request, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
        if not await db.influencers.find_one({"id": iid}, {"_id": 1}):
            raise HTTPException(404, "Creator not found")
        url = await _store(await _read(file), request, user["id"])
        await db.influencers.update_one({"id": iid}, {"$set": {"photo_url": url, "profile_image": url, "photo_source": "team", "photo_updated_at": now_iso(),
                                                         "photo_updated_by": user["id"], "updated_at": now_iso()}, "$unset": {"photo_cached_for": ""}})
        return {"url": url}

    return r
