"""Music Marketing Calculator: budget allocation only. Never returns creator rates, the credit divisor or margins."""
import re
from datetime import datetime, timedelta, timezone
from html import escape
from statistics import median
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

import credit_rates as _cr
from admin_team_routes import require_admin_role
from notifications import notify
from referral_routes import client_ip

SID = "calculator_v2"
DEFAULT = {
    "split_default": {"instagram": 70, "youtube": 30},
    "split_addons": {"instagram": 60, "youtube": 20, "addons": 20},
    "reach_anchors": [[10000, 0.5, 1], [25000, 1.2, 2.5], [50000, 2.5, 5], [75000, 3.7, 7.5], [100000, 5, 10], [150000, 10, 15], [200000, 15, 20],
                      [300000, 22, 28], [400000, 27, 34], [500000, 31, 39], [750000, 38, 48], [1000000, 43, 55]],
    "addons": [
        {"key": "ugc_playlisting", "label": "UGC Playlisting", "selected_label": "UGC Playlisting", "min_inr": 0},
        {"key": "meta_ads", "label": "Meta Ads", "selected_label": "Meta Ads", "min_inr": 0},
        {"key": "media_pitching", "label": "Media Pitching", "selected_label": "Extended Media Pitching", "min_inr": 0},
        {"key": "show_booking_ads", "label": "Show Booking Ads", "selected_label": "Show Booking Ads", "min_inr": 0},
    ],
    "reel_price_override_inr": None,
    "youtube_cpv_inr": None,
    "min_budget": 10000,
    "max_budget": 1000000,
    "budget_steps": [[10000, 100000, 5000], [100000, 500000, 25000], [500000, 1000000, 50000]],
    "quick_amounts": [25000, 100000, 200000, 500000],
    "talk_from": 200000,
    "talk_line": "Campaigns at this size are planned around your release. Talk to us and we'll build the plan with you.",
    "goals": {"Song Launch": [], "Grow Followers": ["meta_ads"], "More Streams": ["ugc_playlisting"],
              "Get Show Bookings": ["show_booking_ads"], "Brand Awareness": ["media_pitching"]},
    "stages": [{"key": "unreleased", "label": "Unreleased", "days": [21, 28]}, {"key": "releasing_soon", "label": "Releasing soon", "days": [14, 21]},
               {"key": "already_released", "label": "Already released", "days": [14, 21]}],
    "languages": ["Punjabi", "Hindi", "Haryanvi", "English", "Other"],
    "free_included": ["Free Distribution", "Expert Talk", "Media Pitching", "Legal Resources"],
    "disclaimer": "Estimates based on past campaigns. Actual reach varies by song, artist and release timing.",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PlanIn(BaseModel):
    budget: float
    addons: List[str] = []
    goal: str = ""
    stage: str = ""
    language: str = ""


class EmailIn(PlanIn):
    email: str
    website: str = ""


def inr(n) -> str:
    s = str(int(round(n)))
    if len(s) <= 3:
        return "₹" + s
    head, tail, parts = s[:-3], s[-3:], []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return "₹" + ",".join(parts) + "," + tail


def build_calculator_router(db, require_role, uid, now_iso):
    r = APIRouter(prefix="/api")
    team = require_admin_role(require_role, "owner", "manager")

    async def cfg() -> Dict:
        doc = await db.settings.find_one({"id": SID}, {"_id": 0}) or {}
        if doc and not doc.get("range_v3"):
            keys = ("reach_anchors", "min_budget", "max_budget", "budget_steps", "quick_amounts", "talk_from", "talk_line")
            patch = {k: DEFAULT[k] for k in keys}
            await db.settings.update_one({"id": SID}, {"$set": {**patch, "range_v3": True}})
            doc.update(patch)
        return {**DEFAULT, **{k: v for k, v in doc.items() if k in DEFAULT}}

    async def reel_price(c: Dict):
        if c.get("reel_price_override_inr"):
            return float(c["reel_price_override_inr"])
        docs = await db.influencers.find({"status": "active", "cost_inr": {"$gt": 0}, "rate_unconfirmed": {"$ne": True}}, {"_id": 0, "cost_inr": 1}).to_list(5000)
        if not docs:
            return None
        rt = await _cr.rates()
        return _cr.cost_credits(median(d["cost_inr"] for d in docs), rt) * rt["purchase_price_inr"]

    def reach(c: Dict, b: float):
        a = sorted(c["reach_anchors"])
        if b <= a[0][0]:
            lo, hi = a[0][1], a[0][2]
        else:
            lo = hi = None
            for (x0, l0, h0), (x1, l1, h1) in zip(a, a[1:]):
                if x0 <= b <= x1:
                    t = (b - x0) / (x1 - x0)
                    lo, hi = l0 + t * (l1 - l0), h0 + t * (h1 - h0)
                    break
            if lo is None:
                lo, hi = a[-1][1], a[-1][2]
        return {"low_m": round(lo, 1), "high_m": round(hi, 1)}

    async def compute(c: Dict, p: PlanIn) -> Dict:
        b = round(float(p.budget))
        if b > c["max_budget"]:
            return {"budget": b, "talk_to_us": True}
        if b < c["min_budget"]:
            return {"budget": b, "below_min": True, "min_budget": c["min_budget"]}
        sel = [a for a in c["addons"] if a["key"] in p.addons]
        sp = c["split_addons"] if sel else c["split_default"]
        ig, yt = round(b * sp["instagram"] / 100), round(b * sp["youtube"] / 100)
        pool = b - ig - yt if sel else 0
        price, cpv = await reel_price(c), c.get("youtube_cpv_inr")
        lines = [{"key": "instagram", "label": "Instagram — Creator Reels", "pct": sp["instagram"], "amount": ig,
                  "detail": f"≈ {int(ig // price)} creator reels" if price else "—"},
                 {"key": "youtube", "label": "YouTube — Ads", "pct": sp["youtube"], "amount": yt,
                  "detail": f"≈ {int(yt / float(cpv)):,} estimated views" if cpv else "—"}]
        warning, addon_lines = None, []
        if sel:
            mins = sorted(float(a.get("min_inr") or 0) for a in sel)
            k = max([n for n in range(len(sel) + 1) if n == 0 or pool / n >= mins[n - 1]])
            if k < len(sel):
                warning = (f"Your budget covers {k} add-on{'' if k == 1 else 's'} at this level. Increase the budget or remove one."
                           if k else "Your budget doesn't cover the add-ons you picked at this level. Increase the budget or remove one.")
            else:
                share = pool / len(sel)
                addon_lines = [{"key": a["key"], "label": a.get("selected_label") or a["label"], "pct": round(sp["addons"] / len(sel), 2), "amount": round(share)} for a in sel]
        stage = next((s for s in c["stages"] if s["key"] == p.stage), None)
        return {"budget": b, "lines": lines, "addons_pool": pool, "addon_lines": addon_lines, "addons_warning": warning,
                "reach": reach(c, b), "days": stage["days"] if stage else None, "free_included": c["free_included"], "disclaimer": c["disclaimer"],
                "talk_line": c["talk_line"] if b > float(c["talk_from"]) else None}

    @r.get("/public/calc/config")
    async def public_config():
        c = await cfg()
        return {k: c[k] for k in ("min_budget", "max_budget", "budget_steps", "quick_amounts", "goals", "stages", "languages", "free_included", "disclaimer")} | {
            "addons": [{"key": a["key"], "label": a["label"], "selected_label": a.get("selected_label") or a["label"]} for a in c["addons"]]}

    @r.post("/public/calc/plan")
    async def public_plan(p: PlanIn):
        return await compute(await cfg(), p)

    def plan_html(pl: Dict) -> str:
        td = 'style="padding:8px 10px;border-top:1px solid #EDEDF0"'
        rows = "".join(f"<tr><td {td}>{escape(x['label'])}</td><td {td}>{inr(x['amount'])}</td><td {td}>{escape(x.get('detail') or '')}</td></tr>"
                       for x in pl["lines"] + pl["addon_lines"])
        warn = f'<p style="color:#b45309">{escape(pl["addons_warning"])}</p>' if pl.get("addons_warning") else ""
        rc = pl["reach"]
        talk = f'<p>{escape(pl["talk_line"])}</p>' if pl.get("talk_line") else ""
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:12px 0;font-size:13px">{rows}</table>{warn}'
                f'<p><b>{rc["low_m"]}M – {rc["high_m"]}M estimated reach</b></p><p style="color:#64748b;font-size:12px">{escape(pl["disclaimer"])}</p>'
                f'<p style="color:#64748b;font-size:12px">Included free: {escape(" · ".join(pl["free_included"]))}</p>{talk}')

    @r.post("/public/calc/email")
    async def email_plan(p: EmailIn, request: Request):
        if p.website:
            return {"ok": True}
        email = p.email.strip().lower()
        if not EMAIL_RE.match(email) or len(email) > 200:
            raise HTTPException(400, "Enter a valid email address")
        ip = client_ip(request)
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        if ip and await db.calculator_leads.count_documents({"ip": ip, "created_at": {"$gte": since}}) >= 5:
            raise HTTPException(429, "Too many requests. Please try again later.")
        c = await cfg()
        pl = await compute(c, p)
        names = [a.get("selected_label") or a["label"] for a in c["addons"] if a["key"] in p.addons]
        stage = next((s["label"] for s in c["stages"] if s["key"] == p.stage), p.stage)
        lead = {"id": uid(), "email": email, "budget": pl["budget"], "goal": p.goal[:60], "release_stage": stage[:60], "language": p.language[:40],
                "addons": names, "talk_to_us": bool(pl.get("talk_to_us") or pl.get("talk_line")), "ip": ip, "created_at": now_iso()}
        await db.calculator_leads.insert_one(dict(lead))
        body = (f"<p>For campaigns above {inr(c['max_budget'])} we build the plan around your release. Reply to this email and we'll talk it through.</p>"
                if pl.get("talk_to_us") else plan_html(pl) if pl.get("lines") else "")
        await notify({"email": email, "name": ""}, "calculator_plan", {"budget": inr(pl["budget"]), "_extra_html": body})
        await notify("admins", "admin_calculator_lead", {"email": email, "budget": inr(pl["budget"]), "goal": p.goal or "—", "addons": ", ".join(names) or "none"})
        return {"ok": True}

    @r.post("/artist/calc/handoff")
    async def handoff(p: PlanIn, user: Dict = Depends(require_role("artist"))):
        """Artist clicked 'Buy these credits': keep their plan on the account and in Calculator Leads."""
        if not 0 < p.budget <= 10_000_000:
            raise HTTPException(400, "Budget out of range")
        c = await cfg()
        names = [a.get("selected_label") or a["label"] for a in c["addons"] if a["key"] in p.addons]
        stage = next((s["label"] for s in c["stages"] if s["key"] == p.stage), p.stage)
        plan = {"budget": round(float(p.budget)), "goal": p.goal[:60], "release_stage": stage[:60], "language": p.language[:40], "addons": names, "at": now_iso()}
        await db.users.update_one({"id": user["id"]}, {"$set": {"last_calculator_plan": plan}})
        await db.calculator_leads.insert_one({"id": uid(), "email": user.get("email"), "user_id": user["id"], "name": user.get("name"), "source": "buy_credits",
                                              "talk_to_us": False, "created_at": plan["at"], **{k: v for k, v in plan.items() if k != "at"}})
        return {"ok": True}

    @r.get("/admin/calc/config")
    async def admin_get(user: Dict = Depends(team)):
        return await cfg()

    @r.put("/admin/calc/config")
    async def admin_put(data: Dict, user: Dict = Depends(team)):
        c = {**(await cfg()), **{k: v for k, v in data.items() if k in DEFAULT}}
        try:
            for k in ("split_default", "split_addons"):
                if round(sum(float(v) for v in c[k].values()), 2) != 100:
                    raise ValueError(f"{k.replace('_', ' ')} must add up to 100%")
            c["reach_anchors"] = sorted([float(x), float(lo), float(hi)] for x, lo, hi in c["reach_anchors"])
            if len(c["reach_anchors"]) < 2:
                raise ValueError("Add at least two reach points")
            if any(lo < 0 or hi < lo for _, lo, hi in c["reach_anchors"]):
                raise ValueError("Each reach point needs a low that is not above its high")
            c["min_budget"], c["max_budget"], c["talk_from"] = float(c["min_budget"]), float(c["max_budget"]), float(c["talk_from"])
            if not 0 < c["min_budget"] < c["max_budget"]:
                raise ValueError("Minimum budget must be below the maximum")
            c["budget_steps"] = sorted([float(a), float(b), float(s)] for a, b, s in c["budget_steps"])
            if not c["budget_steps"] or any(s <= 0 or b <= a for a, b, s in c["budget_steps"]):
                raise ValueError("Each step band needs a from below its to, and a step above zero")
            c["quick_amounts"] = [float(x) for x in c["quick_amounts"] if x not in (None, "")]
            if any(not c["min_budget"] <= x <= c["max_budget"] for x in c["quick_amounts"]):
                raise ValueError("Quick buttons must sit inside the budget range")
            for a in c["addons"]:
                a["min_inr"] = max(0.0, float(a.get("min_inr") or 0))
            for k in ("reel_price_override_inr", "youtube_cpv_inr"):
                c[k] = float(c[k]) if c.get(k) not in (None, "", 0) else None
        except (TypeError, ValueError, KeyError) as e:
            raise HTTPException(400, str(e) or "Check the numbers")
        await db.settings.update_one({"id": SID}, {"$set": {**c, "id": SID, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        return c

    @r.get("/admin/calc/leads")
    async def leads(user: Dict = Depends(team)):
        return await db.calculator_leads.find({}, {"_id": 0, "ip": 0}).sort("created_at", -1).to_list(1000)

    return r
