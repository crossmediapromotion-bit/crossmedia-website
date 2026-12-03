import asyncio
import html
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import Response, HTMLResponse, RedirectResponse
from pydantic import BaseModel

from storage import put_object, get_object

logger = logging.getLogger(__name__)

IMG_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
MAX_IMG = 8 * 1024 * 1024
MAX_GALLERY = 8


class Figure(BaseModel):
    number: str = ""
    label: str = ""


class PortfolioIn(BaseModel):
    title: str
    slug: Optional[str] = None
    client: str = ""
    month: Optional[int] = None
    year: Optional[int] = None
    label: str = ""
    video_url: str = ""
    short_description: str = ""
    brief: str = ""
    what_we_did: str = ""
    result_text: str = ""
    results: List[Figure] = []
    chips: List[Figure] = []
    credits: str = ""
    published: bool = False
    featured: bool = False
    is_case_study: bool = False
    cs: Dict[str, Any] = {}
    confirm_slug_change: bool = False


PLATFORMS = {"youtube", "spotify", "instagram", "facebook", ""}
HIT_ICONS = {"mic", "shield", "speaker", "playlist", "trophy", "ticket", "trending", "star", "users"}


def _s(v, cap=2000) -> str:
    return str(v or "").strip()[:cap]


def clean_cs(cs: Dict[str, Any], existing: Optional[Dict] = None) -> Dict:
    cs = cs or {}
    figs = [{"number": _s(f.get("number"), 24), "label": _s(f.get("label"), 60)} for f in (cs.get("card_figures") or [])[:3]]
    tiles = []
    for t in (cs.get("result_tiles") or [])[:4]:
        p = _s(t.get("platform"), 20).lower()
        tiles.append({"number": _s(t.get("number"), 24), "label": _s(t.get("label"), 80), "source": _s(t.get("source"), 80), "platform": p if p in PLATFORMS else ""})
    weeks = [{k: _s(w.get(k), 600) for k in ("label", "title", "description", "figure")} for w in (cs.get("weeks") or [])[:4]]
    hits = []
    for h in (cs.get("hit_cards") or [])[:3]:
        ic = _s(h.get("icon"), 20)
        hits.append({"icon": ic if ic in HIT_ICONS else "star", "title": _s(h.get("title"), 80), "body": _s(h.get("body"), 300)})
    m = cs.get("moment") or {}
    return {
        "hook": _s(cs.get("hook"), 160), "card_figures": figs,
        "eyebrow": _s(cs.get("eyebrow"), 80), "headline_1": _s(cs.get("headline_1"), 120), "headline_2": _s(cs.get("headline_2"), 120),
        "lead": _s(cs.get("lead"), 1200), "key_line_label": _s(cs.get("key_line_label"), 60), "key_line": _s(cs.get("key_line"), 200),
        "credit_chips": [_s(c, 80) for c in (cs.get("credit_chips") or []) if _s(c)][:10],
        "video_button": _s(cs.get("video_button"), 60),
        "result_tiles": tiles, "result_note": _s(cs.get("result_note"), 400), "weeks": weeks,
        "moment": {k: _s(m.get(k), 1500) for k in ("label", "headline", "line", "body")},
        "call_we_made": _s(cs.get("call_we_made"), 3000), "hit_cards": hits,
        "card_meta": _s(cs.get("card_meta"), 80),
        "video_style": "link" if cs.get("video_style") == "link" else "button",
        "note_style": "plain" if cs.get("note_style") == "plain" else "box",
        "benefits_heading": _s(cs.get("benefits_heading"), 80) or "What this actually bought the artist",
        "brief_heading": _s(cs.get("brief_heading"), 60) or "The brief",
        "call_heading": _s(cs.get("call_heading"), 60) or "The call we made",
        "creative": (existing or {}).get("creative") or [],
    }


class ReorderIn(BaseModel):
    ids: List[str]


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return s[:80] or "project"


def youtube_id(url: str) -> Optional[str]:
    if not url:
        return None
    u = urlparse(url.strip())
    host = (u.hostname or "").lower().replace("www.", "").replace("m.", "")
    if host == "youtu.be":
        return u.path.strip("/").split("/")[0] or None
    if host in ("youtube.com", "youtube-nocookie.com", "music.youtube.com"):
        if u.path == "/watch":
            return (parse_qs(u.query).get("v") or [None])[0]
        m = re.match(r"^/(embed|shorts|live|v)/([^/?#]+)", u.path)
        if m:
            return m.group(2)
    return None


