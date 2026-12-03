"""Distribution stores: admin-controlled store list, bulk store status, Mark Release Live, pasted links, the one 'you are live' message."""
import html as _html
import re
from datetime import date
from typing import Dict, List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from dist_ops import fmt_date, today
from notifications import notify

STATUSES = ["not_started", "in_review", "delivered", "live", "rejected"]
DEFAULT_STORES = [
    {"key": "spotify", "name": "Spotify", "domain": "open.spotify.com"},
    {"key": "apple_music", "name": "Apple Music", "domain": "music.apple.com"},
    {"key": "youtube_music", "name": "YouTube Music", "domain": "music.youtube.com"},
    {"key": "jiosaavn", "name": "JioSaavn", "domain": "jiosaavn.com"},
    {"key": "gaana", "name": "Gaana", "domain": "gaana.com"},
    {"key": "amazon_music", "name": "Amazon Music", "domain": "music.amazon.com, music.amazon.in"},
    {"key": "ig_fb_audio", "name": "Instagram / Facebook audio", "domain": ""},
]
_WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
_S: Dict = {}


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def _domains(s: Dict) -> List[str]:
    return [d.strip().lower().removeprefix("www.") for d in (s.get("domain") or "").split(",") if d.strip()]


def _host_match(url: str, domains: List[str]) -> bool:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in domains)


async def store_list() -> List[Dict]:
    doc = await _S["db"].settings.find_one({"id": "dist_stores"}, {"_id": 0})
    return (doc or {}).get("stores") or [dict(s) for s in DEFAULT_STORES]


async def release_platforms() -> List[Dict]:
    return [{"key": s["key"], "name": s["name"], "status": "not_started", "live_url": ""} for s in await store_list()]


def active(p: Dict) -> List[Dict]:
    return [x for x in (p.get("platforms") or []) if not x.get("excluded")]


def early_message(release_date: Optional[str], live_date: str) -> Optional[str]:
    try:
        rd, ld = date.fromisoformat((release_date or "")[:10]), date.fromisoformat(live_date[:10])
    except ValueError:
        return None
    if ld >= rd:
        return None
    days = (rd - today()).days
    if days > 0 and ld == today():
        n = _WORDS[days] if days < len(_WORDS) else str(days)
        return f"This release date is {fmt_date(rd)}, {n} day{'s' if days != 1 else ''} away. Mark it live anyway?"
    return f"The Went Live date {fmt_date(ld)} is before the release date {fmt_date(rd)}. Save it anyway?"


async def send_live_once(doc: Dict):
    db = _S["db"]
    res = await db.free_service_requests.update_one({"id": doc["id"], "live_email_sent_at": None}, {"$set": {"live_email_sent_at": _S["now_iso"]()}})
    if res.modified_count != 1:
        return
    fresh = await db.free_service_requests.find_one({"id": doc["id"]}, {"_id": 0})
    p = fresh.get("payload") or {}
    links = [(x["name"], x["live_url"]) for x in active(p) if x.get("live_url")]
    text = "\n".join(f"{n}: {u}" for n, u in links) or "Your store links will appear on your Distribution page as each store finishes."
    rows = "".join(f'<tr><td style="padding:6px 12px 6px 0;font-weight:600">{_html.escape(n)}</td><td style="padding:6px 0"><a href="{_html.escape(u)}">{_html.escape(u)}</a></td></tr>' for n, u in links)
    extra = f'<table style="margin:12px 0;font-size:14px">{rows}</table>' if rows else ""
    await notify(fresh["artist_id"], "distribution_release_live", {"song": p.get("song_title") or "Your song", "links": text, "_extra_html": extra})


class StoreIn(BaseModel):
    key: Optional[str] = None
    name: str
    domain: str = ""


class StoresIn(BaseModel):
    stores: List[StoreIn]


class BulkIn(BaseModel):
    status: str


class LiveIn(BaseModel):
    confirm_early: bool = False


class LinksIn(BaseModel):
    text: str


class IncludeIn(BaseModel):
    included: bool


