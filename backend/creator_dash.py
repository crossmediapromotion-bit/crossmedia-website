import asyncio
import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import Depends, HTTPException
from fastapi.responses import Response
from pymongo.errors import DuplicateKeyError

_IDX: List[bool] = []
_LOCKS: Dict[str, asyncio.Lock] = {}

CREATOR_COURT = {"requested", "accepted", "changes_requested", "approved"}
LABEL = {"requested": "Requested", "accepted": "Accepted", "draft_submitted": "Draft submitted", "changes_requested": "Changes requested",
         "approved": "Approved — post now", "posted": "Posted — link sent", "verified": "Verified", "paid": "Paid",
         "held": "Held — post removed early", "cancelled": "Cancelled by artist"}
PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _dt(s) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def register(r, db, require_role, rules, cw, withdraw_gate, now_iso):
    creator = require_role("creator")

    async def _rows(uid_: str) -> List[Dict]:
        s = await rules()
        inf = await db.influencers.find_one({"creator_user_id": uid_}, {"_id": 0, "id": 1})
        if not inf:
            return []
        w = await cw.wallet(uid_)
        rate = await cw.rate_for(w["currency"], await cw.settings())
        camps = await db.campaigns.find({"line_items.ref_id": inf["id"]}, {"_id": 0, "id": 1, "artist_id": 1, "brief.song_name": 1, "created_at": 1, "line_items": 1}).to_list(5000)
        artists = {u["id"]: u.get("company_name") or u.get("name") or "" for u in await db.users.find({"id": {"$in": list({c.get("artist_id") for c in camps})}}, {"_id": 0, "id": 1, "name": 1, "company_name": 1}).to_list(5000)}
        asg = {(a["campaign_id"], a.get("channel_id")): a for a in await db.campaign_assignments.find({"creator_user_id": uid_}, {"_id": 0}).to_list(5000)}
        drafts: Dict = {}
        for d in await db.campaign_drafts.find({"creator_user_id": uid_}, {"_id": 0, "versions": 0, "feedback_thread": 0}).sort("created_at", 1).to_list(5000):
            drafts[(d["campaign_id"], d.get("channel_id"))] = d
        now = datetime.now(timezone.utc)
        out = []
        for c in camps:
            for li in [x for x in c.get("line_items", []) if x.get("ref_id") == inf["id"]]:
                key = (c["id"], li.get("channel_id"))
                a, d = asg.get(key), drafts.get(key) or drafts.get((c["id"], None))
                live = (d or {}).get("live") or {}
                due, due_kind = None, None
                if a and a.get("status") == "cancelled":
                    st = "cancelled"
                elif not a and not d:
                    st = "requested"
                elif not d:
                    acc = _dt((a or {}).get("accepted_at"))
                    st, due, due_kind = "accepted", (acc + timedelta(hours=s["draft_deadline_hours"])) if acc else None, "draft"
                elif d.get("final_hold") or d.get("final_status") == "withheld":
                    st = "held"
                elif live.get("status") == "verified":
                    st = "paid" if d.get("final_status") == "paid" else "verified"
                elif live.get("status") == "pending":
                    st = "posted"
                elif d.get("status") == "approved":
                    st, due, due_kind = "approved", (_dt(d.get("approved_at")) + timedelta(hours=s["live_url_hours"])) if d.get("approved_at") else None, "live"
                elif d.get("status") == "edit_requested":
                    st, due, due_kind = "changes_requested", _dt(d.get("redraft_due_at")), "redraft"
                else:
                    st = "draft_submitted"
                fee = (d or {}).get("agreed_fee_inr") or li.get("cost_inr")
                out.append({"key": f"{c['id']}:{li.get('channel_id') or ''}", "campaign_id": c["id"], "draft_id": (d or {}).get("id"), "created_at": c.get("created_at") or "",
                            "assigned_at": (a or {}).get("accepted_at") or c.get("created_at"), "song": (c.get("brief") or {}).get("song_name", ""),
                            "artist": artists.get(c.get("artist_id"), ""), "type": li.get("format") or li.get("deliverable") or (d or {}).get("content_type") or "Reel",
                            "status": st, "status_label": LABEL[st], "amount": round(float(fee) * rate, 2) if fee else None, "currency": w["currency"],
                            "link": live.get("url") if live.get("status") in ("pending", "verified") else None,
                            "due_at": due.isoformat() if due else None, "due_kind": due_kind, "approved_at": (d or {}).get("approved_at"),
                            "overdue": bool(due and due < now), "_a": a, "_d": d})
        # permanent serials: oldest first, never renumbered (unique per creator+promo; counter is atomic)
        if not _IDX:
            for spec in ([("creator_id", 1), ("key", 1)], [("creator_id", 1), ("n", 1)]):
                try:
                    await db.creator_promo_serials.create_index(spec, unique=True)
                except Exception:
                    pass
            _IDX.append(True)
        lock = _LOCKS.setdefault(uid_, asyncio.Lock())
        async with lock:
            have = {x["key"]: x["n"] for x in await db.creator_promo_serials.find({"creator_id": uid_}, {"_id": 0}).to_list(10000)}
            for x in sorted(out, key=lambda x: (x["created_at"], x["key"])):
                for _ in range(20):
                    if x["key"] in have:
                        break
                    n = max(have.values(), default=0) + 1
                    try:
                        await db.creator_promo_serials.insert_one({"creator_id": uid_, "key": x["key"], "n": n})
                        have[x["key"]] = n
                    except DuplicateKeyError:
                        have = {y["key"]: y["n"] for y in await db.creator_promo_serials.find({"creator_id": uid_}, {"_id": 0}).to_list(10000)}
                x["n"] = have.get(x["key"])
        return sorted(out, key=lambda x: x["n"], reverse=True)

    def _public(x: Dict) -> Dict:
        return {k: v for k, v in x.items() if not k.startswith("_")}

    def _on_time(x: Dict, s: Dict) -> bool:
        a, d = x["_a"] or {}, x["_d"] or {}
        live = d.get("live") or {}
        acc, sub, appr = _dt(a.get("accepted_at")), _dt(d.get("submitted_at")), _dt(d.get("approved_at"))
        posted, lsub = _dt(live.get("posted_at")), _dt(live.get("submitted_at"))
        return bool(acc and sub and appr and posted and lsub and sub <= acc + timedelta(hours=s["draft_deadline_hours"]) and posted >= appr
                    and lsub <= posted + timedelta(hours=s["live_url_hours"]))

    @r.get("/creator/dashboard")
    async def dashboard(period: str = "month", user: Dict = Depends(creator)):
        if period not in PERIOD_DAYS:
            raise HTTPException(400, "Unknown period")
        s, rows = await rules(), await _rows(user["id"])
        now = datetime.now(timezone.utc)
        span = timedelta(days=PERIOD_DAYS[period])

        def stats(lo, hi):
            def inn(v):
                t = _dt(v)
                return bool(t and lo <= t < hi)
            done = [x for x in rows if x["status"] in ("verified", "paid") and inn(((x["_d"] or {}).get("live") or {}).get("verified_at"))]
            cancelled = [x for x in rows if x["status"] == "cancelled" and inn((x["_a"] or {}).get("cancelled_at") or x["created_at"])]
            held = [x for x in rows if x["status"] == "held" and inn((x["_d"] or {}).get("updated_at") or x["created_at"])]
            return {"completed": len(done), "requests": sum(1 for x in rows if inn(x["created_at"])), "on_time": sum(1 for x in done if _on_time(x, s)),
                    "not_completed": {"declined": None, "expired": None, "cancelled": len(cancelled), "removed": len(held)}}
        cur, prev = stats(now - span, now + timedelta(minutes=1)), stats(now - 2 * span, now - span)
        # money: Total earned = Withdrawn + Available + On hold
        w = await cw.wallet(user["id"])
        rate = await cw.rate_for(w["currency"], await cw.settings())
        avail = round(float(w.get("earnings_local", 0)) + float(w.get("bonus_local", 0)), 2)
        processing = round(float(w.get("earnings_processing_local", 0)) + float(w.get("bonus_processing_local", 0)), 2)
        paid_out = sum(float(p.get("amount_local") or 0) for p in await db.payout_requests.find({"creator_id": user["id"], "status": "paid"}, {"_id": 0, "amount_local": 1}).to_list(2000))
        adv_paid = sum(float(a.get("amount_inr") or 0) * rate for a in await db.creator_advances.find({"creator_id": user["id"], "paid_at": {"$exists": True}}, {"_id": 0, "amount_inr": 1}).to_list(500))
        hold_items = []
        for x in rows:
            d = x["_d"] or {}
            if d.get("final_status") == "scheduled" and d.get("final_inr"):
                held = bool(d.get("final_hold") or d.get("redo_pending"))
                hold_items.append({"n": x["n"], "song": x["song"], "amount": round(float(d["final_inr"]) * rate, 2), "releases_at": None if held else d.get("final_available_at"),
                                   "reason": "Held — post removed before 15 days" if held else f"Releases {s['advance_final_days']} days after posting"})
        on_hold = round(sum(h["amount"] for h in hold_items), 2)
        withdrawn = round(paid_out + processing + adv_paid, 2)
        months = []
        for i in range(5, -1, -1):
            y, m = now.year, now.month - i
            while m <= 0:
                m, y = m + 12, y - 1
            tag = f"{y:04d}-{m:02d}"
            months.append({"month": tag, "count": sum(1 for x in rows if x["status"] in ("verified", "paid") and str(((x["_d"] or {}).get("live") or {}).get("verified_at") or "").startswith(tag))})
        hist_months = {str(x["created_at"])[:7] for x in rows if x["created_at"]}
        return {"period": period, "stats": cur, "previous": prev,
                "on_time_rule": f"Draft submitted within {s['draft_deadline_hours'] // 24} days, posted after approval, and the live link submitted within {s['live_url_hours']} hours of posting.",
                "money": {"currency": w["currency"], "total": round(withdrawn + avail + on_hold, 2), "withdrawn": withdrawn, "processing": processing, "available": avail, "on_hold": on_hold, "hold_items": hold_items},
                "gate": await withdraw_gate(user["id"]),
                "chart": months if len(hist_months) >= 2 else None, "has_promos": bool(rows),
                "pending": [_public(x) for x in sorted([x for x in rows if x["status"] in CREATOR_COURT], key=lambda x: x["due_at"] or "9999")],
                "sponsor_interest": bool(await db.feature_interest.find_one({"feature": "sponsored", "user_id": user["id"]}, {"_id": 1}))}

    def _filter(rows, status, q):
        q = (q or "").strip().lower()
        return [x for x in rows if (not status or x["status"] == status or (status == "completed" and x["status"] in ("verified", "paid")))
                and (not q or q in f"{x['song']} {x['artist']}".lower())]

    @r.get("/creator/dashboard/promos")
    async def promos(page: int = 1, status: str = "", q: str = "", user: Dict = Depends(creator)):
        rows = _filter(await _rows(user["id"]), status, q)
        page = max(1, page)
        return {"total": len(rows), "page": page, "per_page": 20, "rows": [_public(x) for x in rows[(page - 1) * 20: page * 20]]}

    @r.get("/creator/dashboard/promos.csv")
    async def promos_csv(status: str = "", q: str = "", user: Dict = Depends(creator)):
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["#", "Date", "Song", "Artist", "Status", "Amount", "Currency", "Link"])
        for x in _filter(await _rows(user["id"]), status, q):
            wr.writerow([x["n"], str(x["assigned_at"] or "")[:10], x["song"], x["artist"], x["status_label"], x["amount"] if x["amount"] is None else round(x["amount"]), x["currency"], x["link"] or ""])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="my-promos.csv"'})

    @r.post("/creator/feature-interest/sponsored")
    async def sponsor_interest(user: Dict = Depends(creator)):
        await db.feature_interest.update_one({"feature": "sponsored", "user_id": user["id"]}, {"$setOnInsert": {"feature": "sponsored", "user_id": user["id"], "name": user.get("name"), "at": now_iso()}}, upsert=True)
        return {"ok": True}

    @r.get("/admin/feature-interest/sponsored")
    async def sponsor_count(user: Dict = Depends(require_role("admin"))):
        return {"count": await db.feature_interest.count_documents({"feature": "sponsored"})}
