import asyncio
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr

from notifications import notify
from phone_util import require_phone
from legal_routes import record_acceptance
import creator_onboarding as _onb
from people_routes import link_signup

LEGAL_FOR = {"artist": ["terms", "privacy"], "creator": ["terms", "creator-terms", "privacy"]}

PATHS = {"artist", "business", "creator"}
BUSINESS_KINDS = {"", "Record label", "Artist management", "Brand", "Film production", "Other"}
MUSIC_LANGS = {"Punjabi", "Hindi", "Punjabi + Hindi", "English", "Haryanvi", "Bhojpuri", "Tamil", "Telugu", "Other"}
DEFAULT_COUNTRIES = ["IN", "AE", "GB", "US", "CA", "AU", "NZ"]
FOLLOWERS = {"under 10K", "10K–50K", "50K–200K", "200K–1M", "1M+"}
CONTENT = {"Music", "Comedy", "Lip-sync", "Dance", "Fashion / Lifestyle", "Vlogger", "Other"}
RELEASES = {"", "1–5", "6–20", "21–50", "50+"}
TOKEN_TTL = timedelta(hours=24)


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    path: str
    name: str
    phone: str
    whatsapp: Optional[str] = ""
    country: str
    city: Optional[str] = ""
    terms_accepted: bool = False
    business_kind: Optional[str] = ""
    stage_name: Optional[str] = ""
    music_language: Optional[str] = ""
    spotify: Optional[str] = ""
    youtube: Optional[str] = ""
    instagram: Optional[str] = ""
    company_name: Optional[str] = ""
    job_role: Optional[str] = ""
    website: Optional[str] = ""
    releases_per_year: Optional[str] = ""
    tax_id: Optional[str] = ""
    follower_range: Optional[str] = ""
    content_types: List[str] = []
    content_languages: List[str] = []
    audience_region: Optional[str] = ""
    facebook: Optional[str] = ""
    snapchat: Optional[str] = ""
    rate_amount: Optional[str] = ""
    rate_currency: Optional[str] = ""
    referral_code: Optional[str] = ""
    profile_photo: Optional[str] = ""


class RegisterV2In(ProfileIn):
    email: EmailStr
    password: str
    hp: Optional[str] = ""


class TokenIn(BaseModel):
    token: str


class EmailIn(BaseModel):
    email: EmailStr


class CountriesIn(BaseModel):
    enabled: List[str]


def _s(v) -> str:
    return (v or "").strip()