def build_dist_stores_router(db, require_role, now_iso):
    _S.update(db=db, now_iso=now_iso)
    r = APIRouter(prefix="/api")
    admin = require_role("admin")

    async def _doc(rid: str) -> Dict:
        d = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution"}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Release not found")
        return d

    async def _save(rid: str, platforms: List[Dict], extra: Optional[Dict] = None):
        await db.free_service_requests.update_one({"id": rid}, {"$set": {"payload.platforms": platforms, "updated_at": now_iso(), **(extra or {})}})
        return await _doc(rid)

    @r.get("/admin/distribution/stores")
    async def get_stores(user: Dict = Depends(admin)):
        return {"stores": await store_list()}

    @r.put("/admin/distribution/stores")
    async def put_stores(data: StoresIn, user: Dict = Depends(admin)):
        out, seen = [], set()
        for s in data.stores:
            name = s.name.strip()[:60]
            if not name:
                continue
            key = _slug(s.key or name)
            if key in seen:
                raise HTTPException(400, f"{name} is in the list twice")
            seen.add(key)
            out.append({"key": key, "name": name, "domain": ", ".join(_domains({"domain": s.domain}))})
        if not out:
            raise HTTPException(400, "Keep at least one store")
        await db.settings.update_one({"id": "dist_stores"}, {"$set": {"stores": out, "updated_at": now_iso(), "updated_by": user.get("name")}}, upsert=True)
        return {"stores": out}

    @r.post("/admin/distribution/requests/{rid}/stores/bulk")
    async def bulk(rid: str, data: BulkIn, user: Dict = Depends(admin)):
        if data.status not in STATUSES:
            raise HTTPException(400, "Invalid store status")
        d = await _doc(rid)
        pl = (d.get("payload") or {}).get("platforms") or []
        for x in pl:
            if not x.get("excluded"):
                if x.get("status") == "live" and data.status != "live" and d.get("dist_status") == "live":
                    x["slipped"] = {"to": data.status, "at": now_iso(), "by": user.get("name")}
                if data.status == "live":
                    x.pop("slipped", None)
                x["status"], x["updated_at"] = data.status, now_iso()
        return await _save(rid, pl)

    @r.post("/admin/distribution/requests/{rid}/mark-live")
    async def mark_live(rid: str, data: LiveIn, user: Dict = Depends(admin)):
        d = await _doc(rid)
        p = d.get("payload") or {}
        t = today().isoformat()
        msg = early_message(p.get("release_date"), t)
        if msg and not data.confirm_early:
            raise HTTPException(409, {"code": "confirm_early", "message": msg})
        pl = p.get("platforms") or []
        for x in pl:
            if not x.get("excluded"):
                x["status"], x["updated_at"] = "live", now_iso()
                x.pop("slipped", None)
        hist = (d.get("status_history") or []) + [{"status": "live", "at": now_iso(), "by": user.get("name"), "note": "Marked release live"}]
        extra = {"dist_status": "live", "live_date": t, "status_history": hist, "live_marked_by": user.get("name")}
        if msg:
            extra["live_early_confirmed"] = {"by": user.get("name"), "at": now_iso(), "message": msg}
        out = await _save(rid, pl, extra)
        await send_live_once(out)
        return out

    @r.post("/admin/distribution/requests/{rid}/store-links")
    async def paste_links(rid: str, data: LinksIn, user: Dict = Depends(admin)):
        d = await _doc(rid)
        pl = (d.get("payload") or {}).get("platforms") or []
        doms = {s["key"]: _domains(s) for s in await store_list()}
        matched, unmatched = [], []
        for line in [x.strip() for x in data.text.splitlines() if x.strip()][:50]:
            url = line if re.match(r"^https?://", line, re.I) else f"https://{line}"
            hit = next((x for x in pl if not x.get("excluded") and doms.get(x["key"]) and _host_match(url, doms[x["key"]])), None)
            if hit:
                hit["live_url"], hit["updated_at"] = url[:500], now_iso()
                matched.append({"key": hit["key"], "name": hit["name"], "url": url})
            else:
                unmatched.append(line)
        out = await _save(rid, pl) if matched else d
        return {"matched": matched, "unmatched": unmatched, "release": out}

    @r.put("/admin/distribution/requests/{rid}/stores/{key}/include")
    async def include(rid: str, key: str, data: IncludeIn, user: Dict = Depends(admin)):
        d = await _doc(rid)
        pl = (d.get("payload") or {}).get("platforms") or []
        hit = next((x for x in pl if x["key"] == key), None)
        if not hit:
            s = next((s for s in await store_list() if s["key"] == key), None)
            if not s:
                raise HTTPException(404, "Store not found")
            hit = {"key": s["key"], "name": s["name"], "status": "not_started", "live_url": ""}
            pl.append(hit)
        hit["excluded"] = not data.included
        return await _save(rid, pl)

    return r
