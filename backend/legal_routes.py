import csv
import io
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from legal_seed import COMPANY_DEFAULTS, DOCS, render_body

SLUGS = list(DOCS)


class DocIn(BaseModel):
    body: str
    material: bool = False


class AcceptIn(BaseModel):
    slugs: List[str]
    context: str = "banner"


async def seed_legal(db, now_iso):
    for slug, (title, body) in DOCS.items():
        await db.legal_docs.update_one({"slug": slug}, {"$setOnInsert": {"slug": slug, "title": title, "body": body, "version": 1,
                                                                         "material_version": 1, "updated_at": now_iso()}}, upsert=True)


async def record_acceptance(db, uid, now_iso, user_id: str, slugs: List[str], context: str):
    docs = {d["slug"]: d for d in await db.legal_docs.find({"slug": {"$in": slugs}}, {"_id": 0, "slug": 1, "version": 1}).to_list(10)}
    for s in slugs:
        if s in docs:
            await db.legal_acceptances.insert_one({"id": uid(), "user_id": user_id, "slug": s, "version": docs[s]["version"], "context": context, "accepted_at": now_iso()})


async def privacy_consent(db, now_iso) -> Dict:
    d = await db.legal_docs.find_one({"slug": "privacy"}, {"_id": 0, "version": 1})
    return {"document": "privacy", "version": (d or {}).get("version", 1), "accepted_at": now_iso()}


async def company_details(db) -> Dict:
    s = await db.settings.find_one({"id": "site_settings"}, {"_id": 0, "legal": 1}) or {}
    return {**COMPANY_DEFAULTS, **(s.get("legal") or {})}


async def needs_fresh_tick(db, user_id: str, slug: str) -> bool:
    d = await db.legal_docs.find_one({"slug": slug}, {"_id": 0, "material_version": 1})
    a = await db.legal_acceptances.find_one({"user_id": user_id, "slug": slug}, {"_id": 0, "version": 1}, sort=[("version", -1)])
    return not a or a["version"] < (d or {}).get("material_version", 1)


def build_legal_router(db, require_role, get_current_user, uid, now_iso):
    r = APIRouter(prefix="/api")

    def _required(user: Dict) -> List[str]:
        return ["terms", "privacy"] + (["creator-terms"] if user.get("role") == "creator" else [])

    async def _latest(user_id: str) -> Dict[str, int]:
        out: Dict[str, int] = {}
        async for a in db.legal_acceptances.find({"user_id": user_id}, {"_id": 0, "slug": 1, "version": 1}):
            out[a["slug"]] = max(out.get(a["slug"], 0), a["version"])
        return out

    @r.get("/legal/{slug}")
    async def get_doc(slug: str, raw: bool = False):
        d = await db.legal_docs.find_one({"slug": slug}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Not found")
        if not raw:
            d["body"] = render_body(d["body"], await company_details(db))
        return d

    @r.get("/legal-status/me")
    async def status(user: Dict = Depends(get_current_user)):
        mine = await _latest(user["id"])
        docs = await db.legal_docs.find({"slug": {"$in": _required(user)}}, {"_id": 0, "body": 0}).to_list(10)
        updated = [{"slug": d["slug"], "title": d["title"], "version": d["version"]} for d in docs if mine.get(d["slug"], 0) < d["version"]]
        material = [d["slug"] for d in docs if mine.get(d["slug"], 0) < d.get("material_version", 1)]
        return {"updated": updated, "needs_fresh_tick": material}

    @r.post("/legal/accept")
    async def accept(data: AcceptIn, user: Dict = Depends(get_current_user)):
        slugs = [s for s in data.slugs if s in SLUGS]
        await record_acceptance(db, uid, now_iso, user["id"], slugs, data.context[:40])
        return {"ok": True}

    @r.put("/admin/legal/{slug}")
    async def save(slug: str, data: DocIn, user: Dict = Depends(require_role("admin"))):
        d = await db.legal_docs.find_one({"slug": slug}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Not found")
        v = d["version"] + 1
        upd = {"body": data.body, "version": v, "updated_at": now_iso(), "updated_by": user["id"]}
        if data.material:
            upd["material_version"] = v
        await db.legal_docs.update_one({"slug": slug}, {"$set": upd})
        await db.legal_doc_history.insert_one({"slug": slug, "version": v, "body": data.body, "material": data.material, "by": user["id"], "at": now_iso()})
        return await db.legal_docs.find_one({"slug": slug}, {"_id": 0})

    async def _log(slug: Optional[str]):
        q = {"slug": slug} if slug else {}
        rows = await db.legal_acceptances.find(q, {"_id": 0}).sort("accepted_at", -1).to_list(5000)
        users = {u["id"]: u for u in await db.users.find({"id": {"$in": list({x["user_id"] for x in rows})}}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(5000)}
        return [{**x, "name": users.get(x["user_id"], {}).get("name", ""), "email": users.get(x["user_id"], {}).get("email", "")} for x in rows]

    @r.get("/admin/legal-acceptances")
    async def log(slug: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        return (await _log(slug))[:500]

    @r.get("/admin/legal-acceptances.csv")
    async def log_csv(slug: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Accepted at", "Name", "Email", "User ID", "Document", "Version", "Where"])
        for x in await _log(slug):
            w.writerow([x["accepted_at"], x["name"], x["email"], x["user_id"], x["slug"], x["version"], x["context"]])
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="legal-acceptances.csv"'})

    return r
