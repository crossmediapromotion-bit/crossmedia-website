import csv
import io
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from creator_wallet_core import CUR_BY_COUNTRY
from messaging import deliver
from notifications import notify
from phone_util import parse_phone
from referral_routes import site_url
from signup_routes import CONTENT, DEFAULT_COUNTRIES, FOLLOWERS

COLUMNS = ["full_name", "phone", "whatsapp", "email", "city", "instagram_handle", "follower_count", "content_types", "audience_location", "languages",
           "youtube", "facebook", "snapchat", "rate_per_reel", "currency", "photo_filename", "internal_notes"]
EXAMPLE = ["Priya Sharma", "+91 98765 43210", "+91 98765 43210", "priya@example.com", "Mumbai", "@priya.dances", "45000", "Dance / Choreography; Comedy",
           "Mostly Mumbai and Pune, 18-24", "Hindi; Punjabi", "https://youtube.com/@priyadances", "", "priya.snaps", "3500", "INR", "priya_sharma.jpg", "Worked on Kulbir campaign, reliable"]
STATUS = {"added_by_team": "Added by team", "invite_sent": "Invite sent", "claimed": "Claimed", "self_signup": "Self signed-up"}
DEFAULT_TEMPLATE = ("Hi {name}, this is Cross Media Networks.\n"
                    "We've set up a creator profile for you on our network — artists find creators here for paid campaigns.\n"
                    "Claim it to keep your details updated and get paid directly:\n{claim_link}")
STALE_DAYS = 90
CONTENT_LC = {c.lower(): c for c in CONTENT}
EXPORT_SKIP = {"_id", "password_hash", "claim_token", "bonus_check", "email_norm"}


class RecordIn(BaseModel):
    full_name: str
    phone: str
    whatsapp: str = ""
    email: str = ""
    city: str = ""
    instagram_handle: str
    follower_count: str
    content_types: List[str] = []
    audience_location: str
    languages: List[str] = []
    youtube: str = ""
    facebook: str = ""
    snapchat: str = ""
    rate_per_reel: str = ""
    currency: str = ""
    profile_photo: str = ""
    internal_notes: str = ""


class TemplateIn(BaseModel):
    whatsapp_template: str
    email_subject: str


class IdsIn(BaseModel):
    ids: List[str]


def _s(v) -> str:
    return str(v if v is not None else "").strip()


def _range(n: int) -> str:
    return "under 10K" if n < 10_000 else "10K–50K" if n < 50_000 else "50K–200K" if n < 200_000 else "200K–1M" if n < 1_000_000 else "1M+"


def normalize(raw: Dict, enabled: List[str]) -> (Dict, List[str]):
    errs, d = [], {}
    d["name"] = _s(raw.get("full_name"))[:120]
    if not d["name"]:
        errs.append("full_name is required")
    p = parse_phone(_s(raw.get("phone")))
    if not p:
        errs.append("phone is not a valid number with country code")
    elif p[1] not in enabled:
        errs.append(f"phone country {p[1]} is not a serviceable country")
    else:
        d["phone"], d["country"] = p
    wa = _s(raw.get("whatsapp"))
    if wa:
        w = parse_phone(wa)
        if not w:
            errs.append("whatsapp is not a valid number")
        else:
            d["whatsapp"] = w[0]
    email = _s(raw.get("email")).lower()
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        errs.append("email looks wrong")
    d["email"] = email or None
    d["city"] = _s(raw.get("city"))[:80]
    ig = _s(raw.get("instagram_handle")).lstrip("@").strip()
    if not ig:
        errs.append("instagram_handle is required")
    d["instagram"] = ig[:120]
    fc = _s(raw.get("follower_count")).replace(",", "")
    if fc.isdigit():
        d["follower_count"], d["follower_range"] = int(fc), _range(int(fc))
    elif fc in FOLLOWERS:
        d["follower_count"], d["follower_range"] = None, fc
    else:
        errs.append("follower_count must be a number like 45000")
    types = raw.get("content_types")
    types = types if isinstance(types, list) else [x for x in _s(types).split(";")]
    good = [CONTENT_LC.get(_s(t).lower()) for t in types if _s(t)]
    if not good or None in good:
        bad = [_s(t) for t in types if _s(t) and _s(t).lower() not in CONTENT_LC]
        errs.append(f"content_types not recognised: {', '.join(bad)}" if bad else "content_types is required")
    d["content_types"] = [g for g in good if g]
    d["category"] = ", ".join(d["content_types"])
    d["audience_region"] = _s(raw.get("audience_location"))[:160]
    if not d["audience_region"]:
        errs.append("audience_location is required")
    langs = raw.get("languages")
    langs = langs if isinstance(langs, list) else _s(langs).split(";")
    d["content_languages"] = [_s(x)[:40] for x in langs if _s(x)][:10]
    for k in ("youtube", "facebook", "snapchat"):
        d[k] = _s(raw.get(k))[:300]
    rate = _s(raw.get("rate_per_reel")).replace(",", "")
    if rate and not rate.replace(".", "", 1).isdigit():
        errs.append("rate_per_reel must be a number")
    d["rate_amount"] = rate[:20]
    cur = _s(raw.get("currency")).upper()[:3]
    d["rate_currency"] = (cur or CUR_BY_COUNTRY.get(d.get("country", ""), "INR")) if rate else ""
    d["internal_notes"] = _s(raw.get("internal_notes"))[:1000]
    return d, errs


