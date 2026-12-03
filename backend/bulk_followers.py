"""Bulk follower / average-views update: paste 'handle followers-K [views-K]' lines; stores full numbers. Imported (unconfirmed) cards only get imported_followers replaced."""
import re
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

LINE = re.compile(r"^\s*(?:https?://)?(?:www\.)?(?:instagram\.com/)?@?([A-Za-z0-9._]+)/?\s*[,;:=\t ]\s*(\S+)(?:\s*[,;:=\t ]\s*(\S+))?\s*$")


class PasteIn(BaseModel):
    text: str


def _k(raw: Optional[str], noun: str):
    """Returns (full number | None to skip, error)."""
    if raw is None or raw in ("-", "—"):
        return None, ""
    num = raw.rstrip("kK")
    if not re.fullmatch(r"\d+(\.\d+)?", num):
        return None, f"{noun.capitalize()} must be a number in K — no letters, spaces or symbols"
    if float(num) > 10000:
        k = round(float(num) / 1000)
        return None, f"Did you mean {k}K? Enter {k} for {k * 1000:,} {noun}"
    return int(round(float(num) * 1000)), ""


def build_bulk_followers_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api/admin/people/creators")

    @r.post("/bulk-followers")
    async def bulk(data: PasteIn, user: Dict = Depends(require_role("admin"))):
        lines = [ln for ln in data.text.splitlines() if ln.strip()]
        if not lines:
            raise HTTPException(400, "Paste at least one line: handle, followers in K, then average views in K (optional)")
        if len(lines) > 2000:
            raise HTTPException(400, "Paste at most 2,000 lines at a time")
        by = user.get("name") or user.get("email")
        updated, unchanged, not_found, errors, seen = [], [], [], [], set()
        for ln in lines:
            m = LINE.match(ln)
            if not m:
                errors.append({"line": ln.strip(), "reason": "Write the handle, then followers in K, then average views in K — e.g. pollywoodbyte 25 8"})
                continue
            h = m.group(1).lower().strip(".")
            fol, e1 = _k(m.group(2), "followers")
            views, e2 = _k(m.group(3), "views")
            if e1 or e2:
                errors.append({"line": ln.strip(), "reason": e1 or e2})
                continue
            if fol is None and views is None:
                errors.append({"line": ln.strip(), "reason": "Nothing to update on this line"})
                continue
            if h in seen:
                errors.append({"line": ln.strip(), "reason": f"@{h} appears twice — only the first line was used"})
                continue
            seen.add(h)
            rx = {"$regex": f"^@?{re.escape(h)}$", "$options": "i"}
            c = await db.influencers.find_one({"archived": None, "$or": [{"handle": rx}, {"instagram": rx}]}, {"_id": 0})
            if not c:
                not_found.append(h)
                continue
            imported = c.get("followers") is None
            ffield = "imported_followers" if imported else "followers"
            row = {"handle": h, "name": c.get("name"), "imported": imported, "old": c.get(ffield), "new": c.get(ffield),
                   "views_old": c.get("avg_views"), "views_new": c.get("avg_views")}
            upd, now, logs = {}, now_iso(), []
            if fol is not None:
                row["new"] = fol
                upd[f"{ffield}_updated_at"] = now
                if not imported:
                    upd["stats_updated_at"] = now
                if fol != row["old"]:
                    upd[ffield] = fol
                    logs.append(("imported followers" if imported else "followers", row["old"], fol))
            if views is not None:
                row["views_new"] = views
                upd.update({"avg_views_updated_at": now, "avg_views_pending": None})
                if views != row["views_old"]:
                    upd["avg_views"] = views
                    logs.append(("avg_views", row["views_old"], views))
            await db.influencers.update_one({"id": c["id"]}, {"$set": upd})
            for field, old, new in logs:
                await db.people_log.insert_one({"id": uid(), "keys": [x for x in (c["id"], c.get("creator_user_id")) if x], "field": field,
                                                "old": old, "new": new, "by": by, "reason": "Bulk follower update", "at": now})
            (updated if logs else unchanged).append(row)
        return {"updated": updated, "unchanged": unchanged, "not_found": not_found, "errors": errors}

    return r