def build_profile(d: ProfileIn, enabled: List[str]) -> Dict:
    if d.path not in PATHS:
        raise HTTPException(400, "Tell us what brings you here")
    if not d.terms_accepted:
        raise HTTPException(400, "Please accept the Terms and Privacy Policy")
    if not _s(d.name):
        raise HTTPException(400, "Full name is required")
    phone, phone_country = require_phone(d.phone)
    whatsapp = require_phone(d.whatsapp)[0] if _s(d.whatsapp) else ""
    if phone_country not in enabled or (whatsapp and require_phone(whatsapp)[1] not in enabled):
        raise HTTPException(400, "Enter a valid phone number for the country you selected.")
    country = _s(d.country).upper()
    if phone.startswith("+1"):
        if country not in ("US", "CA") or country not in enabled:
            raise HTTPException(400, "Choose United States or Canada")
    else:
        country = phone_country
    out = {"signup_path": d.path, "name": _s(d.name)[:120], "phone": phone, "phone_country": phone_country,
           "whatsapp": whatsapp, "country": country, "city": _s(d.city)[:120], "location": _s(d.city)[:120],
           "terms_accepted_at": datetime.now(timezone.utc).isoformat()}
    if d.path == "artist":
        if not _s(d.stage_name) or not _s(d.instagram):
            raise HTTPException(400, "Artist / stage name and Instagram handle are required")
        if d.music_language not in MUSIC_LANGS:
            raise HTTPException(400, "Choose the primary language of your music")
        out.update({"describes": "independent_artist", "stage_name": _s(d.stage_name)[:120], "artist_label_name": _s(d.stage_name)[:120],
                    "instagram": _s(d.instagram)[:120], "music_language": d.music_language,
                    "spotify": _s(d.spotify)[:300], "youtube": _s(d.youtube)[:300], "artist_roles": []})
    elif d.path == "business":
        if not _s(d.company_name):
            raise HTTPException(400, "Company or label name is required")
        if d.business_kind not in BUSINESS_KINDS or d.releases_per_year not in RELEASES:
            raise HTTPException(400, "Invalid option")
        out.update({"describes": "business", "business_kind": d.business_kind, "company_name": _s(d.company_name)[:160],
                    "artist_label_name": _s(d.company_name)[:160], "job_role": _s(d.job_role)[:120], "website": _s(d.website)[:300],
                    "instagram": _s(d.instagram)[:120], "releases_per_year": d.releases_per_year, "tax_id": _s(d.tax_id)[:40],
                    "artist_roles": ["label"] if d.business_kind in ("Record label", "Artist management") else []})
    else:
        if d.rate_amount is None or not _s(d.rate_amount):
            raise HTTPException(400, "Tell us what you charge per reel")
        try:
            rate = float(_s(d.rate_amount).replace(",", ""))
        except ValueError:
            rate = 0
        if rate <= 0:
            raise HTTPException(400, "Enter what you charge per reel as a number")
        handle = _onb.ig_handle(d.instagram)
        if d.follower_range not in FOLLOWERS:
            raise HTTPException(400, "Choose your follower count")
        types = [c for c in d.content_types if c in CONTENT]
        if not types:
            raise HTTPException(400, "Tell us what you make")
        if not _s(d.audience_region):
            raise HTTPException(400, "Tell us where most of your audience is")
        photo = _s(d.profile_photo)
        if not photo.startswith("/api/files/profile-photos/") or ".." in photo:
            raise HTTPException(400, "Profile photo is required")
        out.update({"profile_photo": photo, "photo_status": "ok"})
        out.update({"instagram": handle, "follower_range": d.follower_range, "content_types": types,
                    "category": ", ".join(types), "content_languages": [_s(x)[:40] for x in d.content_languages if _s(x)][:10],
                    "audience_region": _s(d.audience_region)[:160], "youtube": _s(d.youtube)[:300], "facebook": _s(d.facebook)[:300],
                    "snapchat": _s(d.snapchat)[:120], "rate_amount": str(int(rate)) if rate == int(rate) else str(rate),
                    "rate_currency": _onb.currency_for(country)})
    return out


def account_block_reason(user: Dict, action: str) -> Optional[str]:
    if user.get("email_verified") is False:
        return f"Verify your email to {action}."
    if user.get("profile_incomplete") or user.get("pending_completion"):
        return f"Complete your account to {action}."
    return None


def ensure_account_ready(user: Dict, action: str):
    reason = account_block_reason(user, action)
    if reason:
        raise HTTPException(403, reason)


class ClaimIn(BaseModel):
    email: str
    phone: str
    password: str
    terms_accepted: bool = False