def vimeo_id(url: str) -> Optional[str]:
    if not url:
        return None
    u = urlparse(url.strip())
    if "vimeo.com" not in (u.hostname or ""):
        return None
    m = re.search(r"/(\d+)", u.path)
    return m.group(1) if m else None


def clean_figures(items: List[Figure], cap: int) -> List[Dict]:
    out = []
    for f in items:
        n, lab = (f.number or "").strip(), (f.label or "").strip()
        if n:
            out.append({"number": n[:24], "label": lab[:60]})
    return out[:cap]


def thumb_of(doc: Dict) -> Optional[str]:
    if doc.get("thumbnail_key"):
        return f"/api/portfolio-media/{doc['id']}/thumb?v={(doc.get('updated_at') or '')[:19]}"
    if doc.get("thumbnail_url"):
        return doc["thumbnail_url"]
    yid = youtube_id(doc.get("video_url") or "")
    return f"https://i.ytimg.com/vi/{yid}/hqdefault.jpg" if yid else None


def serialize(doc: Dict, admin: bool = False) -> Dict:
    out = {k: v for k, v in doc.items() if k not in ("_id", "thumbnail_key")}
    out["thumbnail"] = thumb_of(doc)
    out["has_custom_thumbnail"] = bool(doc.get("thumbnail_key"))
    out["gallery"] = [
        {"id": g["id"], "url": f"/api/portfolio-media/{doc['id']}/gallery/{g['id']}"}
        for g in (doc.get("gallery") or [])
    ]
    out["video"] = {
        "youtube_id": youtube_id(doc.get("video_url") or ""),
        "vimeo_id": vimeo_id(doc.get("video_url") or ""),
        "file": (doc.get("video_url") or "") if re.search(r"\.(mp4|webm|mov)(\?|$)", (doc.get("video_url") or "").lower()) else None,
    }
    if doc.get("cs"):
        cs = dict(doc["cs"])
        cs["creative"] = [{"id": c["id"], "type": c["type"], "url": creative_url(doc["id"], c), "uploaded": bool(c.get("key"))} for c in cs.get("creative") or []]
        out["cs"] = cs
    if not admin:
        out.pop("ever_published", None)
    return out


def creative_url(pid: str, c: Dict) -> str:
    return f"/api/portfolio-media/{pid}/creative/{c['id']}" if c.get("key") else c.get("url", "")


def card_view(doc: Dict) -> Dict:
    s = serialize(doc)
    keep = ("id", "slug", "title", "client", "month", "year", "label", "short_description", "chips", "results", "thumbnail", "featured", "video", "video_url", "is_case_study")
    out = {k: s.get(k) for k in keep}
    if doc.get("is_case_study"):
        cs = doc.get("cs") or {}
        out["cs"] = {"hook": cs.get("hook", ""), "card_meta": cs.get("card_meta", ""), "card_figures": [f for f in cs.get("card_figures") or [] if f.get("number")]}
    return out


async def read_image(file: UploadFile):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in IMG_EXT:
        raise HTTPException(400, "JPG, PNG or WEBP images only")
    body = await file.read()
    if len(body) > MAX_IMG:
        raise HTTPException(400, "Image must be under 8MB")
    return ext, body


