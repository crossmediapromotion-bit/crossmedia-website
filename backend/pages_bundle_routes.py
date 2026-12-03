"""Pages bundle sheets: the admin's Excel of pages is the bundle's data. Artists only see it after they have bought the bundle — never our cost."""
import io
import re
from typing import Dict, List, Optional
from urllib.parse import quote

from bson import Binary
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel

SAMPLE_HEADERS = ["Page Name", "Link", "Followers", "Category"]
MAX_BYTES = 2 * 1024 * 1024
EDITORS = ("owner", "finance")
DEFAULT_CATEGORIES = ["Meme", "Lyrical", "Fan", "Edit", "Movie"]
COST_COL = re.compile(r"cost|rate|price|inr|₹|rupee|payout|paid|margin|commission|our ", re.I)
LINK = re.compile(r"^(https?://|www\.|@)", re.I)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _disp(name: str) -> str:
    ascii_name = re.sub(r"[^A-Za-z0-9 ._-]+", "", name).strip() or "pages.xlsx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"


def parse_followers(v) -> Optional[int]:
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, (int, float)):
        return int(v) if v >= 0 else None
    m = re.fullmatch(r"([\d.,]+)\s*([kKmM]?)", str(v).strip())
    if not m:
        return None
    try:
        n = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return int(n * {"k": 1_000, "m": 1_000_000}.get(m.group(2).lower(), 1))


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()[:500]