def build_signup_router(db, uid, now_iso, create_token, clean, get_current_user, hash_password, require_role, refs, bonus):
    r = APIRouter(prefix="/api")

    async def _enabled() -> List[str]:
        d = await db.settings.find_one({"id": "serviceable_countries"}, {"_id": 0})
        return (d or {}).get("enabled") or DEFAULT_COUNTRIES

    @r.get("/settings/countries")
    async def countries():
        return {"enabled": await _enabled()}

    @r.put("/admin/settings/countries")
    async def set_countries(data: CountriesIn, user: Dict = Depends(require_role("admin"))):
        import phonenumbers
        codes = []
        for c in data.enabled:
            c = c.strip().upper()
            if c in phonenumbers.SUPPORTED_REGIONS and c not in codes:
                codes.append(c)
        if not codes:
            raise HTTPException(400, "Keep at least one country switched on")
        await db.settings.update_one({"id": "serviceable_countries"}, {"$set": {"id": "serviceable_countries", "enabled": codes, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        return {"enabled": codes}

    def _cookie(response: Response, token: str):
        response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600 * 24 * 7, path="/")

    async def _wallets(user_id: str, role: str):
        if role == "artist" and not await db.artist_wallets.find_one({"user_id": user_id}):
            await db.artist_wallets.insert_one({"id": uid(), "user_id": user_id, "purchased_credits": 0, "bonus_credits": 0, "created_at": now_iso()})
        if role == "creator" and not await db.creator_wallets.find_one({"user_id": user_id}):
            await db.creator_wallets.insert_one({"id": uid(), "user_id": user_id, "available": 0, "pending": 0, "total_earned": 0, "created_at": now_iso()})

    async def _rate(user_id: str):
        now = datetime.now(timezone.utc)
        sent = [t for t in (await db.email_verifications.distinct("sent_at", {"user_id": user_id}))
                if t >= (now - timedelta(hours=1)).isoformat()]
        if any(t >= (now - timedelta(minutes=1)).isoformat() for t in sent):
            raise HTTPException(429, "Please wait a minute before requesting another link.")
        if len(sent) >= 5:
            raise HTTPException(429, "Too many verification emails this hour. Please try again later.")

    async def _send_verification(user: Dict, origin: str):
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        await db.email_verifications.insert_one({
            "id": uid(), "user_id": user["id"], "email": user["email"],
            "token_hash": hashlib.sha256(token.encode()).hexdigest(),
            "sent_at": now.isoformat(), "expires_at": (now + TOKEN_TTL).isoformat(), "used": False,
        })
        if not origin.startswith("https://"):
            return
        asyncio.create_task(notify({"email": user["email"], "name": user.get("name")}, "email_verification", {"link": f"{origin}/verify-email?token={token}"}))

    @r.post("/auth/v2/register")
    async def register_v2(data: RegisterV2In, request: Request, response: Response):
        if data.hp:
            raise HTTPException(400, "Invalid submission")
        if len(data.password or "") < 8:
            raise HTTPException(400, "Password must be at least 8 characters")
        email = data.email.lower()
        if await db.users.find_one({"email": email}):
            raise HTTPException(400, "Email already registered")
        prof = build_profile(data, await _enabled())
        role = "creator" if data.path == "creator" else "artist"
        referral = None if role == "creator" else await refs.validate(data.referral_code, email, prof["phone"])
        extra = {"bonus_check": await bonus.check_signup(email, prof["phone"], request)} if role == "creator" else {"referral_code": await refs._new_code()}
        doc = {"id": uid(), "email": email, "password_hash": hash_password(data.password), "role": role, "profile_photo": None,
               **prof, "verification_status": "pending" if role == "creator" else "verified",
               "auth_provider": "email", "email_verified": False, "phone_verified": False, "created_at": now_iso(),
               **({"creator_status": "self_signup", "details_updated_at": now_iso(), "details_updated_by": "Creator"} if role == "creator" else {}),
               **extra, **refs.signup_meta(email, request)}
        await db.users.insert_one(doc)
        await record_acceptance(db, uid, now_iso, doc["id"], LEGAL_FOR[role], "signup")
        if referral:
            await refs.attach(doc, *referral, request)
        await _wallets(doc["id"], role)
        if role == "creator":
            await _onb.start_signup_review(db, uid, now_iso, doc)
            await link_signup(db, uid, now_iso, doc)
        await _send_verification(doc, request.headers.get("origin") or "")
        token = create_token(doc["id"], role)
        _cookie(response, token)
        return {"access_token": token, "user": clean(doc)}

    async def _claimable(token: str) -> Dict:
        u = await db.users.find_one({"claim_token": token, "role": "creator"}, {"_id": 0})
        if not u or (u.get("claim_token_expires") or "") < now_iso():
            raise HTTPException(404, "This claim link has expired or was already used. Ask the Cross Media team for a new one.")
        if u.get("password_hash") or u.get("creator_status") not in ("added_by_team", "invite_sent"):
            raise HTTPException(400, "This profile has already been claimed. Log in instead.")
        return u

    @r.get("/claim/{token}")
    async def claim_view(token: str):
        u = await _claimable(token)
        keep = ("name", "email", "phone", "whatsapp", "city", "instagram", "follower_range", "content_types", "content_languages", "audience_region",
                "youtube", "facebook", "snapchat", "rate_amount", "rate_currency", "profile_photo")
        return {k: u.get(k) for k in keep}

    @r.post("/claim/{token}")
    async def claim(token: str, data: ClaimIn, request: Request, response: Response):
        u = await _claimable(token)
        email = data.email.strip().lower()
        if "@" not in email:
            raise HTTPException(400, "Enter a valid email")
        if await db.users.find_one({"email": email, "id": {"$ne": u["id"]}}, {"_id": 1}):
            raise HTTPException(400, "That email is already registered. Log in with it, or use another email.")
        if len(data.password or "") < 8:
            raise HTTPException(400, "Password must be at least 8 characters")
        if not data.terms_accepted:
            raise HTTPException(400, "Please accept the terms")
        phone, pc = require_phone(data.phone)
        if pc not in await _enabled():
            raise HTTPException(400, "Enter a valid phone number for the country you selected.")
        if await db.users.find_one({"$or": [{"phone": phone}, {"whatsapp": phone}], "id": {"$ne": u["id"]}}, {"_id": 1}):
            raise HTTPException(400, "That phone number is already on another account.")
        now = now_iso()
        upd = {"email": email, "phone": phone, "country": pc if not phone.startswith("+1") or u.get("country") not in ("US", "CA") else u["country"],
               "password_hash": hash_password(data.password), "auth_provider": "email", "email_verified": False, "phone_verified": False,
               "creator_status": "claimed", "claimed_at": now, "terms_accepted_at": now, "details_updated_at": now, "details_updated_by": "Creator",
               "bonus_check": await bonus.check_signup(email, phone, request, exclude_id=u["id"]), **refs.signup_meta(email, request)}
        res = await db.users.update_one({"id": u["id"], "claim_token": token, "password_hash": {"$exists": False}}, {"$set": upd, "$unset": {"claim_token": "", "claim_token_expires": ""}})
        if not res.modified_count:
            raise HTTPException(400, "This profile has already been claimed. Log in instead.")
        await _wallets(u["id"], "creator")
        await record_acceptance(db, uid, now_iso, u["id"], LEGAL_FOR["creator"], "claim")
        fresh = await db.users.find_one({"id": u["id"]}, {"_id": 0})
        await _send_verification(fresh, request.headers.get("origin") or "")
        tok = create_token(u["id"], "creator")
        _cookie(response, tok)
        return {"access_token": tok, "user": clean(fresh)}

    @r.post("/auth/v2/complete")
    async def complete_v2(data: ProfileIn, request: Request, response: Response, user: Dict = Depends(get_current_user)):
        if not (user.get("pending_completion") or user.get("profile_incomplete")):
            raise HTTPException(400, "Account is already complete")
        prof = build_profile(data, await _enabled())
        referral = None
        if data.path != "creator" and user.get("pending_completion") and not user.get("referred_by"):
            referral = await refs.validate(data.referral_code, user["email"], prof["phone"], exclude_id=user["id"])
        meta = {} if user.get("email_norm") else refs.signup_meta(user["email"], request)
        if data.path == "creator" and "bonus_check" not in user:
            meta["bonus_check"] = await bonus.check_signup(user["email"], prof["phone"], request, exclude_id=user["id"])
        role = "creator" if data.path == "creator" else "artist"
        if user.get("role") in ("artist", "creator") and not user.get("pending_completion"):
            role = user["role"] if (role == "creator") == (user["role"] == "creator") else role
        await db.users.update_one({"id": user["id"]}, {"$set": {
            **prof, **meta, "role": role, "pending_completion": False, "profile_incomplete": False, "phone_verified": False,
            **({"creator_status": "self_signup", "details_updated_at": now_iso(), "details_updated_by": "Creator"} if role == "creator" else {}),
            "email_verified": True, "verification_status": "pending" if role == "creator" else "verified", "completed_at": now_iso()}})
        await _wallets(user["id"], role)
        await record_acceptance(db, uid, now_iso, user["id"], LEGAL_FOR[role], "google_complete")
        await refs.ensure_code(user["id"])
        fresh = await db.users.find_one({"id": user["id"]}, {"_id": 0})
        if referral:
            await refs.attach(fresh, *referral, request)
        if role == "creator":
            await _onb.start_signup_review(db, uid, now_iso, fresh)
            await link_signup(db, uid, now_iso, fresh)
            await bonus.on_verified(user["id"])
        token = create_token(user["id"], role)
        _cookie(response, token)
        return {"access_token": token, "user": clean(fresh)}

    @r.post("/auth/v2/skip-complete")
    async def skip_complete(response: Response, user: Dict = Depends(get_current_user)):
        if not user.get("pending_completion"):
            return {"ok": True}
        role = user.get("pending_intent_role") if user.get("pending_intent_role") in ("artist", "creator") else "artist"
        await db.users.update_one({"id": user["id"]}, {"$set": {"role": role, "pending_completion": False, "profile_incomplete": True, "email_verified": True}})
        await _wallets(user["id"], role)
        fresh = await db.users.find_one({"id": user["id"]}, {"_id": 0})
        token = create_token(user["id"], role)
        _cookie(response, token)
        return {"access_token": token, "user": clean(fresh)}

    @r.post("/auth/verify-email")
    async def verify_email(data: TokenIn):
        rec = await db.email_verifications.find_one({"token_hash": hashlib.sha256(data.token.encode()).hexdigest()})
        if not rec:
            raise HTTPException(400, "This link is not valid.")
        u = await db.users.find_one({"id": rec["user_id"]}, {"_id": 0, "email": 1, "email_verified": 1})
        if u and u.get("email_verified"):
            return {"ok": True, "already": True}
        if rec["used"] or rec["email"] != (u or {}).get("email"):
            raise HTTPException(400, "This link is not valid.")
        if rec["expires_at"] < datetime.now(timezone.utc).isoformat():
            raise HTTPException(410, "This link has expired.")
        await db.email_verifications.update_one({"id": rec["id"]}, {"$set": {"used": True}})
        await db.users.update_one({"id": rec["user_id"]}, {"$set": {"email_verified": True, "email_verified_at": now_iso()}})
        await refs.on_verified(rec["user_id"])
        await bonus.on_verified(rec["user_id"])
        return {"ok": True}

    @r.post("/auth/resend-verification")
    async def resend(request: Request, user: Dict = Depends(get_current_user)):
        if user.get("email_verified") is not False:
            return {"ok": True, "already": True}
        await _rate(user["id"])
        await _send_verification(user, request.headers.get("origin") or "")
        return {"ok": True, "email": user["email"]}

    @r.post("/auth/resend-verification-by-token")
    async def resend_by_token(data: TokenIn, request: Request):
        rec = await db.email_verifications.find_one({"token_hash": hashlib.sha256(data.token.encode()).hexdigest()})
        u = rec and await db.users.find_one({"id": rec["user_id"]}, {"_id": 0})
        if not u or u.get("email_verified") is not False:
            return {"ok": True}
        await _rate(u["id"])
        await _send_verification(u, request.headers.get("origin") or "")
        return {"ok": True}

    @r.post("/auth/change-email")
    async def change_email(data: EmailIn, request: Request, user: Dict = Depends(get_current_user)):
        if user.get("email_verified") is not False:
            raise HTTPException(400, "Your email is already verified.")
        email = data.email.lower()
        if email != user["email"] and await db.users.find_one({"email": email}):
            raise HTTPException(400, "That email is already registered.")
        await _rate(user["id"])
        await db.users.update_one({"id": user["id"]}, {"$set": {"email": email}})
        await _send_verification({**user, "email": email}, request.headers.get("origin") or "")
        return {"ok": True, "email": email}

    @r.get("/proposals/mine")
    async def my_proposals(user: Dict = Depends(get_current_user)):
        return await db.proposals.find({"$or": [{"user_id": user["id"]}, {"email": user["email"]}]}, {"_id": 0}).sort("created_at", -1).to_list(100)

    @r.get("/admin/users/filtered")
    async def admin_users_filtered(country: Optional[str] = None, path: Optional[str] = None, describes: Optional[str] = None,
                                   role: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        q: Dict = {}
        if country:
            q["country"] = country.upper()
        if path:
            q["signup_path"] = path
        if describes:
            q["business_kind"] = describes
        if role:
            q["role"] = role
        return await db.users.find(q, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(1000)

    return r
