import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))

SEED = [
    "Diljit Dosanjh's Delhi concert moved up to 30 October",
    "Neeru Bajwa's Thaapi reaches UAE cinemas on 16 October",
    "Times Music to launch a documentary series on Himachal's Shaktipeeths",
]
DEFAULT_SETTINGS = {"id": "whats_on", "enabled": True, "label": "WHAT'S ON", "speed": 60, "pages": "all"}


class ItemIn(BaseModel):
    headline: str = Field(..., max_length=110)
    link: str = ""
    source: str = ""
    show_from: Optional[str] = None
    show_until: Optional[str] = None
    published: bool = False


class SettingsIn(BaseModel):
    enabled: bool = True
    label: str = Field("WHAT'S ON", max_length=30)
    speed: int = Field(60, ge=20, le=200)
    pages: Literal["all", "home"] = "all"


class ReorderIn(BaseModel):
    ids: List[str]


def today() -> str:
    return datetime.now(IST).date().isoformat()


def clean_date(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    try:
        return datetime.strptime(v[:10], "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise HTTPException(400, "Dates must be YYYY-MM-DD")


def build_whats_on_router(db, require_role, uid, now_iso) -> APIRouter:
    admin = Depends(require_role("admin"))

    async def seed():
        if await db.settings.find_one({"id": "whats_on_seeded"}):
            return
        if not await db.whats_on_items.count_documents({}):
            await db.whats_on_items.insert_many([
                {"id": uid(), "headline": h, "link": "", "source": "", "show_from": None, "show_until": None,
                 "published": True, "order": i, "created_at": now_iso(), "updated_at": now_iso()}
                for i, h in enumerate(SEED)
            ])
        if not await db.settings.find_one({"id": "whats_on"}):
            await db.settings.insert_one(dict(DEFAULT_SETTINGS))
        await db.settings.insert_one({"id": "whats_on_seeded", "at": now_iso()})

    r = APIRouter(prefix="/api", on_startup=[seed])

    async def get_settings() -> Dict:
        s = await db.settings.find_one({"id": "whats_on"}, {"_id": 0}) or {}
        return {**{k: v for k, v in DEFAULT_SETTINGS.items() if k != "id"}, **{k: v for k, v in s.items() if k != "id"}}

    def fields(d: ItemIn) -> Dict:
        h = d.headline.strip()
        if not h:
            raise HTTPException(400, "Headline is required")
        link = d.link.strip()
        if link and not link.lower().startswith(("http://", "https://")):
            link = "https://" + link
        f, u = clean_date(d.show_from), clean_date(d.show_until)
        if f and u and u < f:
            raise HTTPException(400, "'Show until' must be on or after 'Show from'")
        return {"headline": h, "link": link, "source": d.source.strip()[:120], "show_from": f, "show_until": u,
                "published": d.published, "updated_at": now_iso()}

    @r.get("/public/whats-on")
    async def public_whats_on():
        s = await get_settings()
        t = today()
        items = []
        if s.get("enabled"):
            for d in await db.whats_on_items.find({"published": True}, {"_id": 0}).sort("order", 1).to_list(100):
                if (d.get("show_from") and d["show_from"] > t) or (d.get("show_until") and d["show_until"] < t):
                    continue
                items.append({"id": d["id"], "headline": d["headline"], "link": d.get("link") or ""})
        return {"label": s["label"], "speed": s["speed"], "pages": s.get("pages", "all"), "items": items}

    @r.get("/admin/whats-on")
    async def admin_list(user: Dict = admin):
        t = today()
        out = []
        for d in await db.whats_on_items.find({}, {"_id": 0}).sort("order", 1).to_list(500):
            d["expired"] = bool(d.get("show_until") and d["show_until"] < t)
            d["scheduled"] = bool(d.get("show_from") and d["show_from"] > t)
            out.append(d)
        return {"items": out, "settings": await get_settings(), "today": t}

    @r.post("/admin/whats-on")
    async def admin_create(data: ItemIn, user: Dict = admin):
        first = await db.whats_on_items.find_one({}, {"_id": 0, "order": 1}, sort=[("order", 1)])
        doc = {"id": uid(), **fields(data), "order": (first["order"] - 1) if first else 0, "created_at": now_iso()}
        await db.whats_on_items.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @r.put("/admin/whats-on/{iid}")
    async def admin_update(iid: str, data: ItemIn, user: Dict = admin):
        res = await db.whats_on_items.update_one({"id": iid}, {"$set": fields(data)})
        if not res.matched_count:
            raise HTTPException(404, "Item not found")
        return await db.whats_on_items.find_one({"id": iid}, {"_id": 0})

    @r.delete("/admin/whats-on/{iid}")
    async def admin_delete(iid: str, user: Dict = admin):
        await db.whats_on_items.delete_one({"id": iid})
        return {"ok": True}

    @r.post("/admin/whats-on/reorder")
    async def admin_reorder(data: ReorderIn, user: Dict = admin):
        for i, iid in enumerate(data.ids):
            await db.whats_on_items.update_one({"id": iid}, {"$set": {"order": i}})
        return {"ok": True}

    @r.put("/admin/whats-on-settings")
    async def admin_settings(data: SettingsIn, user: Dict = admin):
        upd = {"enabled": data.enabled, "label": data.label.strip() or "WHAT'S ON", "speed": data.speed, "pages": data.pages}
        await db.settings.update_one({"id": "whats_on"}, {"$set": upd}, upsert=True)
        return await get_settings()

    return r
