"""The two credit rates. Every credit figure on the site is derived from these.

WHY THERE IS NO VOLUME DISCOUNT (do not add one):
Our credits cost real cash — they become creator payouts. A discount directly reduces margin on a
purchase the artist would have made anyway, because an artist buys what the campaign needs, not more
because it is cheaper. Large spends are handled through "Talk to Us".

Rounding: UP on costs (rupee cost -> credits), DOWN on credits purchased (rupees paid -> credits).
The creator value per credit never leaves the server except to Owner/Finance admins.
"""
import math
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

DEFAULTS = {"purchase_price_inr": 92.59, "creator_value_inr": 65.0, "gateway_fee_pct": 2.36,
            "plans_inr": [10000, 30000, 50000, 100000], "ai_video_plan_inr": 120000, "ai_video_credits": 1296,
            "min_custom_inr": 10000}
EPS = 1e-9
_S: Dict = {}


def init(db):
    _S["db"] = db


async def rates() -> Dict:
    doc = await _S["db"].settings.find_one({"id": "credit_rates"}, {"_id": 0}) or {}
    gst = await _S["db"].settings.find_one({"id": "billing_settings"}, {"_id": 0, "gst_rate": 1}) or {}
    return {**DEFAULTS, **{k: v for k, v in doc.items() if k in DEFAULTS}, "gst_pct": float(gst.get("gst_rate", 18.0))}


def cost_credits(inr: Optional[float], r: Dict) -> Optional[int]:
    if inr is None or inr == "" or float(inr) <= 0:
        return None
    return int(math.ceil(float(inr) / r["creator_value_inr"] - EPS))


def purchase_credits(inr: float, r: Dict) -> int:
    return int(math.floor(float(inr) / r["purchase_price_inr"] + EPS))


def price_credits(inr: Optional[float], r: Dict) -> Optional[int]:
    """In-house service price (rupees, incl. GST) shown to artists as credits at the purchase rate, rounded up once."""
    if inr is None or inr == "" or float(inr) <= 0:
        return None
    # 0.01-credit tolerance absorbs the 2-decimal display rate (₹10,000 = exactly 108 credits, as on the plan cards).
    return int(math.ceil(float(inr) / r["purchase_price_inr"] - 0.01))


def creator_rupees(credits: float, r: Dict) -> float:
    return round(float(credits) * r["creator_value_inr"], 2)


def snapshot(r: Dict) -> Dict:
    return {"purchase_price_inr": r["purchase_price_inr"], "creator_value_inr": r["creator_value_inr"]}


def breakdown(credits: int, r: Dict, gateway_fee_inr: Optional[float] = None) -> Dict:
    pays = round(credits * r["purchase_price_inr"])
    gst = round(pays - pays / (1 + r["gst_pct"] / 100))
    fee = round(gateway_fee_inr if gateway_fee_inr is not None else pays * r["gateway_fee_pct"] / 100)
    payout = round(credits * r["creator_value_inr"])
    net = pays - gst - fee - payout
    return {"artist_pays": pays, "gst": gst, "gateway_fee": fee, "creator_payout": payout, "net_margin": net,
            "margin_pct": round(net / pays * 100, 1) if pays else 0}


async def plans() -> Dict:
    r = await rates()
    return {"plans": [{"id": f"plan_{int(p)}", "price_inr": p, "credits": purchase_credits(p, r)} for p in r["plans_inr"]],
            "ai_video": {"id": "plan_ai_video", "price_inr": r["ai_video_plan_inr"], "credits": purchase_credits(r["ai_video_plan_inr"], r)},
            "min_custom_inr": r["min_custom_inr"], "purchase_price_inr": r["purchase_price_inr"]}


async def resolve_purchase(plan_id: Optional[str], amount_inr: Optional[float], allow_test: bool = False) -> Dict:
    """Returns {name, price_inr, credits, rates} for a plan or a custom amount."""
    r = await rates()
    p = await plans()
    for x in p["plans"] + [p["ai_video"]]:
        if plan_id and x["id"] == plan_id:
            name = "AI Music Video plan" if x["id"] == "plan_ai_video" else f"Credit plan ₹{x['price_inr']:,}"
            return {"id": x["id"], "name": name, "price_inr": float(x["price_inr"]), "credits": x["credits"], "rates": snapshot(r)}
    if plan_id and plan_id != "custom":
        raise HTTPException(404, "Plan not found")
    if allow_test:
        amt = round(float(amount_inr or 10), 2)
        if amt < 1:
            raise HTTPException(400, "Enter at least ₹1")
        return {"id": "custom", "name": f"Test purchase ₹{amt:,.2f}", "price_inr": amt, "credits": max(1, purchase_credits(amt, r)), "rates": snapshot(r), "test": True}
    amt = round(float(amount_inr or 0), 2)
    if amt < r["min_custom_inr"]:
        raise HTTPException(400, f"The minimum custom amount is ₹{r['min_custom_inr']:,}")
    return {"id": "custom", "name": f"Custom credits ₹{amt:,.0f}", "price_inr": amt, "credits": purchase_credits(amt, r), "rates": snapshot(r)}


class RatesIn(BaseModel):
    purchase_price_inr: Optional[float] = None
    creator_value_inr: Optional[float] = None
    gateway_fee_pct: Optional[float] = None
    ai_video_credits: Optional[int] = None


class CalcIn(BaseModel):
    inr: Optional[float] = None
    credits: Optional[int] = None
    kind: Optional[str] = None


def build_rates_router(db, require_role, now_iso, uid):
    from admin_team_routes import require_admin_role
    r_ = APIRouter(prefix="/api")
    finance = require_admin_role(require_role, "owner", "finance")

    def _is_fin(user):
        return (user.get("admin_role") or "owner") in ("owner", "finance")

    @r_.get("/credit-plans")
    async def public_plans():
        return await plans()

    @r_.get("/admin/credit-rates")
    async def get_rates(user: Dict = Depends(finance)):
        r = await rates()
        hist = await db.credit_rate_history.find({}, {"_id": 0}).sort("at", -1).to_list(50)
        return {**r, "history": hist}

    @r_.put("/admin/credit-rates")
    async def put_rates(data: RatesIn, user: Dict = Depends(require_admin_role(require_role, "owner"))):
        cur = await rates()
        upd = {k: v for k, v in data.model_dump().items() if v is not None}
        for k, v in upd.items():
            if v <= 0 or (k == "gateway_fee_pct" and v >= 20):
                raise HTTPException(400, f"{k} is out of range")
        if not upd:
            raise HTTPException(400, "Nothing to change")
        await db.credit_rate_history.insert_one({"id": uid(), "before": {k: cur[k] for k in upd}, "after": upd, "by": user["id"],
                                                 "by_name": user.get("name") or user.get("email"), "at": now_iso()})
        await db.settings.update_one({"id": "credit_rates"}, {"$set": {"id": "credit_rates", **upd, "updated_at": now_iso()}}, upsert=True)
        return await rates()

    @r_.post("/admin/credit-calc")
    async def calc(data: CalcIn, user: Dict = Depends(require_role("admin"))):
        r = await rates()
        out: Dict = {}
        if data.inr is not None:
            out["credits"] = price_credits(data.inr, r) if data.kind == "bundle" else cost_credits(data.inr, r)
        if data.credits is not None:
            out["rupee_cost"] = round(data.credits * r["creator_value_inr"])
        c = out.get("credits") or data.credits
        if c and _is_fin(user):
            out["breakdown"] = breakdown(int(c), r)
        return out

    return r_