def build_portfolio_router(db, require_role, uid, now_iso) -> APIRouter:
    admin = Depends(require_role("admin"))

    async def migrate_v2():
        if await db.settings.find_one({"id": "portfolio_v2_migrated"}):
            return
        stories = {s.get("kind"): s for s in await db.success_stories.find({}, {"_id": 0}).to_list(50)}
        await db.portfolio.delete_many({})
        plan = [
            ("song", "Kalla Kalla Taara", "kalla-kalla-taara", "Kulbir Jhinjer", "SONG PROMOTION", True),
            ("movie", "Dastaar", "dastaar", "Vehli Janta Films", "MOVIE MARKETING", False),
            ("ai", "Raw Footage → Realistic AI Render", "ai-production-sample", "In-house sample", "AI PRODUCTION SAMPLE", False),
        ]
        docs = []
        for i, (kind, title, slug, client, label, featured) in enumerate(plan):
            s = stories.get(kind) or {}
            docs.append({
                "id": uid(), "title": title, "slug": slug, "client": client, "month": None, "year": None,
                "label": label, "video_url": s.get("video_url", ""), "thumbnail_url": s.get("poster_url"),
                "short_description": "", "brief": "", "what_we_did": "", "result_text": "",
                "results": [], "chips": [], "gallery": [], "credits": "",
                "published": True, "ever_published": True, "featured": featured, "order": i,
                "created_at": now_iso(), "updated_at": now_iso(),
            })
        await db.portfolio.insert_many(docs)
        await db.settings.insert_one({"id": "portfolio_v2_migrated", "at": now_iso()})
        logger.info("Portfolio v2 migration complete (%d projects)", len(docs))

    async def seed_ranjit():
        if await db.settings.find_one({"id": "portfolio_cs_ranjit_seeded"}):
            return
        from portfolio_seed import ranjit_case_study
        doc = ranjit_case_study(uid(), now_iso())
        if not await db.portfolio.find_one({"slug": doc["slug"]}):
            await db.portfolio.insert_one(doc)
        await db.settings.insert_one({"id": "portfolio_cs_ranjit_seeded", "at": now_iso()})

    async def seed_v2():
        if await db.settings.find_one({"id": "portfolio_cs_v2"}):
            return
        from portfolio_seed import prabh_case_study
        await db.portfolio.update_one({"slug": "ranjit-bawa-reel-led-campaign"}, {"$set": {
            "slug": "ranjit-bawa-campaign", "published": True, "ever_published": True, "order": 1,
            "cs.benefits_heading": "What a hit actually buys an artist", "cs.brief_heading": "The brief",
            "cs.call_heading": "The call we made", "updated_at": now_iso()}})
        if not await db.portfolio.find_one({"slug": "mera-a-ve-tu"}):
            await db.portfolio.insert_one(prabh_case_study(uid(), now_iso()))
        await db.settings.insert_one({"id": "portfolio_cs_v2", "at": now_iso()})

    async def seed_v3():
        if await db.settings.find_one({"id": "portfolio_cs_v3"}):
            return
        from portfolio_seed import kalla_updates
        if await db.portfolio.find_one({"slug": "alla-kalla-taara"}):
            await db.portfolio.update_one({"slug": "alla-kalla-taara"}, {"$set": {**kalla_updates(), "updated_at": now_iso()}, "$addToSet": {"old_slugs": "alla-kalla-taara"}})
            await db.portfolio.update_one({"slug": "dastaar"}, {"$set": {"featured": True}})
        await db.settings.insert_one({"id": "portfolio_cs_v3", "at": now_iso()})

    async def seed_v4():
        if await db.settings.find_one({"id": "portfolio_ai_v4"}):
            return
        await db.portfolio.delete_many({"is_case_study": {"$ne": True}})
        for i, (title, slug, artist, poster, url) in enumerate([
            ("Without You", "without-you", "Manindar Gill", "/portfolio/without-you-poster.jpg", "https://www.youtube.com/watch?v=BZi9kL4e4eM"),
            ("So Far", "so-far", "Bhagwan Singh", "/portfolio/so-far-poster.jpg", "https://www.youtube.com/watch?v=N9zW7MPFpmc"),
        ]):
            await db.portfolio.insert_one({
                "id": uid(), "title": title, "slug": slug, "client": artist, "month": None, "year": None,
                "label": "AI MUSIC VIDEO", "video_url": url, "thumbnail_url": poster, "short_description": "",
                "brief": "", "what_we_did": "", "result_text": "", "results": [], "chips": [], "gallery": [],
                "credits": "", "published": True, "ever_published": True, "featured": False, "is_case_study": False,
                "order": i, "created_at": now_iso(), "updated_at": now_iso()})
        await db.settings.insert_one({"id": "portfolio_ai_v4", "at": now_iso()})

    async def startup():
        await migrate_v2()
        await seed_ranjit()
        await seed_v2()
        await seed_v3()
        await seed_v4()

    r = APIRouter(prefix="/api", on_startup=[startup])

    async def unique_slug(slug: str, exclude_id: Optional[str] = None) -> bool:
        q: Dict[str, Any] = {"slug": slug}
        if exclude_id:
            q["id"] = {"$ne": exclude_id}
        return not await db.portfolio.find_one(q, {"_id": 1})

    # ---------- public ----------
    @r.get("/portfolio")
    async def public_list():
        docs = await db.portfolio.find({"published": True}, {"_id": 0}).sort("order", 1).to_list(500)
        cases = [d for d in docs if d.get("is_case_study")]
        projects = [d for d in docs if not d.get("is_case_study")]
        return {"case_studies": [card_view(d) for d in cases], "featured": None, "items": [card_view(d) for d in projects]}

    def with_next(docs: List[Dict], idx: int) -> Dict:
        cur = docs[idx]
        same = [d for d in docs if bool(d.get("is_case_study")) == bool(cur.get("is_case_study"))]
        j = next(i for i, d in enumerate(same) if d["id"] == cur["id"])
        out = serialize(cur)
        nxt = same[(j + 1) % len(same)] if len(same) > 1 else None
        out["next"] = {"slug": nxt["slug"], "title": nxt["title"]} if nxt else None
        return out

    @r.get("/admin/portfolio/preview/{slug}")
    async def admin_preview(slug: str, user: Dict = admin):
        docs = await db.portfolio.find({}, {"_id": 0}).sort("order", 1).to_list(500)
        idx = next((i for i, d in enumerate(docs) if d.get("slug") == slug), None)
        if idx is None:
            raise HTTPException(404, "Project not found")
        pub = [d for d in docs if d.get("published") or d["slug"] == slug]
        return with_next(pub, next(i for i, d in enumerate(pub) if d["slug"] == slug))

    @r.get("/portfolio/{slug}")
    async def public_detail(slug: str):
        docs = await db.portfolio.find({"published": True}, {"_id": 0}).sort("order", 1).to_list(500)
        idx = next((i for i, d in enumerate(docs) if d.get("slug") == slug), None)
        if idx is None:
            alias = await db.portfolio.find_one({"old_slugs": slug, "published": True}, {"_id": 0, "slug": 1})
            if alias:
                return {"redirect": alias["slug"]}
            raise HTTPException(404, "Project not found")
        return with_next(docs, idx)

    @r.get("/portfolio-media/{pid}/thumb")
    async def media_thumb(pid: str):
        doc = await db.portfolio.find_one({"id": pid}, {"_id": 0, "thumbnail_key": 1})
        if not doc or not doc.get("thumbnail_key"):
            raise HTTPException(404, "No thumbnail")
        data, ct = await asyncio.to_thread(get_object, doc["thumbnail_key"])
        return Response(content=data, media_type=ct or "image/jpeg", headers={"Cache-Control": "public, max-age=86400"})

    @r.get("/portfolio-media/{pid}/gallery/{gid}")
    async def media_gallery(pid: str, gid: str):
        doc = await db.portfolio.find_one({"id": pid}, {"_id": 0, "gallery": 1})
        g = next((x for x in (doc or {}).get("gallery") or [] if x["id"] == gid), None)
        if not g:
            raise HTTPException(404, "Image not found")
        data, ct = await asyncio.to_thread(get_object, g["key"])
        return Response(content=data, media_type=ct or "image/jpeg", headers={"Cache-Control": "public, max-age=86400"})

    @r.get("/portfolio-media/{pid}/creative/{cid}")
    async def media_creative(pid: str, cid: str):
        doc = await db.portfolio.find_one({"id": pid}, {"_id": 0, "cs": 1})
        c = next((x for x in ((doc or {}).get("cs") or {}).get("creative") or [] if x["id"] == cid and x.get("key")), None)
        if not c:
            raise HTTPException(404, "Asset not found")
        data, ct = await asyncio.to_thread(get_object, c["key"])
        return Response(content=data, media_type=c.get("content_type") or ct or "application/octet-stream", headers={"Cache-Control": "public, max-age=86400"})

    @r.get("/share/portfolio/{slug}", response_class=HTMLResponse)
    async def share_page(slug: str, request: Request):
        doc = await db.portfolio.find_one({"slug": slug, "published": True}, {"_id": 0})
        if not doc:
            alias = await db.portfolio.find_one({"old_slugs": slug, "published": True}, {"_id": 0, "slug": 1})
            if alias:
                return RedirectResponse(f"/api/share/portfolio/{alias['slug']}", status_code=301)
            raise HTTPException(404, "Project not found")
        host = request.headers.get("x-forwarded-host") or request.headers.get("host")
        base = f"https://{host}"
        page = f"{base}/portfolio/{slug}"
        img = thumb_of(doc) or ""
        if img.startswith("/"):
            img = base + img
        cs = doc.get("cs") or {}
        if doc.get("is_case_study"):
            title = html.escape(f"Case study: {doc.get('client') or ''} — {doc['title']} | Cross Media Networks")
            desc = html.escape((cs.get("hook") or cs.get("lead") or doc["title"])[:200])
        else:
            title = html.escape(f"{doc['title']} — {doc.get('client') or 'Cross Media Networks'} | Cross Media Networks")
            desc = html.escape((doc.get("short_description") or f"{doc['title']} — a Cross Media Networks project.")[:200])
        return f"""<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>
<meta name="description" content="{desc}"><meta property="og:type" content="article">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:image" content="{html.escape(img)}"><meta property="og:url" content="{page}">
<meta name="twitter:card" content="summary_large_image"><meta http-equiv="refresh" content="0;url={page}">
</head><body><a href="{page}">{title}</a></body></html>"""

    # ---------- admin ----------
    @r.get("/admin/portfolio")
    async def admin_list(user: Dict = admin):
        docs = await db.portfolio.find({}, {"_id": 0}).sort("order", 1).to_list(500)
        return [serialize(d, admin=True) for d in docs]

    async def apply_featured(pid: str, featured: bool):
        if featured:
            await db.portfolio.update_many({"id": {"$ne": pid}, "featured": True}, {"$set": {"featured": False}})

    def fields_of(data: PortfolioIn) -> Dict:
        if data.month is not None and not 1 <= data.month <= 12:
            raise HTTPException(400, "Month must be 1–12")
        return {
            "title": data.title.strip()[:160], "client": data.client.strip()[:120], "month": data.month,
            "year": data.year, "label": data.label.strip().upper()[:40], "video_url": data.video_url.strip(),
            "short_description": data.short_description.strip()[:400], "brief": data.brief.strip(),
            "what_we_did": data.what_we_did.strip(), "result_text": data.result_text.strip(),
            "results": clean_figures(data.results, 6), "chips": clean_figures(data.chips, 3),
            "credits": data.credits.strip()[:400], "published": data.published,
            "featured": data.featured and not data.is_case_study, "is_case_study": data.is_case_study,
            "updated_at": now_iso(),
        }

    @r.post("/admin/portfolio")
    async def admin_create(data: PortfolioIn, user: Dict = admin):
        if not data.title.strip():
            raise HTTPException(400, "Title is required")
        slug = slugify(data.slug or data.title)
        if not await unique_slug(slug):
            raise HTTPException(409, f"The slug '{slug}' is already used by another project")
        first = await db.portfolio.find_one({}, {"_id": 0, "order": 1}, sort=[("order", 1)])
        doc = {"id": uid(), "slug": slug, **fields_of(data), "cs": clean_cs(data.cs), "gallery": [], "thumbnail_url": None,
               "ever_published": data.published, "order": (first["order"] - 1) if first else 0, "created_at": now_iso()}
        await db.portfolio.insert_one(doc)
        await apply_featured(doc["id"], data.featured)
        return serialize(await db.portfolio.find_one({"id": doc["id"]}, {"_id": 0}), admin=True)

    @r.put("/admin/portfolio/{pid}")
    async def admin_update(pid: str, data: PortfolioIn, user: Dict = admin):
        cur = await db.portfolio.find_one({"id": pid}, {"_id": 0})
        if not cur:
            raise HTTPException(404, "Project not found")
        if not data.title.strip():
            raise HTTPException(400, "Title is required")
        slug = slugify(data.slug) if data.slug else cur["slug"]
        if slug != cur["slug"]:
            if cur.get("ever_published") and not data.confirm_slug_change:
                raise HTTPException(409, "SLUG_CHANGE_CONFIRM")
            if not await unique_slug(slug, pid):
                raise HTTPException(409, f"The slug '{slug}' is already used by another project")
        upd = {**fields_of(data), "slug": slug, "cs": clean_cs(data.cs, cur.get("cs"))}
        if slug != cur["slug"] and cur.get("ever_published"):
            await db.portfolio.update_one({"id": pid}, {"$addToSet": {"old_slugs": cur["slug"]}})
        if data.published:
            upd["ever_published"] = True
        await db.portfolio.update_one({"id": pid}, {"$set": upd})
        await apply_featured(pid, data.featured)
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    @r.delete("/admin/portfolio/{pid}")
    async def admin_delete(pid: str, user: Dict = admin):
        await db.portfolio.delete_one({"id": pid})
        return {"ok": True}

    @r.post("/admin/portfolio/reorder")
    async def admin_reorder(data: ReorderIn, user: Dict = admin):
        for i, pid in enumerate(data.ids):
            await db.portfolio.update_one({"id": pid}, {"$set": {"order": i}})
        return {"ok": True}

    @r.post("/admin/portfolio/{pid}/thumbnail")
    async def admin_thumb(pid: str, file: UploadFile = File(...), user: Dict = admin):
        if not await db.portfolio.find_one({"id": pid}, {"_id": 1}):
            raise HTTPException(404, "Project not found")
        ext, body = await read_image(file)
        key = f"portfolio/{pid}/thumb-{uid()[:8]}.{ext}"
        await asyncio.to_thread(put_object, key, body, IMG_EXT[ext])
        await db.portfolio.update_one({"id": pid}, {"$set": {"thumbnail_key": key, "updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    @r.delete("/admin/portfolio/{pid}/thumbnail")
    async def admin_thumb_del(pid: str, user: Dict = admin):
        await db.portfolio.update_one({"id": pid}, {"$unset": {"thumbnail_key": ""}, "$set": {"thumbnail_url": None, "updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    @r.post("/admin/portfolio/{pid}/gallery")
    async def admin_gallery_add(pid: str, file: UploadFile = File(...), user: Dict = admin):
        doc = await db.portfolio.find_one({"id": pid}, {"_id": 0, "gallery": 1})
        if not doc:
            raise HTTPException(404, "Project not found")
        if len(doc.get("gallery") or []) >= MAX_GALLERY:
            raise HTTPException(400, f"Up to {MAX_GALLERY} gallery images per project")
        ext, body = await read_image(file)
        gid = uid()
        key = f"portfolio/{pid}/gallery-{gid}.{ext}"
        await asyncio.to_thread(put_object, key, body, IMG_EXT[ext])
        await db.portfolio.update_one({"id": pid}, {"$push": {"gallery": {"id": gid, "key": key}}, "$set": {"updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    class CreativeLinkIn(BaseModel):
        url: str
        type: str

    def check_type(t: str) -> str:
        if t not in ("reel", "poster", "video"):
            raise HTTPException(400, "Type must be reel, poster or video")
        return t

    async def push_creative(pid: str, item: Dict):
        doc = await db.portfolio.find_one({"id": pid}, {"_id": 0, "cs": 1})
        if not doc:
            raise HTTPException(404, "Project not found")
        if len(((doc.get("cs") or {}).get("creative")) or []) >= 20:
            raise HTTPException(400, "Up to 20 creative assets per case study")
        await db.portfolio.update_one({"id": pid}, {"$push": {"cs.creative": item}, "$set": {"updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    @r.post("/admin/portfolio/{pid}/creative")
    async def admin_creative_upload(pid: str, type: str, file: UploadFile = File(...), user: Dict = admin):
        check_type(type)
        ext = (file.filename or "").rsplit(".", 1)[-1].lower()
        vids = {"mp4": "video/mp4", "webm": "video/webm", "mov": "video/quicktime"}
        if ext not in IMG_EXT and ext not in vids:
            raise HTTPException(400, "JPG, PNG, WEBP, MP4, WEBM or MOV only")
        body = await file.read()
        if len(body) > (80 if ext in vids else 8) * 1024 * 1024:
            raise HTTPException(400, "File too large (images 8MB, videos 80MB)")
        cid = uid()
        ct = IMG_EXT.get(ext) or vids[ext]
        key = f"portfolio/{pid}/creative-{cid}.{ext}"
        await asyncio.to_thread(put_object, key, body, ct)
        return await push_creative(pid, {"id": cid, "type": type, "key": key, "content_type": ct})

    @r.post("/admin/portfolio/{pid}/creative-link")
    async def admin_creative_link(pid: str, data: CreativeLinkIn, user: Dict = admin):
        check_type(data.type)
        url = data.url.strip()
        if not url.lower().startswith(("http://", "https://")):
            raise HTTPException(400, "Enter a full https:// link")
        return await push_creative(pid, {"id": uid(), "type": data.type, "url": url})

    @r.delete("/admin/portfolio/{pid}/creative/{cid}")
    async def admin_creative_del(pid: str, cid: str, user: Dict = admin):
        await db.portfolio.update_one({"id": pid}, {"$pull": {"cs.creative": {"id": cid}}, "$set": {"updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    @r.delete("/admin/portfolio/{pid}/gallery/{gid}")
    async def admin_gallery_del(pid: str, gid: str, user: Dict = admin):
        await db.portfolio.update_one({"id": pid}, {"$pull": {"gallery": {"id": gid}}, "$set": {"updated_at": now_iso()}})
        return serialize(await db.portfolio.find_one({"id": pid}, {"_id": 0}), admin=True)

    return r
