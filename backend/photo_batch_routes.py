"""Bulk photo matching: filenames only PROPOSE a creator; nothing is applied until the team confirms a row."""
import re
from typing import Dict, List

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from photo_routes import _read, make_store

OWN = "/api/files/"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


class ConfirmIn(BaseModel):
    influencer_id: str
    replace: bool = False


class ConfirmAllIn(BaseModel):
    item_ids: List[str]


def build_photo_batch_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api/admin/photo-batch")
    store = make_store(db, uid, now_iso)
    admin = require_role("admin")

    async def _creators():
        return await db.influencers.find({}, {"_id": 0, "id": 1, "name": 1, "handle": 1, "username": 1, "photo_url": 1, "profile_image": 1}).to_list(5000)

    def _has_photo(c: Dict) -> bool:
        return str(c.get("photo_url") or c.get("profile_image") or "").startswith(OWN)

    def _propose(stem: str, creators: List[Dict]):
        s = _norm(stem)
        if len(s) < 3:
            return None
        hits = [c for c in creators if s in (_norm(c.get("handle")), _norm(c.get("username")))]
        if not hits:
            hits = [c for c in creators if s == _norm(c.get("name"))]
        return hits[0]["id"] if len(hits) == 1 else None

    async def _batch(bid: str) -> Dict:
        b = await db.photo_batches.find_one({"id": bid}, {"_id": 0})
        if not b:
            raise HTTPException(404, "Batch not found")
        return b

    async def _view(b: Dict) -> Dict:
        cmap = {c["id"]: c for c in await _creators()}
        items = []
        for it in b["items"]:
            c = cmap.get(it.get("influencer_id") or "")
            items.append({**it, "creator": {"id": c["id"], "name": c.get("name"), "handle": (c.get("handle") or c.get("username") or "").lstrip("@"),
                                            "has_photo": _has_photo(c), "photo_url": c.get("photo_url") or c.get("profile_image")} if c else None})
        pending = [i for i in items if i["status"] == "pending"]
        counts: Dict[str, int] = {}
        for i in pending:
            if i["creator"]:
                counts[i["creator"]["id"]] = counts.get(i["creator"]["id"], 0) + 1
        for i in items:
            i["duplicate"] = bool(i["status"] == "pending" and i["creator"] and counts.get(i["creator"]["id"], 0) > 1)
        summary = {"applied": sum(1 for i in items if i["status"] == "applied"), "skipped": sum(1 for i in items if i["status"] == "skipped"),
                   "unmatched": sum(1 for i in items if not i.get("proposed_id")),
                   "pending": len(pending)}
        return {"id": b["id"], "created_at": b["created_at"], "items": items, "summary": summary}

    async def _apply(b: Dict, it: Dict, iid: str, replace: bool, user: Dict):
        c = await db.influencers.find_one({"id": iid}, {"_id": 0, "id": 1, "photo_url": 1, "profile_image": 1})
        if not c:
            raise HTTPException(404, "Creator not found")
        if _has_photo(c) and not replace:
            raise HTTPException(409, "This creator already has a photo. Choose replace to overwrite it.")
        now = now_iso()
        await db.influencers.update_one({"id": iid}, {"$set": {"photo_url": it["url"], "profile_image": it["url"], "photo_source": "team", "photo_updated_at": now,
                                                               "photo_updated_by": user["id"], "updated_at": now}, "$unset": {"photo_cached_for": ""}})
        it.update(status="applied", influencer_id=iid, decided_by=user["id"], decided_at=now)
        await db.photo_batches.update_one({"id": b["id"]}, {"$set": {"items": b["items"]}})

    def _item(b: Dict, item_id: str) -> Dict:
        it = next((i for i in b["items"] if i["id"] == item_id), None)
        if not it:
            raise HTTPException(404, "Photo not found in this batch")
        if it["status"] != "pending":
            raise HTTPException(409, "This photo was already decided")
        return it

    @r.post("")
    async def create(user: Dict = Depends(admin)):
        b = {"id": uid(), "created_by": user["id"], "created_at": now_iso(), "items": []}
        await db.photo_batches.insert_one(dict(b))
        return {"id": b["id"]}

    @r.get("")
    async def latest(user: Dict = Depends(admin)):
        b = await db.photo_batches.find_one({"created_by": user["id"]}, {"_id": 0}, sort=[("created_at", -1)])
        return await _view(b) if b else None

    @r.post("/{bid}/files")
    async def add_file(bid: str, request: Request, file: UploadFile = File(...), user: Dict = Depends(admin)):
        await _batch(bid)
        url = await store(await _read(file), request, user["id"])
        name = (file.filename or "").rsplit("/", 1)[-1]
        prop = _propose(name.rsplit(".", 1)[0], await _creators())
        it = {"id": uid(), "file": name, "url": url, "status": "pending", "influencer_id": prop, "proposed_id": prop}
        await db.photo_batches.update_one({"id": bid}, {"$push": {"items": it}})
        return {"ok": True}

    @r.get("/{bid}")
    async def get(bid: str, user: Dict = Depends(admin)):
        return await _view(await _batch(bid))

    @r.post("/{bid}/items/{item_id}/confirm")
    async def confirm(bid: str, item_id: str, data: ConfirmIn, user: Dict = Depends(admin)):
        b = await _batch(bid)
        await _apply(b, _item(b, item_id), data.influencer_id, data.replace, user)
        for o in b["items"]:
            if o["id"] != item_id and o["status"] == "pending" and o.get("influencer_id") == data.influencer_id:
                o["influencer_id"] = None
        await db.photo_batches.update_one({"id": bid}, {"$set": {"items": b["items"]}})
        return await _view(b)

    @r.post("/{bid}/items/{item_id}/skip")
    async def skip(bid: str, item_id: str, user: Dict = Depends(admin)):
        b = await _batch(bid)
        it = _item(b, item_id)
        it.update(status="skipped", decided_by=user["id"], decided_at=now_iso())
        await db.photo_batches.update_one({"id": bid}, {"$set": {"items": b["items"]}})
        await db.uploads.update_one({"storage_path": it["url"].replace("/api/files/", "", 1)}, {"$set": {"is_deleted": True, "deleted_reason": "skipped in photo matching"}})
        return await _view(b)

    @r.post("/{bid}/confirm-all")
    async def confirm_all(bid: str, data: ConfirmAllIn, user: Dict = Depends(admin)):
        b = await _batch(bid)
        view = await _view(b)
        ok = {i["id"] for i in view["items"] if i["status"] == "pending" and i["creator"] and not i["duplicate"] and not i["creator"]["has_photo"]}
        applied = 0
        for item_id in data.item_ids:
            if item_id in ok:
                await _apply(b, _item(b, item_id), next(i for i in b["items"] if i["id"] == item_id)["influencer_id"], False, user)
                applied += 1
        out = await _view(b)
        out["applied_now"] = applied
        return out

    return r
