"""Distribution report requests: artist asks, team uploads the file. Nothing is pulled from platforms."""
import asyncio
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from admin_team_routes import require_admin_role
from notifications import notify
from storage import get_object, put_object

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULTS = {"lock_months": 3, "repeat_days": 30}
OPEN = ("requested", "in_progress")
EXT = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
       "xls": "application/vnd.ms-excel", "csv": "text/csv"}


class RulesIn(BaseModel):
    lock_months: int
    repeat_days: int


class ReqPatch(BaseModel):
    status: Optional[str] = None
    assignee_id: Optional[str] = None
    notes: Optional[str] = None


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue


def build_dist_report_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")
    artist = require_role("artist")

    async def rules() -> Dict:
        s = await db.settings.find_one({"id": "distribution_report_rules"}, {"_id": 0}) or {}
        return {k: int(s.get(k, v)) for k, v in DEFAULTS.items()}

    async def state(rel: Dict, rl: Dict) -> Dict:
        reqs = await db.dist_report_requests.find({"release_id": rel["id"]}, {"_id": 0, "file_key": 0}).sort("requested_at", -1).to_list(100)
        reports = [x for x in reqs if x["status"] == "delivered"]
        out = {"reports": reports, "open": next((x for x in reqs if x["status"] in OPEN), None)}
        live = rel.get("live_date")
        if not live:
            return {**out, "state": "no_live_date", "available_from": None}
        today = datetime.now(IST).date()
        unlock = add_months(date.fromisoformat(live), rl["lock_months"])
        if out["open"]:
            return {**out, "state": "requested", "available_from": None}
        if reports:
            unlock = max(unlock, datetime.fromisoformat(reports[0]["delivered_at"]).astimezone(IST).date() + timedelta(days=rl["repeat_days"]))
        return {**out, "state": "available" if today >= unlock else "locked", "available_from": unlock.isoformat()}

    async def _release(rid: str, user: Dict) -> Dict:
        d = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution", "artist_id": user["id"]}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Release not found")
        return d

    @r.get("/artist/distribution/report-states")
    async def states(user: Dict = Depends(artist)):
        rl = await rules()
        rels = await db.free_service_requests.find({"request_type": "distribution", "artist_id": user["id"]}, {"_id": 0, "id": 1, "live_date": 1}).to_list(500)
        return {"rules": rl, "states": {x["id"]: await state(x, rl) for x in rels}}

    @r.post("/artist/distribution/requests/{rid}/report-request")
    async def request(rid: str, user: Dict = Depends(artist)):
        rel = await _release(rid, user)
        st = await state(rel, await rules())
        if st["state"] != "available":
            raise HTTPException(400, "A report can't be requested for this song yet" + (f" — available from {st['available_from']}" if st.get("available_from") else ""))
        doc = {"id": uid(), "release_id": rid, "open_key": rid, "artist_id": user["id"], "artist_name": user.get("name"),
               "song_title": (rel.get("payload") or {}).get("song_title", ""), "live_date": rel.get("live_date"),
               "status": "requested", "requested_at": now_iso(), "assignee_id": None, "notes": ""}
        try:
            await db.dist_report_requests.insert_one(dict(doc))
        except DuplicateKeyError:
            raise HTTPException(409, "A report is already requested for this song")
        await notify("admins", "admin_distribution_report_request", {"song": doc["song_title"], "artist": doc["artist_name"]})
        return {"ok": True}

    async def _file(q: Dict):
        d = await db.dist_report_requests.find_one(q, {"_id": 0})
        if not d or not d.get("file_key"):
            raise HTTPException(404, "Report not found")
        data, ct = await asyncio.to_thread(get_object, d["file_key"])
        return Response(content=data, media_type=ct or "application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{d.get("file_name") or "report"}"', "Cache-Control": "private, no-store"})

    @r.get("/artist/distribution/report-requests/{qid}/file")
    async def artist_file(qid: str, user: Dict = Depends(artist)):
        return await _file({"id": qid, "artist_id": user["id"], "status": "delivered"})

    @r.get("/admin/distribution/report-rules")
    async def get_rules(user: Dict = Depends(team)):
        return await rules()

    @r.put("/admin/distribution/report-rules")
    async def put_rules(data: RulesIn, user: Dict = Depends(team)):
        if not (1 <= data.lock_months <= 24) or not (0 <= data.repeat_days <= 365):
            raise HTTPException(400, "Months must be 1–24 and days 0–365")
        await db.settings.update_one({"id": "distribution_report_rules"}, {"$set": {**data.model_dump(), "updated_at": now_iso(), "updated_by": user.get("name")}}, upsert=True)
        return await rules()

    @r.get("/admin/distribution/report-team")
    async def report_team(user: Dict = Depends(team)):
        return await db.users.find({"role": "admin", "admin_role": {"$in": ["owner", "manager", None]}}, {"_id": 0, "id": 1, "name": 1}).to_list(100)

    @r.get("/admin/distribution/report-requests")
    async def queue(user: Dict = Depends(team)):
        return await db.dist_report_requests.find({}, {"_id": 0, "file_key": 0, "open_key": 0}).sort("requested_at", -1).to_list(1000)

    @r.patch("/admin/distribution/report-requests/{qid}")
    async def patch(qid: str, data: ReqPatch, user: Dict = Depends(team)):
        sets = {k: v for k, v in data.model_dump().items() if v is not None}
        if sets.get("status") and sets["status"] not in OPEN:
            raise HTTPException(400, "Upload the report file to mark it delivered")
        res = await db.dist_report_requests.update_one({"id": qid, "status": {"$in": list(OPEN)}}, {"$set": {**sets, "updated_at": now_iso()}})
        if not res.matched_count:
            raise HTTPException(404, "Open request not found (delivered requests can't be changed)")
        return {"ok": True}

    @r.post("/admin/distribution/report-requests/{qid}/file")
    async def upload(qid: str, file: UploadFile = File(...), user: Dict = Depends(team)):
        d = await db.dist_report_requests.find_one({"id": qid}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Request not found")
        ext = (file.filename or "").rsplit(".", 1)[-1].lower()
        if ext not in EXT:
            raise HTTPException(400, "Upload a PDF or spreadsheet (xlsx, xls, csv)")
        body = await file.read()
        if len(body) > 20 * 1024 * 1024:
            raise HTTPException(400, "File must be under 20 MB")
        key = f"distribution-reports/{d['artist_id']}/{qid}.{ext}"
        await asyncio.to_thread(put_object, key, body, EXT[ext])
        now = now_iso()
        await db.dist_report_requests.update_one({"id": qid}, {"$set": {"file_key": key, "file_name": file.filename, "status": "delivered",
                                                                        "delivered_at": now, "delivered_by": user.get("name"), "updated_at": now},
                                                               "$unset": {"open_key": ""}})
        await notify(d["artist_id"], "distribution_report_ready", {"song": d["song_title"]})
        return {"ok": True}

    @r.get("/admin/distribution/report-requests/{qid}/file")
    async def admin_file(qid: str, user: Dict = Depends(team)):
        return await _file({"id": qid})

    return r


async def ensure_indexes(db):
    await db.dist_report_requests.create_index("open_key", unique=True, partialFilterExpression={"open_key": {"$type": "string"}})