def _parse_file(name: str, data: bytes) -> List[Dict]:
    if name.lower().endswith(".xlsx"):
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        head = [_s(h).lower() for h in rows[0]]
        return [{head[i]: (c if c is not None else "") for i, c in enumerate(r) if i < len(head)} for r in rows[1:] if any(c not in (None, "") for c in r)]
    if not name.lower().endswith(".csv"):
        raise HTTPException(400, "Upload a .csv or .xlsx file")
    text = data.decode("utf-8-sig", errors="replace")
    return [{(k or "").strip().lower(): v for k, v in row.items()} for row in csv.DictReader(io.StringIO(text)) if any(_s(v) for v in row.values())]


def build_creator_admin_router(db, require_role, uid, now_iso, store_photo):
    r = APIRouter(prefix="/api")

    async def _enabled():
        d = await db.settings.find_one({"id": "serviceable_countries"}, {"_id": 0})
        return (d or {}).get("enabled") or DEFAULT_COUNTRIES

    async def _dup(phone: str, ig: str, exclude: str = "") -> Optional[str]:
        q = {"$or": [{"phone": phone}, {"whatsapp": phone}]} if phone else None
        ex = {"id": {"$ne": exclude}} if exclude else {}
        if q and await db.users.find_one({**q, **ex}, {"_id": 1}):
            return "phone already on an existing account"
        if ig and await db.users.find_one({"role": "creator", "instagram": {"$regex": f"^@?{_re(ig)}$", "$options": "i"}, **ex}, {"_id": 1}):
            return "Instagram handle already on an existing creator"
        return None

    def _re(s: str) -> str:
        import re
        return re.escape(s)

    async def _email_taken(email: Optional[str], exclude: str = "") -> bool:
        return bool(email and await db.users.find_one({"email": email, **({"id": {"$ne": exclude}} if exclude else {})}, {"_id": 1}))

    def _new_doc(d: Dict, admin: Dict, photo: str) -> Dict:
        now = now_iso()
        doc = {"id": uid(), "role": "creator", "signup_path": "creator", **d, "profile_photo": photo or None, "photo_status": "ok" if photo else "missing",
               "creator_status": "added_by_team", "source": "admin", "verification_status": "verified", "email_verified": False, "phone_verified": False,
               "follower_source": "entered_by_team", "created_by": admin["id"], "created_at": now,
               "details_updated_at": now, "details_updated_by": admin.get("name") or "Admin"}
        if not doc.get("email"):
            doc.pop("email", None)
        return doc

    @r.post("/admin/creators/records")
    async def create(data: RecordIn, user: Dict = Depends(require_role("admin"))):
        raw = data.model_dump()
        d, errs = normalize(raw, await _enabled())
        if errs:
            raise HTTPException(400, errs[0][0].upper() + errs[0][1:])
        dup = await _dup(d["phone"], d["instagram"])
        if dup:
            raise HTTPException(400, f"Duplicate — {dup}")
        if await _email_taken(d.get("email")):
            raise HTTPException(400, "Duplicate — email already on an existing account")
        photo = _s(data.profile_photo) if _s(data.profile_photo).startswith("/api/files/profile-photos/") else ""
        doc = _new_doc(d, user, photo)
        await db.users.insert_one(dict(doc))
        return {"id": doc["id"]}

    @r.put("/admin/creators/records/{cid}")
    async def edit(cid: str, data: RecordIn, user: Dict = Depends(require_role("admin"))):
        cur = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "id": 1})
        if not cur:
            raise HTTPException(404, "Creator not found")
        d, errs = normalize(data.model_dump(), await _enabled())
        if errs:
            raise HTTPException(400, errs[0][0].upper() + errs[0][1:])
        dup = await _dup(d["phone"], d["instagram"], cid)
        if dup:
            raise HTTPException(400, f"Duplicate — {dup}")
        if await _email_taken(d.get("email"), cid):
            raise HTTPException(400, "Duplicate — email already on an existing account")
        upd = {**d, "details_updated_at": now_iso(), "details_updated_by": user.get("name") or "Admin", "follower_source": "entered_by_team"}
        unset = {}
        if not upd.get("email"):
            upd.pop("email", None)
        photo = _s(data.profile_photo)
        if photo.startswith("/api/files/profile-photos/"):
            upd.update({"profile_photo": photo, "photo_status": "ok"})
            unset["photo_removed_reason"] = ""
        await db.users.update_one({"id": cid}, {"$set": upd, **({"$unset": unset} if unset else {})})
        return {"ok": True}

    def _row(u: Dict) -> Dict:
        status = u.get("creator_status") or "self_signup"
        upd = u.get("details_updated_at") or u.get("created_at") or ""
        stale = bool(upd) and datetime.fromisoformat(upd) < datetime.now(timezone.utc) - timedelta(days=STALE_DAYS)
        visible = bool(u.get("profile_photo")) and u.get("photo_status") != "removed"
        keep = ("id", "name", "email", "phone", "whatsapp", "country", "city", "instagram", "follower_count", "follower_range", "content_types",
                "content_languages", "audience_region", "youtube", "facebook", "snapchat", "rate_amount", "rate_currency", "internal_notes",
                "profile_photo", "email_invite_sent_at", "whatsapp_invite_sent_at", "invite_sent_at", "claimed_at", "created_at", "details_updated_by")
        return {**{k: u.get(k) for k in keep}, "status": status, "status_label": STATUS.get(status, status), "details_updated_at": upd,
                "stale": stale, "directory_visible": visible}

    @r.get("/admin/creators/records")
    async def records(status: Optional[str] = None, stale: bool = False, q: str = "", user: Dict = Depends(require_role("admin"))):
        mq: Dict = {"role": "creator"}
        if status == "self_signup":
            mq["$or"] = [{"creator_status": "self_signup"}, {"creator_status": {"$exists": False}}]
        elif status:
            mq["creator_status"] = status
        if q:
            mq["$and"] = [{"$or": [{"name": {"$regex": _re(q), "$options": "i"}}, {"instagram": {"$regex": _re(q), "$options": "i"}},
                                   {"email": {"$regex": _re(q), "$options": "i"}}, {"phone": {"$regex": _re(q)}}]}]
        rows = [_row(u) for u in await db.users.find(mq, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(5000)]
        return [x for x in rows if x["stale"]] if stale else rows

    @r.get("/admin/creators/import/template.csv")
    async def template(user: Dict = Depends(require_role("admin"))):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(COLUMNS)
        w.writerow(EXAMPLE)
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="creator-import-template.csv"'})

    @r.post("/admin/creators/import/preview")
    async def preview(request: Request, file: UploadFile = File(...), photos: List[UploadFile] = File(default=[]), user: Dict = Depends(require_role("admin"))):
        rows = _parse_file(file.filename or "", await file.read())
        if not rows:
            raise HTTPException(400, "The file has no data rows")
        missing = [c for c in ("full_name", "phone", "instagram_handle") if c not in rows[0]]
        if missing:
            raise HTTPException(400, f"Missing columns: {', '.join(missing)}. Use the template.")
        if len(rows) > 2000:
            raise HTTPException(400, "Import up to 2000 rows at a time")
        urls, photo_errors = {}, []
        for ph in photos:
            try:
                urls[(ph.filename or "").strip().lower()] = await store_photo(await ph.read(), request, "")
            except HTTPException as e:
                photo_errors.append(f"{ph.filename}: {e.detail}")
        enabled = await _enabled()
        ok, dups, errors, seen = [], [], [], set()
        for i, raw in enumerate(rows, start=2):
            d, errs = normalize(raw, enabled)
            if errs:
                errors.append({"row": i, "name": _s(raw.get("full_name")), "errors": errs})
                continue
            key_p, key_i = d["phone"], d["instagram"].lower()
            dup = ("same phone as an earlier row" if key_p in seen else "same Instagram as an earlier row" if key_i in seen else None) or await _dup(d["phone"], d["instagram"])
            if not dup and await _email_taken(d.get("email")):
                dup = "email already on an existing account"
            if dup:
                dups.append({"row": i, "name": d["name"], "phone": d["phone"], "instagram": d["instagram"], "reason": dup})
                continue
            seen.update({key_p, key_i})
            fn = _s(raw.get("photo_filename")).lower()
            d["profile_photo"] = urls.get(fn, "")
            d["no_photo"] = not d["profile_photo"]
            d["row"] = i
            ok.append(d)
        imp = {"id": uid(), "filename": file.filename, "rows": ok, "duplicates": dups, "errors": errors, "photo_errors": photo_errors,
               "status": "preview", "created_by": user["id"], "created_at": now_iso()}
        await db.creator_imports.insert_one(dict(imp))
        return {"id": imp["id"], "to_create": len(ok), "no_photo": sum(1 for x in ok if x["no_photo"]), "duplicates": dups, "errors": errors,
                "photo_errors": photo_errors, "photos_matched": len(ok) - sum(1 for x in ok if x["no_photo"]), "sample": ok[:10]}

    @r.post("/admin/creators/import/{iid}/confirm")
    async def confirm(iid: str, user: Dict = Depends(require_role("admin"))):
        imp = await db.creator_imports.find_one_and_update({"id": iid, "status": "preview"}, {"$set": {"status": "importing"}}, projection={"_id": 0})
        if not imp:
            raise HTTPException(400, "This preview was already imported or doesn't exist")
        created, skipped = 0, []
        for d in imp["rows"]:
            dup = await _dup(d["phone"], d["instagram"]) or ("email already on an existing account" if await _email_taken(d.get("email")) else None)
            if dup:
                skipped.append({"row": d["row"], "name": d["name"], "reason": dup})
                continue
            row = {k: v for k, v in d.items() if k not in ("row", "no_photo", "profile_photo")}
            await db.users.insert_one(_new_doc(row, user, d.get("profile_photo") or ""))
            created += 1
        await db.creator_imports.update_one({"id": iid}, {"$set": {"status": "done", "created": created, "skipped_at_confirm": skipped, "confirmed_at": now_iso()}})
        return {"created": created, "skipped": skipped + imp["duplicates"], "errors": imp["errors"]}

    @r.get("/admin/creators/export.csv")
    async def export(user: Dict = Depends(require_role("admin"))):
        users = await db.users.find({"role": "creator", "archived": None}, {k: 0 for k in EXPORT_SKIP}).sort("created_at", 1).to_list(20000)
        keys: List[str] = []
        for u in users:
            u.setdefault("creator_status", "self_signup")
            for k in u:
                if k not in keys:
                    keys.append(k)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(keys)
        for u in users:
            w.writerow(["; ".join(map(str, u[k])) if isinstance(u.get(k), list) else ("" if u.get(k) is None else u.get(k)) for k in keys])
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="creators-{now_iso()[:10]}.csv"'})

    # ---- claim invites ----
    async def _tpl() -> Dict:
        d = await db.settings.find_one({"id": "creator_invites"}, {"_id": 0}) or {}
        return {"whatsapp_template": d.get("whatsapp_template") or DEFAULT_TEMPLATE, "email_subject": d.get("email_subject") or "Your creator profile on Cross Media is ready"}

    @r.get("/admin/creators/invite-template")
    async def get_tpl(user: Dict = Depends(require_role("admin"))):
        return await _tpl()

    @r.put("/admin/creators/invite-template")
    async def put_tpl(data: TemplateIn, user: Dict = Depends(require_role("admin"))):
        if "{claim_link}" not in data.whatsapp_template:
            raise HTTPException(400, "The message must include {claim_link}")
        await db.settings.update_one({"id": "creator_invites"}, {"$set": {"id": "creator_invites", "whatsapp_template": data.whatsapp_template[:2000],
                                                                         "email_subject": data.email_subject.strip()[:150] or "Your creator profile on Cross Media is ready"}}, upsert=True)
        return await _tpl()

    def _origin(request: Request) -> str:
        o = request.headers.get("origin") or ""
        return o.rstrip("/") if o.startswith("https://") else site_url()

    async def _invite(u: Dict, request: Request) -> Dict:
        if (u.get("creator_status") or "self_signup") not in ("added_by_team", "invite_sent"):
            raise HTTPException(400, f"{u.get('name')} already has a login")
        token = u.get("claim_token")
        if not token or (u.get("claim_token_expires") or "") < now_iso():
            token = secrets.token_urlsafe(24)
            await db.users.update_one({"id": u["id"]}, {"$set": {"claim_token": token, "claim_token_expires": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()}})
        link = f"{_origin(request)}/claim/{token}"
        t = await _tpl()
        first = (u.get("name") or "").split(" ")[0] or "there"
        msg = t["whatsapp_template"].replace("{name}", first).replace("{claim_link}", link)
        wa = await deliver("whatsapp", u.get("whatsapp") or u.get("phone") or "", text=msg)
        return {"id": u["id"], "name": u.get("name"), "phone": u.get("whatsapp") or u.get("phone"), "email": u.get("email"), "link": link, "message": msg,
                "whatsapp_url": wa["url"], "subject": t["email_subject"], "whatsapp_invite_sent_at": u.get("whatsapp_invite_sent_at")}

    @r.get("/admin/creators/records/{cid}/invite-message")
    async def invite_message(cid: str, request: Request, user: Dict = Depends(require_role("admin"))):
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "password_hash": 0})
        if not u:
            raise HTTPException(404, "Creator not found")
        return await _invite(u, request)

    @r.post("/admin/creators/invites")
    async def send_invites(data: IdsIn, request: Request, user: Dict = Depends(require_role("admin"))):
        out = []
        for cid in data.ids[:500]:
            u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "password_hash": 0})
            if not u:
                continue
            try:
                inv = await _invite(u, request)
            except HTTPException as e:
                out.append({"id": cid, "name": u.get("name"), "error": e.detail})
                continue
            inv["email_sent"] = False
            if u.get("email"):
                res = await notify({"email": u["email"], "name": u.get("name")}, "creator_claim_invite", {"link": inv["link"]})
                inv["email_sent"] = res.get("email") == "sent"
                await db.users.update_one({"id": cid}, {"$set": {"email_invite_sent_at": now_iso()}})
            await db.users.update_one({"id": cid}, {"$set": {"creator_status": "invite_sent", "invite_sent_at": now_iso()}})
            out.append(inv)
        return out

    @r.post("/admin/creators/records/{cid}/whatsapp-sent")
    async def whatsapp_sent(cid: str, user: Dict = Depends(require_role("admin"))):
        u = await db.users.find_one({"id": cid, "role": "creator"}, {"_id": 0, "creator_status": 1})
        if not u:
            raise HTTPException(404, "Creator not found")
        upd = {"whatsapp_invite_sent_at": now_iso()}
        if u.get("creator_status") == "added_by_team":
            upd.update({"creator_status": "invite_sent", "invite_sent_at": now_iso()})
        await db.users.update_one({"id": cid}, {"$set": upd})
        return {"ok": True, **upd}

    return r