def parse_sheet(body: bytes) -> Dict:
    try:
        ws = load_workbook(io.BytesIO(body), read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
    except Exception:
        raise HTTPException(400, "This file could not be read. Upload an .xlsx file.")
    rows = [r for r in rows if any(_cell(c) for c in r)]
    if len(rows) < 2:
        raise HTTPException(400, "The sheet needs a heading row and at least one page.")
    head = [_cell(h) for h in rows[0]]
    cols = [(i, h) for i, h in enumerate(head) if h]
    fcol = next((i for i, h in cols if "follower" in h.lower()), None)
    ok, issues = [], []
    for n, r in enumerate(rows[1:], start=2):
        rec = {h: _cell(r[i]) if i < len(r) else "" for i, h in cols}
        if not any(rec.values()):
            issues.append({"row": n, "reason": "no values under any heading"})
            continue
        if not any(LINK.match(v) or ".com" in v.lower() for v in rec.values()):
            issues.append({"row": n, "reason": "no link found in this row"})
        if fcol is not None and rec.get(head[fcol]) and parse_followers(r[fcol] if fcol < len(r) else None) is None:
            issues.append({"row": n, "reason": f"follower count “{rec[head[fcol]]}” could not be read"})
        ok.append(rec)
    followers = sum(parse_followers(x.get(head[fcol])) or 0 for x in ok) if fcol is not None else 0
    return {"headers": [h for _, h in cols], "rows": ok, "issues": issues, "followers": followers}


def public_sheet(s: Optional[Dict]) -> Dict:
    heads = [h for h in (s or {}).get("headers") or [] if not COST_COL.search(h)]
    return {"headers": heads, "rows": [{h: r.get(h, "") for h in heads} for r in (s or {}).get("rows") or []]}


def xlsx_of(sheet: Dict, title: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = (re.sub(r"[\[\]:*?/\\]", "", title) or "Pages")[:31]
    ws.append(sheet["headers"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in sheet["rows"]:
        ws.append([r.get(h, "") for h in sheet["headers"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class CatsIn(BaseModel):
    items: List[str]


def build(db, require_role, uid, now_iso):
    r = APIRouter()

    def editor(user: Dict = Depends(require_role("admin"))):
        if (user.get("admin_role") or "owner") not in EDITORS:
            raise HTTPException(403, "Only the Owner can change bundles")
        return user

    async def cats() -> List[str]:
        d = await db.settings.find_one({"id": "bundle_categories"}, {"_id": 0})
        return (d or {}).get("items") or list(DEFAULT_CATEGORIES)

    @r.get("/admin/bundle-categories")
    async def get_cats(user: Dict = Depends(require_role("admin"))):
        return {"items": await cats()}

    @r.put("/admin/bundle-categories")
    async def put_cats(data: CatsIn, user: Dict = Depends(editor)):
        items = list(dict.fromkeys(x.strip()[:40] for x in data.items if x.strip()))
        if not items:
            raise HTTPException(400, "Keep at least one category")
        await db.settings.update_one({"id": "bundle_categories"}, {"$set": {"items": items, "updated_at": now_iso()}}, upsert=True)
        return {"items": items}

    @r.get("/admin/pages-packages/sample-sheet")
    async def sample(user: Dict = Depends(require_role("admin"))):
        wb = Workbook()
        ws = wb.active
        ws.title = "Pages"
        ws.append(SAMPLE_HEADERS)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="E11D74")
        ws.append(["Example Meme Page", "https://instagram.com/examplememes", "250K", "Meme"])
        for col, w in zip("ABCD", (28, 44, 12, 14)):
            ws.column_dimensions[col].width = w
        buf = io.BytesIO()
        wb.save(buf)
        return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="pages-bundle-sample.xlsx"'})

    @r.post("/admin/pages-packages/{pid}/sheet")
    async def upload(pid: str, file: UploadFile = File(...), user: Dict = Depends(editor)):
        if not await db.pages_packages.find_one({"id": pid}, {"_id": 1}):
            raise HTTPException(404, "Bundle not found")
        body = await file.read()
        if len(body) > MAX_BYTES:
            raise HTTPException(400, "The file is larger than 2 MB.")
        res = parse_sheet(body)
        sid = uid()
        await db.pages_bundle_sheets.update_many({"bundle_id": pid, "status": "active"}, {"$set": {"status": "replaced", "replaced_at": now_iso()}})
        await db.pages_bundle_sheets.insert_one({"id": sid, "bundle_id": pid, "status": "active", "filename": (file.filename or "sheet.xlsx")[:120], "file": Binary(body),
                                                  **res, "uploaded_by": user["id"], "uploaded_at": now_iso(), "committed_at": now_iso()})
        await db.pages_packages.update_one({"id": pid}, {"$set": {"num_pages": len(res["rows"]), "combined_followers": res["followers"], "updated_at": now_iso()}})
        return {"sheet_id": sid, "rows_read": len(res["rows"]), "issues": res["issues"], "headers": res["headers"]}

    @r.get("/admin/pages-packages/{pid}/sheets")
    async def history(pid: str, user: Dict = Depends(require_role("admin"))):
        return await db.pages_bundle_sheets.find({"bundle_id": pid, "status": {"$in": ["active", "replaced"]}}, {"_id": 0, "file": 0}).sort("uploaded_at", -1).to_list(50)

    @r.get("/admin/pages-packages/{pid}/sheets/{sid}/file")
    async def download(pid: str, sid: str, user: Dict = Depends(require_role("admin"))):
        s = await db.pages_bundle_sheets.find_one({"id": sid, "bundle_id": pid}, {"_id": 0, "file": 1, "filename": 1})
        if not s:
            raise HTTPException(404, "Not found")
        return Response(bytes(s["file"]), media_type=XLSX, headers={"Content-Disposition": _disp(s["filename"])})

    buyer = require_role("artist", "business", "admin")

    async def _bought(cid: str, user: Dict) -> Dict:
        c = await db.campaigns.find_one({"id": cid}, {"_id": 0, "artist_id": 1, "page_package_ids": 1, "bundle_sheets": 1})
        if not c or (user["role"] != "admin" and c.get("artist_id") != user["id"]):
            raise HTTPException(404, "Campaign not found")
        return c

    async def _sheet_for(c: Dict, pid: str) -> Dict:
        sid = (c.get("bundle_sheets") or {}).get(pid)
        q = {"id": sid} if sid else {"bundle_id": pid, "status": "active"}
        return public_sheet(await db.pages_bundle_sheets.find_one(q, {"_id": 0, "headers": 1, "rows": 1}))

    @r.get("/campaigns/{cid}/bundles")
    async def campaign_bundles(cid: str, user: Dict = Depends(buyer)):
        c = await _bought(cid, user)
        ids = c.get("page_package_ids") or []
        out = []
        for p in await db.pages_packages.find({"id": {"$in": list(set(ids))}}, {"_id": 0, "id": 1, "title": 1, "category": 1}).to_list(50):
            out.append({**p, "qty": ids.count(p["id"]), **(await _sheet_for(c, p["id"]))})
        return out

    @r.get("/campaigns/{cid}/bundles/{pid}/sheet.xlsx")
    async def campaign_bundle_xlsx(cid: str, pid: str, user: Dict = Depends(buyer)):
        c = await _bought(cid, user)
        if pid not in (c.get("page_package_ids") or []):
            raise HTTPException(404, "This bundle is not on your campaign")
        b = await db.pages_packages.find_one({"id": pid}, {"_id": 0, "title": 1}) or {}
        title = b.get("title") or "Pages bundle"
        safe = re.sub(r'[\\/:*?"<>|]+', "", title).strip() or "Pages bundle"
        return Response(xlsx_of(await _sheet_for(c, pid), title), media_type=XLSX, headers={"Content-Disposition": _disp(f"{safe}.xlsx")})

    return r, editor


def rows_of(sheet: Optional[Dict]) -> List[Dict]:
    return (sheet or {}).get("rows") or []
