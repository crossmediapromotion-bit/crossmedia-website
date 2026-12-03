import re
import catalogue as _cat
from datetime import datetime, timedelta, timezone
from itertools import combinations
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import creator_onboarding as _onb
import credit_rates as _cr
from phone_util import parse_phone

LOGIN_OFF = ("added_by_team", "invite_sent")
CARD_PRIVATE = ("contact_phone", "contact_email", "internal_notes", "creator_type", "rate_local", "rate_local_currency")
NO_PWD = {"_id": 0, "password_hash": 0, "claim_token": 0}
STATE_LABEL = {"live": "Live", "pending": "Pending approval", "not_taking_work": "Not taking work", "declined": "Declined", "paused": "Paused by us"}


def norm_ig(v) -> str:
    return _onb.ig_strip(v or "").lower()


def norm_phone(v) -> str:
    p = parse_phone(v) if v else None
    return p[0] if p else ""


def norm_email(v) -> str:
    return (v or "").strip().lower()


def has_login(u: Optional[Dict]) -> bool:
    return bool(u) and bool(u.get("password_hash") or u.get("auth_provider") in ("google", "both")) and u.get("creator_status") not in LOGIN_OFF


def account_kind(u: Dict) -> str:
    role = u.get("role")
    if role == "admin":
        return "admin"
    if u.get("pending_completion") and not u.get("admin_type_set"):
        return "unclassified"
    if role == "creator":
        return "creator"
    if role == "enterprise" or (role == "artist" and u.get("signup_path") == "business"):
        return "business"
    if role == "artist":
        return "artist"
    return "unclassified"


def _rx(q: str) -> Dict:
    return {"$regex": re.escape(q), "$options": "i"}


async def link_signup(db, uid, now_iso, user: Dict) -> Optional[str]:
    """New creator account whose Instagram matches an unlinked card: link to it, never create a second card."""
    h = norm_ig(user.get("instagram"))
    if not h:
        return None
    card = await db.influencers.find_one({"$and": [{"$or": [{"handle": {"$regex": f"^@?{re.escape(h)}$", "$options": "i"}}, {"instagram": {"$regex": f"^@?{re.escape(h)}$", "$options": "i"}}]},
                                                   {"$or": [{"creator_user_id": {"$exists": False}}, {"creator_user_id": None}, {"creator_user_id": ""}]}]}, {"_id": 0})
    if not card:
        return None
    now = now_iso()
    await db.influencers.update_one({"id": card["id"]}, {"$set": {"creator_user_id": user["id"], "linked_at": now, "linked_by": "Signup (Instagram match)"}})
    await db.users.update_one({"id": user["id"]}, {"$set": {"linked_card_id": card["id"]}})
    await db.rate_change_requests.update_one({"creator_id": user["id"], "kind": "signup"}, {"$set": {"is_update": True, "linked_card_id": card["id"], "current_inr": card.get("cost_inr")}})
    await db.people_log.insert_one({"id": uid(), "keys": [card["id"], user["id"]], "field": "link", "old": None, "new": f"Account {user.get('email') or user['id']} linked to existing card @{h}",
                                    "by": "Signup (Instagram match)", "at": now})
    return card["id"]


class CardIn(BaseModel):
    name: str
    instagram: str
    youtube: str = ""
    facebook: str = ""
    snapchat: str = ""
    phone: str = ""
    email: str = ""
    country: str = ""
    city: str = ""
    content_languages: List[str] = []
    content_types: List[str] = []
    followers: Optional[int] = None
    avg_views: Optional[int] = None
    posts: Optional[int] = None
    rate_amount: Optional[float] = None
    bio: str = ""
    availability: str = "available"
    photo_url: str = ""
    internal_notes: str = ""
    gender: str = ""


class LinkIn(BaseModel):
    card_id: str
    user_id: str


class PairIn(BaseModel):
    a: str
    b: str


class TypeIn(BaseModel):
    type: str


class AssignIn(BaseModel):
    admin_id: str = ""


class PaymentIn(BaseModel):
    paid_on: str
    amount: float
    currency: str = "INR"
    method: str = ""
    reference: str = ""
    note: str = ""
    reason: str = ""


def fy_start(today=None) -> str:
    from datetime import date
    t = today or date.today()
    return date(t.year if t.month >= 4 else t.year - 1, 4, 1).isoformat()


