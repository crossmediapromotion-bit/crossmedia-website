"""Admin-editable page titles (applied in the browser). Owner + Manager; every change audited."""
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

PAGES = {
    "home": "Cross Media Networks — One artist. One platform. A whole team.",
    "pricing": "Pricing — Cross Media Networks",
    "services": "Our Services — Cross Media Networks",
    "portfolio": "Our Portfolio — Cross Media Networks",
    "about": "About Us — Cross Media Networks",
    "contact": "Contact Us — Cross Media Networks",
}
_cache: Dict[str, Dict] = {}


class TitleIn(BaseModel):
    title: str


def build(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")

    def editor(user: Dict = Depends(require_role("admin"))):
        if (user.get("admin_role") or "owner") not in ("owner", "manager"):
            raise HTTPException(403, "Only Owner and Manager can change site settings")
        return user

    async def titles() -> Dict[str, str]:
        if "titles" not in _cache:
            doc = await db.settings.find_one({"id": "site_titles"}, {"_id": 0}) or {}
            _cache["titles"] = {k: (doc.get(k) or "").strip() or v for k, v in PAGES.items()}
        return _cache["titles"]

    @r.get("/page-titles")
    async def public():
        return {"titles": await titles()}

    @r.get("/admin/page-titles")
    async def admin_get(user: Dict = Depends(editor)):
        return {"titles": await titles(), "defaults": PAGES}

    @r.put("/admin/page-titles/{page}")
    async def put_title(page: str, data: TitleIn, user: Dict = Depends(editor)):
        if page not in PAGES:
            raise HTTPException(404, "Unknown page")
        new = data.title.strip()[:200]
        old = (await titles())[page]
        await db.settings.update_one({"id": "site_titles"}, {"$set": {page: new}}, upsert=True)
        _cache.clear()
        await db.admin_audit_log.insert_one({"id": uid(), "action": "site_title_changed", "page": page, "old": old, "new": new or PAGES[page],
                                             "by": user["id"], "by_email": user.get("email"), "at": now_iso()})
        return {"titles": await titles()}

    return r
