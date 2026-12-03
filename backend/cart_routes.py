"""Per-user campaign cart, saved so it survives logout, other devices and closed tabs."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict


class CartIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    influencers: List[str] = []
    pages: List[str] = []
    channels: Dict[str, List[str]] = {}
    draft: Dict[str, Any] = {}


def build_cart_router(db, require_role, now_iso):
    r = APIRouter(prefix="/api")
    artist = require_role("artist")

    @r.get("/cart")
    async def get_cart(user: Dict = Depends(artist)):
        d = await db.carts.find_one({"user_id": user["id"]}, {"_id": 0, "user_id": 0})
        return d or {"influencers": [], "pages": [], "channels": {}, "draft": {}}

    @r.put("/cart")
    async def put_cart(data: CartIn, user: Dict = Depends(artist)):
        body = data.model_dump()
        body["influencers"] = list(dict.fromkeys(body["influencers"]))[:200]
        pages = [str(x) for x in body["pages"]][:50]
        body["pages"] = [x for i, x in enumerate(pages) if pages[:i].count(x) < 20]
        await db.carts.update_one({"user_id": user["id"]}, {"$set": {**body, "updated_at": now_iso()}}, upsert=True)
        return {"ok": True}

    return r