def build_people_router(db, require_role, uid, now_iso):
    from admin_team_routes import require_admin_role
    r = APIRouter(prefix="/api/admin/people")
    admin = require_role("admin")
    money_team = require_admin_role(require_role, "owner", "finance")

    async def fx():
        return (await _onb.fx_table(db))["inr_per_unit"]

    def _chips(c, u, pending_ids):
        ph_raw = (u or {}).get("phone") or (c or {}).get("contact_phone")
        fdate = ((c or {}).get("followers_updated_at") or (c or {}).get("imported_followers_updated_at") or (c or {}).get("created_at") or "") if c else ""
        return {
            "followers_checked_at": fdate or None,
            "followers_stale": bool(c) and fdate < (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(),
            "phone_fix": bool((u or {}).get("phone_needs_update")) or bool(ph_raw and not norm_phone(ph_raw)),
            "no_photo": not ((c or {}).get("photo_url") or (u or {}).get("profile_photo")),
            "rate_unconfirmed": bool((c or {}).get("rate_unconfirmed") or (c or {}).get("followers_unconfirmed")),
            "rate_to_review": bool((c or {}).get("rate_review")),
            "pending_changes": bool((c or {}).get("avg_views_pending")) or any((c or {}).get("pending_changes", {}).get(f) for f in _cat.REVIEWED_FIELDS) or any((ch or {}).get("followers_pending") for ch in ((u or {}).get("channels") or []))
                               or bool(u and u["id"] in pending_ids),
        }

    def _state(c, u):
        live_acct = has_login(u)
        if live_acct and (u.get("approval") == "declined" or u.get("verification_status") == "rejected"):
            return "declined"
        if not c:
            return "pending"
        cs = c.get("catalogue_status") or "pending"
        if cs != "live":
            return cs if cs in STATE_LABEL else "pending"
        if c.get("rate_unconfirmed") or not (c.get("cost_inr") or 0) > 0:
            return "pending"
        ua = ((u or {}).get("availability") or {}).get("status") if live_acct else None
        if c.get("status", "active") != "active" or c.get("availability") == "not_taking_work" or ua == "not_taking_work":
            return "not_taking_work"
        return "live"

    def _row(c, u, rates, pending_ids):
        c, u = c or None, u or None
        key = f"card:{c['id']}" if c else f"acct:{u['id']}"
        ig = (c or {}).get("handle") or (c or {}).get("instagram") or (u or {}).get("instagram") or ""
        phone = (u or {}).get("phone") or (c or {}).get("contact_phone") or ""
        email = (u or {}).get("email") or (c or {}).get("contact_email") or ""
        st = _state(c, u)
        keys = [k for k in (f"ig:{norm_ig(ig)}" if norm_ig(ig) else "", f"ph:{norm_phone(phone)}" if norm_phone(phone) else "",
                            f"ph:{norm_phone((u or {}).get('whatsapp'))}" if norm_phone((u or {}).get("whatsapp")) else "", f"em:{norm_email(email)}" if norm_email(email) else "") if k]
        return {"key": key, "card_id": (c or {}).get("id"), "account_id": (u or {}).get("id"), "has_login": has_login(u),
                "name": (c or {}).get("name") or (u or {}).get("name") or "", "instagram": _onb.ig_strip(ig), "phone": phone, "email": email,
                "photo": (c or {}).get("photo_url") or (u or {}).get("profile_photo"), "country": (u or {}).get("country") or (c or {}).get("country") or "",
                "city": (u or {}).get("city") or (c or {}).get("city") or (c or {}).get("location") or "",
                "followers": ((c or {}).get("followers") if (c or {}).get("followers") is not None else (c or {}).get("imported_followers")) if c else ((u or {}).get("follower_count") or (u or {}).get("follower_range")),
                "credits": _cr.cost_credits((c or {}).get("cost_inr"), rates) if (c or {}).get("cost_inr") else None,
                "state": st, "state_label": STATE_LABEL[st], "managed": not has_login(u), "update": bool(c and u and has_login(u) and st == "pending"),
                "created_at": (c or {}).get("created_at") or (u or {}).get("created_at") or "", **_chips(c, u, pending_ids), "_keys": list(dict.fromkeys(keys)),
                "rate_confirmed_at": (c or {}).get("rate_confirmed_at"), "rate_decline_count": int((c or {}).get("rate_decline_count") or 0),
                "rate_decline_last_at": (c or {}).get("rate_decline_last_at")}

    async def all_rows() -> List[Dict]:
        rates = await _cr.rates()
        cards = await db.influencers.find({"archived": None}, {"_id": 0}).to_list(20000)
        users = await db.users.find({"role": "creator", "archived": None}, {"_id": 0, "claim_token": 0}).to_list(20000)
        pending_ids = set(await db.rate_change_requests.distinct("creator_id", {"status": "under_review"}))
        ub = {u["id"]: u for u in users}
        linked, rows = set(), []
        for c in cards:
            u = ub.get(c.get("creator_user_id") or "")
            if u:
                linked.add(u["id"])
            rows.append(_row(c, u, rates, pending_ids))
        rows += [_row(None, u, rates, pending_ids) for u in users if u["id"] not in linked]
        dismissed = set(await db.creator_dup_dismissals.distinct("pair"))
        idx: Dict[str, List[Dict]] = {}
        for x in rows:
            for k in x["_keys"]:
                idx.setdefault(k, []).append(x)
        for x in rows:
            x["duplicates"] = []
        pairs: Dict[str, List[str]] = {}
        for k, xs in idx.items():
            for a, b in combinations(xs, 2):
                p = "|".join(sorted([a["key"], b["key"]]))
                if p not in dismissed:
                    pairs.setdefault(p, []).append({"ig": "Instagram", "ph": "phone", "em": "email"}[k[:2]])
        by = {x["key"]: x for x in rows}
        for p, on in pairs.items():
            a, b = (by[k] for k in p.split("|"))
            card, acct = (a, b) if a["card_id"] and not a["account_id"] else (b, a)
            can = bool(card["card_id"] and not card["account_id"] and acct["account_id"] and not acct["card_id"])
            for me, other in ((a, b), (b, a)):
                me["duplicates"].append({"key": other["key"], "name": other["name"], "on": sorted(set(on)), "can_link": can,
                                         "card_id": card["card_id"] if can else None, "account_id": acct["account_id"] if can else None})
        for x in rows:
            x.pop("_keys", None)
        return rows

    @r.get("/creators")
    async def creators(user: Dict = Depends(admin)):
        rows = sorted(await all_rows(), key=lambda x: x["created_at"] or "", reverse=True)
        counts = {s: sum(1 for x in rows if x["state"] == s) for s in STATE_LABEL}
        counts.update({k: sum(1 for x in rows if x[k]) for k in ("managed", "phone_fix", "no_photo", "rate_unconfirmed", "rate_to_review", "pending_changes", "followers_stale")})
        counts["duplicate"] = sum(1 for x in rows if x["duplicates"])
        counts["all"] = len(rows)
        since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        lost = await db.campaign_assignments.find({"status": "declined", "decline_reason": "rate_too_low", "declined_at": {"$gte": since}}, {"_id": 0, "refund_credits": 1}).to_list(10000)
        return {"rows": rows, "counts": counts, "rate_cost_30d": {"declines": len(lost), "credits": sum(int(x.get("refund_credits") or 0) for x in lost)}}

    async def _log(keys, field, old, new, by, reason=""):
        await db.people_log.insert_one({"id": uid(), "keys": keys, "field": field, "old": old, "new": new, "by": by, "reason": reason, "at": now_iso()})

    @r.post("/creators/link")
    async def link(data: LinkIn, user: Dict = Depends(admin)):
        card = await db.influencers.find_one({"id": data.card_id}, {"_id": 0})
        acct = await db.users.find_one({"id": data.user_id, "role": "creator"}, {"_id": 0, "id": 1, "name": 1, "email": 1})
        if not card or not acct:
            raise HTTPException(404, "Record not found")
        if card.get("creator_user_id"):
            raise HTTPException(400, "This card is already linked to an account")
        if await db.influencers.find_one({"creator_user_id": acct["id"]}, {"_id": 1}):
            raise HTTPException(400, "This account is already linked to another card")
        await db.influencers.update_one({"id": card["id"]}, {"$set": {"creator_user_id": acct["id"], "linked_at": now_iso(), "linked_by": user.get("name") or user["email"]}})
        await db.users.update_one({"id": acct["id"]}, {"$set": {"linked_card_id": card["id"]}})
        await _log([card["id"], acct["id"]], "link", None, f"Card @{card.get('handle')} linked to account {acct.get('email') or acct['id']}", user.get("name") or user["email"])
        return {"ok": True, "card_id": card["id"]}

    @r.post("/creators/not-duplicate")
    async def not_dup(data: PairIn, user: Dict = Depends(admin)):
        if not all(re.match(r"^(card|acct):.+", k) for k in (data.a, data.b)) or data.a == data.b:
            raise HTTPException(400, "Unknown records")
        p = "|".join(sorted([data.a, data.b]))
        await db.creator_dup_dismissals.update_one({"pair": p}, {"$set": {"pair": p, "by": user.get("name") or user["email"], "at": now_iso()}}, upsert=True)
        ids = [k.split(":", 1)[1] for k in (data.a, data.b)]
        await _log(ids, "not_duplicate", None, "Marked not the same person", user.get("name") or user["email"])
        return {"ok": True}

    @r.get("/quote")
    async def quote(amount: float = 0, country: str = "IN", user: Dict = Depends(admin)):
        cur = _onb.currency_for(country)
        inr = round(amount * (await fx()).get(cur, 1.0), 2)
        return {"currency": cur, "inr": inr, "credits": _cr.cost_credits(inr, await _cr.rates()) if inr > 0 else None}

    async def _validate(d: CardIn, exclude_keys: List[str]):
        name = d.name.strip()
        if not name:
            raise HTTPException(400, "Enter the creator's name")
        h = _onb.ig_handle(d.instagram)
        phone = ""
        if d.phone.strip():
            phone = norm_phone(d.phone)
            if not phone:
                raise HTTPException(400, "Enter a valid phone number for the country you selected.")
        email = norm_email(d.email)
        if email and ("@" not in email or "." not in email.split("@")[-1]):
            raise HTTPException(400, "Email looks wrong")
        if not d.content_types:
            raise HTTPException(400, "Pick at least one content type")
        if d.followers is None or d.followers < 0:
            raise HTTPException(400, "Enter the follower count")
        if not d.rate_amount or d.rate_amount <= 0:
            raise HTTPException(400, "Enter the rate per reel")
        if d.availability not in ("available", "busy", "not_taking_work"):
            raise HTTPException(400, "Pick availability")
        mine = {f"ig:{h.lower()}", *([f"ph:{phone}"] if phone else []), *([f"em:{email}"] if email else [])}
        for x in await all_rows():
            if x["key"] in exclude_keys:
                continue
            xk = {f"ig:{norm_ig(x['instagram'])}", f"ph:{norm_phone(x['phone'])}", f"em:{norm_email(x['email'])}"}
            hit = mine & xk
            if hit:
                what = {"ig": "Instagram handle", "ph": "phone number", "em": "email"}[sorted(hit)[0][:2]]
                raise HTTPException(409, f"Same {what} as {x['name']} — already on the Creators list. Open that record instead.")
        return name, h, phone, email

    async def _card_doc(d: CardIn, name, h, phone, email, user):
        cur = _onb.currency_for(d.country or "IN")
        inr = round(float(d.rate_amount) * (await fx()).get(cur, 1.0), 2)
        return {"name": name[:120], "handle": h, "instagram": h, "username": h, "platform": "Instagram", "profile_url": f"https://instagram.com/{h}",
                "youtube": d.youtube.strip()[:300], "facebook": d.facebook.strip()[:300], "snapchat": d.snapchat.strip().lstrip("@")[:120],
                "contact_phone": phone, "contact_email": email, "country": d.country.upper()[:2], "city": d.city.strip()[:80], "location": d.city.strip()[:80] or None,
                "content_languages": [x[:40] for x in d.content_languages][:10], "content_types": d.content_types[:10], "primary_category": d.content_types[0],
                "category": ", ".join(d.content_types), "followers": int(d.followers), "avg_views": d.avg_views, "posts": d.posts,
                "rate_local": float(d.rate_amount), "rate_local_currency": cur, "cost_inr": inr, "bio": d.bio.strip()[:1000], "availability": d.availability,
                "internal_notes": d.internal_notes.strip()[:1000], "gender": d.gender[:20],
                **({"photo_url": d.photo_url, "profile_image": d.photo_url} if d.photo_url else {})}

    def _who(user):
        return user.get("name") or user.get("email") or "Team"

    @r.post("/creators")
    async def create(d: CardIn, user: Dict = Depends(admin)):
        if not d.photo_url:
            raise HTTPException(400, "Add a profile photo")
        name, h, phone, email = await _validate(d, [])
        now = now_iso()
        doc = {"id": uid(), **(await _card_doc(d, name, h, phone, email, user)), "status": "active", "catalogue_status": "pending", "creator_type": "managed", "source": "admin_manual",
               "rate_unconfirmed": False, "followers_unconfirmed": False, "rate_confirmed_at": now, "rate_confirmed_by": user["id"], "rate_confirmed_by_name": _who(user),
               "followers_updated_at": now, "avg_views_updated_at": now if d.avg_views is not None else None, "posts_updated_at": now if d.posts is not None else None,
               "photo_source": "team", "photo_updated_at": now, "created_by": user["id"], "created_at": now, "updated_at": now}
        await db.influencers.insert_one(dict(doc))
        await _log([doc["id"]], "created", None, f"Added by team as Managed creator @{h}", _who(user))
        return {"id": doc["id"]}

    DATED = {"followers": "followers_updated_at", "avg_views": "avg_views_updated_at", "posts": "posts_updated_at", "cost_inr": "rate_confirmed_at", "photo_url": "photo_updated_at"}

    @r.put("/creators/card/{iid}")
    async def edit(iid: str, d: CardIn, user: Dict = Depends(admin)):
        cur = await db.influencers.find_one({"id": iid}, {"_id": 0})
        if not cur:
            raise HTTPException(404, "Creator not found")
        keys = [f"card:{iid}"] + ([f"acct:{cur['creator_user_id']}"] if cur.get("creator_user_id") else [])
        name, h, phone, email = await _validate(d, keys)
        new = await _card_doc(d, name, h, phone, email, user)
        now, sets = now_iso(), {}
        for k, v in new.items():
            if cur.get(k) != v and not (cur.get(k) in (None, "", []) and v in (None, "", [])):
                sets[k] = v
                if k in DATED:
                    sets[DATED[k]] = now
                if k not in ("profile_image", "username", "profile_url", "location", "category", "primary_category", "instagram", "cost_inr"):
                    await _log([iid] + ([cur["creator_user_id"]] if cur.get("creator_user_id") else []), k, cur.get(k), v, _who(user))
        if "cost_inr" in sets:
            sets.update({"rate_unconfirmed": False, "rate_confirmed_by": user["id"], "rate_confirmed_by_name": _who(user), "rate_review": None, "rate_decline_count": 0})
        if "followers" in sets:
            sets["followers_unconfirmed"] = False
        if "photo_url" in sets:
            sets["photo_source"] = "team"
        if sets:
            await db.influencers.update_one({"id": iid}, {"$set": {**sets, "updated_at": now}})
        return {"ok": True, "changed": [k for k in sets if not k.endswith("_at")]}

    @r.post("/creators/card/{iid}/availability")
    async def card_avail(iid: str, data: Dict, user: Dict = Depends(admin)):
        st, reason = data.get("status"), (data.get("reason") or "").strip()
        if st not in ("available", "busy", "not_taking_work") or not reason:
            raise HTTPException(400, "Pick a status and say why")
        cur = await db.influencers.find_one({"id": iid}, {"_id": 0, "availability": 1})
        if cur is None:
            raise HTTPException(404, "Creator not found")
        await db.influencers.update_one({"id": iid}, {"$set": {"availability": st, "availability_changed_at": now_iso()}})
        await _log([iid], "availability", cur.get("availability") or "available", st, _who(user), reason)
        return {"ok": True}

    @r.post("/creators/card/{iid}/assign")
    async def card_assign(iid: str, data: AssignIn, user: Dict = Depends(admin)):
        a = await db.users.find_one({"id": data.admin_id, "role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1}) if data.admin_id else None
        if not await db.influencers.find_one({"id": iid}, {"_id": 1}):
            raise HTTPException(404, "Creator not found")
        await db.influencers.update_one({"id": iid}, {"$set": {"assigned_to_id": (a or {}).get("id"), "assigned_to_name": (a or {}).get("name") or (a or {}).get("email")}})
        await _log([iid], "assigned_to", None, (a or {}).get("name") or "Nobody", _who(user))
        return {"ok": True}

    def _pay_clean(d: PaymentIn):
        from datetime import date
        try:
            day = date.fromisoformat(d.paid_on[:10])
        except ValueError:
            raise HTTPException(400, "Enter the payment date")
        if day > date.today():
            raise HTTPException(400, "The payment date can't be in the future")
        if not d.amount or d.amount <= 0:
            raise HTTPException(400, "Enter the amount paid")
        if not d.method.strip():
            raise HTTPException(400, "Enter how it was paid")
        return {"paid_on": day.isoformat(), "amount": round(float(d.amount), 2), "currency": (d.currency or "INR").upper()[:3], "method": d.method.strip()[:60],
                "reference": d.reference.strip()[:120], "note": d.note.strip()[:500]}

    async def _audit(action, user, pid, iid, extra):
        await db.admin_audit_log.insert_one({"id": uid(), "action": action, "by": user["id"], "by_name": _who(user), "admin_role": user.get("admin_role") or "owner",
                                             "target": pid, "creator_id": iid, **extra, "at": now_iso()})

    @r.get("/creators/card/{iid}/payments")
    async def payments(iid: str, user: Dict = Depends(money_team)):
        rows = await db.creator_payments.find({"card_id": iid}, {"_id": 0}).sort("paid_on", -1).to_list(1000)
        start = fy_start()
        fy: Dict[str, float] = {}
        for p in rows:
            if p["paid_on"] >= start:
                fy[p["currency"]] = round(fy.get(p["currency"], 0) + p["amount"], 2)
        return {"rows": rows, "fy_start": start, "fy_totals": fy}

    @r.post("/creators/card/{iid}/payments")
    async def add_payment(iid: str, d: PaymentIn, user: Dict = Depends(money_team)):
        if not await db.influencers.find_one({"id": iid}, {"_id": 1}):
            raise HTTPException(404, "Creator not found")
        doc = {"id": uid(), "card_id": iid, **_pay_clean(d), "recorded_by_id": user["id"], "recorded_by_name": _who(user), "recorded_at": now_iso(), "corrections": []}
        await db.creator_payments.insert_one(dict(doc))
        await _audit("creator_payment_recorded", user, doc["id"], iid, {"amount": doc["amount"], "currency": doc["currency"]})
        doc.pop("_id", None)
        return doc

    @r.put("/creators/payments/{pid}")
    async def fix_payment(pid: str, d: PaymentIn, user: Dict = Depends(money_team)):
        cur = await db.creator_payments.find_one({"id": pid}, {"_id": 0})
        if not cur:
            raise HTTPException(404, "Payment not found")
        if not d.reason.strip():
            raise HTTPException(400, "Say why you are correcting it")
        new = _pay_clean(d)
        before = {k: cur.get(k) for k in new}
        await db.creator_payments.update_one({"id": pid}, {"$set": new, "$push": {"corrections": {"at": now_iso(), "by": _who(user), "reason": d.reason.strip()[:300], "before": before}}})
        await _audit("creator_payment_corrected", user, pid, cur["card_id"], {"before": before, "after": new, "reason": d.reason.strip()[:300]})
        return {"ok": True}

    @r.get("/creators/record")
    async def record(card: str = "", acct: str = "", user: Dict = Depends(admin)):
        c = await db.influencers.find_one({"id": card}, {"_id": 0}) if card else None
        if not c and acct:
            c = await db.influencers.find_one({"creator_user_id": acct}, {"_id": 0})
        aid = (c or {}).get("creator_user_id") or acct
        u = await db.users.find_one({"id": aid, "role": "creator"}, {"_id": 0, "claim_token": 0}) if aid else None
        if not c and not u:
            raise HTTPException(404, "Creator not found")
        key = f"card:{c['id']}" if c else f"acct:{u['id']}"
        row = next((x for x in await all_rows() if x["key"] == key), {})
        login = has_login(u)
        if u:
            u.pop("password_hash", None)
        ids = [x for x in ((c or {}).get("id"), (u or {}).get("id")) if x]
        rates, table = await _cr.rates(), await fx()
        cur = (c or {}).get("rate_local_currency") or (u or {}).get("rate_currency") or _onb.currency_for((u or {}).get("country") or (c or {}).get("country"))
        inr = (c or {}).get("cost_inr")
        rate = {"currency": cur, "inr": inr, "local": round(inr / table.get(cur, 1.0), 2) if inr else ((u or {}).get("rate_amount") and float(u["rate_amount"])),
                "credits": _cr.cost_credits(inr, rates) if inr else None, "fx": table.get(cur, 1.0)}
        uid_ = (u or {}).get("id") or "__none__"
        cid_ = (c or {}).get("id") or "__none__"
        drafts = await db.campaign_drafts.find({"influencer_id": cid_}, {"_id": 0, "video": 0}).sort("created_at", -1).to_list(500)
        camps = await db.campaigns.find({"$or": [{"influencer_ids": cid_}, {"line_items.ref_id": cid_}]}, {"_id": 0, "id": 1, "artist_name": 1, "status": 1, "created_at": 1, "brief": 1, "draft_review": 1}).sort("created_at", -1).to_list(500)
        hist = await db.people_log.find({"keys": {"$in": ids}}, {"_id": 0}).to_list(1000)
        hist += [{**x, "source": "profile"} for x in await db.creator_profile_log.find({"creator_id": {"$in": ids}}, {"_id": 0}).to_list(1000)]
        hist += [{"at": x.get("at"), "field": x.get("action"), "by": x.get("by_name") or x.get("by"), "reason": x.get("reason", ""),
                  "new": f"{x.get('currency', '')} {x.get('amount', '')}".strip() if x.get("action") == "creator_payment_recorded" else
                         (f"{(x.get('after') or {}).get('currency', '')} {(x.get('after') or {}).get('amount', '')} on {(x.get('after') or {}).get('paid_on', '')}" if x.get("action") == "creator_payment_corrected" else x.get("status") or x.get("target"))}
                 for x in await db.admin_audit_log.find({"$or": [{"creator_id": {"$in": ids}}, {"target": {"$in": ids}}]}, {"_id": 0}).to_list(500)]
        return {
            "key": key, "row": row, "card": {k: v for k, v in (c or {}).items()} if c else None, "account": u, "has_login": login, "rate": rate,
            "approval_check": _cat.missing(c) if c else ["no catalogue card yet — confirm their rate in Rate requests"],
            "rate_requests": await db.rate_change_requests.find({"creator_id": uid_}, {"_id": 0}).sort("created_at", -1).to_list(100),
            "bonuses": await db.creator_bonuses.find({"$or": [{"user_id": uid_}, {"creator_id": uid_}]}, {"_id": 0}).sort("created_at", -1).to_list(100),
            "wallet": await db.creator_wallets.find_one({"user_id": uid_}, {"_id": 0}),
            "advances": await db.creator_advances.find({"$or": [{"creator_id": uid_}, {"user_id": uid_}]}, {"_id": 0}).sort("created_at", -1).to_list(100),
            "payouts": await db.payout_requests.find({"creator_id": uid_}, {"_id": 0, "payout": 0}).sort("created_at", -1).to_list(200),
            "campaigns": camps, "drafts": [{k: d.get(k) for k in ("id", "campaign_id", "campaign_name", "status", "created_at", "submitted_at", "live", "platform", "content_type", "uploaded_by_name")} for d in drafts],
            "assignments": await db.campaign_assignments.find({"$or": [{"influencer_id": cid_}, {"creator_user_id": uid_}]}, {"_id": 0}).to_list(500),
            "promos_completed": sum(1 for d in drafts if (d.get("live") or {}).get("status") == "verified"),
            "missed_deliveries": await db.creator_reliability.count_documents({"creator_id": {"$in": ids or ["__none__"]}, "kind": "missed_delivery"}),
            "pending": {"avg_views": (c or {}).get("avg_views_pending"), "avg_views_at": (c or {}).get("avg_views_pending_at"),
                        "followers": [{"channel_id": ch["id"], "platform": ch.get("platform"), "handle": ch.get("handle"), "current": ch.get("followers"), "requested": ch["followers_pending"]}
                                      for ch in ((u or {}).get("channels") or []) if ch.get("followers_pending")]},
            "history": sorted(hist, key=lambda x: x.get("at") or "", reverse=True),
        }

    @r.get("/accounts")
    async def accounts(kind: str = "artist", user: Dict = Depends(admin)):
        docs = await db.users.find({}, {"_id": 0, "password_hash": 0, "claim_token": 0}).sort("created_at", -1).to_list(20000)
        counts: Dict[str, int] = {}
        for d in docs:
            d["kind"] = account_kind(d)
            counts[d["kind"]] = counts.get(d["kind"], 0) + 1
        counts["total"] = len(docs)
        want = ("artist", "business", "unclassified") if kind == "all" else (kind,)
        return {"rows": [d for d in docs if d["kind"] in want], "counts": counts}

    @r.post("/accounts/{aid}/type")
    async def set_type(aid: str, data: TypeIn, user: Dict = Depends(admin)):
        u = await db.users.find_one({"id": aid}, {"_id": 0, "role": 1, "signup_path": 1})
        if not u or u.get("role") == "admin":
            raise HTTPException(404, "Account not found")
        sets = {"artist": {"role": "artist", "signup_path": "artist"}, "business": {"role": "artist", "signup_path": "business"},
                "creator": {"role": "creator", "signup_path": "creator", "approval": "pending"}}.get(data.type)
        if not sets:
            raise HTTPException(400, "Pick Artist, Business or Creator")
        await db.users.update_one({"id": aid}, {"$set": {**sets, "admin_type_set": True}})
        if data.type == "creator":
            fresh = await db.users.find_one({"id": aid}, {"_id": 0})
            await _onb.start_signup_review(db, uid, now_iso, fresh)
            await link_signup(db, uid, now_iso, fresh)
        await _log([aid], "account_type", u.get("signup_path") or u.get("role"), data.type, _who(user))
        return {"ok": True}

    @r.post("/accounts/{aid}/assign")
    async def assign(aid: str, data: AssignIn, user: Dict = Depends(admin)):
        a = await db.users.find_one({"id": data.admin_id, "role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1}) if data.admin_id else None
        await db.users.update_one({"id": aid}, {"$set": {"assigned_to_id": (a or {}).get("id"), "assigned_to_name": (a or {}).get("name") or (a or {}).get("email")}})
        await _log([aid], "assigned_to", None, (a or {}).get("name") or "Nobody", _who(user))
        return {"ok": True}

    @r.get("/team")
    async def team(user: Dict = Depends(admin)):
        return await db.users.find({"role": "admin"}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(200)

    @r.get("/accounts/{aid}")
    async def account(aid: str, user: Dict = Depends(admin)):
        u = await db.users.find_one({"id": aid}, NO_PWD)
        if not u:
            raise HTTPException(404, "Account not found")
        u["kind"] = account_kind(u)
        em = norm_email(u.get("email")) or "__none__"
        fs = await db.free_service_requests.find({"artist_id": aid}, {"_id": 0}).sort("created_at", -1).to_list(300)
        txs = await db.credit_transactions.find({"user_id": aid}, {"_id": 0}).to_list(500) + await db.wallet_transactions.find({"user_id": aid}, {"_id": 0}).to_list(500)
        return {
            "account": u, "wallet": await db.artist_wallets.find_one({"user_id": aid}, {"_id": 0}),
            "transactions": sorted(txs, key=lambda x: x.get("created_at") or "", reverse=True),
            "campaigns": await db.campaigns.find({"artist_id": aid}, {"_id": 0, "id": 1, "status": 1, "created_at": 1, "total_credits": 1, "brief": 1}).sort("created_at", -1).to_list(300),
            "distribution": [x for x in fs if x.get("request_type") == "distribution"], "expert_talks": [x for x in fs if x.get("request_type") == "expert_talk"],
            "legal": await db.legal_consultations.find({"artist_id": aid}, {"_id": 0, "document": 0}).sort("created_at", -1).to_list(100),
            "queries": await db.support_queries.find({"user_id": aid}, {"_id": 0, "attachments": 0}).sort("created_at", -1).to_list(200),
            "show_bookings": await db.show_bookings_campaigns.find({"artist_id": aid}, {"_id": 0}).sort("created_at", -1).to_list(100),
            "invoices": await db.invoices.find({"user_id": aid}, {"_id": 0}).sort("issued_at", -1).to_list(300),
            "billing": await db.billing_addresses.find({"user_id": aid}, {"_id": 0}).to_list(20),
            "business_enquiries": await db.business_enquiries.find({"$or": [{"user_id": aid}, {"email": em}]}, {"_id": 0}).sort("created_at", -1).to_list(200),
            "proposals": await db.proposals.find({"email": em}, {"_id": 0}).sort("created_at", -1).to_list(200),
            "enquiries": await db.enquiries.find({"email": em}, {"_id": 0}).sort("created_at", -1).to_list(200),
            "history": await db.people_log.find({"keys": aid}, {"_id": 0}).sort("at", -1).to_list(300),
        }

    @r.get("/talent/{tid}")
    async def talent(tid: str, user: Dict = Depends(admin)):
        t = await db.talent.find_one({"id": tid}, {"_id": 0})
        if not t:
            raise HTTPException(404, "Talent not found")
        return {"talent": t, "listings": await db.talent_listings.find({"user_id": t.get("user_id") or "__none__"}, {"_id": 0}).to_list(50),
                "enquiries": await db.talent_enquiries.find({"talent_id": tid}, {"_id": 0}).sort("created_at", -1).to_list(200)}

    def _path(kind, id_, card=None):
        if kind == "creator":
            return f"/admin/creators/record?{'card=' + card if card else 'acct=' + id_}"
        if kind == "talent":
            return f"/admin/talent/record/{id_}"
        if kind == "admin":
            return "/admin/team"
        return f"/admin/people/account/{id_}"

    @r.get("/resolve/{pid}")
    async def resolve(pid: str, user: Dict = Depends(admin)):
        u = await db.users.find_one({"id": pid}, {"_id": 0, "id": 1, "role": 1, "signup_path": 1, "pending_completion": 1, "admin_type_set": 1})
        if u:
            k = account_kind(u)
            if k == "creator":
                c = await db.influencers.find_one({"creator_user_id": pid}, {"_id": 0, "id": 1})
                return {"path": _path("creator", pid, (c or {}).get("id"))}
            return {"path": _path(k, pid)}
        if await db.influencers.find_one({"id": pid}, {"_id": 1}):
            return {"path": _path("creator", pid, pid)}
        if await db.talent.find_one({"id": pid}, {"_id": 1}):
            return {"path": _path("talent", pid)}
        raise HTTPException(404, "No record found")

    @r.get("/search")
    async def search(q: str = "", user: Dict = Depends(admin)):
        q = q.strip()
        if len(q) < 2:
            return []
        digits = re.sub(r"\D", "", q)
        h = _onb.ig_strip(q)
        ors = [{"name": _rx(q)}, {"email": _rx(q)}, {"instagram": _rx(h)}] + ([{"phone": {"$regex": digits}}, {"whatsapp": {"$regex": digits}}] if len(digits) >= 4 else [])
        out, seen = [], set()
        for u in await db.users.find({"role": {"$ne": "admin"}, "$or": ors}, {"_id": 0, "id": 1, "name": 1, "email": 1, "phone": 1, "instagram": 1, "role": 1, "signup_path": 1, "pending_completion": 1, "admin_type_set": 1}).to_list(15):
            k = account_kind(u)
            card = await db.influencers.find_one({"creator_user_id": u["id"]}, {"_id": 0, "id": 1}) if k == "creator" else None
            if card:
                seen.add(card["id"])
            out.append({"kind": k, "name": u.get("name"), "sub": " · ".join(x for x in (u.get("email"), u.get("phone"), u.get("instagram") and "@" + u["instagram"]) if x), "path": _path(k, u["id"], (card or {}).get("id"))})
        cors = [{"name": _rx(q)}, {"handle": _rx(h)}, {"contact_email": _rx(q)}] + ([{"contact_phone": {"$regex": digits}}] if len(digits) >= 4 else [])
        for c in await db.influencers.find({"$or": cors}, {"_id": 0, "id": 1, "name": 1, "handle": 1, "contact_phone": 1, "creator_user_id": 1}).to_list(15):
            if c["id"] in seen or c.get("creator_user_id") and any(o["path"].endswith(c["id"]) for o in out):
                continue
            out.append({"kind": "creator", "name": c.get("name"), "sub": " · ".join(x for x in ("@" + (c.get("handle") or ""), c.get("contact_phone")) if x and x != "@"), "path": _path("creator", c["id"], c["id"])})
        tors = [{"name": _rx(q)}, {"instagram": _rx(h)}, {"admin_email": _rx(q)}] + ([{"phone": {"$regex": digits}}, {"whatsapp": {"$regex": digits}}] if len(digits) >= 4 else [])
        for t in await db.talent.find({"$or": tors}, {"_id": 0, "id": 1, "name": 1, "category": 1}).to_list(10):
            out.append({"kind": "talent", "name": t.get("name"), "sub": t.get("category") or "", "path": _path("talent", t["id"])})
        return out[:25]

    return r
