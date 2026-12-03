from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import uuid
import logging
import httpx
import re as _re
import io as _io
import html as _html
import time as _time
import asyncio as _asyncio
from datetime import date, datetime, timezone, timedelta
from typing import List, Optional, Any, Dict
import bcrypt
import jwt
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, EmailStr, ConfigDict
from phone_util import require_phone, optional_phone
from signup_routes import ensure_account_ready
from notifications import notify
from billing_core import build_tax_pdf
from storage import init_storage, put_object, get_object, APP_NAME as STORAGE_APP
from email_util import stale_rows_html
from service_admin_routes import public_service_page

# ============ CONFIG ============
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]
# Demo creators, page bundles, service packages and old credit packs were starter data, removed on 2026-10-15.
# Prices are set by the team in admin; never re-seed them.
SEED_DEMO_CATALOG = False
import credit_rates as _cr  # noqa: E402
import channel_booking as _chb  # noqa: E402
import avg_views as _av  # noqa: E402
import dist_checks as _dchk  # noqa: E402
import pages_bundle_routes as _pb  # noqa: E402
import wallet_spend as _ws  # noqa: E402
import draft_review as _drv  # noqa: E402
import catalogue as _cat  # noqa: E402
import dist_ops as _dops  # noqa: E402
import dist_stores as _dstores  # noqa: E402
_cr.init(db)
PUBLIC_INF_PROJ = {"_id": 0, "vendor_cost": 0, "gateway_cost": 0, "margin_pct": 0, "gst_pct": 0, "customer_price": 0,
                   "original_credit_price": 0, "rate_unconfirmed": 0, "credit_price": 0, "imported_followers": 0, "avg_views": 0, "avg_views_pending": 0, "avg_views_pending_at": 0,
                   "imported_posts": 0, "followers_unconfirmed": 0, "rate_confirmed_at": 0, "rate_confirmed_by": 0,
                   "rate_confirmed_by_name": 0, "imported_gender": 0, "imported_location": 0, "imported_primary_category": 0,
                   "profile_unconfirmed": 0, "channels.rate_inr": 0, "contact_phone": 0, "contact_email": 0, "internal_notes": 0,
                   "creator_type": 0, "rate_local": 0, "rate_local_currency": 0, "source": 0, "linked_by": 0, "created_by": 0,
                   **{k: 0 for k in _cat.INTERNAL_FIELDS}}
_PRICE_PROJ = {k: v for k, v in PUBLIC_INF_PROJ.items() if k not in ("channels.rate_inr", "avg_views")}


async def _priced(docs: List[Dict], key: str = "credit_price", hide_cost: bool = False, channels: bool = False, bundle: bool = False) -> List[Dict]:
    """Adds the derived credit figure; prices are never stored in credits."""
    r = await _cr.rates()
    for d in docs:
        d[key] = (_cr.price_credits if bundle else _cr.cost_credits)(d.get("cost_inr"), r)
        if hide_cost:
            d["avg_views_band"] = _av.band(d.pop("avg_views", None))
        if channels:
            d["channel_prices"] = [{k: c[k] for k in ("id", "platform", "handle", "followers")} | {"credits": _cr.cost_credits(c["cost_inr"], r)} for c in _chb.bookable_channels(d)]
            d["channels"] = [{k: v for k, v in c.items() if k != "rate_inr"} for c in d.get("channels") or []]
        if hide_cost:
            d.pop("cost_inr", None)
    return docs


def _clean_price_input(data: Dict) -> Dict:
    data = {k: v for k, v in data.items() if k not in ("credit_price", "credits", "customer_price", "original_credit_price")}
    if "cost_inr" in data:
        v = data["cost_inr"]
        data["cost_inr"] = round(float(v), 2) if v not in (None, "") and float(v) > 0 else None
        data["rate_unconfirmed"] = False
        data["rate_confirmed_at"] = datetime.now(timezone.utc).isoformat()
    if data.get("followers"):
        data["followers_unconfirmed"] = False
        data["followers_updated_at"] = datetime.now(timezone.utc).isoformat()
    # Only our own uploads may be used as creator photos.
    for k in ("profile_image", "photo_url"):
        if k in data:
            v = str(data.get(k) or "")
            data[k] = v if v.startswith("/api/files/profile-photos/") else None
    if data.get("profile_image") and not data.get("photo_url"):
        data["photo_url"] = data["profile_image"]
    return data


async def _recheck_days() -> int:
    s = await db.settings.find_one({"id": "creator_staleness"}, {"_id": 0}) or {}
    return int(s.get("days") or 180)


def _staleness(d: Dict, cutoff: str) -> Dict:
    """Internal only. Unconfirmed imports are tracked by Rate Review, not here."""
    base = d.get("created_at") or ""
    fs = not d.get("followers_unconfirmed") and (d.get("followers_updated_at") or base) < cutoff
    rs = not d.get("rate_unconfirmed") and (d.get("rate_confirmed_at") or base) < cutoff
    return {"followers_stale": bool(fs), "rate_stale": bool(rs), "needs_recheck": bool(fs or rs)}


async def _recheck_cutoff() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=await _recheck_days())).isoformat()

JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALG = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24 * 7

# Signup protection
RECAPTCHA_SECRET_KEY = os.environ.get('RECAPTCHA_SECRET_KEY', '')
RECAPTCHA_MIN_SCORE = float(os.environ.get('RECAPTCHA_MIN_SCORE', '0.5'))
WHATSAPP_DEV_MODE = os.environ.get('WHATSAPP_DEV_MODE', 'true').lower() == 'true'
TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN', '')
TWILIO_WHATSAPP_FROM = os.environ.get('TWILIO_WHATSAPP_FROM', '')
OTP_EXPIRY_MIN = 5
OTP_RESEND_COOLDOWN = 30
OTP_TOKEN_EXPIRE_MIN = 30
SIGNUP_RATE_LIMIT_MAX = 5
SIGNUP_RATE_LIMIT_WINDOW_SEC = 600  # 10 minutes

app = FastAPI(title="Cross Media API")
import admin_access as _acc  # noqa: E402
api = APIRouter(prefix="/api")
security = HTTPBearer(auto_error=False)

# ============ HELPERS ============
def uid() -> str:
    return str(uuid.uuid4())

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False

def create_token(user_id: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def clean(doc: Optional[Dict]) -> Optional[Dict]:
    if not doc:
        return doc
    for k in ("_id", "password_hash", "totp_secret", "totp_pending_secret", "recovery_codes", "totp_last_step"):
        doc.pop(k, None)
    return doc

async def get_current_user(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Dict:
    token = None
    pre = request.scope.get("state", {}).get("cm_user")
    if pre:
        return pre
    if creds:
        token = creds.credentials
    if not token:
        token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.users.find_one({"id": payload["sub"]})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if user.get("sessions_cut_at") and int(payload.get("iat") or 0) < int(user["sessions_cut_at"]):
        raise HTTPException(status_code=401, detail="Your session has ended. Please sign in again.")
    if user.get("role") == "admin":
        await _acc.check_session(db, user, token, payload)
    return clean(user)


async def _optional_user(request: Request) -> Optional[Dict]:
    """Signed-in user if a valid token is present, else None (public forms never require login)."""
    auth = request.headers.get("authorization", "")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth[7:]) if auth.lower().startswith("bearer ") else None
    try:
        return await get_current_user(request, creds)
    except HTTPException:
        return None

def require_role(*roles):
    async def _dep(user: Dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        return user
    return _dep

# ============ MODELS ============
class OTPSendIn(BaseModel):
    whatsapp: str

class OTPVerifyIn(BaseModel):
    whatsapp: str
    code: str

class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    email: EmailStr
    password: str
    role: str  # artist, creator, enterprise
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    artist_label_name: Optional[str] = None
    instagram: Optional[str] = None
    company_name: Optional[str] = None
    location: Optional[str] = None
    category: Optional[str] = None
    recaptcha_token: Optional[str] = None
    whatsapp_otp_token: Optional[str] = None
    website: Optional[str] = None  # honeypot — real users leave empty
    # Artist-only talent-directory fields
    artist_roles: List[str] = []  # ["singer","lyricist","composer","label"]
    gender: Optional[str] = None  # for singer role: "Female" | "Male" | "Prefer not to say"
    list_in_talent_directory: bool = False
    consent_18plus: bool = False

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class BuyCreditsIn(BaseModel):
    package_id: str
    amount_inr: Optional[float] = None

class CheckoutIn(BaseModel):
    package_id: str
    amount_inr: Optional[float] = None
    origin_url: str
    accept_terms: bool = False
    address_id: str = ""

class DraftUploadIn(BaseModel):
    delivery_id: str
    file_url: str
    poster_url: Optional[str] = None
    note: Optional[str] = None

class DraftActionIn(BaseModel):
    action: str  # approve | request_changes
    note: Optional[str] = None

class DeliveryUpdateIn(BaseModel):
    status: Optional[str] = None
    live_link: Optional[str] = None
    date: Optional[str] = None

class HomepageContentIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    hero_title: Optional[str] = None
    hero_title_line1: Optional[str] = None
    hero_title_line2: Optional[str] = None
    hero_title_line3: Optional[str] = None
    hero_subtitle: Optional[str] = None
    hero_badge: Optional[str] = None
    stat_creators: Optional[str] = None
    stat_pages: Optional[str] = None
    baseline_campaigns_count: Optional[int] = None
    baseline_artists_count: Optional[int] = None
    baseline_reach_billions: Optional[int] = None
    reach_per_campaign_millions: Optional[int] = None
    featured_work_title: Optional[str] = None
    featured_portfolio_ids: Optional[List[str]] = None
    cta_headline: Optional[str] = None
    cta_subline: Optional[str] = None
    hero_cards: Optional[List[Dict[str, Any]]] = None
    visitor_metric_mode: Optional[str] = None
    visitor_live_threshold: Optional[int] = None

class RequestCallIn(BaseModel):
    service_id: str
    service_name: str
    name: str
    phone: str
    whatsapp: Optional[str] = None
    email: EmailStr
    message: Optional[str] = None

class ProposalIn(BaseModel):
    company_name: str
    contact_person: str
    phone: str
    whatsapp: Optional[str] = None
    email: EmailStr
    requirement: str
    num_artists: Optional[str] = None
    estimated_budget: Optional[str] = None
    timeline: Optional[str] = None
    services_required: Optional[str] = None
    additional_details: Optional[str] = None

class CampaignBrief(BaseModel):
    song_name: str
    instagram_song_link: Optional[str] = None
    is_released: bool = True
    release_date: Optional[str] = None  # ISO date string for unreleased songs
    unreleased_file_url: Optional[str] = None
    song_file_url: Optional[str] = None
    song_file_name: Optional[str] = None
    song_file_size: Optional[int] = None
    song_parts: List[Dict[str, Any]] = []  # [{label,start,end}] — start/end as mm:ss
    song_moments: List[Dict[str, Any]] = []
    content_requirement: str = "Let Influencer Decide"
    other_requirement: Optional[str] = None
    genre: str = "Other"
    artist_instagram: str
    tagged_accounts: List[str] = []

class CampaignSubmitIn(BaseModel):
    influencer_ids: List[str] = []
    channel_picks: Dict[str, List[str]] = {}
    page_package_ids: List[str] = []
    brief: CampaignBrief
    addons: Dict[str, bool] = {}  # {"draft": true, "rush": true}
    rush_terms_accepted: bool = False
    draft_review_credits: Optional[int] = None
    no_draft_ack: bool = False
    creator_notes: Dict[str, str] = {}

class QueryIn(BaseModel):
    type: str
    subject: str
    message: str
    campaign_id: Optional[str] = None

class WithdrawIn(BaseModel):
    amount: float
    method: str  # bank / upi
    details: Optional[str] = None

# ============ AUTH ROUTES ============
def _normalize_wa(w: str) -> str:
    return "".join(c for c in (w or "") if c.isdigit())

async def verify_recaptcha(token: str, ip: str) -> tuple[bool, float]:
    if not RECAPTCHA_SECRET_KEY:
        return True, 1.0
    if not token:
        return False, 0.0
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            r = await c.post("https://www.google.com/recaptcha/api/siteverify",
                             data={"secret": RECAPTCHA_SECRET_KEY, "response": token, "remoteip": ip})
            j = r.json()
            score = float(j.get("score", 0))
            return bool(j.get("success")) and score >= RECAPTCHA_MIN_SCORE, score
    except Exception:
        logging.exception("recaptcha verify failed")
        return False, 0.0

async def check_signup_rate_limit(ip: str):
    since = (datetime.now(timezone.utc) - timedelta(seconds=SIGNUP_RATE_LIMIT_WINDOW_SEC)).isoformat()
    count = await db.signup_attempts.count_documents({"ip": ip, "at": {"$gte": since}})
    if count >= SIGNUP_RATE_LIMIT_MAX:
        raise HTTPException(429, "Too many signup attempts. Please try again later.")
    await db.signup_attempts.insert_one({"ip": ip, "at": now_iso()})

async def send_whatsapp_otp_message(whatsapp: str, code: str) -> bool:
    # OTP flow removed — kept as no-op helper in case future flows want it back
    logging.warning(f"[DEV OTP] WhatsApp {whatsapp} => {code}")
    return True

@api.post("/auth/register")
async def register(data: RegisterIn, request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"
    # Honeypot
    if data.website:
        raise HTTPException(400, "Invalid submission")
    await check_signup_rate_limit(ip)
    # reCAPTCHA v3
    ok, score = await verify_recaptcha(data.recaptcha_token or "", ip)
    logging.info(f"[SIGNUP] recaptcha score={score} ok={ok} ip={ip}")
    if not ok:
        raise HTTPException(400, f"Bot check failed (score={score}). Please refresh and try again.")
    if data.role not in ("artist", "creator", "enterprise"):
        raise HTTPException(400, "Invalid role")
    email = data.email.lower()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(400, "Email already registered")
    if data.role == "artist" and (not data.phone or not data.whatsapp):
        raise HTTPException(400, "Phone and WhatsApp are required for Artists")
    su_phone, su_country = optional_phone(data.phone)
    su_wa, _ = optional_phone(data.whatsapp)
    user_id = uid()
    _valid_roles = {"singer", "lyricist", "composer", "label"}
    cleaned_artist_roles = [r for r in (data.artist_roles or []) if r in _valid_roles]
    talent_roles = [r for r in cleaned_artist_roles if r != "label"]
    wants_listing = bool(data.list_in_talent_directory) and len(talent_roles) > 0
    if wants_listing and not data.consent_18plus:
        raise HTTPException(400, "18+ confirmation is required to list in the Talent Directory")
    if "singer" in cleaned_artist_roles and not data.gender:
        raise HTTPException(400, "Gender is required when signing up as a singer")
    doc = {
        "id": user_id,
        "email": email,
        "password_hash": hash_password(data.password),
        "name": data.name,
        "role": data.role,
        "phone": su_phone,
        "phone_country": su_country,
        "whatsapp": su_wa,
        "artist_label_name": data.artist_label_name,
        "instagram": data.instagram,
        "company_name": data.company_name,
        "location": data.location,
        "category": data.category,
        "verification_status": "pending" if data.role == "creator" else "verified",
        "profile_photo": None,
        "auth_provider": "email",
        "created_at": now_iso(),
    }
    if data.role == "artist":
        doc["artist_roles"] = cleaned_artist_roles
        doc["artist_gender"] = data.gender if "singer" in cleaned_artist_roles else None
        doc["talent_listing_consent"] = wants_listing
        doc["talent_listing_consent_at"] = now_iso() if wants_listing else None
        doc["consent_18plus"] = bool(data.consent_18plus)
        doc["consent_18plus_at"] = now_iso() if data.consent_18plus else None
    await db.users.insert_one(doc)
    await referrals.ensure_code(doc["id"])

    # Auto-create talent profiles (Draft status) if the artist opted in
    if data.role == "artist" and wants_listing:
        await _autocreate_talent_profiles(doc)

    # Initialize wallets
    if data.role == "artist":
        await db.artist_wallets.insert_one({
            "id": uid(), "user_id": user_id,
            "purchased_credits": 0, "bonus_credits": 0,
            "created_at": now_iso(),
        })
    if data.role == "creator":
        await db.creator_wallets.insert_one({
            "id": uid(), "user_id": user_id,
            "available": 0, "pending": 0, "total_earned": 0,
            "created_at": now_iso(),
        })

    token = create_token(user_id, data.role)
    response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600*24*7, path="/")
    return {"access_token": token, "user": clean(doc)}

@api.post("/auth/login")
async def login(data: LoginIn, response: Response):
    email = data.email.lower()
    user = await db.users.find_one({"email": email})
    if not user:
        raise HTTPException(401, "Invalid email or password")
    if not user.get("password_hash") and user.get("auth_provider") == "google":
        raise HTTPException(400, "This account uses Google sign-in. Please continue with Google.")
    if not user.get("password_hash"):
        raise HTTPException(401, "Invalid email or password")
    if not verify_password(data.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    if user.get("totp_enabled"):
        return two_factor_challenge(user)
    if user.get("role") == "admin" and user.get("suspended_at"):
        raise HTTPException(403, "This account is suspended. Ask the Owner if you think this is a mistake.")
    token = create_token(user["id"], user["role"])
    response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600*24*7, path="/")
    return {"access_token": token, "user": clean(user)}


# ============ GOOGLE SIGN-IN (Emergent-managed Google Auth) ============
GOOGLE_SESSION_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"


class GoogleSessionIn(BaseModel):
    session_id: str
    intent_role: Optional[str] = None


class GoogleCompleteIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    role: str
    phone: str
    whatsapp: Optional[str] = None
    artist_label_name: Optional[str] = None
    instagram: Optional[str] = None
    company_name: Optional[str] = None
    location: Optional[str] = None
    category: Optional[str] = None
    artist_roles: List[str] = []
    gender: Optional[str] = None
    list_in_talent_directory: bool = False
    consent_18plus: bool = False


@api.post("/auth/google/session")
async def google_session(data: GoogleSessionIn, response: Response):
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(GOOGLE_SESSION_URL, headers={"X-Session-ID": data.session_id})
    except Exception:
        logging.exception("Google session exchange failed")
        raise HTTPException(502, "Could not reach Google sign-in service")
    if r.status_code != 200:
        raise HTTPException(401, "Google session invalid or expired")
    info = r.json()
    email = (info.get("email") or "").lower()
    if not email:
        raise HTTPException(400, "Google returned no email")
    google_sub = info.get("id")
    picture = info.get("picture")
    display_name = info.get("name") or email.split("@")[0]

    existing = await db.users.find_one({"email": email})
    if existing:
        updates = {"google_sub": google_sub, "google_linked_at": now_iso()}
        updates["auth_provider"] = "both" if existing.get("password_hash") else "google"
        if not existing.get("profile_photo") and picture:
            updates["profile_photo"] = picture
        if not existing.get("name"):
            updates["name"] = display_name
        await db.users.update_one({"id": existing["id"]}, {"$set": updates})
        user_doc = await db.users.find_one({"id": existing["id"]})
    else:
        intent_role = data.intent_role if data.intent_role in ("artist", "creator", "business") else None
        user_id = uid()
        user_doc = {
            "id": user_id,
            "email": email,
            "name": display_name,
            "role": "creator" if intent_role == "creator" else "artist",
            "phone": None,
            "whatsapp": None,
            "profile_photo": picture,
            "auth_provider": "google",
            "google_sub": google_sub,
            "pending_completion": True,
            "pending_intent_role": intent_role,
            "verification_status": "pending",
            "created_at": now_iso(),
        }
        await db.users.insert_one(user_doc)
        await referrals.ensure_code(user_id)

    if user_doc.get("totp_enabled"):
        raise HTTPException(403, "Two-factor is on for this account. Please log in with your email and password.")
    token = create_token(user_doc["id"], user_doc["role"])
    response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600*24*7, path="/")
    return {
        "access_token": token,
        "user": clean(user_doc),
        "needs_completion": bool(user_doc.get("pending_completion")),
    }


@api.post("/auth/google/complete")
async def google_complete(data: GoogleCompleteIn, response: Response, user: Dict = Depends(get_current_user)):
    if not user.get("pending_completion"):
        raise HTTPException(400, "Account is already complete")
    if data.role not in ("artist", "creator", "enterprise"):
        raise HTTPException(400, "Invalid account type")
    if not (data.phone and data.phone.strip()):
        raise HTTPException(400, "Phone number is required")
    gc_phone, gc_country = require_phone(data.phone)
    gc_wa = optional_phone(data.whatsapp)[0] or gc_phone
    updates = {
        "role": data.role,
        "phone": gc_phone,
        "phone_country": gc_country,
        "whatsapp": gc_wa,
        "artist_label_name": data.artist_label_name,
        "instagram": data.instagram,
        "company_name": data.company_name,
        "location": data.location,
        "category": data.category,
        "pending_completion": False,
        "verification_status": "pending" if data.role == "creator" else "verified",
        "completed_at": now_iso(),
    }
    if data.role == "artist":
        _valid_roles = {"singer", "lyricist", "composer", "label"}
        cleaned_roles = [r for r in (data.artist_roles or []) if r in _valid_roles]
        if not cleaned_roles:
            raise HTTPException(400, "Please select at least one artist role")
        talent_roles = [r for r in cleaned_roles if r != "label"]
        wants_listing = bool(data.list_in_talent_directory) and len(talent_roles) > 0
        if wants_listing and not data.consent_18plus:
            raise HTTPException(400, "18+ confirmation is required to list in the Talent Directory")
        if "singer" in cleaned_roles and not data.gender:
            raise HTTPException(400, "Gender is required when signing up as a singer")
        updates["artist_roles"] = cleaned_roles
        updates["artist_gender"] = data.gender if "singer" in cleaned_roles else None
        updates["talent_listing_consent"] = wants_listing
        updates["talent_listing_consent_at"] = now_iso() if wants_listing else None
        updates["consent_18plus"] = bool(data.consent_18plus)
        updates["consent_18plus_at"] = now_iso() if data.consent_18plus else None
    if data.role == "enterprise" and not (data.company_name and data.company_name.strip()):
        raise HTTPException(400, "Company name is required for Business accounts")

    await db.users.update_one({"id": user["id"]}, {"$set": updates})
    fresh = await db.users.find_one({"id": user["id"]})

    if data.role == "artist":
        if not await db.artist_wallets.find_one({"user_id": user["id"]}):
            await db.artist_wallets.insert_one({"id": uid(), "user_id": user["id"], "purchased_credits": 0, "bonus_credits": 0, "created_at": now_iso()})
        if fresh.get("talent_listing_consent"):
            try:
                await _autocreate_talent_profiles(fresh)
            except Exception:
                logging.exception("talent profile autocreate failed for %s", user["id"])
    if data.role == "creator":
        if not await db.creator_wallets.find_one({"user_id": user["id"]}):
            await db.creator_wallets.insert_one({"id": uid(), "user_id": user["id"], "available": 0, "pending": 0, "total_earned": 0, "created_at": now_iso()})

    token = create_token(fresh["id"], fresh["role"])
    response.set_cookie("access_token", token, httponly=True, samesite="none", secure=True, max_age=3600*24*7, path="/")
    return {"access_token": token, "user": clean(fresh)}

@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

@api.get("/auth/me")
async def me(user: Dict = Depends(get_current_user)):
    return user

# ============ ARTIST WALLET & CREDITS ============
@api.get("/wallet")
async def get_wallet(user: Dict = Depends(require_role("artist"))):
    w = await db.artist_wallets.find_one({"user_id": user["id"]})
    if not w:
        w = {"purchased_credits": 0, "bonus_credits": 0}
    return {
        "purchased_credits": w.get("purchased_credits", 0),
        "bonus_credits": w.get("bonus_credits", 0),
        "total_credits": w.get("purchased_credits", 0) + w.get("bonus_credits", 0),
        "referral_blocked_labels": _ws.labels((await _ws.settings(db))["blocked_services"]),
    }

async def _grant_purchase(user_id: str, p: Dict, session_id: Optional[str] = None):
    await db.artist_wallets.update_one({"user_id": user_id}, {"$inc": {"purchased_credits": p["credits"]}}, upsert=True)
    await db.credit_transactions.insert_one({
        "id": uid(), "user_id": user_id, "type": "purchase", "package_id": p["id"], "package_name": p["name"],
        "amount_inr": p["price_inr"], "purchased_credits_added": p["credits"], "bonus_credits_added": 0,
        "rates": p["rates"], "status": "paid", "session_id": session_id, "created_at": now_iso(),
    })

# Credit purchases: payments_rzp.py (Razorpay, INR only).

@api.get("/wallet/transactions")
async def wallet_transactions(user: Dict = Depends(require_role("artist"))):
    txns = await db.credit_transactions.find({"user_id": user["id"]}, {"_id": 0, "rates": 0}).sort("created_at", -1).to_list(200)
    return txns

# ============ SERVICES ============
@api.get("/services")
async def list_services():
    services = await db.services.find({}, {"_id": 0}).to_list(200)
    # Hide internal costing
    return [{k: v for k, v in s.items() if k not in ("vendor_cost", "gateway_cost", "margin_pct", "gst_pct")} for s in services]

# ============ INFLUENCERS ============
@api.get("/influencers")
async def list_influencers(
    gender: Optional[str] = None,
    followers: Optional[str] = None,
    location: Optional[str] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    page: int = 1,
    limit: int = 24,
):
    q: Dict = dict(_cat.LIVE_Q)
    if category and category != "all":
        q["content_types"] = category
    if gender and gender != "all":
        q["gender"] = gender
    if location and location != "all":
        q["location"] = location
    if search:
        q["$or"] = [{"name": {"$regex": search, "$options": "i"}}, {"username": {"$regex": search, "$options": "i"}}, {"handle": {"$regex": search, "$options": "i"}}]
    proj = _PRICE_PROJ
    if followers and followers != "all":
        bands = {"10k-50k": (10000, 50000), "50k-100k": (50000, 100000),
                 "100k-500k": (100000, 500000), "500k-1m": (500000, 1000000),
                 "1m+": (1000000, 10**12)}
        lo, hi = bands.get(followers, (0, 10**12))
        q["followers"] = {"$gte": lo, "$lt": hi}
    total = await db.influencers.count_documents(q)
    page = max(1, int(page or 1))
    limit = max(1, min(100, int(limit or 24)))
    docs = await _priced(await db.influencers.find(q, proj).skip((page - 1) * limit).limit(limit).to_list(limit), hide_cost=True, channels=True)
    return {"items": docs, "total": total, "page": page, "limit": limit, "has_more": page * limit < total}

@api.post("/influencers/availability")
async def influencers_availability(ids: List[str], user: Dict = Depends(require_role("artist"))):
    ids = ids[:500]
    ok = {d["id"] for d in await db.influencers.find({"id": {"$in": ids}, **_cat.LIVE_Q}, {"_id": 0, "id": 1}).to_list(500)}
    docs = [{"id": i, "name": "A creator"} for i in ids if i not in ok]
    return {"unavailable": docs}


@api.get("/influencers/{iid}")
async def get_influencer(iid: str):
    doc = await db.influencers.find_one({"id": iid, **_cat.LIVE_Q}, _PRICE_PROJ)
    if not doc:
        raise HTTPException(404, "Not found")
    return (await _priced([doc], hide_cost=True, channels=True))[0]

# ============ PAGES MARKETPLACE ============
@api.get("/pages-packages")
async def list_pages_packages(category: Optional[str] = None):
    q: Dict = {"status": "active"}
    if category and category != "all":
        q["category"] = category
    q["cost_inr"] = {"$gt": 0}
    q["published"] = {"$ne": False}
    q["num_pages"] = {"$gt": 0}
    proj = {"_id": 0, "id": 1, "title": 1, "description": 1, "category": 1, "cost_inr": 1, "sort_order": 1}
    return await _priced(await db.pages_packages.find(q, proj).sort("sort_order", 1).to_list(200), "credits", hide_cost=True, bundle=True)


@api.get("/admin/pages-packages")
async def admin_pages_packages(user: Dict = Depends(require_role("admin"))):
    docs = await _priced(await db.pages_packages.find({}, {"_id": 0}).sort("sort_order", 1).to_list(500), "credits", bundle=True)
    if (user.get("admin_role") or "owner") not in _pb.EDITORS:
        for d in docs:
            d.pop("cost_inr", None)
    return docs


_BUNDLE_LIVE = {"status": "active", "published": {"$ne": False}, "num_pages": {"$gt": 0}, "cost_inr": {"$gt": 0}}


def _bundle_units(pkgs: List[Dict], ids: List[str]) -> List[Dict]:
    by = {p["id"]: p for p in pkgs}
    return [by[i] for i in ids if i in by]
BUNDLE_FIELDS = ("title", "description", "scope", "cost_inr", "published", "sort_order", "category", "rate_unconfirmed")
_pb_router, _pb_editor = _pb.build(db, require_role, uid, now_iso)


@api.post("/admin/pages-packages")
async def admin_add_pages_package(data: Dict[str, Any], user: Dict = Depends(_pb_editor)):
    data = _clean_price_input(data)
    if not (data.get("title") or "").strip() or not data.get("cost_inr"):
        raise HTTPException(400, "Title and rupee cost are required")
    doc = {"id": uid(), **{k: data.get(k) for k in BUNDLE_FIELDS if k != "rate_unconfirmed"}, "num_pages": 0, "combined_followers": 0, "status": "active", "created_at": now_iso()}
    doc["published"] = bool(doc.get("published"))
    doc["sort_order"] = int(doc.get("sort_order") or 0)
    doc["scope"] = [s for s in (doc.get("scope") or []) if str(s).strip()]
    await db.pages_packages.insert_one(dict(doc))
    return doc


@api.put("/admin/pages-packages/{pid}")
async def admin_edit_pages_package(pid: str, data: Dict[str, Any], user: Dict = Depends(_pb_editor)):
    data = {k: v for k, v in _clean_price_input(data).items() if k in BUNDLE_FIELDS}
    if "cost_inr" in data and not data["cost_inr"]:
        raise HTTPException(400, "Rupee cost is required")
    await db.pages_packages.update_one({"id": pid}, {"$set": {**data, "updated_at": now_iso()}})
    return {"ok": True}


@api.delete("/admin/pages-packages/{pid}")
async def admin_del_pages_package(pid: str, user: Dict = Depends(_pb_editor)):
    await db.pages_packages.delete_one({"id": pid})
    return {"ok": True}

# ============ CAMPAIGNS ============
MAX_SONG_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB

@api.post("/campaigns/song-upload")
async def upload_campaign_song(
    file: UploadFile = File(...),
    user: Dict = Depends(require_role("artist")),
):
    """Upload an unreleased song file (WAV/MP3, ≤50MB). Stored on Emergent Object Storage,
    associated with the uploading artist. Retrieval is gated by /campaigns/{cid}/song."""
    fname = file.filename or "song"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext not in ("mp3", "wav"):
        raise HTTPException(400, "Only .mp3 and .wav files are supported")
    content_type = {"mp3": "audio/mpeg", "wav": "audio/wav"}[ext]
    # Read in chunks with a hard size cap
    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 512)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_SONG_UPLOAD_BYTES:
            raise HTTPException(400, f"File too large. Max size is {MAX_SONG_UPLOAD_BYTES // (1024*1024)}MB")
    if len(chunks) < 1024:
        raise HTTPException(400, "File appears empty or corrupt")
    key = f"campaign-songs/{user['id']}/{uid()}.{ext}"
    try:
        result = await _asyncio.to_thread(put_object, key, bytes(chunks), content_type)
    except Exception:
        logging.exception("Song upload to storage failed")
        raise HTTPException(500, "Upload failed. Please retry.")
    # Store metadata for later access control
    await db.campaign_songs.insert_one({
        "id": uid(), "artist_id": user["id"], "storage_key": key,
        "file_name": fname, "size": len(chunks), "content_type": content_type,
        "created_at": now_iso(),
    })
    return {
        "storage_key": key,
        "file_name": fname,
        "size": len(chunks),
    }


@api.get("/campaigns/song")
async def download_campaign_song(
    key: str = Query(..., description="Storage key returned by /campaigns/song-upload"),
    user: Dict = Depends(get_current_user),
):
    """Stream the raw song bytes. Admin or the uploading artist only."""
    if not key.startswith("campaign-songs/"):
        raise HTTPException(400, "Invalid key")
    meta = await db.campaign_songs.find_one({"storage_key": key}, {"_id": 0})
    if not meta:
        raise HTTPException(404, "Song not found")
    if user["role"] != "admin" and meta.get("artist_id") != user["id"]:
        raise HTTPException(403, "Not authorized to access this file")
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        logging.exception(f"song fetch failed for {key}")
        raise HTTPException(500, "File retrieval failed")
    fname = meta.get("file_name", "song")
    return FastAPIResponse(
        content=data,
        media_type=meta.get("content_type") or ct or "audio/mpeg",
        headers={"Content-Disposition": f'inline; filename="{fname}"'},
    )


# ============ CAMPAIGNS ============
async def _campaign_parts(infls, pkgs, rates, addon_credits: int) -> Dict:
    blocked = (await _ws.settings(db))["blocked_services"]
    inf = sum(_cr.cost_credits(x["cost_inr"], rates) for x in infls)
    pg = sum(_cr.price_credits(x["cost_inr"], rates) for x in pkgs)
    r_inf = "influencer_marketing" in blocked
    r_pg = "pages_network" in blocked
    restricted = (inf if r_inf else 0) + (pg if r_pg else 0) + (addon_credits if (infls and r_inf) else 0)
    total = inf + pg + addon_credits
    return {"influencers": inf, "pages": pg, "addons": addon_credits, "restricted": restricted, "flexible": total - restricted,
            "restricted_label": " and ".join(n for n, on in (("Influencer Marketing", inf and r_inf), ("Pages", pg and r_pg)) if on)}


def _inf_lines(infls: List[Dict], picks: Dict[str, List[str]]) -> List[Dict]:
    return [{**ch, "inf": i} for i in infls for ch in _chb.pick_lines(i, picks.get(i["id"]))]


class SplitPreviewIn(BaseModel):
    influencer_ids: List[str] = []
    channel_picks: Dict[str, List[str]] = {}
    page_package_ids: List[str] = []
    rush: bool = False
    draft: bool = False


@api.post("/wallet/split-preview")
async def wallet_split_preview(data: SplitPreviewIn, user: Dict = Depends(require_role("artist"))):
    rates = await _cr.rates()
    infls = await db.influencers.find({"id": {"$in": data.influencer_ids}, **_cat.LIVE_Q}, {"_id": 0, "id": 1, "name": 1, "cost_inr": 1, "channels": 1, "username": 1, "followers": 1}).to_list(500)
    pkgs = _bundle_units(await db.pages_packages.find({"id": {"$in": data.page_package_ids}, **_BUNDLE_LIVE}, {"_id": 0, "id": 1, "cost_inr": 1}).to_list(500), data.page_package_ids)
    infls = [x for x in _inf_lines(infls, data.channel_picks) if _cr.cost_credits(x.get("cost_inr"), rates)]
    pkgs = [x for x in pkgs if _cr.price_credits(x.get("cost_inr"), rates)]
    pricing = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    addon = (_cr.cost_credits(pricing.get("rush_addon_cost_inr"), rates) or 0) if data.rush else 0
    dq = await _drv.quote(db, len(set(data.influencer_ids))) if data.draft else None
    addon += dq["credits"] if dq else 0
    parts = await _campaign_parts(infls, pkgs, rates, addon)
    return {**parts, "draft_review": dq, **(await _ws.preview(db, user["id"], parts["restricted"], parts["flexible"])), "block_message": await _ws.block_message(db)}


class CampaignRefundIn(BaseModel):
    reason: str


@api.post("/admin/campaigns/{cid}/refund")
async def admin_refund_campaign(cid: str, data: CampaignRefundIn, user: Dict = Depends(require_role("admin"))):
    if (user.get("admin_role") or "owner") not in ("owner", "finance", "manager"):
        raise HTTPException(403, "Your admin role does not allow this")
    reason = data.reason.strip()
    if not reason:
        raise HTTPException(400, "Reason required")
    c = await db.campaigns.find_one({"id": cid}, {"_id": 0})
    if not c:
        raise HTTPException(404, "Campaign not found")
    res = await db.campaigns.update_one({"id": cid, "refunded": {"$ne": True}}, {"$set": {"refunded": True, "status": "refunded", "refund_reason": reason, "refunded_at": now_iso()}})
    if not res.modified_count:
        raise HTTPException(400, "Already refunded")
    split = c.get("paid_split") or {"referral": 0, "purchased": int(c.get("total_credits") or 0)}
    back = await _ws.refund(db, c["artist_id"], split, split["referral"] + split["purchased"])
    await db.campaigns.update_one({"id": cid}, {"$set": {"refund_split": back}})
    await db.credit_transactions.insert_one({"id": uid(), "user_id": c["artist_id"], "type": "campaign_refund", "campaign_id": cid,
                                             "purchased_credits_added": back["purchased"], "bonus_credits_added": back["referral"],
                                             "status": "completed", "note": reason, "created_at": now_iso()})
    return {"ok": True, "refunded": back}


@api.post("/campaigns")
async def create_campaign(data: CampaignSubmitIn, user: Dict = Depends(require_role("artist"))):
    ensure_account_ready(user, "run a campaign")
    sk = (data.brief.song_file_url or "").strip()
    if sk and not await db.campaign_songs.find_one({"storage_key": sk, "artist_id": user["id"]}, {"_id": 1}):
        raise HTTPException(400, "Upload the song again — we couldn't find that file on your account.")
    min_inf = await _min_influencers()
    n_inf = len(set(data.influencer_ids))
    if 0 < n_inf < min_inf:
        raise HTTPException(400, _chb.MIN_MSG.format(n=min_inf))
    infls = await db.influencers.find({"id": {"$in": data.influencer_ids}, **_cat.LIVE_Q}, {"_id": 0}).to_list(500)
    if len(infls) != len(set(data.influencer_ids)):
        raise HTTPException(400, "One of the creators in your cart is no longer available. Remove them to continue.")
    gone = [x.get("name") or "A creator" for x in infls if x.get("availability") == "not_taking_work"]
    if gone:
        raise HTTPException(400, f"{gone[0]} is no longer taking work. Remove them to continue.")
    if 0 < len(infls) < min_inf:
        raise HTTPException(400, _chb.MIN_MSG.format(n=min_inf))
    lines = _inf_lines(infls, data.channel_picks)
    _fx = (await _onb.fx_table(db))["inr_per_unit"]
    _cur = {u["id"]: (u.get("rate_currency") or "INR") for u in await db.users.find(
        {"id": {"$in": [i.get("creator_user_id") for i in infls if i.get("creator_user_id")]}}, {"_id": 0, "id": 1, "rate_currency": 1}).to_list(500)}
    _lfx = lambda inf: {"creator_currency": _cur.get(inf.get("creator_user_id"), "INR"), "fx_inr_per_unit": _fx.get(_cur.get(inf.get("creator_user_id"), "INR"), 1.0)}  # noqa: E731
    if any(not any(ln["inf"]["id"] == i["id"] for ln in lines) for i in infls):
        raise HTTPException(400, "One of the selected creators isn't available right now.")
    pkgs = await db.pages_packages.find({"id": {"$in": data.page_package_ids}, **_BUNDLE_LIVE}, {"_id": 0}).to_list(500)
    if len(pkgs) != len(set(data.page_package_ids)):
        raise HTTPException(400, "One of the page bundles in your cart is no longer available. Remove it and try again.")
    if any(data.page_package_ids.count(i) > 20 for i in set(data.page_package_ids)):
        raise HTTPException(400, "You can order up to 20 of one bundle.")
    sheets = {s["bundle_id"]: s["id"] for s in await db.pages_bundle_sheets.find({"bundle_id": {"$in": list(set(data.page_package_ids))}, "status": "active"}, {"_id": 0, "id": 1, "bundle_id": 1}).to_list(100)}
    pkgs = _bundle_units(pkgs, data.page_package_ids)
    rates = await _cr.rates()
    if any(_cr.cost_credits(x.get("cost_inr"), rates) is None for x in lines) or any(_cr.price_credits(x.get("cost_inr"), rates) is None for x in pkgs):
        raise HTTPException(400, "One of the selected creators or bundles isn't available right now.")
    base_credits = sum(_cr.cost_credits(x["cost_inr"], rates) for x in lines) + sum(_cr.price_credits(x["cost_inr"], rates) for x in pkgs)

    addon_credits = 0
    addons_list = []
    pricing = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    if data.addons.get("rush"):
        rush_credits = _cr.cost_credits(pricing.get("rush_addon_cost_inr"), rates)
        if rush_credits is None:
            raise HTTPException(400, "Rush delivery isn't available right now.")
        if not data.rush_terms_accepted:
            raise HTTPException(400, "Rush terms not accepted")
        addon_credits += rush_credits
        addons_list.append({"type": "rush", "credits": rush_credits})

    want_dr = bool(data.addons.get("draft")) and n_inf > 0
    n_found = len({i["id"] for i in infls})
    dr_purchase, ack = None, None
    if want_dr:
        dq = await _drv.quote(db, n_found)
        if not dq:
            raise HTTPException(400, "Draft review isn't available right now. Untick it to continue.")
        if data.draft_review_credits != dq["credits"]:
            raise HTTPException(409, f"Draft review for {n_found} creators is now {dq['credits']} credits. Check the new total and submit again.")
        addon_credits += dq["credits"]
        addons_list.append({"type": "draft_review", **dq})
        dr_purchase = {**dq, "stage": "checkout", "bought_at": now_iso(), "refunded_at": None}
    elif n_inf > 0:
        if not data.no_draft_ack:
            raise HTTPException(400, "Tick the box to confirm you understand creators will post without draft review.")
        ack = {"ticked": True, "at": now_iso(), "by": user["id"], "text": _drv.NO_DRAFT_TEXT}
    notes = {k: str(v).strip()[:1000] for k, v in (data.creator_notes or {}).items() if k in set(data.influencer_ids) and str(v or "").strip()}

    total_credits = base_credits + addon_credits

    parts = await _campaign_parts(lines, pkgs, rates, addon_credits)
    split = await _ws.charge(db, user["id"], parts["restricted"], parts["flexible"])

    campaign_id = uid()
    campaign = {
        "id": campaign_id, "artist_id": user["id"], "artist_name": user.get("name"),
        "influencer_ids": data.influencer_ids,
        "page_package_ids": data.page_package_ids,
        "bundle_sheets": sheets,
        "brief": data.brief.model_dump(),
        "addons": addons_list,
        "base_credits": base_credits,
        "addon_credits": addon_credits,
        "total_credits": total_credits,
        "paid_split": split,
        "rates": _cr.snapshot(rates),
        "line_items": [{"ref_id": ln["inf"]["id"], "channel_id": ln["id"], "platform": ln["platform"], "cost_inr": ln["cost_inr"],
                        "credits": _cr.cost_credits(ln["cost_inr"], rates), **_lfx(ln["inf"])} for ln in lines]
                      + [{"ref_id": x["id"], "cost_inr": x["cost_inr"], "credits": _cr.price_credits(x["cost_inr"], rates)} for x in pkgs],
        "status": "pending_review",
        "deliveries": [
            {"id": uid(), "type": "influencer", "ref_id": ln["inf"]["id"], "channel_id": ln["id"], "platform": ln["platform"], "name": ln["inf"].get("name"),
             "handle": ln.get("handle") or ln["inf"].get("username"), "status": "Awaiting Brief", "live_link": None, "date": None}
            for ln in lines
        ] + [
            {"id": uid(), "type": "page_package", "ref_id": p["id"], "name": p.get("title"),
             "handle": None, "status": "Awaiting Brief", "live_link": None, "date": None}
            for p in pkgs
        ],
        "drafts": [],
        "draft_review": want_dr,
        "draft_review_purchase": dr_purchase,
        "no_draft_ack": ack,
        "creator_notes": notes,
        "created_at": now_iso(),
    }
    await db.campaigns.insert_one(campaign)
    await db.credit_transactions.insert_one({
        "id": uid(), "user_id": user["id"], "type": "campaign_deduction",
        "campaign_id": campaign_id, "purchased_credits_added": -split["purchased"],
        "bonus_credits_added": -split["referral"], "amount_inr": 0, "rates": _cr.snapshot(rates), "status": "completed",
        "created_at": now_iso(),
    })
    await notify(user, "campaign_submitted", {"campaign": data.brief.song_name, "credits": total_credits, "_ref": {"campaign_id": campaign_id}})
    _asyncio.create_task(_notify_booked_creators(campaign))
    return {"ok": True, "campaign_id": campaign_id, "total_credits": total_credits}


async def _notify_booked_creators(campaign: Dict):
    """Only the creators on this campaign hear about it: in-app + email, no audio, no artist contact details."""
    song = (campaign.get("brief") or {}).get("song_name", "")
    a = await db.users.find_one({"id": campaign.get("artist_id")}, {"_id": 0, "name": 1, "company_name": 1})
    artist = (a or {}).get("company_name") or (a or {}).get("name") or "An artist"
    by_card: Dict[str, List[Dict]] = {}
    for li in campaign.get("line_items", []):
        if li.get("platform"):
            by_card.setdefault(li["ref_id"], []).append(li)
    hours = (await PROMO["rules"]())["draft_deadline_hours"]
    need = _drv.required(campaign)
    mode = "Draft required before posting" if need else "Post directly — no draft needed"
    deadline = f"{'draft due' if need else 'post within'} {hours // 24} days after you accept"
    for card_id, lis in by_card.items():
        inf = await db.influencers.find_one({"id": card_id}, {"_id": 0, "name": 1, "creator_user_id": 1, "assigned_to_id": 1})
        if not inf:
            continue
        types = ", ".join(sorted({li.get("platform") or "Reel" for li in lis}))
        try:
            if inf.get("creator_user_id"):
                w = await creator_bonus.wallet(inf["creator_user_id"])
                rate = await creator_bonus.rate_for(w["currency"])
                fee = sum(float(li.get("cost_inr") or 0) for li in lis) * rate
                sym = {"INR": "₹", "GBP": "£", "USD": "$", "AED": "AED ", "CAD": "CA$", "AUD": "A$", "NZD": "NZ$"}.get(w["currency"], w["currency"] + " ")
                await notify(inf["creator_user_id"], "promo_request_creator", {"campaign": song, "artist": artist, "type": types,
                             "fee": f"{sym}{fee:,.0f}", "deadline": deadline, "mode": mode})
            else:
                await notify(inf.get("assigned_to_id") or "admins", "team_managed_promo_reminder", {"creator": inf.get("name") or "A creator", "campaign": song,
                             "what": f"New promo request ({types}). {mode}. Contact the creator and accept the brief on their record."})
        except Exception:
            logging.exception("Creator promo-request notification failed")

async def _creator_card_id(user: Dict) -> Optional[str]:
    inf = await db.influencers.find_one({"creator_user_id": user["id"]}, {"_id": 0, "id": 1})
    return (inf or {}).get("id")


async def _creator_view(camp: Dict, card_id: str, user: Dict) -> Dict:
    """What an assigned creator may see: never budget, credits, other creators or artist contact details."""
    brief = {k: v for k, v in (camp.get("brief") or {}).items() if k not in ("song_file_url",) and not any(t in k for t in ("phone", "email", "whatsapp", "budget", "credit", "contact"))}
    w = await creator_bonus.wallet(user["id"])
    rate = await creator_bonus.rate_for(w["currency"])
    mine = [{"channel_id": li.get("channel_id"), "platform": li.get("platform"), "fee": round(float(li.get("cost_inr") or 0) * rate, 2), "currency": w["currency"]}
            for li in camp.get("line_items", []) if li.get("ref_id") == card_id]
    a = await db.users.find_one({"id": camp.get("artist_id")}, {"_id": 0, "name": 1, "company_name": 1})
    return {"id": camp["id"], "status": camp.get("status"), "created_at": camp.get("created_at"), "brief": brief,
            "artist_name": (a or {}).get("company_name") or (a or {}).get("name") or "", "my_promos": mine,
            "draft_required": _drv.required(camp), "my_note": (camp.get("creator_notes") or {}).get(card_id, "")}


@api.get("/campaigns")
async def my_campaigns(user: Dict = Depends(get_current_user)):
    hide = {"_id": 0, "rates": 0, "line_items": 0}
    if user["role"] == "admin":
        docs = await db.campaigns.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    elif user["role"] in ("artist", "enterprise"):
        docs = await db.campaigns.find({"artist_id": user["id"]}, hide).sort("created_at", -1).to_list(500)
    elif user["role"] == "creator":
        card = await _creator_card_id(user)
        docs = [await _creator_view(c, card, user) for c in await db.campaigns.find({"line_items.ref_id": card}, {"_id": 0}).sort("created_at", -1).to_list(500)] if card else []
    else:
        docs = []
    return docs

@api.get("/campaigns/{cid}")
async def get_campaign(cid: str, user: Dict = Depends(get_current_user)):
    if user["role"] == "creator":
        card = await _creator_card_id(user)
        camp = await db.campaigns.find_one({"id": cid, "line_items.ref_id": card or "__none__"}, {"_id": 0})
        if not camp:
            raise HTTPException(404, "Not found")
        return await _creator_view(camp, card, user)
    if user["role"] not in ("admin", "artist", "enterprise"):
        raise HTTPException(404, "Not found")
    doc = await db.campaigns.find_one({"id": cid}, {"_id": 0} if user["role"] == "admin" else {"_id": 0, "rates": 0, "line_items": 0})
    if not doc or (user["role"] != "admin" and doc.get("artist_id") != user["id"]):
        raise HTTPException(404, "Not found")
    full = doc if user["role"] == "admin" else await db.campaigns.find_one({"id": cid}, {"_id": 0, "line_items": 1, "deliveries": 1})
    live = {(d.get("influencer_id"), d.get("channel_id")) for d in await db.campaign_drafts.find(
        {"campaign_id": cid, "live.status": {"$in": ["pending", "verified"]}}, {"_id": 0, "influencer_id": 1, "channel_id": 1}).to_list(500)}
    legacy = {(k[0], None) for k in live}
    sizes = {p["id"]: int(p.get("num_pages") or 0) for p in await db.pages_packages.find({"id": {"$in": doc.get("page_package_ids") or []}}, {"_id": 0, "id": 1, "num_pages": 1}).to_list(100)}
    doc["channel_mix"] = _chb.channel_mix(full, live | legacy, sizes)
    return doc

# ============ DRAFTS ============
@api.post("/admin/campaigns/{cid}/drafts")
async def admin_upload_draft(cid: str, data: DraftUploadIn, user: Dict = Depends(require_role("admin"))):
    camp = await db.campaigns.find_one({"id": cid})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    delivery = next((d for d in camp.get("deliveries", []) if d["id"] == data.delivery_id), None)
    if not delivery:
        raise HTTPException(404, "Delivery not found")
    # Determine version
    prev = [d for d in camp.get("drafts", []) if d.get("delivery_id") == data.delivery_id]
    version = len(prev) + 1
    draft = {
        "id": uid(), "delivery_id": data.delivery_id,
        "delivery_name": delivery.get("name"),
        "file_url": data.file_url, "poster_url": data.poster_url,
        "version": version,
        "status": "pending_review", "admin_note": data.note,
        "artist_note": None, "created_at": now_iso(),
    }
    await db.campaigns.update_one(
        {"id": cid},
        {"$push": {"drafts": draft},
         "$set": {f"deliveries.$[d].status": "Draft"}},
        array_filters=[{"d.id": data.delivery_id}],
    )
    await notify(camp["artist_id"], "draft_ready", {"creator": delivery.get("handle") or delivery.get("name"), "campaign": (camp.get("brief") or {}).get("song_name") or "your campaign", "_ref": {"campaign_id": cid}})
    return {"ok": True, "draft_id": draft["id"], "version": version}

@api.post("/campaigns/{cid}/drafts/{draft_id}/action")
async def artist_draft_action(cid: str, draft_id: str, data: DraftActionIn, user: Dict = Depends(require_role("artist"))):
    camp = await db.campaigns.find_one({"id": cid})
    if not camp or camp.get("artist_id") != user["id"]:
        raise HTTPException(404, "Not found")
    draft = next((d for d in camp.get("drafts", []) if d["id"] == draft_id), None)
    if not draft:
        raise HTTPException(404, "Draft not found")
    if data.action not in ("approve", "request_changes"):
        raise HTTPException(400, "Invalid action")
    new_status = "approved" if data.action == "approve" else "changes_requested"
    await db.campaigns.update_one(
        {"id": cid, "drafts.id": draft_id},
        {"$set": {"drafts.$.status": new_status, "drafts.$.artist_note": data.note,
                  "drafts.$.decided_at": now_iso()}},
    )
    # If approved, bump delivery to Scheduled; if changes requested, admin will re-upload
    if data.action == "approve":
        await db.campaigns.update_one(
            {"id": cid},
            {"$set": {f"deliveries.$[d].status": "Scheduled"}},
            array_filters=[{"d.id": draft["delivery_id"]}],
        )
    return {"ok": True, "status": new_status}

# ============ CAMPAIGN DRAFTS (v2 — with influencer + edit credits) ============
class CampaignDraftCreateIn(BaseModel):
    campaign_id: str
    influencer_id: str
    media_url: str
    poster_url: Optional[str] = None
    content_type: str  # "Instagram Reel", "YouTube Video", etc.
    duration: Optional[str] = None
    note: Optional[str] = None

class CampaignDraftRevisedIn(BaseModel):
    media_url: str
    poster_url: Optional[str] = None
    duration: Optional[str] = None
    note: Optional[str] = None

class CampaignDraftEditIn(BaseModel):
    feedback: str
    kind: str = "guidelines"
    confirm: bool = False

async def _get_edit_credit_cost() -> int:
    s = await db.settings.find_one({"key": "edit_credit_cost"})
    return int(s.get("value", 500)) if s else 500

async def _hydrate_draft(draft: Dict[str, Any]) -> Dict[str, Any]:
    """Attach fresh influencer profile + campaign name to a draft."""
    inf = await db.influencers.find_one({"id": draft["influencer_id"]}, PUBLIC_INF_PROJ)
    camp = await db.campaigns.find_one({"id": draft["campaign_id"]}, {"_id": 0, "brief": 1, "artist_id": 1})
    draft["influencer"] = inf or {}
    draft["campaign_name"] = (camp or {}).get("brief", {}).get("song_name") if camp else draft.get("campaign_name")
    return draft

@api.get("/settings/edit-credit-cost")
async def get_edit_credit_cost():
    return {"cost": await _get_edit_credit_cost()}


async def _min_influencers() -> int:
    d = await db.settings.find_one({"id": "campaign_rules"}, {"_id": 0}) or {}
    return int(d.get("min_influencers", 5))


class CampaignRulesIn(BaseModel):
    min_influencers: int


@api.get("/settings/campaign-rules")
async def get_campaign_rules():
    return {"min_influencers": await _min_influencers()}


@api.put("/admin/settings/campaign-rules")
async def set_campaign_rules(data: CampaignRulesIn, user: Dict = Depends(require_role("admin"))):
    if not 1 <= data.min_influencers <= 100:
        raise HTTPException(400, "Minimum must be between 1 and 100")
    await db.settings.update_one({"id": "campaign_rules"}, {"$set": {
        "id": "campaign_rules", "min_influencers": data.min_influencers,
        "updated_at": now_iso(), "updated_by": user["id"],
    }}, upsert=True)
    return {"min_influencers": data.min_influencers}


# ============ ADD-ON PRICING (public read, admin write) ============
@api.get("/addon-pricing")
async def get_addon_pricing():
    """Public: add-on credit costs. None means the price isn't set and the option is hidden."""
    p = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    r = await _cr.rates()
    return {
        "rush_addon_credits": _cr.cost_credits(p.get("rush_addon_cost_inr"), r),
        "legal_consult_credits": _lc.offer_credits(p),
        "draft_review_bands": (lambda s: s["bands"] if s["enabled"] else None)(await _drv.settings(db)),
    }


async def _admin_addon_view() -> Dict:
    p = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    r = await _cr.rates()
    return {k: p.get(k) for k in ("rush_addon_cost_inr", "legal_consult_cost_inr", *_lc.INCLUDE_KEYS)} | {
        "rush_addon_credits": _cr.cost_credits(p.get("rush_addon_cost_inr"), r),
        "legal_consult_credits": _lc.offer_credits(p)}


@api.get("/admin/addon-pricing")
async def admin_get_addon_pricing(user: Dict = Depends(require_role("admin"))):
    return await _admin_addon_view()


@api.put("/admin/addon-pricing")
async def admin_update_addon_pricing(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    """Admin: set add-on rupee costs (empty = not set, option hidden). Logs change history."""
    updates: Dict[str, Any] = {}
    for k in ("rush_addon_cost_inr", "legal_consult_cost_inr"):
        if k in data:
            v = data[k]
            if v in (None, ""):
                updates[k] = None
                continue
            try:
                fv = round(float(v), 2)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be a rupee amount")
            if fv <= 0:
                raise HTTPException(400, f"{k} must be more than zero")
            updates[k] = fv
    for k in _lc.INCLUDE_KEYS:
        if k in data:
            updates[k] = str(data[k] or "").strip()[:200]
    if not updates:
        raise HTTPException(400, "Nothing to update")
    before = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    await db.settings.update_one({"id": "pricing"}, {"$set": updates}, upsert=True)
    now = now_iso()
    for field, new_val in updates.items():
        old_val = before.get(field)
        if old_val == new_val:
            continue
        await db.addon_pricing_history.insert_one({
            "id": uid(), "field": field, "old_value": old_val, "new_value": new_val,
            "changed_by_id": user["id"], "changed_by_name": user.get("name", ""),
            "changed_by_email": user.get("email", ""), "changed_at": now,
        })
    after = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
    return await _admin_addon_view()


@api.get("/admin/addon-pricing/history")
async def admin_addon_pricing_history(user: Dict = Depends(require_role("admin"))):
    """Audit log: who changed which add-on price and when."""
    return await db.addon_pricing_history.find({}, {"_id": 0}).sort("changed_at", -1).to_list(200)


@api.post("/admin/settings/edit-credit-cost")
async def set_edit_credit_cost(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    cost = int(data.get("cost", 500))
    await db.settings.update_one({"key": "edit_credit_cost"}, {"$set": {"key": "edit_credit_cost", "value": cost}}, upsert=True)
    return {"ok": True, "cost": cost}

@api.get("/admin/campaigns-list")
async def admin_campaigns_list(user: Dict = Depends(require_role("admin"))):
    docs = await db.campaigns.find({}, {"_id": 0, "id": 1, "artist_id": 1, "brief.song_name": 1, "status": 1}).sort("created_at", -1).to_list(500)
    # Attach artist name
    aids = list({d.get("artist_id") for d in docs if d.get("artist_id")})
    users = await db.users.find({"id": {"$in": aids}}, {"_id": 0, "id": 1, "name": 1}).to_list(500)
    umap = {u["id"]: u["name"] for u in users}
    for d in docs:
        d["artist_name"] = umap.get(d.get("artist_id"), "")
        d["song_name"] = (d.get("brief") or {}).get("song_name", "")
    return docs

@api.post("/admin/campaign-drafts")
async def admin_create_campaign_draft(data: CampaignDraftCreateIn, user: Dict = Depends(require_role("admin"))):
    camp = await db.campaigns.find_one({"id": data.campaign_id})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    inf = await db.influencers.find_one({"id": data.influencer_id})
    if not inf:
        raise HTTPException(404, "Influencer not found")
    if not _drv.required(camp):
        raise HTTPException(400, "This campaign has no draft step. The creator posts directly — enter the live link on their record.")
    now = now_iso()
    who = user.get("name") or user.get("email") or "Team"
    a = await db.campaign_assignments.find_one({"campaign_id": data.campaign_id, "influencer_id": data.influencer_id}, {"_id": 0})
    if a and a.get("status") == "cancelled":
        raise HTTPException(409, "This promo was cancelled before the draft was submitted.")
    if a:
        await db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"draft_submitted_at": a.get("draft_submitted_at") or now}})
    doc = {
        "id": uid(),
        "campaign_id": data.campaign_id,
        "artist_id": camp["artist_id"],
        "influencer_id": data.influencer_id,
        "uploaded_by_id": user["id"], "uploaded_by_name": who, "on_behalf": True,
        "campaign_name": (camp.get("brief") or {}).get("song_name", ""),
        "content_type": data.content_type,
        "current_version": 1,
        "status": "pending_review",
        "free_edit_used": False,
        "additional_edits": 0,
        "credits_used": 0,
        "versions": [{
            "version": 1, "media_url": data.media_url, "poster_url": data.poster_url or "",
            "duration": data.duration or "", "submitted_at": now, "note": data.note or "",
            "uploaded_by_id": user["id"], "uploaded_by_name": who, "on_behalf": True,
        }],
        "feedback_thread": [],
        "submitted_at": now, "updated_at": now, "approved_at": None,
    }
    if inf.get("creator_user_id"):
        doc["creator_user_id"] = inf["creator_user_id"]
    await db.campaign_drafts.insert_one(doc)
    await db.people_log.insert_one({"id": uid(), "keys": [x for x in (inf["id"], inf.get("creator_user_id")) if x], "field": "draft_on_behalf", "old": None,
                                    "new": f"Draft v1 uploaded by team for {inf.get('name')} · {doc['campaign_name']}", "by": who, "at": now})
    await PROMO["on_draft_submitted"](doc["id"])
    await notify(camp["artist_id"], "draft_ready", {"creator": inf.get("name") or "A creator", "campaign": doc["campaign_name"], "_ref": {"campaign_id": data.campaign_id}})
    return {"ok": True, "id": doc["id"]}

@api.post("/admin/campaign-drafts/{did}/revised")
async def admin_upload_revised(did: str, data: CampaignDraftRevisedIn, user: Dict = Depends(require_role("admin"))):
    draft = await db.campaign_drafts.find_one({"id": did})
    if not draft:
        raise HTTPException(404, "Draft not found")
    if draft["status"] not in ("edit_requested",):
        raise HTTPException(400, "No pending edit request on this draft")
    next_v = int(draft.get("current_version", 1)) + 1
    now = now_iso()
    _who = user.get("name") or user.get("email") or "Team"
    await db.people_log.insert_one({"id": uid(), "keys": [x for x in (draft.get("influencer_id"), draft.get("creator_user_id")) if x], "field": "draft_on_behalf", "old": None,
                                    "new": f"Re-draft v{next_v} uploaded by team · {draft.get('campaign_name', '')}", "by": _who, "at": now})
    version_doc = {
        "uploaded_by_id": user["id"], "uploaded_by_name": _who, "on_behalf": True,
        "version": next_v, "media_url": data.media_url,
        "poster_url": data.poster_url or "", "duration": data.duration or "",
        "submitted_at": now, "note": data.note or "",
    }
    await db.campaign_drafts.update_one({"id": did}, {
        "$set": {"status": "revised", "current_version": next_v, "updated_at": now, "redraft_due_at": None},
        "$push": {"versions": version_doc},
    })
    await redrafts.on_delivered(did)
    await PROMO["on_draft_submitted"](did)
    await notify(draft["artist_id"], "draft_revised", {"version": next_v, "campaign": draft.get("campaign_name", ""), "_ref": {"campaign_id": draft["campaign_id"]}})
    return {"ok": True, "version": next_v}

@api.get("/admin/campaign-drafts")
async def admin_list_campaign_drafts(user: Dict = Depends(require_role("admin"))):
    docs = await db.campaign_drafts.find({}, {"_id": 0}).sort("submitted_at", -1).to_list(500)
    out = []
    for d in docs:
        await _hydrate_draft(d)
        out.append(d)
    return out

@api.get("/artist/campaign-drafts")
async def artist_list_campaign_drafts(user: Dict = Depends(require_role("artist"))):
    docs = await db.campaign_drafts.find({"artist_id": user["id"]}, {"_id": 0}).sort("submitted_at", -1).to_list(500)
    out = []
    for d in docs:
        await _hydrate_draft(d)
        out.append(PROMO["decorate"](d, "artist"))
    return out

@api.post("/artist/campaign-drafts/{did}/approve")
async def artist_approve_draft(did: str, user: Dict = Depends(require_role("artist"))):
    draft = await db.campaign_drafts.find_one({"id": did})
    if not draft or draft.get("artist_id") != user["id"]:
        raise HTTPException(404, "Not found")
    if draft["status"] == "approved":
        return {"ok": True, "status": "approved"}
    now = now_iso()
    await db.campaign_drafts.update_one({"id": did}, {"$set": {"status": "approved", "approved_at": now, "updated_at": now}})
    try:
        await redrafts.on_approved(draft)
    except Exception:
        logger.exception("redraft payout failed")
    # Earnings become payable only when our team verifies the live post (promo_routes).
    # Email the creator (if the draft was uploaded by a real creator user)
    creator_uid = draft.get("creator_user_id")
    if creator_uid:
        await notify(creator_uid, "draft_approved", {"campaign": draft.get("campaign_name", "")})
    return {"ok": True, "status": "approved"}

@api.post("/artist/campaign-drafts/{did}/request-edit")
async def artist_request_edit(did: str, data: CampaignDraftEditIn, user: Dict = Depends(require_role("artist"))):
    draft = await db.campaign_drafts.find_one({"id": did})
    if not draft or draft.get("artist_id") != user["id"]:
        raise HTTPException(404, "Not found")
    if draft["status"] == "edit_requested":
        raise HTTPException(400, f"Cannot request edit in current status: {draft['status']}")
    await PROMO["can_request_edit"](draft, data.kind)
    if not (data.feedback or "").strip():
        raise HTTPException(400, "Feedback is required")
    charged = 0
    if data.kind == "different_take":
        if not data.confirm:
            q = await redrafts.quote(draft, user["id"])
            raise HTTPException(402, f"This re-draft costs {q['cost']} credits. Your balance: {q['balance']} credits.")
        rdoc = await redrafts.charge(draft, user, data.feedback.strip())
        charged = rdoc["credits"]
        set_ops, inc_ops = {"last_change_kind": "different_take"}, {"additional_edits": 1, "credits_used": charged}
    elif data.kind == "guidelines":
        set_ops, inc_ops = {"last_change_kind": "guidelines"}, {}
    else:
        raise HTTPException(400, "Choose a change type")
    now = now_iso()
    rh = (await PROMO["rules"]())["redraft_hours"]
    update = {"$set": {"status": "edit_requested", "updated_at": now, "redraft_requested_at": now, "redraft_reminders": [], "redraft_missed_at": None,
                       "redraft_due_at": (datetime.now(timezone.utc) + timedelta(hours=rh)).isoformat(), **set_ops},
              "$push": {"feedback_thread": {"version": draft.get("current_version", 1),
                                            "from_role": "artist", "message": data.feedback.strip(), "at": now}}}
    if inc_ops:
        update["$inc"] = inc_ops
    await db.campaign_drafts.update_one({"id": did}, update)
    return {"ok": True, "status": "edit_requested", "charged": charged}

# ---- Creator direct-upload drafts ----
async def _get_or_create_influencer_for_creator(user: Dict) -> Dict:
    """Bridge: find or create an influencer doc that mirrors this creator user."""
    inf = await db.influencers.find_one({"creator_user_id": user["id"]})
    if inf:
        return inf
    handle = (user.get("instagram") or "").lstrip("@") or (user.get("email", "").split("@")[0])
    doc = {
        "id": uid(),
        "creator_user_id": user["id"],
        "name": user.get("name", "Creator"),
        "handle": handle,
        "instagram": handle,
        "platform": "Instagram",
        "followers": int(user.get("followers", 0) or 0),
        "photo_url": user.get("profile_photo") if user.get("photo_status") != "removed" else None,
        "profile_url": f"https://instagram.com/{handle}" if handle else "",
        "category": user.get("category", ""),
        "content_types": user.get("content_types") or [],
        "status": "active",
        "catalogue_status": "pending",
        "rate_unconfirmed": True,
        **({"approval": user["approval"]} if user.get("approval") else {}),
        "created_at": now_iso(),
    }
    await db.influencers.insert_one(doc)
    return doc

class CreatorDraftCreateIn(BaseModel):
    campaign_id: str
    channel_id: Optional[str] = None
    media_url: str
    poster_url: Optional[str] = None
    content_type: str = "Instagram Reel"
    duration: Optional[str] = None
    note: Optional[str] = None

class CreatorDraftRevisedIn(BaseModel):
    media_url: str
    poster_url: Optional[str] = None
    duration: Optional[str] = None
    note: Optional[str] = None

@api.get("/creator/campaigns-list")
async def creator_campaigns_list(user: Dict = Depends(require_role("creator"))):
    card = await _creator_card_id(user)
    if not card:
        return []
    docs = await db.campaigns.find(
        {"status": {"$ne": "completed"}, "line_items.ref_id": card},
        {"_id": 0, "id": 1, "artist_id": 1, "brief.song_name": 1, "status": 1, "draft_review": 1, "creator_notes": 1}
    ).sort("created_at", -1).to_list(200)
    posted = {(d["campaign_id"], d.get("channel_id")) for d in await db.campaign_drafts.find({"creator_user_id": user["id"]}, {"_id": 0, "campaign_id": 1, "channel_id": 1}).to_list(2000)}
    asg: Dict[str, List[Dict]] = {}
    for a in await db.campaign_assignments.find({"creator_user_id": user["id"]}, {"_id": 0}).to_list(2000):
        asg.setdefault(a["campaign_id"], []).append(a)
    aids = list({d.get("artist_id") for d in docs if d.get("artist_id")})
    users = await db.users.find({"id": {"$in": aids}}, {"_id": 0, "id": 1, "name": 1}).to_list(500)
    umap = {u["id"]: u["name"] for u in users}
    out = []
    for d in docs:
        notes = d.pop("creator_notes", None) or {}
        base = {**d, "artist_name": umap.get(d.get("artist_id"), ""), "song_name": (d.get("brief") or {}).get("song_name", ""), "channel_id": None, "platform": None, "key": d["id"],
                "draft_required": _drv.required(d), "my_note": notes.get(card, ""), "accepted": False, "has_submission": False}
        base.pop("draft_review", None)
        mine = asg.get(d["id"])
        if not mine:
            out.append(base)
            continue
        for a in mine:
            if a.get("status") not in ("cancelled", "declined"):
                out.append({**base, "channel_id": a.get("channel_id"), "platform": a.get("platform"), "key": f"{d['id']}:{a.get('channel_id') or ''}",
                            "accepted": True, "has_submission": (d["id"], a.get("channel_id")) in posted})
    return out

@api.post("/creator/campaign-drafts")
async def creator_create_campaign_draft(data: CreatorDraftCreateIn, user: Dict = Depends(require_role("creator"))):
    camp = await db.campaigns.find_one({"id": data.campaign_id})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    card = await _creator_card_id(user)
    if not card or not any(x.get("ref_id") == card for x in camp.get("line_items", [])):
        raise HTTPException(404, "Campaign not found")
    if not _drv.required(camp):
        raise HTTPException(400, "This campaign has no draft step. Post directly — no draft needed — then submit the live link.")
    inf = await _get_or_create_influencer_for_creator(user)
    ch_id = data.channel_id
    if ch_id is None:
        mine = await db.campaign_assignments.find({"campaign_id": data.campaign_id, "creator_user_id": user["id"], "status": {"$ne": "cancelled"}}, {"_id": 0, "channel_id": 1}).to_list(20)
        if len(mine) > 1:
            raise HTTPException(400, "You're booked on more than one channel for this campaign. Pick which channel this draft is for.")
        ch_id = mine[0].get("channel_id") if mine else None
    mine_li = [x for x in camp.get("line_items", []) if x.get("ref_id") == inf["id"]]
    li = next((x for x in mine_li if x.get("channel_id") == ch_id), None)
    if (mine_li or ch_id is not None) and not li:
        raise HTTPException(400, "You aren't booked on that channel for this campaign.")
    await PROMO["claim_for_draft"](data.campaign_id, user["id"], ch_id)
    now = now_iso()
    doc = {
        "id": uid(),
        "campaign_id": data.campaign_id,
        "artist_id": camp["artist_id"],
        "influencer_id": inf["id"],
        "creator_user_id": user["id"],
        "channel_id": ch_id, "channel_platform": (li or {}).get("platform"),
        "campaign_name": (camp.get("brief") or {}).get("song_name", ""),
        "content_type": data.content_type,
        "current_version": 1,
        "status": "pending_review",
        "source": "creator",
        "free_edit_used": False,
        "additional_edits": 0,
        "credits_used": 0,
        "versions": [{
            "version": 1, "media_url": data.media_url, "poster_url": data.poster_url or "",
            "duration": data.duration or "", "submitted_at": now, "note": data.note or ""
        }],
        "feedback_thread": [],
        "submitted_at": now, "updated_at": now, "approved_at": None,
    }
    await db.campaign_drafts.insert_one(doc)
    await PROMO["on_draft_submitted"](doc["id"])
    await notify(camp["artist_id"], "draft_ready", {"creator": inf["name"], "campaign": doc["campaign_name"], "_ref": {"campaign_id": data.campaign_id}})
    return {"ok": True, "id": doc["id"]}

@api.get("/creator/campaign-drafts")
async def creator_list_campaign_drafts(user: Dict = Depends(require_role("creator"))):
    docs = await db.campaign_drafts.find({"creator_user_id": user["id"]}, {"_id": 0}).sort("submitted_at", -1).to_list(200)
    out = []
    for d in docs:
        await _hydrate_draft(d)
        # Also attach artist name for context
        a = await db.users.find_one({"id": d.get("artist_id")}, {"_id": 0, "name": 1})
        d["artist_name"] = (a or {}).get("name", "")
        out.append(PROMO["decorate"](d, "creator"))
    return out

@api.post("/creator/campaign-drafts/{did}/revised")
async def creator_upload_revised(did: str, data: CreatorDraftRevisedIn, user: Dict = Depends(require_role("creator"))):
    draft = await db.campaign_drafts.find_one({"id": did})
    if not draft or draft.get("creator_user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    if draft["status"] != "edit_requested":
        raise HTTPException(400, "No edit currently requested on this draft")
    next_v = int(draft.get("current_version", 1)) + 1
    now = now_iso()
    version_doc = {
        "version": next_v, "media_url": data.media_url, "poster_url": data.poster_url or "",
        "duration": data.duration or "", "submitted_at": now, "note": data.note or "",
    }
    await db.campaign_drafts.update_one({"id": did}, {
        "$set": {"status": "revised", "current_version": next_v, "updated_at": now, "redraft_due_at": None},
        "$push": {"versions": version_doc},
    })
    await redrafts.on_delivered(did)
    await PROMO["on_draft_submitted"](did)
    await notify(draft["artist_id"], "draft_revised", {"version": next_v, "campaign": draft.get("campaign_name", ""), "_ref": {"campaign_id": draft["campaign_id"]}})
    return {"ok": True, "version": next_v}

# ============ CREATOR SONG ACCESS (time-limited playback for accepted briefs) ============
import base64 as _b64
import hashlib as _hashlib

SONG_LINK_TTL_HOURS = 24


def _sign_song_token(campaign_id: str, creator_id: str, exp_ts: int) -> str:
    if not WEBHOOK_CRON_SECRET:
        # Fallback secret so signing never returns an empty token in dev
        secret_bytes = JWT_SECRET.encode()
    else:
        secret_bytes = WEBHOOK_CRON_SECRET.encode()
    payload = f"{campaign_id}.{creator_id}.{exp_ts}"
    sig = _hmac.new(secret_bytes, payload.encode(), _hashlib.sha256).digest()
    sig_b64 = _b64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{_b64.urlsafe_b64encode(payload.encode()).rstrip(b'=').decode()}.{sig_b64}"


def _verify_song_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        pad = "=" * (-len(payload_b64) % 4)
        payload = _b64.urlsafe_b64decode(payload_b64 + pad).decode()
        campaign_id, creator_id, exp_str = payload.split(".", 2)
        exp_ts = int(exp_str)
    except Exception:
        return None
    expected = _sign_song_token(campaign_id, creator_id, exp_ts)
    if not _hmac.compare_digest(expected, token):
        return None
    if int(datetime.now(timezone.utc).timestamp()) > exp_ts:
        return None
    return {"campaign_id": campaign_id, "creator_id": creator_id, "exp": exp_ts}


@api.post("/creator/campaigns/{cid}/accept")
async def creator_accept_brief(cid: str, user: Dict = Depends(require_role("creator"))):
    """Verified creator opts into a brief. Idempotent — repeat calls just return the existing assignment."""
    if user.get("verification_status") != "verified":
        raise HTTPException(403, "Only verified creators can accept briefs")
    camp = await db.campaigns.find_one({"id": cid}, {"_id": 0})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    inf = await db.influencers.find_one({"creator_user_id": user["id"]}, {"_id": 0, "id": 1})
    lines = [li for li in camp.get("line_items", []) if inf and li.get("ref_id") == inf["id"]]
    if not lines:
        raise HTTPException(404, "Campaign not found")
    slots = {li.get("channel_id"): li.get("platform") for li in lines}
    states = []
    for ch, platform in slots.items():
        existing = await db.campaign_assignments.find_one({"campaign_id": cid, "creator_user_id": user["id"], "channel_id": ch}, {"_id": 0})
        if existing:
            states.append(existing.get("status"))
            continue
        if not await _drv.claim_slot(db, cid, user["id"], ch):
            again = await db.campaign_assignments.find_one({"campaign_id": cid, "creator_user_id": user["id"], "channel_id": ch}, {"_id": 0, "status": 1})
            if not again:
                raise HTTPException(409, "This brief is being updated. Please try again.")
            states.append(again.get("status"))
            continue
        await db.campaign_assignments.insert_one({
            "id": uid(), "campaign_id": cid, "creator_user_id": user["id"], "influencer_id": inf["id"], "channel_id": ch, "platform": platform,
            "artist_id": camp.get("artist_id"), "accepted_at": now_iso(),
            "status": "accepted", "draft_submitted_at": None, "cancel_notified_at": None, "replaced_by": None,
        })
        states.append("accepted")
    if states and any(s == "declined" for s in states):
        raise HTTPException(409, "You declined this promo.")
    if states and all(s == "cancelled" for s in states):
        raise HTTPException(409, "This promo was cancelled.")
    return {"ok": True, "campaign_id": cid, "song_name": (camp.get("brief") or {}).get("song_name", "")}


@api.get("/creator/campaigns/{cid}/song-link")
async def creator_song_link(cid: str, user: Dict = Depends(require_role("creator"))):
    """Returns a time-limited signed playback URL for an accepted brief.
    Only available if (a) creator is verified, (b) creator has accepted the campaign,
    (c) the brief is Unreleased with a stored song file."""
    if user.get("verification_status") != "verified":
        raise HTTPException(403, "Only verified creators can access campaign songs")
    assignment = await db.campaign_assignments.find_one({"campaign_id": cid, "creator_user_id": user["id"]})
    if not assignment:
        raise HTTPException(404, "Not found")
    if assignment.get("status") in ("cancelled", "declined"):
        raise HTTPException(409, "You declined this promo." if assignment.get("status") == "declined" else "This promo was cancelled.")
    camp = await db.campaigns.find_one({"id": cid}, {"_id": 0})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    brief = camp.get("brief") or {}
    if brief.get("is_released", True) or not brief.get("song_file_url"):
        raise HTTPException(404, "No unreleased song attached to this campaign")
    exp_ts = int(datetime.now(timezone.utc).timestamp()) + SONG_LINK_TTL_HOURS * 3600
    token = _sign_song_token(cid, user["id"], exp_ts)
    return {
        "token": token,
        "url": f"/api/campaign-song-token?t={token}",
        "expires_at": datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat(),
        "expires_in_hours": SONG_LINK_TTL_HOURS,
        "song_name": brief.get("song_name", ""),
        "file_name": brief.get("song_file_name", ""),
    }


@api.get("/campaign-song-token")
async def campaigns_song_by_token(t: str = Query(..., description="Signed playback token")):
    """Streams the campaign song for a valid signed token. No user auth required — the token
    itself is scoped to a single (campaign, creator) pair and expires."""
    payload = _verify_song_token(t)
    if not payload:
        raise HTTPException(401, "Invalid or expired token")
    camp = await db.campaigns.find_one({"id": payload["campaign_id"]}, {"_id": 0})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    brief = camp.get("brief") or {}
    key = brief.get("song_file_url") or ""
    if not key:
        raise HTTPException(404, "Song not found")
    # Verify assignment still exists (revocation-safe)
    assignment = await db.campaign_assignments.find_one({
        "campaign_id": payload["campaign_id"],
        "creator_user_id": payload["creator_id"],
    })
    if not assignment or assignment.get("status") == "cancelled":
        raise HTTPException(403, "Assignment revoked")
    meta = await db.campaign_songs.find_one({"storage_key": key}, {"_id": 0})
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        logging.exception(f"song fetch failed for {key}")
        raise HTTPException(500, "File retrieval failed")
    fname = (meta or {}).get("file_name", "song")
    return FastAPIResponse(
        content=data,
        media_type=(meta or {}).get("content_type") or ct or "audio/mpeg",
        headers={"Content-Disposition": f'inline; filename="{fname}"'},
    )


# ============ DELIVERY TRACKER ============
@api.post("/admin/campaigns/{cid}/delivery/{did}/update")
async def admin_update_delivery_v2(cid: str, did: str, data: DeliveryUpdateIn, user: Dict = Depends(require_role("admin"))):
    updates = {}
    if data.status is not None: updates["deliveries.$.status"] = data.status
    if data.live_link is not None: updates["deliveries.$.live_link"] = data.live_link
    if data.date is not None: updates["deliveries.$.date"] = data.date
    if not updates:
        raise HTTPException(400, "No fields to update")
    result = await db.campaigns.update_one({"id": cid, "deliveries.id": did}, {"$set": updates})
    if result.matched_count == 0:
        raise HTTPException(404, "Delivery not found")
    if data.status == "Posted" and data.live_link:
        camp = await db.campaigns.find_one({"id": cid})
        delivery = next((d for d in camp.get("deliveries", []) if d["id"] == did), None) if camp else None
        if camp and delivery:
            await notify(camp["artist_id"], "campaign_posted", {"creator": delivery.get("handle") or delivery.get("name"),
                                                              "campaign": (camp.get("brief") or {}).get("song_name") or "your campaign", "_ref": {"campaign_id": cid}})
    return {"ok": True}

# ============ HOMEPAGE CMS ============
@api.get("/activity/live-feed")
async def activity_live_feed(user: Dict = Depends(require_role("artist"))):
    """Recent posted deliveries across the artist's own campaigns, most recent first."""
    camps = await db.campaigns.find({"artist_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    events = []
    for c in camps:
        for d in c.get("deliveries", []):
            if d.get("status") in ("Posted", "Verified", "Completed") and d.get("live_link"):
                events.append({
                    "campaign_id": c["id"],
                    "song_name": c.get("brief", {}).get("song_name"),
                    "delivery_id": d["id"],
                    "creator_name": d.get("name"),
                    "creator_handle": d.get("handle"),
                    "delivery_type": d.get("type"),
                    "status": d.get("status"),
                    "live_link": d.get("live_link"),
                    "date": d.get("date"),
                })
    # Sort by date desc when present, else newest campaign first
    events.sort(key=lambda e: (e.get("date") or ""), reverse=True)
    return events[:30]


@api.get("/homepage-content")
async def get_homepage():
    doc = await db.homepage_content.find_one({"id": "homepage"}, {"_id": 0}) or {}
    doc.setdefault("hero_title_line1", "One artist.")
    doc.setdefault("hero_title_line2", "One platform.")
    doc.setdefault("hero_title_line3", "A whole team.")
    doc.setdefault("hero_subtitle", "Everything your music needs, under one roof — from your first release to your next show. Distribution, promotion, creative, legal and live bookings, all in one place.")
    doc.setdefault("stat_1_value", "1080+")
    doc.setdefault("stat_1_label", "Artists")
    doc.setdefault("stat_2_value", "5000+")
    doc.setdefault("stat_2_label", "Creators")
    doc.setdefault("stat_3_value", "4500+")
    doc.setdefault("stat_3_label", "Campaigns")
    doc.setdefault("hero_cards", [
        {"title": "Distribution", "desc": "150+ platforms, free", "icon": "headphones", "link": "/services/free-distribution"},
        {"title": "Promotion", "desc": "5000+ creators", "icon": "speaker", "link": "/artist/influencers"},
        {"title": "AI Music Videos", "desc": "Videos, VFX, visualisers", "icon": "play_sparkle", "link": "/artist/services/ai_music_video/packages"},
        {"title": "Legal & Rights", "desc": "Contracts, royalties", "icon": "shield_check", "link": "/services/legal-resources"},
        {"title": "Live Shows", "desc": "Bookings & leads", "icon": "mic", "link": "/artist/show-bookings"},
        {"title": "Editorial & UGC Playlisting", "desc": "", "icon": "playlist", "link": "/services"},
    ])
    doc.setdefault("visitor_metric_mode", "weekly")
    doc.setdefault("visitor_live_threshold", 3)
    doc.setdefault("hero_rotate_seconds", 4)
    doc.setdefault("hero_pill1_states", [
        {"label": "NOW RUNNING", "number": 58, "unit": "campaigns", "visible": True},
        {"label": "THIS WEEK", "number": 756, "unit": "creator reels posted", "visible": True},
        {"label": "THIS MONTH", "number": 183, "unit": "songs released", "visible": True},
        {"label": "DELIVERED", "number": 4528, "unit": "campaigns", "visible": True},
    ])
    doc.setdefault("hero_pill2_number", 1426)
    doc.setdefault("hero_pill2_text", "artists visited this week")
    doc.setdefault("hero_pill2_visible", True)
    doc.setdefault("featured_work_title", "From Release to Impact")
    doc.setdefault("cta_headline", "Turn Your Music Into a Movement.")
    doc.setdefault("cta_subline", "Artists create. Cross Media markets. Creators earn. Businesses scale.")
    doc.setdefault("featured_portfolio_ids", [])
    doc["hero_photo_url"] = "/api/public/hero-photo" if doc.get("hero_photo_key") else None
    # Live counts
    live_campaigns = await db.campaigns.count_documents({})
    live_artists = await db.users.count_documents({"role": "artist"})
    doc["stat_campaigns_live_count"] = live_campaigns
    doc["stat_artists_live_count"] = live_artists
    # Campaigns — round down to nearest 100
    total_campaigns = int(doc.get("baseline_campaigns_count") or 4500) + live_campaigns
    doc["stat_campaigns"] = f"{(total_campaigns // 100) * 100}+"
    # Artists — round down to nearest 10
    total_artists = int(doc.get("baseline_artists_count") or 1080) + live_artists
    doc["stat_artists"] = f"{(total_artists // 10) * 10}+"
    return doc


@api.get("/testimonials")
async def list_testimonials():
    return await db.testimonials.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(50)


@api.get("/admin/testimonials")
async def admin_list_testimonials(user: Dict = Depends(require_role("admin"))):
    return await db.testimonials.find({}, {"_id": 0}).sort("order", 1).to_list(100)


@api.post("/admin/testimonials")
async def admin_add_testimonial(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    n = await db.testimonials.count_documents({})
    doc = {"id": uid(), "active": True, "order": n, **data, "created_at": now_iso()}
    await db.testimonials.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


@api.put("/admin/testimonials/{tid}")
async def admin_edit_testimonial(tid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data.pop("id", None); data.pop("_id", None)
    await db.testimonials.update_one({"id": tid}, {"$set": data})
    return {"ok": True}


@api.delete("/admin/testimonials/{tid}")
async def admin_delete_testimonial(tid: str, user: Dict = Depends(require_role("admin"))):
    await db.testimonials.delete_one({"id": tid})
    return {"ok": True}

@api.put("/admin/homepage-content")
async def update_homepage(data: HomepageContentIn, user: Dict = Depends(require_role("admin"))):
    payload = {k: v for k, v in data.model_dump().items() if v is not None}
    payload["updated_at"] = now_iso()
    await db.homepage_content.update_one(
        {"id": "homepage"},
        {"$set": payload, "$setOnInsert": {"id": "homepage"}},
        upsert=True,
    )
    return {"ok": True}


# ============ HERO LIVE STATS & VISITOR ANALYTICS ============
class TrackVisitIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    visitor_id: str
    path: Optional[str] = "/"


@api.post("/public/track-visit")
async def track_visit(data: TrackVisitIn):
    vid = (data.visitor_id or "").strip()[:64]
    if not vid:
        return {"ok": False}
    now = datetime.now(timezone.utc)
    await db.site_visits.insert_one({"id": uid(), "visitor_id": vid, "path": (data.path or "/")[:200], "ts": now.isoformat(), "date": now.date().isoformat()})
    return {"ok": True}


@api.get("/public/creator-count")
async def public_creator_count():
    return {"live": await db.influencers.count_documents(_cat.LIVE_Q)}


@api.get("/public/hero-live")
async def hero_live_stats():
    """Hero badge-row content. Every figure is an admin-typed value — nothing is
    auto-generated, auto-incremented or simulated. Empty/zero states are skipped;
    pill 2 hides entirely when its number is empty."""
    doc = await db.homepage_content.find_one({"id": "homepage"}, {"_id": 0}) or {}
    states = doc.get("hero_pill1_states") or [
        {"label": "NOW RUNNING", "number": 58, "unit": "campaigns", "visible": True},
        {"label": "THIS WEEK", "number": 756, "unit": "creator reels posted", "visible": True},
        {"label": "THIS MONTH", "number": 183, "unit": "songs released", "visible": True},
        {"label": "DELIVERED", "number": 4528, "unit": "campaigns", "visible": True},
    ]
    out_states = []
    for s in states:
        try:
            n = int(s.get("number"))
        except (TypeError, ValueError):
            continue
        if s.get("visible", True) and n > 0 and (s.get("label") or "").strip():
            out_states.append({"label": (s.get("label") or "").strip().upper(), "number": n, "unit": (s.get("unit") or "").strip()})
    if not out_states:
        out_states = [{"label": "DELIVERED", "number": 4528, "unit": "campaigns"}]

    pill2_visible = bool(doc.get("hero_pill2_visible", True))
    pill2_number = doc.get("hero_pill2_number", 1426)
    try:
        pill2_number = int(pill2_number)
    except (TypeError, ValueError):
        pill2_number = None
    if not pill2_number or pill2_number <= 0:
        pill2_visible = False

    return {
        "states": out_states,
        "rotate_seconds": max(1, int(doc.get("hero_rotate_seconds") or 4)),
        "pill2": {
            "visible": pill2_visible,
            "number": pill2_number,
            "text": (doc.get("hero_pill2_text") or "artists visited this week").strip(),
        },
    }


@api.post("/admin/homepage-content/hero-photo")
async def admin_upload_hero_photo(file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    ext = (file.filename or "jpg").rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "JPG / PNG / WEBP only")
    body = await file.read()
    if len(body) > 8 * 1024 * 1024:
        raise HTTPException(400, "Max 8MB")
    key = f"hero/center-photo.{ext}"
    await _asyncio.to_thread(put_object, key, body, file.content_type or "image/jpeg")
    await db.homepage_content.update_one({"id": "homepage"}, {"$set": {"hero_photo_key": key, "updated_at": now_iso()}}, upsert=True)
    return {"ok": True, "url": "/api/public/hero-photo"}


@api.get("/public/hero-photo")
async def get_hero_photo():
    from fastapi.responses import Response as FastAPIResponse
    doc = await db.homepage_content.find_one({"id": "homepage"})
    if not doc or not doc.get("hero_photo_key"):
        raise HTTPException(404, "No hero photo")
    data, ct = await _asyncio.to_thread(get_object, doc["hero_photo_key"])
    return FastAPIResponse(content=data, media_type=ct or "image/jpeg", headers={"Cache-Control": "public, max-age=3600"})

# ============ QUERIES ============
@api.post("/queries")
async def create_query(data: QueryIn, user: Dict = Depends(get_current_user)):
    doc = {
        "id": uid(), "user_id": user["id"], "user_name": user.get("name"), "user_role": user["role"],
        "type": data.type, "subject": data.subject, "message": data.message,
        "campaign_id": data.campaign_id, "status": "Open", "created_at": now_iso(),
    }
    await db.queries.insert_one(doc)
    return {"ok": True, "id": doc["id"]}

@api.get("/queries")
async def list_queries(user: Dict = Depends(get_current_user)):
    q = {} if user["role"] == "admin" else {"user_id": user["id"]}
    return await db.queries.find(q, {"_id": 0}).sort("created_at", -1).to_list(200)

# ============ REQUEST A CALL & PROPOSAL ============
@api.post("/request-call")
async def request_call(data: RequestCallIn):
    doc = {"id": uid(), **data.model_dump(), "status": "new", "created_at": now_iso()}
    await db.call_requests.insert_one(doc)
    return {"ok": True}

@api.post("/proposals")
async def create_proposal(data: ProposalIn):
    doc = {"id": uid(), **data.model_dump(), "status": "new", "created_at": now_iso()}
    doc["phone"] = require_phone(data.phone)[0]
    await db.proposals.insert_one(doc)
    return {"ok": True}


@api.post("/proposals/mine")
async def create_my_proposal(data: ProposalIn, user: Dict = Depends(get_current_user)):
    doc = {"id": uid(), **data.model_dump(), "user_id": user["id"], "email": user["email"], "status": "new", "created_at": now_iso()}
    doc["phone"] = require_phone(data.phone)[0]
    await db.proposals.insert_one(doc)
    return {"ok": True}

# ============ ARTISTS & LABELS ============
@api.get("/showcase/artists")
async def showcase_artists():
    return await db.showcase_artists.find({"featured": True}, {"_id": 0}).to_list(100)

@api.get("/showcase/labels")
async def showcase_labels():
    return await db.showcase_labels.find({"featured": True}, {"_id": 0}).to_list(100)

# ============ NOTIFICATIONS ============
@api.get("/notifications")
async def list_notifs(user: Dict = Depends(get_current_user)):
    return await db.notifications.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)

@api.post("/notifications/{nid}/read")
async def read_notif(nid: str, user: Dict = Depends(get_current_user)):
    await db.notifications.update_one({"id": nid, "user_id": user["id"]}, {"$set": {"read": True}})
    return {"ok": True}

# ============ CREATOR WALLET ============ (see creator_wallet_routes.py / payout_routes.py)
@api.get("/creator/earnings")
async def creator_earnings(user: Dict = Depends(require_role("creator"))):
    return await db.creator_earnings.find({"creator_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/creator/opportunities")
async def creator_opportunities(user: Dict = Depends(require_role("creator"))):
    # Only verified creators can see live opportunities
    if user.get("verification_status") != "verified":
        return []
    return await db.opportunities.find({"status": "open"}, {"_id": 0}).sort("created_at", -1).to_list(100)


# ============ ADMIN — Creator Verification Queue ============
# ============ FIND TALENT ============
TALENT_CATEGORIES = {"model", "female_vocalist", "male_vocalist", "lyricist", "music_director", "vocalist"}
TALENT_SAMPLE_TTL_MIN = 60  # signed audio URL lifetime for other artists


def _talent_categories_from_user(user: Dict) -> List[str]:
    """Map user's artist_roles + gender → talent categories to auto-create."""
    roles = set(user.get("artist_roles") or [])
    gender = (user.get("artist_gender") or "").lower()
    cats: List[str] = []
    if "singer" in roles:
        if gender == "female": cats.append("female_vocalist")
        elif gender == "male": cats.append("male_vocalist")
        # Prefer-not-to-say → no auto-tab (admin must assign)
    if "lyricist" in roles:
        cats.append("lyricist")
    if "composer" in roles:
        cats.append("music_director")
    return cats


async def _autocreate_talent_profiles(user: Dict):
    """Create Draft talent profiles for each category the user maps to, if not already present."""
    cats = _talent_categories_from_user(user)
    if not cats:
        return 0
    created = 0
    now = now_iso()
    for cat in cats:
        exists = await db.talent.find_one({"user_id": user["id"], "category": cat})
        if exists:
            continue
        await db.talent.insert_one({
            "id": uid(),
            "category": cat,
            "user_id": user["id"],
            "source": "self_registered",
            "name": user.get("name", ""),
            "city": user.get("location", "") or "",
            "instagram": user.get("instagram", "") or "",
            "photo_url": _own_talent_photos({"photo_url": user.get("profile_photo")})["photo_url"],
            "photos": [],
            "bio": "",
            "languages": [],
            "genres": [],
            "services": [],
            "released_songs": [],
            "audio_samples": [],
            "available": True,
            "active": False,   # not shown to others until Live
            "status": "draft",
            "consent_listed": bool(user.get("talent_listing_consent")),
            "consent_18plus": bool(user.get("consent_18plus")),
            "phone": user.get("phone", ""),
            "whatsapp": user.get("whatsapp", ""),
            "admin_email": user.get("email", ""),
            "created_at": now,
            "updated_at": now,
        })
        created += 1
    return created


def _talent_public(doc: Dict) -> Dict:
    """Strip admin-only fields before returning to artists."""
    if not doc:
        return doc
    out = {k: v for k, v in doc.items() if k not in ("_id", "phone", "whatsapp", "admin_email", "admin_notes", "internal_notes", "consent_listed", "consent_18plus", "contact_preference", "photo_storage_key", "password_hash")}
    return out


def _valid_talent_active(doc: Dict) -> None:
    """A talent cannot be Active/Live unless consent + 18+ are on record."""
    if doc.get("status") == "live":
        if not doc.get("consent_listed") or not doc.get("consent_18plus"):
            raise HTTPException(400, "Cannot set to Live without Consent-to-be-listed and 18+ confirmation")


@api.get("/talent")
async def list_talent(
    category: str = Query(...),
    q: Optional[str] = None,
    city: Optional[str] = None,
    language: Optional[str] = None,
    genre: Optional[str] = None,
    service: Optional[str] = None,
    remote: Optional[bool] = None,
    user: Dict = Depends(get_current_user),
):
    if user["role"] not in ("artist", "admin"):
        raise HTTPException(403, "Find Talent is for Artists / Labels only")
    if category not in TALENT_CATEGORIES:
        raise HTTPException(400, "Invalid category")
    mongo_q: Dict[str, Any] = {"category": category, "status": "live", "active": {"$ne": False}}
    if q:
        mongo_q["name"] = {"$regex": _re.escape(q), "$options": "i"}
    if city:
        mongo_q["city"] = {"$regex": f"^{_re.escape(city)}$", "$options": "i"}
    if language:
        mongo_q["languages"] = {"$regex": _re.escape(language), "$options": "i"}
    if genre:
        mongo_q["genres"] = {"$regex": _re.escape(genre), "$options": "i"}
    if service:
        mongo_q["services"] = {"$regex": _re.escape(service), "$options": "i"}
    if remote is True:
        mongo_q["remote_recording"] = True
    # Available first, then newest
    docs = await db.talent.find(mongo_q).sort([("available", -1), ("created_at", -1)]).to_list(300)
    return [_talent_public(d) for d in docs]


@api.get("/talent/{tid}")
async def get_talent(tid: str, user: Dict = Depends(get_current_user)):
    if user["role"] not in ("artist", "admin"):
        raise HTTPException(403, "Find Talent is for Artists / Labels only")
    doc = await db.talent.find_one({"id": tid, "status": "live", "active": {"$ne": False}})
    if not doc:
        raise HTTPException(404, "Talent not found")
    return _talent_public(doc)


@api.post("/talent/{tid}/sample-link")
async def talent_sample_signed_link(tid: str, sample_index: int = 0, user: Dict = Depends(get_current_user)):
    """Short-lived signed link for a specific audio sample. Only logged-in Artists/Admins."""
    if user["role"] not in ("artist", "admin"):
        raise HTTPException(403, "Streaming is for Artists / Labels only")
    doc = await db.talent.find_one({"id": tid, "status": "live"})
    if not doc:
        raise HTTPException(404, "Talent not found")
    samples = doc.get("audio_samples") or []
    if sample_index < 0 or sample_index >= len(samples):
        raise HTTPException(404, "Sample not found")
    key = samples[sample_index].get("storage_key") or ""
    if not key.startswith("talent-audio/"):
        raise HTTPException(400, "Invalid sample key")
    exp_ts = int(datetime.now(timezone.utc).timestamp()) + TALENT_SAMPLE_TTL_MIN * 60
    # Reuse the song-token signing (payload = tid.userid.exp) but with prefix "talent"
    payload = f"talent.{tid}.{sample_index}.{user['id']}.{exp_ts}"
    secret = (WEBHOOK_CRON_SECRET or JWT_SECRET).encode()
    sig = _hmac.new(secret, payload.encode(), _hashlib.sha256).digest()
    sig_b64 = _b64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    token = f"{_b64.urlsafe_b64encode(payload.encode()).rstrip(b'=').decode()}.{sig_b64}"
    return {"url": f"/api/talent-sample-token?t={token}", "expires_in_seconds": TALENT_SAMPLE_TTL_MIN * 60}


@api.get("/talent-sample-token")
async def talent_sample_by_token(t: str = Query(...)):
    try:
        payload_b64, sig_b64 = t.split(".", 1)
        pad = "=" * (-len(payload_b64) % 4)
        payload = _b64.urlsafe_b64decode(payload_b64 + pad).decode()
        prefix, tid, idx_s, uid_, exp_s = payload.split(".", 4)
        if prefix != "talent":
            raise ValueError()
        sample_index = int(idx_s)
        exp_ts = int(exp_s)
    except Exception:
        raise HTTPException(401, "Invalid token")
    secret = (WEBHOOK_CRON_SECRET or JWT_SECRET).encode()
    expected_sig = _b64.urlsafe_b64encode(_hmac.new(secret, payload.encode(), _hashlib.sha256).digest()).rstrip(b"=").decode()
    if not _hmac.compare_digest(expected_sig, sig_b64):
        raise HTTPException(401, "Invalid token")
    if int(datetime.now(timezone.utc).timestamp()) > exp_ts:
        raise HTTPException(401, "Token expired")
    doc = await db.talent.find_one({"id": tid})
    if not doc:
        raise HTTPException(404, "Talent not found")
    samples = doc.get("audio_samples") or []
    if sample_index < 0 or sample_index >= len(samples):
        raise HTTPException(404, "Sample not found")
    key = samples[sample_index]["storage_key"]
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        raise HTTPException(500, "Playback failed")
    return FastAPIResponse(
        content=data,
        media_type=ct or "audio/mpeg",
        headers={
            "Content-Disposition": "inline",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---- Enquiries ----
@api.post("/talent-enquiries")
async def create_talent_enquiry(data: Dict[str, Any], user: Dict = Depends(get_current_user)):
    if user["role"] != "artist":
        raise HTTPException(403, "Only Artists can send enquiries")
    tid = data.get("talent_id")
    if not tid:
        raise HTTPException(400, "talent_id required")
    doc = await db.talent.find_one({"id": tid, "status": "live"})
    if not doc:
        raise HTTPException(404, "Talent not found")
    if doc.get("user_id") == user["id"]:
        raise HTTPException(400, "You cannot send an enquiry to your own talent profile")
    existing = await db.talent_enquiries.find_one({
        "talent_id": tid, "artist_id": user["id"],
        "status": {"$in": ["new", "in_progress"]},
    })
    if existing:
        raise HTTPException(400, "You already have an open enquiry for this talent")
    now = now_iso()
    enquiry = {
        "id": uid(),
        "talent_id": tid,
        "talent_name": doc.get("name", ""),
        "category": doc.get("category"),
        "artist_id": user["id"],
        "artist_name": user.get("name", ""),
        "artist_phone": user.get("phone", ""),
        "artist_email": user.get("email", ""),
        "status": "new",
        "details": {k: v for k, v in data.items() if k != "talent_id"},
        "admin_notes": "",
        "created_at": now,
        "updated_at": now,
    }
    await db.talent_enquiries.insert_one(enquiry)
    # Notify admin (aggregate flag; not per-user)
    await notify("admins", "admin_talent_enquiry", {"artist": enquiry["artist_name"], "talent": enquiry["talent_name"], "category": enquiry["category"],
                                                    "_ref": {"talent_enquiry_id": enquiry["id"]}})
    return {"ok": True, "id": enquiry["id"], "message": "Enquiry sent. Cross Media will connect you shortly."}


@api.get("/talent-enquiries")
async def list_my_talent_enquiries(user: Dict = Depends(get_current_user)):
    if user["role"] != "artist":
        raise HTTPException(403, "Artists only")
    docs = await db.talent_enquiries.find({"artist_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)
    # Attach talent contact details only when the talent's preference allows it
    for e in docs:
        if e.get("status") != "connected":
            continue
        talent = await db.talent.find_one({"id": e.get("talent_id")})
        pref = (talent or {}).get("contact_preference") or "never_share"
        allowed = pref == "share_directly"
        if pref == "ask_each_time":
            allowed = bool(await db.talent_contact_requests.find_one({"enquiry_id": e["id"], "status": "approved"}))
        if allowed and talent:
            e["talent_contact"] = {"phone": talent.get("phone", ""), "email": talent.get("admin_email", "")}
    return docs


# ---- Admin ----
@api.get("/admin/talent")
async def admin_list_talent(category: Optional[str] = None, source: Optional[str] = None, status_filter: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
    q: Dict[str, Any] = {}
    if category and category in TALENT_CATEGORIES:
        q["category"] = category
    if source in ("admin_added", "self_registered"):
        q["source"] = source
    if status_filter in ("draft", "pending_review", "live", "rejected"):
        q["status"] = status_filter
    return await db.talent.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.post("/admin/talent/{tid}/approve")
async def admin_approve_talent(tid: str, user: Dict = Depends(require_role("admin"))):
    """Approve a Pending-Review or Draft profile → Live. Emails + in-app notifies the owner."""
    doc = await db.talent.find_one({"id": tid})
    if not doc:
        raise HTTPException(404, "Talent not found")
    if not doc.get("consent_listed") or not doc.get("consent_18plus"):
        raise HTTPException(400, "Cannot approve without both consent + 18+ confirmation")
    await db.talent.update_one({"id": tid}, {"$set": {"status": "live", "active": True, "rejection_reason": "", "reviewed_at": now_iso(), "reviewed_by": user["id"], "updated_at": now_iso()}})
    owner_id = doc.get("user_id")
    if owner_id:
        await notify(owner_id, "talent_profile_approved", {"category": doc.get("category", "").replace("_", " ")})
    return {"ok": True}


@api.post("/admin/talent/{tid}/reject")
async def admin_reject_talent(tid: str, data: Dict[str, Any] = None, user: Dict = Depends(require_role("admin"))):
    reason = ((data or {}).get("reason") or "").strip()
    if not reason:
        raise HTTPException(400, "Rejection reason is required")
    doc = await db.talent.find_one({"id": tid})
    if not doc:
        raise HTTPException(404, "Talent not found")
    await db.talent.update_one({"id": tid}, {"$set": {"status": "rejected", "active": False, "rejection_reason": reason, "reviewed_at": now_iso(), "reviewed_by": user["id"], "updated_at": now_iso()}})
    owner_id = doc.get("user_id")
    if owner_id:
        await notify(owner_id, "talent_profile_rejected", {"category": doc.get("category", "").replace("_", " "), "reason": reason})
    return {"ok": True}


# ---- Self-serve talent profile (Artist owner) ----
def _talent_min_ready(doc: Dict) -> bool:
    """Minimum profile requirements per category before submitting for review."""
    if not (doc.get("photo_url") and doc.get("city") and (doc.get("genres") or [])):
        return False
    cat = doc.get("category")
    if cat in {"female_vocalist", "male_vocalist", "vocalist"}:
        return len(doc.get("audio_samples") or []) >= 1
    if cat == "lyricist":
        return any(s.get("link") for s in (doc.get("released_songs") or []))
    if cat == "music_director":
        return len(doc.get("audio_samples") or []) >= 1 or any(s.get("link") for s in (doc.get("released_songs") or []))
    if cat == "model":
        return True
    return False


@api.get("/artist/talent-profiles")
async def artist_talent_profiles(user: Dict = Depends(require_role("artist"))):
    """List all of my talent profiles (one per category)."""
    docs = await db.talent.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", 1).to_list(20)
    for d in docs:
        d["min_ready"] = _talent_min_ready(d)
    return docs


@api.put("/artist/talent-profile/{tid}")
async def artist_update_talent_profile(tid: str, data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    # Only allow editing safe self-serve fields — admin-only fields locked
    allowed = {"name", "city", "instagram", "photo_url", "photos", "bio", "languages",
               "genres", "services", "vocal_style", "studio_city", "remote_recording",
               "released_songs", "available", "active"}
    updates = _own_talent_photos({k: v for k, v in data.items() if k in allowed})
    if updates:
        updates["updated_at"] = now_iso()
        await db.talent.update_one({"id": tid}, {"$set": updates})
    return {"ok": True}


@api.post("/artist/talent-profile/{tid}/submit")
async def artist_submit_talent_profile(tid: str, user: Dict = Depends(require_role("artist"))):
    ensure_account_ready(user, "get listed in the Talent Directory")
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    if not _talent_min_ready(doc):
        raise HTTPException(400, "Complete the minimum profile first (photo, city, genres, at least one sample/link)")
    if doc.get("status") == "live":
        return {"ok": True, "status": "live"}
    await db.talent.update_one({"id": tid}, {"$set": {"status": "pending_review", "updated_at": now_iso()}})
    # Notify admins
    await notify("admins", "admin_talent_submitted", {"artist": user.get("name", ""), "category": doc.get("category", "").replace("_", " "), "_ref": {"talent_id": tid}})
    return {"ok": True, "status": "pending_review"}


@api.post("/artist/talent-profile/{tid}/pause")
async def artist_pause_talent_profile(tid: str, data: Dict[str, Any] = None, user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    active = bool((data or {}).get("active", not doc.get("active", True)))
    await db.talent.update_one({"id": tid}, {"$set": {"active": active, "updated_at": now_iso()}})
    return {"ok": True, "active": active}


@api.post("/artist/talent-profile/{tid}/audio")
async def artist_upload_talent_audio(tid: str, file: UploadFile = File(...), title: str = "", user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    fname = file.filename or "sample"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext not in ("mp3", "wav"):
        raise HTTPException(400, "Only .mp3 or .wav")
    body = await file.read()
    if len(body) > 10 * 1024 * 1024:
        raise HTTPException(400, "Max 10MB per sample")
    samples = list(doc.get("audio_samples") or [])
    if len(samples) >= 5:
        raise HTTPException(400, "Max 5 audio samples per profile")
    key = f"talent-audio/{tid}/{uid()}.{ext}"
    ct = "audio/mpeg" if ext == "mp3" else "audio/wav"
    await _asyncio.to_thread(put_object, key, body, ct)
    samples.append({"title": title or fname, "storage_key": key, "size": len(body), "uploaded_at": now_iso()})
    await db.talent.update_one({"id": tid}, {"$set": {"audio_samples": samples, "updated_at": now_iso()}})
    return {"ok": True, "count": len(samples)}


@api.delete("/artist/talent-profile/{tid}/audio/{idx}")
async def artist_delete_talent_audio(tid: str, idx: int, user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    samples = list(doc.get("audio_samples") or [])
    if idx < 0 or idx >= len(samples):
        raise HTTPException(404, "Sample not found")
    samples.pop(idx)
    await db.talent.update_one({"id": tid}, {"$set": {"audio_samples": samples, "updated_at": now_iso()}})
    return {"ok": True, "count": len(samples)}


@api.delete("/artist/talent-profile/{tid}")
async def artist_delete_talent_profile(tid: str, user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid})
    if not doc or doc.get("user_id") != user["id"]:
        raise HTTPException(404, "Not found")
    await db.talent.delete_one({"id": tid})
    return {"ok": True}


@api.get("/artist/talent-spotlight")
async def artist_talent_spotlight(user: Dict = Depends(get_current_user)):
    """Rotating weekly picks — up to 3 Live+active talents, deterministic per ISO week."""
    if user["role"] not in ("artist", "admin"):
        raise HTTPException(403, "Artists only")
    now = datetime.now(timezone.utc)
    iso_year, iso_week, _ = now.isocalendar()
    week_key = f"{iso_year}-{iso_week}"
    docs = await db.talent.find(
        {"status": "live", "active": True},
        {"_id": 0, "id": 1, "name": 1, "category": 1, "city": 1, "photo_url": 1, "genres": 1, "available": 1, "audio_samples": 1, "released_songs": 1},
    ).to_list(500)
    if not docs:
        return {"week": week_key, "talents": []}
    docs.sort(key=lambda d: _hashlib.md5(f"{week_key}{d['id']}".encode()).hexdigest())
    picks: List[Dict] = []
    seen_cat = set()
    for d in docs:
        if d["category"] in seen_cat:
            continue
        picks.append(d)
        seen_cat.add(d["category"])
        if len(picks) >= 3:
            break
    if len(picks) < 3:
        for d in docs:
            if d in picks:
                continue
            picks.append(d)
            if len(picks) >= 3:
                break
    for p in picks:
        p["sample_count"] = len(p.pop("audio_samples", []) or [])
        p["credit_count"] = len(p.pop("released_songs", []) or [])
    # Log impressions (batch increment)
    if user["role"] == "artist" and picks:
        for p in picks:
            await db.talent_spotlight_events.insert_one({
                "id": uid(), "type": "impression", "talent_id": p["id"],
                "artist_id": user["id"], "week": week_key, "at": now_iso(),
            })
    return {"week": week_key, "talents": picks}


@api.post("/artist/talent-spotlight/click")
async def artist_talent_spotlight_click(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    tid = data.get("talent_id")
    if not tid:
        raise HTTPException(400, "talent_id required")
    now = datetime.now(timezone.utc)
    iso_year, iso_week, _ = now.isocalendar()
    await db.talent_spotlight_events.insert_one({
        "id": uid(), "type": "click", "talent_id": tid,
        "artist_id": user["id"], "week": f"{iso_year}-{iso_week}", "at": now_iso(),
    })
    return {"ok": True}


@api.get("/admin/talent-spotlight/analytics")
async def admin_talent_spotlight_analytics(user: Dict = Depends(require_role("admin"))):
    """Aggregate impressions and clicks per talent."""
    pipeline = [
        {"$group": {"_id": {"talent_id": "$talent_id", "type": "$type"}, "count": {"$sum": 1}}},
    ]
    rows = await db.talent_spotlight_events.aggregate(pipeline).to_list(1000)
    agg: Dict[str, Dict[str, int]] = {}
    for r in rows:
        tid = r["_id"]["talent_id"]
        agg.setdefault(tid, {"impressions": 0, "clicks": 0})[
            "impressions" if r["_id"]["type"] == "impression" else "clicks"
        ] = r["count"]
    ids = list(agg.keys())
    talents = await db.talent.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1, "category": 1}).to_list(500)
    tmap = {t["id"]: t for t in talents}
    out = []
    for tid, counts in agg.items():
        t = tmap.get(tid, {})
        ctr = round((counts["clicks"] / counts["impressions"]) * 100, 1) if counts["impressions"] else 0.0
        out.append({
            "talent_id": tid, "name": t.get("name", "(deleted)"), "category": t.get("category", ""),
            "impressions": counts["impressions"], "clicks": counts["clicks"], "ctr_pct": ctr,
        })
    out.sort(key=lambda x: (-x["clicks"], -x["impressions"]))
    return out


# ============ SHOW BOOKINGS (Artist Ad Campaigns for Live Shows) ============
SHOW_STATUSES = ["brief_submitted", "creative_in_progress", "awaiting_approval", "ads_live", "completed", "cancelled", "refunded"]
DEFAULT_SHOW_PRICING = {
    "packages": [
        # Rupee cost is internal; artists only ever receive credits (credit_rates.price_credits).
        {"key": "basic", "name": "Basic", "cost_inr": 8000, "days": 7, "creatives": "1 Post + 1 Story", "est_leads_min": 8, "est_leads_max": 20},
        {"key": "standard", "name": "Standard", "cost_inr": 10000, "days": None, "creatives": "", "est_leads_min": None, "est_leads_max": None, "popular": True},
        {"key": "growth", "name": "Growth", "cost_inr": 15000, "days": 15, "creatives": "2 Posts + 1 Reel", "est_leads_min": 25, "est_leads_max": 60},
        {"key": "premium", "name": "Premium", "cost_inr": 25000, "days": 30, "creatives": "3 Posts + 2 Reels + Story Set", "est_leads_min": 60, "est_leads_max": 150},
    ],
    "custom": {
        "min_days": 7,
        "max_days": 45,
        "default_days": 15,
        "tiers": [
            {"key": "starter", "label": "Starter", "daily_inr": 300, "leads_per_1k_credits_min": 1.0, "leads_per_1k_credits_max": 2.2, "creatives": "1 Post + 1 Story"},
            {"key": "growth", "label": "Growth", "daily_inr": 500, "leads_per_1k_credits_min": 1.2, "leads_per_1k_credits_max": 2.6, "creatives": "1 Post + 1 Reel"},
            {"key": "pro", "label": "Pro", "daily_inr": 800, "leads_per_1k_credits_min": 1.4, "leads_per_1k_credits_max": 2.8, "creatives": "2 Posts + 1 Reel", "popular": True},
            {"key": "boost", "label": "Boost", "daily_inr": 1200, "leads_per_1k_credits_min": 1.6, "leads_per_1k_credits_max": 3.0, "creatives": "2 Posts + 2 Reels"},
            {"key": "max", "label": "Max", "daily_inr": 2000, "leads_per_1k_credits_min": 1.8, "leads_per_1k_credits_max": 3.4, "creatives": "3 Posts + 2 Reels + Story Set"},
        ],
    },
    "refund_policy": "If your ads cannot go live due to platform or account issues on our side, we refund the full credit amount to your wallet within 5 business days. Manual creative revisions after the first free edit are billed per the Campaign Drafts policy.",
}


async def _get_show_pricing() -> Dict[str, Any]:
    doc = await db.settings.find_one({"id": "show_bookings_pricing"}, {"_id": 0}) or {}
    return {**DEFAULT_SHOW_PRICING, **{k: v for k, v in doc.items() if k != "id"}}


def _show_artist_view(p: Dict, r: Dict) -> Dict:
    """Credits only: strip every rupee figure before it reaches an artist."""
    pk = [{**{k: v for k, v in x.items() if k != "cost_inr"}, "credits": _cr.price_credits(x.get("cost_inr"), r),
           "ready": bool(x.get("days") and x.get("cost_inr"))} for x in p["packages"]]
    tiers = [{k: v for k, v in t.items() if k != "daily_inr"} for t in p["custom"]["tiers"]]
    return {**p, "packages": pk, "custom": {**p["custom"], "tiers": tiers}}


def _custom_quote(tier: Dict, days: int, r: Dict) -> Dict:
    # Total in rupees first, convert to credits once, round up once. Lead factors are per ₹1,000 of ad spend.
    total_inr = float(tier.get("daily_inr") or 0) * days
    credits = _cr.price_credits(total_inr, r) or 0
    return {"credits": credits, "est_leads_min": int(round(total_inr / 1000 * float(tier.get("leads_per_1k_credits_min") or 1))),
            "est_leads_max": int(round(total_inr / 1000 * float(tier.get("leads_per_1k_credits_max") or 1)))}


@api.get("/show-bookings/pricing")
async def get_show_pricing(user: Dict = Depends(get_current_user)):
    if user["role"] not in ("artist", "admin"):
        raise HTTPException(403, "Artists only")
    p, r = await _get_show_pricing(), await _cr.rates()
    if user["role"] == "admin":
        return {**p, "packages": [{**x, "credits": _cr.price_credits(x.get("cost_inr"), r)} for x in p["packages"]]}
    return _show_artist_view(p, r)


@api.post("/show-bookings/quote")
async def show_quote(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    cfg = (await _get_show_pricing())["custom"]
    tier = next((t for t in cfg["tiers"] if t["key"] == data.get("tier")), None)
    days = int(data.get("days") or 0)
    if not tier or not cfg["min_days"] <= days <= cfg["max_days"]:
        raise HTTPException(400, "Pick a tier and a valid number of days")
    return _custom_quote(tier, days, await _cr.rates())


@api.put("/admin/show-bookings/pricing")
async def admin_update_show_pricing(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    before = await db.settings.find_one({"id": "show_bookings_pricing"}, {"_id": 0}) or {}
    patch = {k: v for k, v in data.items() if k in ("packages", "custom", "refund_policy", "cpl_min", "cpl_max")}
    await db.settings.update_one({"id": "show_bookings_pricing"}, {"$set": patch}, upsert=True)
    await db.show_bookings_pricing_history.insert_one({
        "id": uid(), "changed_by": user["id"], "changed_by_email": user.get("email", ""),
        "before": before, "after": patch, "at": now_iso(),
    })
    return await _get_show_pricing()


@api.post("/show-bookings/campaigns")
async def create_show_campaign(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    package_key = data.get("package_key")
    pricing = await _get_show_pricing()
    pkg: Optional[Dict[str, Any]] = None
    if package_key == "custom":
        custom_cfg = pricing.get("custom", {})
        custom_in = data.get("custom") or {}
        tier_key = custom_in.get("tier")
        try:
            days = int(custom_in.get("days") or 0)
        except (TypeError, ValueError):
            days = 0
        min_d = int(custom_cfg.get("min_days") or 7)
        max_d = int(custom_cfg.get("max_days") or 45)
        if days < min_d or days > max_d:
            raise HTTPException(400, f"Days must be between {min_d} and {max_d}")
        tier = next((t for t in (custom_cfg.get("tiers") or []) if t.get("key") == tier_key), None)
        if not tier:
            raise HTTPException(400, "Invalid budget tier")
        q = _custom_quote(tier, days, await _cr.rates())
        credits, est_leads_min, est_leads_max = q["credits"], q["est_leads_min"], q["est_leads_max"]
        pkg = {
            "key": "custom",
            "name": f"Custom · {tier['label']}",
            "credits": credits,
            "days": days,
            "creatives": tier.get("creatives", ""),
            "cost_inr": float(tier.get("daily_inr") or 0) * days,
            "tier": tier_key,
            "est_leads_min": est_leads_min,
            "est_leads_max": est_leads_max,
        }
    else:
        pkg = next((p for p in pricing["packages"] if p["key"] == package_key), None)
        if not pkg or not pkg.get("days") or not pkg.get("cost_inr"):
            raise HTTPException(400, "This package isn't available yet")
        pkg = {**pkg, "credits": _cr.price_credits(pkg["cost_inr"], await _cr.rates())}
    brief = data.get("brief") or {}
    required = ["stage_name", "available_for", "target_locations", "whatsapp", "instagram"]
    for k in required:
        if not brief.get(k):
            raise HTTPException(400, f"Missing brief field: {k}")
    brief["whatsapp"] = require_phone(brief["whatsapp"])[0]
    if not brief.get("page_access_agreed"):
        raise HTTPException(400, "You must agree to give partner page access")
    credits_to_charge = int(pkg["credits"])
    sb_blocked = await _ws.is_blocked(db, "show_bookings")
    sb_split = await _ws.charge(db, user["id"], credits_to_charge if sb_blocked else 0, 0 if sb_blocked else credits_to_charge)
    now = now_iso()
    camp = {
        "id": uid(),
        "artist_id": user["id"],
        "artist_name": user.get("name", ""),
        "package_key": package_key,
        "package_name": pkg["name"],
        "days": pkg["days"],
        "creatives": pkg["creatives"],
        "credits_paid": credits_to_charge,
        "paid_split": sb_split,
        "brief": brief,
        "status": "brief_submitted",
        "page_access_pending": False,
        "leads_count": 0,
        "results": {},
        "est_leads_min": pkg.get("est_leads_min"),
        "est_leads_max": pkg.get("est_leads_max"),
        "custom": {"tier": pkg.get("tier")} if package_key == "custom" else None,
        "created_at": now,
        "updated_at": now,
    }
    await db.show_bookings_campaigns.insert_one(camp)
    await _ws.log_tx(db, uid, now_iso, user["id"], "show_bookings", sb_split, -1, "Show Bookings Campaign", campaign_id=camp["id"])
    await db.wallet_transactions.insert_one({
        "id": uid(), "user_id": user["id"], "type": "debit",
        "amount": credits_to_charge, "reason": "Show Bookings Campaign",
        "campaign_id": camp["id"], "at": now,
    })
    # Notify admins
    await notify("admins", "admin_show_brief", {"artist": user.get("name", ""), "package": pkg["name"]})
    sb_bal = await _ws.balances(db, user["id"])
    return {"ok": True, "id": camp["id"], "credits_remaining": sb_bal["purchased"] + sb_bal["referral"],
            "package": {k: v for k, v in pkg.items() if k not in ("cost_inr", "daily_inr")}}


@api.get("/show-bookings/campaigns")
async def list_my_show_campaigns(user: Dict = Depends(require_role("artist"))):
    return await db.show_bookings_campaigns.find({"artist_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)


@api.get("/show-bookings/campaigns/{cid}")
async def get_my_show_campaign(cid: str, user: Dict = Depends(get_current_user)):
    doc = await db.show_bookings_campaigns.find_one({"id": cid}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Not found")
    if user["role"] == "artist" and doc["artist_id"] != user["id"]:
        raise HTTPException(403, "Forbidden")
    doc["leads"] = await db.show_booking_leads.find({"campaign_id": cid}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return doc


@api.put("/show-bookings/leads/{lid}")
async def artist_update_show_lead(lid: str, data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    lead = await db.show_booking_leads.find_one({"id": lid})
    if not lead:
        raise HTTPException(404, "Lead not found")
    camp = await db.show_bookings_campaigns.find_one({"id": lead["campaign_id"]})
    if not camp or camp["artist_id"] != user["id"]:
        raise HTTPException(403, "Forbidden")
    new_status = data.get("status")
    if new_status not in {"new", "contacted", "negotiating", "booked", "not_interested"}:
        raise HTTPException(400, "Invalid status")
    await db.show_booking_leads.update_one({"id": lid}, {"$set": {"status": new_status, "updated_at": now_iso()}})
    return {"ok": True}


# ---- Admin ----
@api.get("/admin/show-bookings/campaigns")
async def admin_list_show_campaigns(user: Dict = Depends(require_role("admin"))):
    return await db.show_bookings_campaigns.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)


@api.put("/admin/show-bookings/campaigns/{cid}")
async def admin_update_show_campaign(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    doc = await db.show_bookings_campaigns.find_one({"id": cid})
    if not doc:
        raise HTTPException(404, "Not found")
    patch: Dict[str, Any] = {}
    for k in ("status", "page_access_pending", "results", "admin_notes"):
        if k in data:
            patch[k] = data[k]
    if "status" in patch and patch["status"] not in SHOW_STATUSES:
        raise HTTPException(400, "Invalid status")
    patch["updated_at"] = now_iso()
    await db.show_bookings_campaigns.update_one({"id": cid}, {"$set": patch})
    # Notify artist on status change
    if "status" in patch and patch["status"] != doc.get("status"):
        await notify(doc["artist_id"], "show_campaign_status", {"status": patch["status"].replace("_", " "), "_ref": {"campaign_id": cid}})
    return {"ok": True}


@api.post("/admin/show-bookings/campaigns/{cid}/leads")
async def admin_add_show_lead(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    camp = await db.show_bookings_campaigns.find_one({"id": cid})
    if not camp:
        raise HTTPException(404, "Not found")
    phone = (data.get("phone") or "").strip()
    if not phone:
        raise HTTPException(400, "phone required")
    phone = require_phone(phone)[0]
    dup = await db.show_booking_leads.find_one({"campaign_id": cid, "phone": phone})
    if dup:
        raise HTTPException(400, "Duplicate phone for this campaign")
    now = now_iso()
    lead = {
        "id": uid(),
        "campaign_id": cid,
        "artist_id": camp["artist_id"],
        "name": data.get("name", ""),
        "phone": phone,
        "city": data.get("city", ""),
        "event_type": data.get("event_type", ""),
        "event_date": data.get("event_date", ""),
        "budget_range": data.get("budget_range", ""),
        "status": "new",
        "created_at": now, "updated_at": now,
    }
    await db.show_booking_leads.insert_one(lead)
    await db.show_bookings_campaigns.update_one({"id": cid}, {"$inc": {"leads_count": 1}})
    await notify(camp["artist_id"], "show_lead_new", {"lead": lead["name"] or "A prospect", "city": lead["city"] or "an unknown city",
                                                    "event": lead["event_type"] or "show", "_ref": {"campaign_id": cid}})
    return {"ok": True, "id": lead["id"]}


@api.post("/admin/show-bookings/campaigns/{cid}/refund")
async def admin_refund_show_campaign(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    doc = await db.show_bookings_campaigns.find_one({"id": cid})
    if not doc:
        raise HTTPException(404, "Not found")
    amount = int(data.get("amount", 0))
    reason = (data.get("reason") or "").strip()
    if amount <= 0 or amount > doc.get("credits_paid", 0):
        raise HTTPException(400, "Invalid refund amount")
    if not reason:
        raise HTTPException(400, "Reason required")
    now = now_iso()
    back = await _ws.refund(db, doc["artist_id"], doc.get("paid_split") or {"referral": 0, "purchased": doc["credits_paid"]}, amount, doc.get("refund_split"))
    await db.wallet_transactions.insert_one({
        "id": uid(), "user_id": doc["artist_id"], "type": "credit",
        "amount": amount, "split": back, "reason": f"Show Bookings refund: {reason}",
        "campaign_id": cid, "at": now,
    })
    await db.show_bookings_campaigns.update_one({"id": cid}, {"$set": {
        "refund_split": _ws.add_split(doc.get("refund_split"), back),
        "status": "refunded" if amount == doc["credits_paid"] else doc.get("status"),
        "refund_amount": (doc.get("refund_amount", 0) + amount),
        "refund_reason": reason, "refunded_by": user["id"], "refunded_at": now, "updated_at": now,
    }})
    await notify(doc["artist_id"], "show_refund", {"credits": amount, "reason": reason, "_ref": {"campaign_id": cid}})
    await _ws.log_tx(db, uid, now_iso, doc["artist_id"], "show_bookings_refund", back, 1, f"Show Bookings refund: {reason}", campaign_id=cid)
    return {"ok": True}


@api.post("/artist/show-bookings/dismiss-hero")
async def artist_dismiss_show_hero(user: Dict = Depends(require_role("artist"))):
    await db.users.update_one({"id": user["id"]}, {"$set": {"show_hero_dismissed_at": now_iso()}})
    return {"ok": True}


@api.post("/artist/dismiss-talent-banner")
async def artist_dismiss_talent_banner(user: Dict = Depends(require_role("artist"))):
    await db.users.update_one({"id": user["id"]}, {"$set": {"talent_banner_dismissed": True, "talent_banner_dismissed_at": now_iso()}})
    return {"ok": True}


@api.post("/artist/talent-signup-fillin")
async def artist_talent_signup_fillin(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    """Legacy artist filling in the 'What do you do?' + consent step after signup."""
    _valid = {"singer", "lyricist", "composer", "label"}
    roles = [r for r in (data.get("artist_roles") or []) if r in _valid]
    gender = data.get("gender") or None
    list_consent = bool(data.get("list_in_talent_directory"))
    consent_18 = bool(data.get("consent_18plus"))
    talent_roles = [r for r in roles if r != "label"]
    wants_listing = list_consent and len(talent_roles) > 0
    if wants_listing and not consent_18:
        raise HTTPException(400, "18+ confirmation is required to list in the Talent Directory")
    if "singer" in roles and not gender:
        raise HTTPException(400, "Gender is required when signing up as a singer")
    now = now_iso()
    patch = {
        "artist_roles": roles,
        "artist_gender": gender if "singer" in roles else None,
        "talent_listing_consent": wants_listing,
        "talent_listing_consent_at": now if wants_listing else None,
        "consent_18plus": consent_18,
        "consent_18plus_at": now if consent_18 else None,
        "talent_banner_dismissed": True,
        "talent_banner_dismissed_at": now,
    }
    await db.users.update_one({"id": user["id"]}, {"$set": patch})
    fresh = await db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0})
    created = 0
    if wants_listing:
        created = await _autocreate_talent_profiles(fresh)
    return {"ok": True, "created_profiles": created}


_OWN_PHOTO = ("/api/files/profile-photos/", "/api/talent-photo/")


def _own_talent_photos(d: Dict) -> Dict:
    """Talent photos must be files in our own storage; external links are dropped."""
    if "photo_url" in d:
        v = str(d.get("photo_url") or "")
        d["photo_url"] = v if v.startswith(_OWN_PHOTO) else ""
    if "photos" in d:
        d["photos"] = [p for p in (d.get("photos") or []) if isinstance(p, str) and p.startswith(_OWN_PHOTO)][:8]
    return d


@api.post("/admin/talent")
async def admin_create_talent(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data = _own_talent_photos(data)
    if data.get("category") not in TALENT_CATEGORIES:
        raise HTTPException(400, "Invalid category")
    for pk in ("phone", "whatsapp"):
        if pk in data:
            data[pk] = optional_phone(data.get(pk))[0]
    now = now_iso()
    doc = {
        "id": uid(), "created_at": now, "updated_at": now,
        "status": data.get("status") or "live",
        "active": bool(data.get("active", True)),
        "available": bool(data.get("available", True)),
        "source": "admin_added",
        "user_id": None,
        **{k: v for k, v in data.items() if k not in ("id", "_id")},
    }
    _valid_talent_active(doc)
    await db.talent.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


@api.put("/admin/talent/{tid}")
async def admin_update_talent(tid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    existing = await db.talent.find_one({"id": tid})
    if not existing:
        raise HTTPException(404, "Talent not found")
    updates = _own_talent_photos({k: v for k, v in data.items() if k not in ("id", "_id")})
    for pk in ("phone", "whatsapp"):
        if pk in updates and updates[pk] != existing.get(pk):
            updates[pk] = optional_phone(updates.get(pk))[0]
    updates["updated_at"] = now_iso()
    merged = {**existing, **updates}
    _valid_talent_active(merged)
    await db.talent.update_one({"id": tid}, {"$set": updates})
    return {"ok": True}


@api.delete("/admin/talent/{tid}")
async def admin_delete_talent(tid: str, user: Dict = Depends(require_role("admin"))):
    r = await db.talent.delete_one({"id": tid})
    if r.deleted_count == 0:
        raise HTTPException(404, "Talent not found")
    return {"ok": True}


# ============ TALENT BULK IMPORT (Excel) ============
_TALENT_IMPORT_HEADERS = {
    "model": [
        "Name*", "Instagram*", "City", "Phone", "WhatsApp",
        "Languages", "Genres", "Services",
        "Bio", "Consent to be listed (yes/no)*", "Age 18+ (yes/no)*",
    ],
    "female_vocalist": [
        "Name*", "Instagram*", "City", "Phone", "WhatsApp",
        "Languages", "Genres", "Vocal Style", "Studio City", "Remote Recording (yes/no)",
        "Bio", "Consent to be listed (yes/no)*", "Age 18+ (yes/no)*",
    ],
    "male_vocalist": [
        "Name*", "Instagram*", "City", "Phone", "WhatsApp",
        "Languages", "Genres", "Vocal Style", "Studio City", "Remote Recording (yes/no)",
        "Bio", "Consent to be listed (yes/no)*", "Age 18+ (yes/no)*",
    ],
    "lyricist": [
        "Name*", "Instagram*", "City", "Phone", "WhatsApp",
        "Languages", "Genres",
        "Bio", "Consent to be listed (yes/no)*", "Age 18+ (yes/no)*",
    ],
    "music_director": [
        "Name*", "Instagram*", "City", "Phone", "WhatsApp",
        "Languages", "Genres", "Studio City", "Remote Recording (yes/no)",
        "Bio", "Consent to be listed (yes/no)*", "Age 18+ (yes/no)*",
    ],
}
_TALENT_IMPORT_EXAMPLE = {
    "model": ["Priya Sharma", "@priyasharma", "Mumbai", "+91 98765 43210", "+91 98765 43210", "Hindi, English", "Fashion, Bollywood", "Music Video, Print", "Fashion model / actor with 5+ years experience.", "yes", "yes"],
    "female_vocalist": ["Simran Kaur", "@simrankaur", "Ludhiana", "+91 98765 43210", "+91 98765 43210", "Punjabi, Hindi", "Folk, Sufi", "Melisma", "Mohali", "yes", "Playback singer with 3 released tracks.", "yes", "yes"],
    "male_vocalist": ["Karan Aujla", "@karanaujlaexample", "Chandigarh", "+91 98765 43210", "+91 98765 43210", "Punjabi, Hindi", "Hip-Hop, Pop", "Rap-Melodic", "Mohali", "no", "Playback singer with 5+ tracks.", "yes", "yes"],
    "lyricist": ["Amrinder Gill", "@amrindergill", "Amritsar", "+91 98765 43210", "+91 98765 43210", "Punjabi, Hindi", "Folk, Pop", "Lyricist for 20+ tracks.", "yes", "yes"],
    "music_director": ["Jay B", "@jaybmusic", "Mumbai", "+91 98765 43210", "+91 98765 43210", "Punjabi, Hindi", "Pop, Folk", "Mumbai", "yes", "Music director / composer.", "yes", "yes"],
}


_HANDLE_RE = _re.compile(r"^[a-zA-Z0-9._]{1,30}$")
_PHONE_RE = _re.compile(r"^\+?[0-9][0-9\s\-]{6,19}$")


def _norm_ig_handle(v) -> str:
    s = str(v or "").strip().lower()
    if not s:
        return ""
    for pref in ("https://www.instagram.com/", "http://www.instagram.com/",
                 "https://instagram.com/", "http://instagram.com/",
                 "www.instagram.com/", "instagram.com/"):
        if s.startswith(pref):
            s = s[len(pref):]
            break
    s = s.strip("/").split("/")[0].split("?")[0]
    if s.startswith("@"):
        s = s[1:]
    return s


def _yes_val(v) -> bool:
    return str(v or "").strip().lower() in ("y", "yes", "true", "1", "checked", "tick", "✓", "x")


def _split_csv_cell(v) -> List[str]:
    return [s.strip() for s in str(v or "").split(",") if s and s.strip()]


def _col_finder(header_lower: List[str]):
    def find(*needles: str):
        for i, h in enumerate(header_lower):
            for n in needles:
                if n in h:
                    return i
        return None
    return find


@api.get("/admin/talent/import-template")
async def admin_talent_import_template(category: str = Query(...), user: Dict = Depends(require_role("admin"))):
    if category not in TALENT_CATEGORIES:
        raise HTTPException(400, "Invalid category")
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from fastapi.responses import Response as FastAPIResponse
    wb = Workbook()
    ws = wb.active
    ws.title = category[:31]
    headers = _TALENT_IMPORT_HEADERS[category]
    ws.append(headers)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="EC4899", end_color="EC4899", fill_type="solid")
    for c in ws[1]:
        c.font = header_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal="center", vertical="center")
    for i in range(1, len(headers) + 1):
        letter = ws.cell(row=1, column=i).column_letter
        ws.column_dimensions[letter].width = max(len(headers[i - 1]) + 4, 18)
    example = _TALENT_IMPORT_EXAMPLE.get(category)
    if example:
        ws.append(example)
        for c in ws[2]:
            c.font = Font(italic=True, color="94A3B8")
        ws.append([])
        ws.append(["Delete this example row before uploading."])
        ws[4][0].font = Font(italic=True, color="EF4444")
    buf = _io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return FastAPIResponse(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="talent-import-{category}.xlsx"'},
    )


def _parse_talent_rows(all_rows, category):
    if not all_rows:
        return [], "Empty spreadsheet"
    header_lower = [str(h or "").strip().lower() for h in all_rows[0]]
    find = _col_finder(header_lower)
    idx = {
        "name": find("name"),
        "instagram": find("instagram", "handle"),
        "city": find("city"),
        "phone": find("phone"),
        "whatsapp": find("whatsapp"),
        "languages": find("language"),
        "genres": find("genre"),
        "services": find("service"),
        "vocal_style": find("vocal style", "voice style"),
        "studio_city": find("studio"),
        "remote_recording": find("remote"),
        "bio": find("bio", "about"),
        "consent_listed": find("consent"),
        "consent_18plus": find("18+", "age 18", "18 plus"),
    }
    if idx["name"] is None or idx["instagram"] is None:
        return [], "Excel must have Name and Instagram columns"
    parsed = []
    example_handles = {_norm_ig_handle(_TALENT_IMPORT_EXAMPLE.get(category, [None, ""])[1] if len(_TALENT_IMPORT_EXAMPLE.get(category, [])) > 1 else "")}
    for row_i, r in enumerate(all_rows[1:], start=2):
        if not r or all(v in (None, "") for v in r):
            continue
        def cell(k):
            i = idx.get(k)
            return r[i] if i is not None and i < len(r) else None
        name = str(cell("name") or "").strip()
        handle_norm = _norm_ig_handle(cell("instagram"))
        # Skip untouched example row silently
        if handle_norm and handle_norm in example_handles and name in ("Priya Sharma", "Simran Kaur", "Karan Aujla", "Amrinder Gill", "Jay B"):
            continue
        errors = []
        if not name:
            errors.append("Missing name")
        if not handle_norm:
            errors.append("Missing Instagram handle")
        elif not _HANDLE_RE.match(handle_norm):
            errors.append("Invalid Instagram handle format")
        phone_val = str(cell("phone") or "").strip()
        if phone_val and not _PHONE_RE.match(phone_val):
            errors.append("Invalid phone format")
        wa_val = str(cell("whatsapp") or "").strip()
        if wa_val and not _PHONE_RE.match(wa_val):
            errors.append("Invalid WhatsApp format")
        consent_listed = _yes_val(cell("consent_listed"))
        consent_18plus = _yes_val(cell("consent_18plus"))
        remote = _yes_val(cell("remote_recording")) if idx.get("remote_recording") is not None else False
        data = {
            "category": category,
            "name": name,
            "instagram": ("@" + handle_norm) if handle_norm else "",
            "handle_norm": handle_norm,
            "city": str(cell("city") or "").strip(),
            "phone": phone_val,
            "whatsapp": wa_val,
            "languages": _split_csv_cell(cell("languages")),
            "genres": _split_csv_cell(cell("genres")),
            "services": _split_csv_cell(cell("services")) if category == "model" else [],
            "vocal_style": str(cell("vocal_style") or "").strip() if category in ("female_vocalist", "male_vocalist") else "",
            "studio_city": str(cell("studio_city") or "").strip() if category in ("female_vocalist", "male_vocalist", "music_director") else "",
            "remote_recording": bool(remote),
            "bio": str(cell("bio") or "").strip(),
            "consent_listed": consent_listed,
            "consent_18plus": consent_18plus,
        }
        parsed.append({"row_num": row_i, "data": data, "errors": errors})
    return parsed, None


@api.post("/admin/talent/import")
async def admin_talent_import(
    file: UploadFile = File(...),
    category: str = Query(...),
    dedupe_action: str = Query("skip"),
    dry_run: bool = Query(True),
    user: Dict = Depends(require_role("admin")),
):
    if category not in TALENT_CATEGORIES:
        raise HTTPException(400, "Invalid category")
    if dedupe_action not in ("skip", "update"):
        raise HTTPException(400, "Invalid dedupe_action")
    from openpyxl import load_workbook
    body = await file.read()
    if len(body) > 5 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 5 MB)")
    try:
        wb = load_workbook(_io.BytesIO(body), data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Invalid Excel file: {e}")
    ws = wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    parsed, err = _parse_talent_rows(all_rows, category)
    if err:
        raise HTTPException(400, err)

    handles = [p["data"]["handle_norm"] for p in parsed if p["data"]["handle_norm"]]
    existing: Dict[str, str] = {}
    if handles:
        async for doc in db.talent.find(
            {"category": category, "handle_norm": {"$in": handles}}, {"_id": 0, "id": 1, "handle_norm": 1}
        ):
            existing[doc["handle_norm"]] = doc["id"]

    seen_in_file: set = set()
    rows_out = []
    stats = {"total": len(parsed), "will_create": 0, "will_update": 0, "will_skip": 0,
             "invalid": 0, "duplicates_in_file": 0, "duplicates_in_db": 0, "inactive_no_consent": 0}

    for p in parsed:
        d = p["data"]
        errs = list(p["errors"])
        handle = d["handle_norm"]
        action = "create"
        reason = ""
        if errs:
            action = "skip"; reason = "; ".join(errs); stats["invalid"] += 1
        elif handle and handle in seen_in_file:
            action = "skip"; reason = "Duplicate within uploaded file"; stats["duplicates_in_file"] += 1
        elif handle and handle in existing:
            stats["duplicates_in_db"] += 1
            if dedupe_action == "update":
                action = "update"; reason = "Existing profile will be updated"
            else:
                action = "skip"; reason = "Duplicate — Instagram already in this category"
        if handle and action != "skip":
            seen_in_file.add(handle)
        will_be_inactive = bool(action in ("create", "update") and not (d["consent_listed"] and d["consent_18plus"]))
        if will_be_inactive and action != "skip":
            stats["inactive_no_consent"] += 1
        if action == "create": stats["will_create"] += 1
        elif action == "update": stats["will_update"] += 1
        else: stats["will_skip"] += 1
        rows_out.append({
            "row_num": p["row_num"], "action": action, "reason": reason,
            "will_be_inactive": will_be_inactive, "data": d, "errors": errs,
        })

    committed = False
    created = updated = 0
    if not dry_run:
        now = now_iso()
        for r in rows_out:
            if r["action"] == "skip":
                continue
            d = r["data"]
            has_consent = d["consent_listed"] and d["consent_18plus"]
            base_doc = {
                "category": category,
                "name": d["name"],
                "instagram": d["instagram"],
                "handle_norm": d["handle_norm"],
                "city": d["city"],
                "phone": d["phone"],
                "whatsapp": d["whatsapp"],
                "languages": d["languages"],
                "genres": d["genres"],
                "services": d["services"],
                "vocal_style": d["vocal_style"],
                "studio_city": d["studio_city"],
                "remote_recording": d["remote_recording"],
                "bio": d["bio"],
                "consent_listed": d["consent_listed"],
                "consent_18plus": d["consent_18plus"],
                "available": True,
                "active": has_consent,
                "status": "live" if has_consent else "draft",
                "source": "admin_bulk_import",
                "updated_at": now,
            }
            if r["action"] == "update":
                tid = existing.get(d["handle_norm"])
                if tid:
                    await db.talent.update_one({"id": tid}, {"$set": base_doc})
                    updated += 1
            else:
                base_doc.update({
                    "id": uid(), "created_at": now,
                    "photos": [], "audio_samples": [], "released_songs": [], "user_id": None,
                })
                await db.talent.insert_one(base_doc)
                created += 1
        committed = True

    return {
        "summary": stats, "rows": rows_out, "committed": committed,
        "created": created, "updated": updated, "dedupe_action": dedupe_action,
    }


@api.post("/admin/talent/{tid}/audio")
async def admin_upload_talent_audio(tid: str, file: UploadFile = File(...), title: str = "", user: Dict = Depends(require_role("admin"))):
    existing = await db.talent.find_one({"id": tid})
    if not existing:
        raise HTTPException(404, "Talent not found")
    fname = file.filename or "sample"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext not in ("mp3", "wav"):
        raise HTTPException(400, "Only .mp3 or .wav")
    body = await file.read()
    if len(body) > 10 * 1024 * 1024:
        raise HTTPException(400, "Max 10MB per sample")
    key = f"talent-audio/{tid}/{uid()}.{ext}"
    ct = "audio/mpeg" if ext == "mp3" else "audio/wav"
    await _asyncio.to_thread(put_object, key, body, ct)
    samples = list(existing.get("audio_samples") or [])
    if len(samples) >= 5:
        raise HTTPException(400, "Max 5 audio samples per profile")
    samples.append({"title": title or fname, "storage_key": key, "size": len(body), "uploaded_at": now_iso()})
    await db.talent.update_one({"id": tid}, {"$set": {"audio_samples": samples, "updated_at": now_iso()}})
    return {"ok": True, "sample_index": len(samples) - 1, "count": len(samples)}


@api.delete("/admin/talent/{tid}/audio/{idx}")
async def admin_delete_talent_audio(tid: str, idx: int, user: Dict = Depends(require_role("admin"))):
    existing = await db.talent.find_one({"id": tid})
    if not existing:
        raise HTTPException(404, "Talent not found")
    samples = list(existing.get("audio_samples") or [])
    if idx < 0 or idx >= len(samples):
        raise HTTPException(404, "Sample not found")
    samples.pop(idx)
    await db.talent.update_one({"id": tid}, {"$set": {"audio_samples": samples, "updated_at": now_iso()}})
    return {"ok": True, "count": len(samples)}


@api.get("/admin/talent-enquiries")
async def admin_list_talent_enquiries(category: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
    q: Dict[str, Any] = {}
    if category and category in TALENT_CATEGORIES:
        q["category"] = category
    return await db.talent_enquiries.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.put("/admin/talent-enquiries/{eid}")
async def admin_update_talent_enquiry(eid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    existing = await db.talent_enquiries.find_one({"id": eid})
    if not existing:
        raise HTTPException(404, "Enquiry not found")
    updates: Dict[str, Any] = {}
    status_changed = False
    if "status" in data and data["status"] in {"new", "in_progress", "connected", "closed"}:
        if data["status"] != existing.get("status"):
            status_changed = True
        updates["status"] = data["status"]
    if "admin_notes" in data:
        updates["admin_notes"] = str(data["admin_notes"])
    if not updates:
        raise HTTPException(400, "Nothing to update")
    updates["updated_at"] = now_iso()
    await db.talent_enquiries.update_one({"id": eid}, {"$set": updates})
    # Notify the artist on status change
    if status_changed:
        await notify(existing["artist_id"], "talent_enquiry_status", {"talent": existing.get("talent_name", ""), "status": updates["status"].replace("_", " "),
                                                                      "_ref": {"talent_enquiry_id": eid}})
    # Honour the talent's contact-sharing preference when an enquiry is connected
    if status_changed and updates.get("status") == "connected":
        talent = await db.talent.find_one({"id": existing.get("talent_id")})
        pref = (talent or {}).get("contact_preference") or "never_share"
        if pref == "share_directly":
            await db.talent_enquiries.update_one({"id": eid}, {"$set": {"contact_shared": True}})
            await notify(existing["artist_id"], "talent_contact_shared", {"talent": existing.get("talent_name", ""), "phone": (talent or {}).get("phone") or "—",
                                                                          "email": (talent or {}).get("admin_email") or "—", "_ref": {"talent_enquiry_id": eid}})
        elif pref == "ask_each_time" and (talent or {}).get("user_id"):
            await db.talent_contact_requests.insert_one({
                "id": uid(), "enquiry_id": eid, "talent_id": talent["id"], "talent_user_id": talent["user_id"],
                "talent_name": talent.get("name", ""), "artist_id": existing["artist_id"], "artist_name": existing.get("artist_name", ""),
                "status": "pending", "created_at": now_iso(),
            })
            await notify(talent["user_id"], "talent_contact_request", {"artist": existing.get("artist_name") or "An artist", "_ref": {"talent_enquiry_id": eid}})
    return {"ok": True}


# ============ TALENT DIRECTORY — LISTING POPUP, CONSENT & CONTACT PREFERENCES ============

TALENT_TERMS_V1 = """TALENT DIRECTORY — TERMS AND CONSENT

By listing yourself in the Cross Media Talent Directory, you agree that:

1. The details you provide here — your stage name, photo, city, languages, genres, bio, work samples and public profile links — will be shown to signed-in Cross Media artists and labels who are looking for someone to work with.
2. Your phone number, email address and any ID details are never shown on your public listing.
3. Cross Media may contact you on your registered phone number, WhatsApp or email about enquiries received for you, and about your listing.
4. When an artist or label sends an enquiry for you, Cross Media may share your name and contact details with them so they can reach you directly, according to the contact preference you choose below.
5. Any fee, date or term for the work is agreed directly between you and the person who contacts you. Cross Media only makes the introduction. We are not a party to your agreement and we do not take a commission from it.
6. You can pause or remove your listing at any time from My Talent Profile. This stops future enquiries, but it cannot recall contact details already shared with someone.
7. You confirm you are 18 years of age or older, and that the samples, photos and links you upload are your own work or that you have permission to use them."""

CONTACT_PREFERENCES = {"share_directly", "ask_each_time", "never_share"}

POPUP_ROLE_MAP = {
    "lyricist": ["lyricist"],
    "composer": ["music_director"],
    "producer": ["music_director"],
}


async def _seed_talent_terms():
    if await db.talent_terms_versions.find_one({"version": "v1"}):
        return
    await db.talent_terms_versions.insert_one({
        "id": uid(), "version": "v1", "text": TALENT_TERMS_V1,
        "active": True, "created_at": now_iso(),
    })


async def _current_terms() -> Dict:
    doc = await db.talent_terms_versions.find_one({"active": True}, {"_id": 0})
    if not doc:
        return {"id": None, "version": "v1", "text": TALENT_TERMS_V1, "active": True, "created_at": None}
    return doc


@api.get("/talent-terms/current")
async def get_current_terms(user: Dict = Depends(get_current_user)):
    return await _current_terms()


@api.get("/talent-terms/{version}")
async def get_terms_version(version: str, user: Dict = Depends(get_current_user)):
    doc = await db.talent_terms_versions.find_one({"version": version}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Terms version not found")
    return doc


@api.get("/admin/talent-terms")
async def admin_list_terms(user: Dict = Depends(require_role("admin"))):
    return await db.talent_terms_versions.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)


class TermsVersionIn(BaseModel):
    text: str


@api.post("/admin/talent-terms")
async def admin_create_terms_version(data: TermsVersionIn, user: Dict = Depends(require_role("admin"))):
    text = (data.text or "").strip()
    if len(text) < 100:
        raise HTTPException(400, "Terms text too short")
    count = await db.talent_terms_versions.count_documents({})
    version = f"v{count + 1}"
    await db.talent_terms_versions.update_many({}, {"$set": {"active": False}})
    doc = {"id": uid(), "version": version, "text": text, "active": True, "created_at": now_iso(), "created_by": user["id"]}
    await db.talent_terms_versions.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/artist/talent-popup/status")
async def talent_popup_status(user: Dict = Depends(require_role("artist"))):
    dismissals = int(user.get("talent_popup_dismissals") or 0)
    eligible = bool(user.get("talent_listing_consent")) or user.get("auth_provider") == "google"
    listed = await db.talent.find_one({"user_id": user["id"], "status": {"$in": ["pending_review", "live", "rejected"]}})
    return {"show": bool(eligible and not listed and dismissals < 3), "dismissals": dismissals}


@api.post("/artist/talent-popup/dismiss")
async def talent_popup_dismiss(user: Dict = Depends(require_role("artist"))):
    await db.users.update_one({"id": user["id"]}, {"$inc": {"talent_popup_dismissals": 1}, "$set": {"talent_popup_last_dismissed_at": now_iso()}})
    return {"ok": True}


def _popup_categories(roles: List[str], gender: Optional[str]) -> List[str]:
    cats: List[str] = []
    if "singer" in roles:
        g = (gender or "").lower()
        cats.append("female_vocalist" if g == "female" else "male_vocalist" if g == "male" else "vocalist")
    for r in roles:
        for c in POPUP_ROLE_MAP.get(r, []):
            if c not in cats:
                cats.append(c)
    return cats


class TalentListingIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    roles: List[str]
    gender: Optional[str] = None
    stage_name: str
    city: str
    languages: List[str] = []
    genres: List[str] = []
    bio: Optional[str] = None
    instagram: str
    spotify_link: Optional[str] = None
    available: bool = True
    released_songs: List[Dict[str, Any]] = []
    contact_preference: str
    accept_terms: bool
    accept_18plus: bool


@api.post("/artist/talent-directory/listing")
async def create_talent_listing(data: TalentListingIn, request: Request, user: Dict = Depends(require_role("artist"))):
    ensure_account_ready(user, "get listed in the Talent Directory")
    roles = [r for r in (data.roles or []) if r in ("singer", "lyricist", "composer", "producer")]
    if not roles:
        raise HTTPException(400, "Select at least one role")
    if "singer" in roles and not data.gender:
        raise HTTPException(400, "Gender is required for singers")
    if not data.stage_name.strip() or not data.city.strip() or not data.instagram.strip():
        raise HTTPException(400, "Stage name, city and Instagram are required")
    if not data.languages or not data.genres:
        raise HTTPException(400, "Select at least one language and one genre")
    if not data.accept_terms or not data.accept_18plus:
        raise HTTPException(400, "Please accept the terms and confirm you are 18 or older")
    if data.contact_preference not in CONTACT_PREFERENCES:
        raise HTTPException(400, "Choose how we should share your contact details")
    if data.bio and len(data.bio) > 300:
        raise HTTPException(400, "Bio must be 300 characters or fewer")

    terms = await _current_terms()
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown")
    now = now_iso()

    songs = [s for s in (data.released_songs or [])[:3] if (s.get("name") or s.get("link"))]
    cats = _popup_categories(roles, data.gender)
    created_ids = []
    for cat in cats:
        existing = await db.talent.find_one({"user_id": user["id"], "category": cat})
        patch = {
            "name": data.stage_name.strip(),
            "city": data.city.strip(),
            "languages": data.languages,
            "genres": data.genres,
            "bio": (data.bio or "")[:300],
            "instagram": data.instagram.strip(),
            "spotify_link": (data.spotify_link or "").strip(),
            "released_songs": songs,
            "available": bool(data.available),
            "photo_url": _own_talent_photos({"photo_url": user.get("profile_photo")})["photo_url"],
            "consent_listed": True,
            "consent_18plus": True,
            "contact_preference": data.contact_preference,
            "status": "pending_review",
            "active": False,
            "rejection_reason": "",
            "updated_at": now,
        }
        if existing:
            await db.talent.update_one({"id": existing["id"]}, {"$set": patch})
            created_ids.append(existing["id"])
        else:
            doc = {
                "id": uid(), "category": cat, "user_id": user["id"], "source": "self_registered",
                "photos": [], "services": [], "audio_samples": [],
                "phone": user.get("phone", ""), "whatsapp": user.get("whatsapp", ""), "admin_email": user.get("email", ""),
                "created_at": now, **patch,
            }
            await db.talent.insert_one(doc)
            created_ids.append(doc["id"])

    consent_record = {
        "id": uid(), "user_id": user["id"],
        "terms_version": terms.get("version"), "terms_version_id": terms.get("id"),
        "contact_preference": data.contact_preference,
        "accepted_at": now, "ip": ip,
    }
    await db.talent_consents.insert_one(consent_record)
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "talent_directory_consent": {k: v for k, v in consent_record.items() if k not in ("id", "_id")},
        "talent_listing_consent": True,
        "talent_listing_consent_at": now,
        "consent_18plus": True,
        "consent_18plus_at": now,
    }})
    await notify(user, "talent_directory_submitted", {})
    return {"ok": True, "profile_ids": created_ids, "status": "pending_review"}


@api.get("/artist/talent-directory")
async def get_my_listing(user: Dict = Depends(require_role("artist"))):
    consent = user.get("talent_directory_consent")
    terms = await _current_terms()
    return {
        "contact_preference": (consent or {}).get("contact_preference"),
        "consent": consent,
        "current_terms": {"version": terms.get("version"), "created_at": terms.get("created_at"), "text": terms.get("text")},
    }


class PreferenceIn(BaseModel):
    contact_preference: str


@api.put("/artist/talent-directory/preference")
async def update_preference(data: PreferenceIn, request: Request, user: Dict = Depends(require_role("artist"))):
    if data.contact_preference not in CONTACT_PREFERENCES:
        raise HTTPException(400, "Invalid preference")
    now = now_iso()
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown")
    terms = await _current_terms()
    await db.talent_consents.insert_one({
        "id": uid(), "user_id": user["id"], "change": "contact_preference",
        "terms_version": terms.get("version"), "terms_version_id": terms.get("id"),
        "contact_preference": data.contact_preference, "accepted_at": now, "ip": ip,
    })
    await db.users.update_one({"id": user["id"]}, {"$set": {"talent_directory_consent.contact_preference": data.contact_preference}})
    await db.talent.update_many({"user_id": user["id"]}, {"$set": {"contact_preference": data.contact_preference, "updated_at": now}})
    return {"ok": True}


@api.post("/artist/talent-profile/{tid}/photo")
async def upload_talent_photo(tid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("artist"))):
    doc = await db.talent.find_one({"id": tid, "user_id": user["id"]})
    if not doc:
        raise HTTPException(404, "Profile not found")
    ext = (file.filename or "jpg").rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "JPG / PNG / WEBP only")
    body = await file.read()
    if len(body) > 5 * 1024 * 1024:
        raise HTTPException(400, "Max 5MB")
    key = f"talent-photos/{tid}/{uid()}.{ext}"
    await _asyncio.to_thread(put_object, key, body, file.content_type or "image/jpeg")
    await db.talent.update_one({"id": tid}, {"$set": {"photo_storage_key": key, "photo_url": f"/api/talent-photo/{tid}", "updated_at": now_iso()}})
    return {"ok": True, "photo_url": f"/api/talent-photo/{tid}"}


@api.get("/talent-photo/{tid}")
async def get_talent_photo(tid: str, user: Dict = Depends(get_current_user)):
    from fastapi.responses import Response as FastAPIResponse
    doc = await db.talent.find_one({"id": tid})
    if not doc or not doc.get("photo_storage_key"):
        raise HTTPException(404, "No photo")
    data, ct = await _asyncio.to_thread(get_object, doc["photo_storage_key"])
    return FastAPIResponse(content=data, media_type=ct or "image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


@api.get("/artist/talent-contact-requests")
async def my_contact_requests(user: Dict = Depends(require_role("artist"))):
    return await db.talent_contact_requests.find({"talent_user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.post("/artist/talent-contact-requests/{rid}/approve")
async def approve_contact_request(rid: str, user: Dict = Depends(require_role("artist"))):
    req = await db.talent_contact_requests.find_one({"id": rid, "talent_user_id": user["id"]})
    if not req:
        raise HTTPException(404, "Request not found")
    if req.get("status") != "pending":
        raise HTTPException(400, "Already handled")
    talent = await db.talent.find_one({"id": req["talent_id"]})
    await db.talent_contact_requests.update_one({"id": rid}, {"$set": {"status": "approved", "handled_at": now_iso()}})
    await notify(req["artist_id"], "talent_contact_approved", {"talent": req["talent_name"], "phone": (talent or {}).get("phone") or "—",
                                                             "email": (talent or {}).get("admin_email") or "—", "_ref": {"talent_enquiry_id": req.get("enquiry_id")}})
    return {"ok": True}


@api.post("/artist/talent-contact-requests/{rid}/decline")
async def decline_contact_request(rid: str, user: Dict = Depends(require_role("artist"))):
    req = await db.talent_contact_requests.find_one({"id": rid, "talent_user_id": user["id"]})
    if not req:
        raise HTTPException(404, "Request not found")
    if req.get("status") != "pending":
        raise HTTPException(400, "Already handled")
    await db.talent_contact_requests.update_one({"id": rid}, {"$set": {"status": "declined", "handled_at": now_iso()}})
    await notify(req["artist_id"], "talent_contact_declined", {"talent": req["talent_name"], "_ref": {"talent_enquiry_id": req.get("enquiry_id")}})
    return {"ok": True}


@api.get("/admin/creators/pending")
async def admin_pending_creators(user: Dict = Depends(require_role("admin"))):
    docs = await db.users.find(
        {"role": "creator", "verification_status": {"$in": ["pending", "rejected"]}},
        {"_id": 0, "password_hash": 0},
    ).sort("created_at", -1).to_list(500)
    return docs

@api.get("/admin/creators/counts")
async def admin_creator_counts(user: Dict = Depends(require_role("admin"))):
    return {
        "pending": await db.users.count_documents({"role": "creator", "verification_status": "pending"}),
        "verified": await db.users.count_documents({"role": "creator", "verification_status": "verified"}),
        "rejected": await db.users.count_documents({"role": "creator", "verification_status": "rejected"}),
    }

@api.post("/admin/creators/{uid_}/verify")
async def admin_verify_creator(uid_: str, user: Dict = Depends(require_role("admin"))):
    target = await db.users.find_one({"id": uid_, "role": "creator"})
    if not target:
        raise HTTPException(404, "Creator not found")
    card = await db.influencers.find_one({"creator_user_id": uid_}, {"_id": 0})
    if not card:
        raise HTTPException(400, _cat.blocked_msg(["rate not confirmed (accept or agree it in Rate requests first)"]))
    await _cat.approve(db, card, user, now_iso)
    await db.users.update_one({"id": uid_}, {"$set": {"verified_by": user["id"]}})
    return {"ok": True}

@api.post("/admin/creators/{uid_}/reject")
async def admin_reject_creator(uid_: str, data: Dict[str, Any] = None, user: Dict = Depends(require_role("admin"))):
    reason = (data or {}).get("reason", "")
    target = await db.users.find_one({"id": uid_, "role": "creator"})
    if not target:
        raise HTTPException(404, "Creator not found")
    await db.users.update_one(
        {"id": uid_},
        {"$set": {"verification_status": "rejected", "rejection_reason": reason, "reviewed_at": now_iso(), "reviewed_by": user["id"]}},
    )
    await db.influencers.update_many({"creator_user_id": uid_}, {"$set": {"catalogue_status": "declined", "approval": "declined"}})
    await notify(uid_, "creator_rejected", {"reason": reason or "none given"})
    return {"ok": True}

# ============ B2B ENTERPRISE ============
@api.get("/enterprise/requests")
async def enterprise_requests(user: Dict = Depends(require_role("enterprise"))):
    return await db.proposals.find({"email": user["email"]}, {"_id": 0}).sort("created_at", -1).to_list(100)

# ============ ADMIN ============
@api.get("/admin/stats")
async def admin_stats(user: Dict = Depends(require_role("admin"))):
    return {
        "pending_campaigns": await db.campaigns.count_documents({"status": "pending_review"}),
        "total_campaigns": await db.campaigns.count_documents({}),
        "total_influencers": await db.influencers.count_documents({}),
        "active_influencers": await db.influencers.count_documents(_cat.LIVE_Q),
        "total_pages": await db.pages_packages.count_documents({}),
        "open_queries": await db.support_queries.count_documents({"status": {"$in": ["new", "contacted"]}}),
        "withdrawal_requests": await db.payout_requests.count_documents({"status": {"$in": ["requested", "under_review"]}}),
        "total_artists": await db.users.count_documents({"role": "artist"}),
        "total_creators": await db.users.count_documents({"role": "creator"}),
        "total_enterprises": await db.users.count_documents({"role": "enterprise"}),
        "call_requests": await db.enquiries.count_documents({"entry_point": "Request a Call", "call_status": {"$in": ["New", None]}}),
        "proposals": await db.business_enquiries.count_documents({"is_proposal": True, "status": "New"}),
        "creators_need_recheck": await _count_recheck(),
        "creators_pending_approval": await db.users.count_documents({"role": "creator", "approval": "pending"}),
    }


async def _count_recheck() -> int:
    cutoff = await _recheck_cutoff()
    docs = await db.influencers.find({}, {"_id": 0, "created_at": 1, "followers_updated_at": 1, "rate_confirmed_at": 1, "followers_unconfirmed": 1, "rate_unconfirmed": 1}).to_list(5000)
    return sum(1 for d in docs if _staleness(d, cutoff)["needs_recheck"])


@api.get("/admin/creator-staleness")
async def get_staleness(user: Dict = Depends(require_role("admin"))):
    return {"days": await _recheck_days()}


@api.put("/admin/creator-staleness")
async def put_staleness(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    try:
        days = int(data.get("days"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Enter a number of days")
    if not 7 <= days <= 1095:
        raise HTTPException(400, "Choose between 7 and 1,095 days")
    await db.settings.update_one({"id": "creator_staleness"}, {"$set": {"id": "creator_staleness", "days": days, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
    return {"days": days}

@api.get("/admin/users")
async def admin_users(role: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
    q = {"role": role} if role else {}
    return await db.users.find(q, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(500)

@api.get("/admin/rate-review")
async def admin_rate_review(user: Dict = Depends(require_role("admin"))):
    q = {"original_credit_price": {"$exists": True}}
    proj = {"_id": 0, "id": 1, "name": 1, "username": 1, "instagram": 1, "handle": 1, "followers": 1, "photo_url": 1, "profile_image": 1,
            "cost_inr": 1, "original_credit_price": 1, "rate_unconfirmed": 1, "rate_confirmed_at": 1, "rate_confirmed_by_name": 1, "self_confirmed_at": 1,
            "imported_followers": 1, "followers_unconfirmed": 1, "followers_updated_at": 1, "avg_views": 1, "avg_views_updated_at": 1, "posts": 1,
            "imported_posts": 1, "gender": 1, "location": 1, "primary_category": 1,
            "imported_gender": 1, "imported_location": 1, "imported_primary_category": 1}
    items = await _priced(await db.influencers.find(q, proj).sort("followers", -1).to_list(1000))
    total = len(items)
    return {"total": total, "confirmed": sum(1 for i in items if not i.get("rate_unconfirmed") and not i.get("followers_unconfirmed")), "items": items}


@api.post("/admin/rate-review/{iid}/confirm")
async def admin_rate_confirm(iid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    try:
        v = round(float(data.get("cost_inr")), 2)
        f = int(data.get("followers"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Enter both the rupee rate and the real follower count")
    if v <= 0 or f <= 0:
        raise HTTPException(400, "Enter both the rupee rate and the real follower count")
    now = now_iso()
    extra = {}
    for k, cast in (("avg_views", int), ("posts", int)):
        if data.get(k) not in (None, ""):
            try:
                extra[k] = cast(float(data[k]))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k.replace('_', ' ')} must be a number")
    if "avg_views" in extra:
        extra["avg_views_updated_at"] = now
        extra["avg_views_pending"] = None
    for k in ("gender", "location", "primary_category"):
        s = str(data.get(k) or "").strip()[:60]
        if s:
            if k == "gender" and s not in ("Male", "Female"):
                raise HTTPException(400, "Gender must be Male or Female")
            extra[k] = s
    if all(extra.get(k) for k in ("gender", "location", "primary_category")):
        extra["profile_unconfirmed"] = False
    r = await db.influencers.update_one({"id": iid}, {"$set": {**extra, "cost_inr": v, "rate_unconfirmed": False, "rate_confirmed_at": now, "followers": f,
                                                              "followers_unconfirmed": False, "followers_updated_at": now,
                                                              "rate_confirmed_by": user["id"], "rate_confirmed_by_name": user.get("name") or user.get("email"),
                                                              "rate_review": None, "rate_decline_count": 0,
                                                              "updated_at": now}})
    if not r.matched_count:
        raise HTTPException(404, "Creator not found")
    return {"ok": True, "credits": _cr.cost_credits(v, await _cr.rates())}


@api.get("/admin/influencers")
async def admin_influencers(unconfirmed: bool = False, needs_recheck: bool = False, user: Dict = Depends(require_role("admin"))):
    q = {"rate_unconfirmed": True} if unconfirmed else {}
    cutoff = await _recheck_cutoff()
    docs = await _priced(await db.influencers.find({**q, "archived": None}, {"_id": 0}).to_list(1000))
    for d in docs:
        d.update(_staleness(d, cutoff))
    return [d for d in docs if d["needs_recheck"]] if needs_recheck else docs

# ============ Cron: monthly creator recheck email ============
import hmac as _hmac

WEBHOOK_CRON_SECRET = os.environ.get("WEBHOOK_CRON_SECRET", "")
ADMIN_DIGEST_EMAIL = os.environ.get("ADMIN_DIGEST_EMAIL") or os.environ.get("EMAIL_REPLY_TO") or os.environ.get("ADMIN_EMAIL", "")


def _cron_auth_ok(auth_header: str) -> bool:
    if not WEBHOOK_CRON_SECRET or not auth_header:
        return False
    if not auth_header.lower().startswith("bearer "):
        return False
    return _hmac.compare_digest(auth_header.split(" ", 1)[1].strip(), WEBHOOK_CRON_SECRET)


async def _run_stale_digest():
    """Emails the team the creators whose followers or rate are older than the recheck setting."""
    days = await _recheck_days()
    cutoff = await _recheck_cutoff()
    docs = await db.influencers.find({}, {"_id": 0, "name": 1, "handle": 1, "created_at": 1, "followers_updated_at": 1, "rate_confirmed_at": 1,
                                          "followers_unconfirmed": 1, "rate_unconfirmed": 1}).sort("name", 1).to_list(5000)
    day = lambda v: (v or "")[:10] or "never"  # noqa: E731
    stale = []
    for d in docs:
        s = _staleness(d, cutoff)
        if s["needs_recheck"]:
            what = " & ".join(x for x, f in (("Followers", s["followers_stale"]), ("Rate", s["rate_stale"])) if f)
            stale.append({"name": d.get("name", ""), "handle": (d.get("handle") or "").lstrip("@"), "what": what,
                          "followers_on": day(d.get("followers_updated_at") or d.get("created_at")),
                          "rate_on": day(d.get("rate_confirmed_at") or d.get("created_at"))})
    pending = await db.influencers.count_documents({"$or": [{"rate_unconfirmed": True}, {"followers_unconfirmed": True}]})
    if ADMIN_DIGEST_EMAIL:
        await notify({"email": ADMIN_DIGEST_EMAIL, "name": "Team"}, "admin_stale_digest",
                     {"count": len(stale), "days": days, "pending": pending, "_extra_html": stale_rows_html(stale, days)})
    await db.cron_runs.insert_one({
        "id": uid(), "job": "stale-digest",
        "stale_count": len(stale), "total": len(docs),
        "run_at": now_iso(),
    })


@api.post("/cron/stale-digest")
async def cron_stale_digest(request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("Authorization", "")
    if not _cron_auth_ok(auth):
        raise HTTPException(401, "Unauthorized")
    run_id = request.headers.get("X-Webhook-Id") or ""
    if run_id and await db.cron_runs.find_one({"webhook_id": run_id}):
        return {"ok": True, "duplicate": True}
    # Fire-and-forget; ack immediately
    _asyncio.create_task(_run_stale_digest())
    if run_id:
        await db.cron_runs.insert_one({"id": uid(), "webhook_id": run_id, "job": "stale-digest", "queued_at": now_iso()})
    return {"ok": True, "queued": True}


@api.post("/admin/cron/stale-digest/run-now")
async def admin_run_stale_digest_now(user: Dict = Depends(require_role("admin"))):
    """Manual trigger for the monthly recheck email; one send per 5 minutes."""
    since = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    if await db.cron_runs.find_one({"job": "stale-digest", "run_at": {"$gte": since}}):
        raise HTTPException(429, "The recheck email was just sent. Try again in a few minutes.")
    _asyncio.create_task(_run_stale_digest())
    return {"ok": True, "queued": True}


@api.get("/admin/influencers/stats-template")
async def admin_stats_template(user: Dict = Depends(require_role("admin"))):
    """Download an Excel template pre-filled with every influencer's Name + handle.
    Ops fills Followers / Engagement % / Posts and re-uploads via /import-stats."""
    from openpyxl import Workbook
    from fastapi.responses import Response as FastAPIResponse
    wb = Workbook()
    ws = wb.active
    ws.title = "Influencer Stats"
    ws.append(["Name", "Instagram", "Followers", "Avg views", "Posts"])
    docs = await db.influencers.find({}, {"_id": 0, "name": 1, "handle": 1, "followers": 1, "avg_views": 1, "posts": 1}).sort("name", 1).to_list(2000)
    for d in docs:
        ws.append([
            d.get("name", ""),
            d.get("handle") or "",
            d.get("followers") if d.get("followers") is not None else "",
            d.get("avg_views") if d.get("avg_views") is not None else "",
            d.get("posts") if d.get("posts") is not None else "",
        ])
    for col, width in [("A", 28), ("B", 26), ("C", 14), ("D", 16), ("E", 10)]:
        ws.column_dimensions[col].width = width
    buf = _io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return FastAPIResponse(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="influencer-stats-template.xlsx"'},
    )

@api.post("/admin/influencers")
async def admin_add_influencer(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data = _clean_price_input(data)
    if data.get("photo_url"):
        data.update(photo_source="team", photo_updated_at=now_iso(), photo_updated_by=user["id"])
    doc = {"id": uid(), **data, "status": data.get("status", "active"),
           "created_at": now_iso(), "updated_at": now_iso()}
    await db.influencers.insert_one(doc)
    return {"ok": True, "id": doc["id"]}

@api.put("/admin/influencers/{iid}")
async def admin_edit_influencer(iid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data = _clean_price_input(data)
    data["updated_at"] = now_iso()
    data.pop("id", None); data.pop("_id", None)
    await db.influencers.update_one({"id": iid}, {"$set": data})
    return {"ok": True}

@api.delete("/admin/influencers/{iid}")
async def admin_del_influencer(iid: str, user: Dict = Depends(require_role("admin"))):
    raise HTTPException(410, "Use Remove on the creator: it checks history, asks for the handle and keeps a 7-day recycle bin.")

# ============ INFLUENCER BULK IMPORT (Excel + auto-photo) ============

def _handle_from_url(u: str) -> str:
    if not u: return ""
    m = _re.search(r"instagram\.com/([^/?#]+)", str(u))
    return (m.group(1) if m else str(u).strip().lstrip("@")).strip("/")

# Creator photos come only from team or creator uploads (photo_routes); never fetched from Instagram or any social platform.

async def _run_import_job(job_id: str, rows: List[Dict[str, Any]], gender: str, retry: bool = True):
    """Background job: upsert rows, fetch photos, update progress in Mongo."""
    total = len(rows)
    processed = 0; with_photo = 0; with_placeholder = 0
    now = now_iso()
    for row in rows:
        handle = _handle_from_url(row.get("url", ""))
        name = row.get("name", "").strip()
        if not name and not handle:
            processed += 1; continue
        # Idempotency: reuse cached photo if handle unchanged
        existing = await db.influencers.find_one({"handle": handle}) if handle else None
        photo_url = (existing or {}).get("photo_url") or None
        if photo_url:
            with_photo += 1
        else:
            with_placeholder += 1
        # Preserve existing stats; new rows get None (shown as "—") until manually entered.
        ex_followers = (existing or {}).get("followers")
        ex_avg_views = (existing or {}).get("avg_views")
        ex_posts = (existing or {}).get("posts")
        doc = {
            "name": name, "handle": handle, "instagram": handle,
            "username": f"@{handle}" if handle else "",
            "profile_url": row.get("url", ""),
            "gender": gender, "platform": "Instagram",
            "location": (existing or {}).get("location", "Pan India"),
            "primary_category": (existing or {}).get("primary_category", "Music"),
            "followers": ex_followers,
            "avg_views": ex_avg_views,
            "avg_views_updated_at": (existing or {}).get("avg_views_updated_at"),
            "posts": ex_posts,
            "stats_updated_at": (existing or {}).get("stats_updated_at"),
            "verification_status": (existing or {}).get("verification_status", "unverified"),
            "profile_image": photo_url, "photo_url": photo_url,
            "cost_inr": float(row.get("cost") or (existing or {}).get("cost_inr") or 0) or None,
            "status": "active", "updated_at": now_iso(),
        }
        if existing:
            # Profile fields and confirmed rates are owned by Rate Review, not the spreadsheet.
            for k in ("gender", "location", "primary_category"):
                doc.pop(k)
            if existing.get("cost_inr") and not existing.get("rate_unconfirmed"):
                doc.pop("cost_inr")
            await db.influencers.update_one({"id": existing["id"]}, {"$set": doc})
        else:
            doc.update({"id": uid(), "created_at": now_iso(), "source": "bulk_import"})
            await db.influencers.insert_one(doc)
        processed += 1
        if processed % 5 == 0 or processed == total:
            await db.import_jobs.update_one({"id": job_id},
                {"$set": {"processed": processed, "with_photo": with_photo, "with_placeholder": with_placeholder, "updated_at": now_iso()}})
    await db.import_jobs.update_one({"id": job_id},
        {"$set": {"status": "completed", "processed": processed, "with_photo": with_photo,
                  "with_placeholder": with_placeholder, "completed_at": now_iso()}})

@api.post("/admin/influencers/import")
async def admin_import_influencers(
    file: UploadFile = File(...),
    gender: str = Query("Male"),
    replace_existing: bool = Query(False),
    user: Dict = Depends(require_role("admin")),
):
    """Upload Excel (Name, Costing, Instagram Handle). Kicks off async import + photo fetch."""
    from openpyxl import load_workbook
    data = await file.read()
    try:
        wb = load_workbook(_io.BytesIO(data), data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Invalid Excel file: {e}")
    ws = wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        raise HTTPException(400, "Empty spreadsheet")
    header = [str(h or "").strip().lower() for h in all_rows[0]]
    def col_idx(names):
        for i, h in enumerate(header):
            for n in names:
                if n in h:
                    return i
        return None
    ni = col_idx(["name"])
    ci = col_idx(["cost", "price", "rate"])
    hi = col_idx(["instagram", "handle", "profile", "link", "url"])
    if ni is None or hi is None:
        raise HTTPException(400, "Excel must have Name and Instagram Handle columns")
    def to_int(v):
        if v is None: return None
        if isinstance(v, (int, float)): return int(v)
        try: return int(float(str(v).replace(",", "").replace("₹", "").strip()))
        except Exception: return None
    rows: List[Dict[str, Any]] = []
    for r in all_rows[1:]:
        if not r: continue
        name = str(r[ni] or "").strip() if ni is not None else ""
        url = str(r[hi] or "").strip() if hi is not None else ""
        if not name or "instagram.com" not in url.lower():
            continue
        rows.append({"name": name, "cost": to_int(r[ci]) if ci is not None else None, "url": url})
    if not rows:
        raise HTTPException(400, "No usable rows found (need Name + Instagram URL)")
    if replace_existing:
        await db.influencers.delete_many({"$or": [{"gender": gender}, {"imported_gender": gender}], "source": {"$in": ["bulk_import", "male_xlsx_import"]}})
    job_id = uid()
    await db.import_jobs.insert_one({
        "id": job_id, "gender": gender, "total": len(rows), "processed": 0,
        "with_photo": 0, "with_placeholder": 0, "status": "running",
        "created_at": now_iso(), "updated_at": now_iso(), "started_by": user["id"],
    })
    _asyncio.create_task(_run_import_job(job_id, rows, gender))
    return {"job_id": job_id, "total": len(rows), "gender": gender}

@api.get("/admin/influencers/import/{job_id}")
async def admin_import_status(job_id: str, user: Dict = Depends(require_role("admin"))):
    job = await db.import_jobs.find_one({"id": job_id}, {"_id": 0})
    if not job:
        raise HTTPException(404, "Job not found")
    return job

@api.get("/admin/influencers/import-jobs")
async def admin_import_jobs_list(user: Dict = Depends(require_role("admin"))):
    return await db.import_jobs.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

@api.patch("/admin/influencers/{iid}/stats")
async def admin_update_influencer_stats(iid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    """Inline-edit followers / avg_views / posts (full numbers, never K). Sets stats_updated_at."""
    updates: Dict[str, Any] = {}

    def _whole(k):
        v = data.get(k)
        if v in (None, "", "-", "—"):
            return None
        s = str(v).replace(",", "").strip()
        if not _re.fullmatch(r"\d+(\.\d+)?", s):
            raise HTTPException(400, f"{k.replace('_', ' ').capitalize()} must be a number — no letters, spaces or symbols.")
        return int(round(float(s)))
    if "followers" in data:
        updates["followers"] = _whole("followers")
    if "avg_views" in data:
        updates["avg_views"] = _whole("avg_views")
        updates["avg_views_updated_at"] = now_iso()
        updates["avg_views_pending"] = None
    if "posts" in data:
        updates["posts"] = _whole("posts")
    if not updates:
        raise HTTPException(400, "Nothing to update")
    updates["stats_updated_at"] = now_iso()
    if updates.get("followers"):
        updates.update(followers_unconfirmed=False, followers_updated_at=now_iso())
    updates["updated_at"] = now_iso()
    r = await db.influencers.update_one({"id": iid}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Influencer not found")
    return {"ok": True, "stats_updated_at": updates["stats_updated_at"]}


@api.post("/admin/influencers/import-stats")
async def admin_import_influencer_stats(
    file: UploadFile = File(...),
    user: Dict = Depends(require_role("admin")),
):
    """Bulk-update stats via Excel. Match by Instagram handle. Expects columns:
    Instagram (handle or URL), Followers, Engagement (%), Posts. Blank cells are skipped."""
    from openpyxl import load_workbook
    data = await file.read()
    try:
        wb = load_workbook(_io.BytesIO(data), data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Invalid Excel file: {e}")
    ws = wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        raise HTTPException(400, "Empty spreadsheet")
    header = [str(h or "").strip().lower() for h in all_rows[0]]
    def col_idx(names):
        for i, h in enumerate(header):
            for n in names:
                if n in h:
                    return i
        return None
    hi = col_idx(["instagram", "handle", "profile", "link", "url"])
    fi = col_idx(["follower"])
    ei = col_idx(["avg view", "average view", "views"])
    pi = col_idx(["post"])
    if hi is None:
        raise HTTPException(400, "Excel must have an Instagram Handle column")
    if fi is None and ei is None and pi is None:
        raise HTTPException(400, "Need at least one of: Followers / Avg views / Posts columns")

    def parse_num(v, is_float=False):
        if v is None: return None
        s = str(v).strip()
        if not s or s in ("-", "—"): return None
        s = s.replace(",", "").replace("₹", "").replace("%", "").strip()
        try:
            return float(s) if is_float else int(float(s))
        except Exception:
            return None

    ts = now_iso()
    matched = 0
    updated_no_change = 0
    not_found: List[str] = []
    for r in all_rows[1:]:
        if not r: continue
        raw = str(r[hi] or "").strip() if hi is not None else ""
        handle = _handle_from_url(raw).lstrip("@").strip("/").lower()
        if not handle:
            continue
        updates: Dict[str, Any] = {}
        if fi is not None:
            v = parse_num(r[fi])
            if v is not None:
                updates["followers"] = v
        if ei is not None:
            v = parse_num(r[ei])
            if v is not None:
                updates["avg_views"] = v
                updates["avg_views_updated_at"] = now_iso()
        if pi is not None:
            v = parse_num(r[pi])
            if v is not None:
                updates["posts"] = v
        if not updates:
            continue
        updates["stats_updated_at"] = ts
        if updates.get("followers"):
            updates.update(followers_unconfirmed=False, followers_updated_at=ts)
        updates["updated_at"] = ts
        res = await db.influencers.update_one(
            {"handle": {"$regex": f"^{_re.escape(handle)}$", "$options": "i"}},
            {"$set": updates},
        )
        if res.matched_count:
            matched += 1
        else:
            not_found.append(handle)
    return {
        "matched": matched,
        "not_found_count": len(not_found),
        "not_found": not_found[:50],
        "total_rows": len(all_rows) - 1,
    }


# Bulk photo upload lives in photo_batch_routes.py: filename matches are proposals, applied only on confirm.

@api.get("/admin/services")
async def admin_services(user: Dict = Depends(require_role("admin"))):
    return await db.services.find({}, {"_id": 0}).to_list(200)

@api.put("/admin/services/{sid}")
async def admin_update_service(sid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data.pop("id", None); data.pop("_id", None)
    await db.services.update_one({"id": sid}, {"$set": data})
    return {"ok": True}

@api.get("/admin/packages")
async def admin_packages(user: Dict = Depends(require_role("admin"))):
    return await db.credit_packages.find({}, {"_id": 0}).sort("price_inr", 1).to_list(50)

@api.put("/admin/packages/{pid}")
async def admin_update_package(pid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data.pop("id", None); data.pop("_id", None)
    await db.credit_packages.update_one({"id": pid}, {"$set": data})
    return {"ok": True}

@api.post("/admin/campaigns/{cid}/status")
async def admin_campaign_status(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    new_status = data.get("status")
    await db.campaigns.update_one({"id": cid}, {"$set": {"status": new_status}})
    return {"ok": True}

@api.post("/admin/campaigns/{cid}/delivery/{did}")
async def admin_update_delivery(cid: str, did: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    updates = {}
    for k in ("status", "live_link", "date"):
        if k in data:
            updates[f"deliveries.$.{k}"] = data[k]
    if updates:
        await db.campaigns.update_one({"id": cid, "deliveries.id": did}, {"$set": updates})
    return {"ok": True}

@api.get("/admin/withdrawals")
async def admin_withdrawals(user: Dict = Depends(require_role("admin"))):
    return await db.withdrawals.find({}, {"_id": 0}).sort("created_at", -1).to_list(300)

@api.post("/admin/withdrawals/{wid}/status")
async def admin_withdraw_status(wid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    await db.withdrawals.update_one({"id": wid}, {"$set": {"status": data.get("status")}})
    return {"ok": True}

@api.get("/admin/proposals")
async def admin_proposals(user: Dict = Depends(require_role("admin"))):
    return await db.proposals.find({}, {"_id": 0}).sort("created_at", -1).to_list(300)

@api.get("/admin/queries")
async def admin_queries(user: Dict = Depends(require_role("admin"))):
    return await db.queries.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)

@api.post("/admin/queries/{qid}/status")
async def admin_query_status(qid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    await db.queries.update_one({"id": qid}, {"$set": {"status": data.get("status")}})
    return {"ok": True}

# ============ SUCCESS STORIES (HOMEPAGE TESTIMONIALS) ============
@api.get("/success-stories")
async def list_stories():
    return await db.success_stories.find({"active": True}, {"_id": 0}).sort("order", 1).to_list(50)

@api.get("/admin/success-stories")
async def admin_list_stories(user: Dict = Depends(require_role("admin"))):
    return await db.success_stories.find({}, {"_id": 0}).sort("order", 1).to_list(100)

@api.post("/admin/success-stories")
async def admin_add_story(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    n = await db.success_stories.count_documents({})
    doc = {"id": uid(), "active": True, "order": n, **data, "created_at": now_iso()}
    await db.success_stories.insert_one(doc)
    return {"ok": True, "id": doc["id"]}

@api.put("/admin/success-stories/{sid}")
async def admin_edit_story(sid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data.pop("id", None); data.pop("_id", None)
    await db.success_stories.update_one({"id": sid}, {"$set": data})
    return {"ok": True}

@api.delete("/admin/success-stories/{sid}")
async def admin_delete_story(sid: str, user: Dict = Depends(require_role("admin"))):
    await db.success_stories.delete_one({"id": sid})
    return {"ok": True}


# ============ ADMIN UPLOAD (Object Storage) ============
_ALLOWED_VIDEO_MIME = {"video/mp4", "video/webm", "video/quicktime", "video/x-m4v"}
_MAX_UPLOAD_BYTES = 250 * 1024 * 1024  # 250 MB
DRAFT_TYPES = {"mp4": "video/mp4", "mov": "video/quicktime", "m4v": "video/x-m4v", "webm": "video/webm", "mkv": "video/x-matroska", "avi": "video/x-msvideo",
               "3gp": "video/3gpp", "pdf": "application/pdf", "doc": "application/msword",
               "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "heic": "image/heic"}
DRAFT_ACCEPT = "MP4, MOV, M4V, WEBM, MKV, AVI, 3GP, PDF, DOC, DOCX, JPG, PNG and HEIC"
_VIDEO_EXT = {"mp4", "mov", "m4v", "webm", "mkv", "avi", "3gp"}


def _human_size(n: int) -> str:
    return f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{max(1, round(n / 1024 ** 2))} MB"


def _sniff_ok(head: bytes, ext: str) -> bool:
    """Check the real file contents, not just the name."""
    if ext in ("mp4", "mov", "m4v", "3gp"):
        return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot")
    if ext in ("webm", "mkv"):
        return head[:4] == b"\x1a\x45\xdf\xa3"
    if ext == "avi":
        return head[:4] == b"RIFF" and head[8:12] == b"AVI "
    if ext == "pdf":
        return head[:5] == b"%PDF-"
    if ext == "doc":
        return head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    if ext == "docx":
        return head[:4] == b"PK\x03\x04"
    if ext in ("jpg", "jpeg"):
        return head[:3] == b"\xff\xd8\xff"
    if ext == "png":
        return head[:8] == b"\x89PNG\r\n\x1a\n"
    if ext == "heic":
        return head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis", b"hevc")
    return False


async def _log_rejection(user: Dict, name: str, size: Optional[int], ext: str, reason: str, where: str):
    await db.upload_rejections.insert_one({"id": uid(), "user_id": user["id"], "user_name": user.get("name"), "role": user.get("role"),
                                           "file_name": (name or "")[:200], "size": size, "ext": ext, "reason": reason, "where": where, "at": now_iso()})


class RejectIn(BaseModel):
    file_name: str = ""
    size: Optional[int] = None
    reason: str


@api.post("/uploads/rejected")
async def log_client_rejection(data: RejectIn, user: Dict = Depends(require_role("creator", "admin"))):
    """The browser refuses too-big or wrong-type files before sending them; we still record them."""
    if data.reason not in ("too_large", "bad_format"):
        raise HTTPException(400, "Unknown reason")
    ext = (data.file_name or "").rsplit(".", 1)[-1].lower() if "." in (data.file_name or "") else ""
    await _log_rejection(user, data.file_name, data.size, ext, data.reason, "browser")
    return {"ok": True}


@api.get("/admin/upload-rejections")
async def upload_rejections(days: int = 14, user: Dict = Depends(require_role("admin"))):
    since = (datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))).isoformat()
    rows = await db.upload_rejections.find({"at": {"$gte": since}}, {"_id": 0}).sort("at", -1).to_list(5000)
    big = [r for r in rows if r["reason"] == "too_large"]
    return {"since": since, "total": len(rows), "too_large": len(big), "bad_format": sum(1 for r in rows if r["reason"] == "bad_format"),
            "too_large_sizes": sorted(r.get("size") or 0 for r in big), "rows": rows}


async def _ingest_draft_media(file: UploadFile, user: Dict) -> Dict:
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in DRAFT_TYPES:
        await _log_rejection(user, name, None, ext, "bad_format", "server")
        raise HTTPException(400, f"We accept {DRAFT_ACCEPT}. This file is {'.' + ext if ext else 'not a recognised type'}.")
    chunks, size, head = bytearray(), 0, b""
    while True:
        part = await file.read(1024 * 1024)
        if not part:
            break
        size += len(part)
        if not head:
            head = bytes(part[:16])
        if size <= _MAX_UPLOAD_BYTES:
            chunks += part
    if size > _MAX_UPLOAD_BYTES:
        await _log_rejection(user, name, size, ext, "too_large", "server")
        raise HTTPException(413, f"This file is {_human_size(size)}. The limit is {_human_size(_MAX_UPLOAD_BYTES)}.")
    if not size or not _sniff_ok(head, ext):
        await _log_rejection(user, name, size, ext, "bad_format", "server")
        raise HTTPException(400, f"This file is named .{ext} but it is not a real {ext.upper()} file. Export it again from your phone or editor and upload that.")
    return {"data": bytes(chunks), "ext": "jpg" if ext == "jpeg" else ext, "ct": DRAFT_TYPES[ext], "size": size}


@api.post("/creator/upload/draft-media")
async def creator_upload_draft_media(file: UploadFile = File(...), user: Dict = Depends(require_role("creator"))):
    return await _store_draft_media(file, user)


@api.post("/admin/upload/video")
async def admin_upload_video(file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    return await _store_draft_media(file, user)


async def _store_draft_media(file: UploadFile, user: Dict) -> Dict:
    m = await _ingest_draft_media(file, user)
    data, ext, ct = m["data"], m["ext"], m["ct"]
    file_id = uid()
    path = f"{STORAGE_APP}/uploads/{user['id']}/{file_id}.{ext}"
    try:
        result = await _asyncio.to_thread(put_object, path, data, ct)
    except Exception:
        logger.exception("Draft media upload failed while saving to storage")
        raise HTTPException(502, "Your file reached us but could not be saved to storage. Nothing was submitted. Please try again in a minute.")
    if ext not in _VIDEO_EXT:
        await db.uploads.insert_one({"id": file_id, "storage_path": result["path"], "original_filename": file.filename, "content_type": ct, "size": m["size"],
                                     "uploaded_by": user["id"], "is_deleted": False, "kind": "draft_media", "created_at": now_iso()})
        return {"id": file_id, "url": f"/api/files/{result['path']}", "poster_url": None, "size": m["size"], "content_type": ct}

    # Auto-extract a poster frame with ffmpeg (best-effort — video row still saves even if this fails)
    poster_url = None
    poster_storage_path = None
    import tempfile, subprocess
    try:
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as vfile:
            vfile.write(data); vsrc = vfile.name
        pfile = vsrc.rsplit(".", 1)[0] + "_poster.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "00:00:01.0", "-i", vsrc,
             "-frames:v", "1", "-update", "1", "-vf", "scale=800:-1",
             "-q:v", "4", pfile],
            capture_output=True, timeout=30,
        )
        try:
            with open(pfile, "rb") as pf:
                poster_bytes = pf.read()
            if poster_bytes:
                poster_storage_path = f"{STORAGE_APP}/uploads/{user['id']}/{file_id}_poster.jpg"
                p_result = put_object(poster_storage_path, poster_bytes, "image/jpeg")
                poster_storage_path = p_result["path"]
                poster_url = f"/api/files/{poster_storage_path}"
                await db.uploads.insert_one({
                    "id": uid(), "storage_path": poster_storage_path,
                    "original_filename": f"{file_id}_poster.jpg",
                    "content_type": "image/jpeg", "size": len(poster_bytes),
                    "uploaded_by": user["id"], "is_deleted": False,
                    "kind": "poster", "video_id": file_id, "created_at": now_iso(),
                })
        finally:
            for f_ in (vsrc, pfile):
                try: os.unlink(f_)
                except Exception: pass
    except Exception as e:
        logger.warning("Poster extraction failed: %s", e)

    doc = {
        "id": file_id,
        "storage_path": result["path"],
        "original_filename": file.filename,
        "content_type": ct,
        "size": result.get("size", len(data)),
        "poster_storage_path": poster_storage_path,
        "uploaded_by": user["id"],
        "is_deleted": False,
        "created_at": now_iso(),
    }
    await db.uploads.insert_one(doc)
    return {"id": file_id, "url": f"/api/files/{result['path']}",
            "poster_url": poster_url,
            "size": doc["size"], "content_type": ct}


@api.get("/files/{path:path}")
async def serve_file(path: str):
    record = await db.uploads.find_one({"storage_path": path, "is_deleted": False}, {"_id": 0})
    if not record:
        raise HTTPException(404, "File not found")
    try:
        data, ct = get_object(path)
    except Exception:
        raise HTTPException(404, "File missing in storage")
    return Response(content=data, media_type=record.get("content_type", ct),
                    headers={"Cache-Control": "public, max-age=31536000, immutable",
                             "Accept-Ranges": "bytes"})


# ============ FREE SERVICES HUB ============
FREE_SERVICE_TYPES = ["distribution", "expert_talk", "media_pitching"]
FREE_SERVICE_STATUSES = ["new", "in_progress", "completed", "closed"]
DEFAULT_FREE_CONFIG = {
    "distribution_terms": "By requesting free distribution you confirm that you hold 100% of the master and publishing rights to this work, or have the authority to distribute on behalf of all rights holders. Cross Media keeps 0% of your royalties — payouts go directly to your account from each platform.",
    "expert_talk_response_time": "Our team usually responds within 48 hours on the contact method you choose.",
    "media_pitching_note": "Pitching is free. Media coverage depends on editorial interest and cannot be guaranteed.",
    "legal_disclaimer": "These templates are provided for general guidance only and are not legal advice. Please have a qualified lawyer review any agreement before signing.",
    "audit_promise": "You will receive a written report covering profile presentation, content consistency, audience engagement, release strategy and next steps.",
    "legal_consult_disclaimer": "Cross Media connects you with an independent qualified lawyer. Cross Media is not a law firm and does not provide legal advice. The lawyer-client relationship is between you and the lawyer.",
}

def _pretty_free_type(t: str) -> str:
    return {
        "distribution": "Distribution",
        "expert_talk": "Expert Talk",
        "media_pitching": "Media Pitching",
        "artist_audit": "Free Artist Audit",
        "legal_help": "Legal Consultation",
        "legal_consultation": "Legal Consultation",
    }.get(t, t.replace("_", " ").title())


async def _get_free_config() -> Dict[str, Any]:
    doc = await db.free_service_config.find_one({"_id": "singleton"})
    if not doc:
        doc = {"_id": "singleton", **DEFAULT_FREE_CONFIG}
        await db.free_service_config.insert_one(doc)
    out = {k: v for k, v in doc.items() if k != "_id"}
    for k, v in DEFAULT_FREE_CONFIG.items():
        out.setdefault(k, v)
    return out


class FreeRequestIn(BaseModel):
    request_type: str
    payload: Dict[str, Any] = {}


class FreeRequestUpdateIn(BaseModel):
    status: Optional[str] = None
    admin_notes: Optional[str] = None
    assignee: Optional[str] = None
    close_reason: Optional[str] = None


class LegalTemplateIn(BaseModel):
    category: str
    title: str
    description: Optional[str] = ""
    format: Optional[str] = "pdf"
    order: Optional[int] = 100


@api.get("/free-services/config")
async def free_services_config_read(user: Dict = Depends(get_current_user)):
    return await _get_free_config()


@api.get("/free-services/requests")
async def artist_list_free_requests(user: Dict = Depends(require_role("artist"))):
    rows = await db.free_service_requests.find({"artist_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [_et_public(r) for r in rows]


@api.get("/free-services/requests/{rid}")
async def artist_get_free_request(rid: str, user: Dict = Depends(require_role("artist"))):
    r = await db.free_service_requests.find_one({"id": rid, "artist_id": user["id"]}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Request not found")
    return r


DEFAULT_DIST_PLATFORMS = [
    {"key": "spotify", "name": "Spotify"},
    {"key": "apple_music", "name": "Apple Music"},
    {"key": "youtube_music", "name": "YouTube Music"},
    {"key": "jiosaavn", "name": "JioSaavn"},
    {"key": "gaana", "name": "Gaana"},
    {"key": "amazon_music", "name": "Amazon Music"},
    {"key": "ig_fb_audio", "name": "Instagram / Facebook audio"},
]
DIST_PLATFORM_STATUSES = ["not_started", "in_review", "delivered", "live", "rejected"]


async def _audit_snapshot(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Best-effort public snapshot via oEmbed (YouTube + Spotify). IG needs a scraper key so we just echo the handle."""
    snap: Dict[str, Any] = {}
    ua = "Mozilla/5.0 (X11; Linux x86_64) CrossMedia-Audit"
    async with httpx.AsyncClient(timeout=8, headers={"User-Agent": ua}) as c:
        yt = str(payload.get("youtube") or "").strip()
        if yt:
            try:
                r = await c.get("https://www.youtube.com/oembed", params={"url": yt, "format": "json"})
                if r.status_code == 200:
                    j = r.json()
                    snap["youtube"] = {"title": j.get("title"), "author_name": j.get("author_name"), "thumbnail_url": j.get("thumbnail_url"), "url": yt}
            except Exception:
                pass
        sp = str(payload.get("spotify") or "").strip()
        if sp:
            try:
                r = await c.get("https://open.spotify.com/oembed", params={"url": sp})
                if r.status_code == 200:
                    j = r.json()
                    snap["spotify"] = {"title": j.get("title"), "thumbnail_url": j.get("thumbnail_url"), "url": sp}
            except Exception:
                pass
        ig = str(payload.get("instagram") or "").strip()
        if ig:
            handle = _norm_ig_handle(ig) or ig.lstrip("@")
            snap["instagram"] = {"handle": handle, "url": f"https://instagram.com/{handle}", "stats_available": False, "note": "Follower stats require a scraper key."}
    snap["captured_at"] = now_iso()
    return snap


@api.post("/free-services/requests")
async def artist_create_free_request(data: FreeRequestIn, user: Dict = Depends(require_role("artist"))):
    if data.request_type not in FREE_SERVICE_TYPES:
        raise HTTPException(400, "Invalid request_type")
    dup = await db.free_service_requests.find_one({
        "artist_id": user["id"],
        "request_type": data.request_type,
        "status": {"$in": ["new", "in_progress"]},
    })
    if dup:
        raise HTTPException(409, "Your request is already in progress. We will follow up soon.")
    now = now_iso()
    payload = data.payload or {}
    credits_paid = 0
    if data.request_type == "distribution":
        payload["platforms"] = await _dstores.release_platforms()
    if data.request_type == "legal_consultation":
        pricing_doc = await db.settings.find_one({"id": "pricing"}, {"_id": 0}) or {}
        credits_needed = _cr.cost_credits(pricing_doc.get("legal_consult_cost_inr"), await _cr.rates())
        if credits_needed is None:
            raise HTTPException(404, "Legal Consultation isn't available right now.")
        wallet = await db.artist_wallets.find_one({"user_id": user["id"]})
        have = (wallet or {}).get("purchased_credits", 0)
        if have < credits_needed:
            raise HTTPException(402, f"You need {credits_needed - have} more credits.")
        await db.artist_wallets.update_one({"user_id": user["id"]}, {"$inc": {"purchased_credits": -credits_needed}})
        credits_paid = credits_needed
    doc = {
        "id": uid(),
        "artist_id": user["id"],
        "artist_name": user.get("name"),
        "artist_email": user.get("email"),
        "artist_phone": user.get("phone") or user.get("whatsapp"),
        "request_type": data.request_type,
        "status": "new",
        "payload": payload,
        "credits_paid": credits_paid,
        "lawyer_name": "",
        "lawyer_contact": "",
        "refund_reason": "",
        "documents": [],
        "admin_notes": "",
        "assignee": "",
        "close_reason": "",
        "report_key": "",
        "report_file_name": "",
        "created_at": now,
        "updated_at": now,
        "status_history": [{"status": "new", "at": now, "by": user["id"]}],
    }
    await db.free_service_requests.insert_one(doc)
    if credits_paid:
        await db.wallet_transactions.insert_one({
            "id": uid(), "user_id": user["id"], "type": "debit",
            "amount": credits_paid, "reason": "Legal Consultation",
            "request_id": doc["id"], "at": now,
        })
    await notify(user, "service_request_received", {"service": _pretty_free_type(data.request_type)})
    if data.request_type == "artist_audit":
        async def _snap_task():
            try:
                snap = await _audit_snapshot(payload)
                await db.free_service_requests.update_one({"id": doc["id"]}, {"$set": {"payload.snapshot": snap, "updated_at": now_iso()}})
            except Exception:
                logging.exception("audit snapshot failed")
        _asyncio.create_task(_snap_task())
    return {k: v for k, v in doc.items() if k != "_id"}


class PlatformUpdateIn(BaseModel):
    key: str
    status: Optional[str] = None
    live_url: Optional[str] = None


@api.put("/admin/free-services/requests/{rid}/platform")
async def admin_update_dist_platform(rid: str, data: PlatformUpdateIn, user: Dict = Depends(require_role("admin"))):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r or r.get("request_type") != "distribution":
        raise HTTPException(404, "Distribution request not found")
    if data.status is not None and data.status not in DIST_PLATFORM_STATUSES:
        raise HTTPException(400, "Invalid platform status")
    platforms = (r.get("payload") or {}).get("platforms") or []
    matched = False
    for p in platforms:
        if p.get("key") == data.key:
            if data.status is not None:
                if p.get("status") == "live" and data.status != "live" and r.get("dist_status") == "live":
                    p["slipped"] = {"to": data.status, "at": now_iso(), "by": user.get("name")}
                if data.status == "live":
                    p.pop("slipped", None)
                p["status"] = data.status
            if data.live_url is not None: p["live_url"] = data.live_url
            p["updated_at"] = now_iso()
            matched = True
            break
    if not matched:
        raise HTTPException(404, "Platform not found in this request")
    await db.free_service_requests.update_one({"id": rid}, {"$set": {"payload.platforms": platforms, "updated_at": now_iso()}})
    return {"ok": True, "platforms": platforms}


@api.get("/free-services/legal-templates")
async def artist_list_legal_templates(user: Dict = Depends(require_role("artist"))):
    return await db.legal_templates.find({"hidden": {"$ne": True}}, {"_id": 0}).sort([("order", 1), ("created_at", 1)]).to_list(500)


@api.get("/free-services/legal-templates/{tid}/download")
async def artist_download_legal_template(tid: str, user: Dict = Depends(require_role("artist"))):
    t = await db.legal_templates.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("hidden"):
        raise HTTPException(404, "Template not found")
    key = t.get("storage_key")
    if not key:
        raise HTTPException(404, "Template file not uploaded yet")
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        logging.exception("legal template fetch failed")
        raise HTTPException(500, "Download failed")
    fname = t.get("file_name") or f"{t.get('title', 'template')}.{t.get('format', 'pdf')}"
    return FastAPIResponse(
        content=data,
        media_type=ct or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@api.get("/free-services/requests/{rid}/report")
async def artist_download_audit_report(rid: str, user: Dict = Depends(require_role("artist"))):
    r = await db.free_service_requests.find_one({"id": rid, "artist_id": user["id"]}, {"_id": 0})
    if not r or not r.get("report_key"):
        raise HTTPException(404, "Report not available")
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, r["report_key"])
    except Exception:
        logging.exception("audit report fetch failed")
        raise HTTPException(500, "Download failed")
    fname = r.get("report_file_name") or "artist-audit-report.pdf"
    return FastAPIResponse(
        content=data,
        media_type=ct or "application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---- Admin: free service requests queue ----
@api.get("/admin/free-services/requests")
async def admin_list_free_requests(
    type: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    user: Dict = Depends(require_role("admin")),
):
    q: Dict[str, Any] = {"request_type": {"$ne": "expert_talk"}}
    if type and type != "expert_talk":
        q["request_type"] = type
    if status_filter:
        q["status"] = status_filter
    return await db.free_service_requests.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.get("/admin/free-services/counts")
async def admin_free_counts(user: Dict = Depends(require_role("admin"))):
    out: Dict[str, Any] = {"by_type_open": {}, "by_status": {}, "total": 0}
    for t in FREE_SERVICE_TYPES:
        out["by_type_open"][t] = await db.free_service_requests.count_documents({
            "request_type": t, "status": {"$in": ["new", "in_progress"]},
        })
    for s in FREE_SERVICE_STATUSES:
        out["by_status"][s] = await db.free_service_requests.count_documents({"status": s})
    out["total"] = await db.free_service_requests.count_documents({})
    return out


@api.put("/admin/free-services/requests/{rid}")
async def admin_update_free_request(rid: str, data: FreeRequestUpdateIn, user: Dict = Depends(require_role("admin"))):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r:
        raise HTTPException(404, "Request not found")
    updates: Dict[str, Any] = {"updated_at": now_iso()}
    notify_msg: Optional[str] = None
    if data.status is not None:
        if data.status not in FREE_SERVICE_STATUSES:
            raise HTTPException(400, "Invalid status")
        if data.status != r.get("status"):
            updates["status"] = data.status
            history = r.get("status_history") or []
            history.append({"status": data.status, "at": now_iso(), "by": user["id"]})
            updates["status_history"] = history
            notify_msg = data.status.replace('_', ' ')
    if data.admin_notes is not None:
        updates["admin_notes"] = data.admin_notes
    if data.assignee is not None:
        updates["assignee"] = data.assignee
    if data.close_reason is not None:
        updates["close_reason"] = data.close_reason
    await db.free_service_requests.update_one({"id": rid}, {"$set": updates})
    if notify_msg:
        await notify(r["artist_id"], "service_request_update", {"service": _pretty_free_type(r["request_type"]), "status": notify_msg})
    return await db.free_service_requests.find_one({"id": rid}, {"_id": 0})


MAX_FREE_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


@api.post("/admin/free-services/requests/{rid}/file")
async def admin_upload_free_file(rid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r:
        raise HTTPException(404, "Request not found")
    fname = file.filename or "report.pdf"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "pdf"
    if ext not in ("pdf", "docx", "png", "jpg", "jpeg"):
        raise HTTPException(400, "Only pdf/docx/png/jpg are supported")
    ct = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    }[ext]
    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 512)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_FREE_UPLOAD_BYTES:
            raise HTTPException(400, f"File too large (max {MAX_FREE_UPLOAD_BYTES // (1024 * 1024)} MB)")
    key = f"free-services/{rid}/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, bytes(chunks), ct)
    except Exception:
        logging.exception("free service upload failed")
        raise HTTPException(500, "Upload failed")
    await db.free_service_requests.update_one({"id": rid}, {"$set": {
        "report_key": key, "report_file_name": fname, "updated_at": now_iso(),
    }})
    await notify(r["artist_id"], "service_report_ready", {"service": _pretty_free_type(r["request_type"])})
    return {"ok": True, "report_key": key, "report_file_name": fname}


@api.post("/free-services/requests/{rid}/documents")
async def artist_upload_legal_doc(rid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("artist"))):
    r = await db.free_service_requests.find_one({"id": rid, "artist_id": user["id"]})
    if not r or r.get("request_type") != "legal_consultation":
        raise HTTPException(404, "Request not found")
    existing = r.get("documents") or []
    if len(existing) >= 3:
        raise HTTPException(400, "Maximum 3 documents allowed")
    fname = file.filename or "document.pdf"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "pdf"
    if ext not in ("pdf", "docx"):
        raise HTTPException(400, "Only PDF/DOCX allowed")
    ct = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[ext]
    body = await file.read()
    if len(body) > 10 * 1024 * 1024:
        raise HTTPException(400, "Document too large (max 10 MB)")
    key = f"free-services/{rid}/docs/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, body, ct)
    except Exception:
        logging.exception("legal doc upload failed")
        raise HTTPException(500, "Upload failed")
    existing.append({"key": key, "name": fname, "size": len(body), "uploaded_at": now_iso()})
    await db.free_service_requests.update_one({"id": rid}, {"$set": {"documents": existing, "updated_at": now_iso()}})
    return {"ok": True, "documents": existing}


@api.get("/free-services/requests/{rid}/documents/{idx}")
async def artist_get_legal_doc(rid: str, idx: int, user: Dict = Depends(get_current_user)):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r:
        raise HTTPException(404, "Request not found")
    if user["id"] != r.get("artist_id") and user.get("role") != "admin":
        raise HTTPException(403, "Not allowed")
    docs = r.get("documents") or []
    if idx < 0 or idx >= len(docs):
        raise HTTPException(404, "Document not found")
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, docs[idx]["key"])
    except Exception:
        raise HTTPException(500, "Fetch failed")
    return FastAPIResponse(content=data, media_type=ct or "application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{docs[idx]["name"]}"'})


@api.put("/admin/free-services/requests/{rid}/lawyer")
async def admin_set_lawyer(rid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r or r.get("request_type") != "legal_consultation":
        raise HTTPException(404, "Legal consultation not found")
    patch = {"updated_at": now_iso()}
    if "lawyer_name" in (data or {}): patch["lawyer_name"] = str(data["lawyer_name"] or "")
    if "lawyer_contact" in (data or {}): patch["lawyer_contact"] = str(data["lawyer_contact"] or "")
    await db.free_service_requests.update_one({"id": rid}, {"$set": patch})
    return {"ok": True}


@api.post("/admin/free-services/requests/{rid}/refund")
async def admin_refund_legal(rid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    r = await db.free_service_requests.find_one({"id": rid})
    if not r or r.get("request_type") != "legal_consultation":
        raise HTTPException(404, "Legal consultation not found")
    reason = str((data or {}).get("reason") or "").strip()
    if not reason:
        raise HTTPException(400, "Refund reason required")
    amount = int(r.get("credits_paid") or 0)
    if amount <= 0:
        raise HTTPException(400, "Nothing to refund")
    if r.get("refunded"):
        raise HTTPException(400, "Already refunded")
    await db.artist_wallets.update_one({"user_id": r["artist_id"]}, {"$inc": {"purchased_credits": amount}})
    await db.wallet_transactions.insert_one({
        "id": uid(), "user_id": r["artist_id"], "type": "credit",
        "amount": amount, "reason": f"Legal Consultation refund — {reason}",
        "request_id": rid, "at": now_iso(),
    })
    await db.free_service_requests.update_one({"id": rid}, {"$set": {
        "refunded": True, "refund_reason": reason, "status": "closed", "close_reason": f"Refunded: {reason}", "updated_at": now_iso(),
    }})
    await notify(r["artist_id"], "legal_refund", {"credits": amount, "reason": reason})
    return {"ok": True, "refunded": amount}


@api.get("/admin/free-services/config")
async def admin_get_free_config(user: Dict = Depends(require_role("admin"))):
    return await _get_free_config()


@api.put("/admin/free-services/config")
async def admin_update_free_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = set(DEFAULT_FREE_CONFIG.keys())
    updates = {k: v for k, v in (data or {}).items() if k in allowed and isinstance(v, str)}
    if not updates:
        raise HTTPException(400, "No valid fields")
    await db.free_service_config.update_one({"_id": "singleton"}, {"$set": updates}, upsert=True)
    return await _get_free_config()


# ---- Admin: legal templates library ----
@api.get("/admin/free-services/legal-templates")
async def admin_list_legal_templates(user: Dict = Depends(require_role("admin"))):
    return await db.legal_templates.find({}, {"_id": 0}).sort([("order", 1), ("created_at", 1)]).to_list(500)


@api.post("/admin/free-services/legal-templates")
async def admin_create_legal_template(data: LegalTemplateIn, user: Dict = Depends(require_role("admin"))):
    doc = {
        "id": uid(),
        "category": data.category.strip(),
        "title": data.title.strip(),
        "description": (data.description or "").strip(),
        "format": (data.format or "pdf").lower(),
        "order": data.order or 100,
        "hidden": False,
        "storage_key": "", "file_name": "", "size": 0,
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await db.legal_templates.insert_one(doc)
    return {k: v for k, v in doc.items() if k != "_id"}


@api.put("/admin/free-services/legal-templates/{tid}")
async def admin_update_legal_template(tid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"category", "title", "description", "format", "order", "hidden"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    updates["updated_at"] = now_iso()
    r = await db.legal_templates.update_one({"id": tid}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Template not found")
    return await db.legal_templates.find_one({"id": tid}, {"_id": 0})


@api.delete("/admin/free-services/legal-templates/{tid}")
async def admin_delete_legal_template(tid: str, user: Dict = Depends(require_role("admin"))):
    await db.legal_templates.delete_one({"id": tid})
    return {"ok": True}


@api.post("/admin/free-services/legal-templates/{tid}/upload")
async def admin_upload_legal_template_file(tid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    t = await db.legal_templates.find_one({"id": tid})
    if not t:
        raise HTTPException(404, "Template not found")
    fname = file.filename or "template.pdf"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "pdf"
    if ext not in ("pdf", "docx"):
        raise HTTPException(400, "Only pdf/docx allowed")
    ct = {"pdf": "application/pdf",
          "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[ext]
    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 512)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > MAX_FREE_UPLOAD_BYTES:
            raise HTTPException(400, f"File too large (max {MAX_FREE_UPLOAD_BYTES // (1024 * 1024)} MB)")
    key = f"legal-templates/{tid}/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, bytes(chunks), ct)
    except Exception:
        logging.exception("legal template upload failed")
        raise HTTPException(500, "Upload failed")
    await db.legal_templates.update_one({"id": tid}, {"$set": {
        "storage_key": key, "file_name": fname, "size": len(chunks), "format": ext, "updated_at": now_iso(),
    }})
    return {"ok": True, "storage_key": key, "file_name": fname, "size": len(chunks)}


# ============ BRAND COLLABS ============
BRAND_CAMPAIGN_STATUSES = ["draft", "open", "closed", "completed"]
BRAND_APP_STATUSES = ["applied", "shortlisted", "selected", "not_selected", "completed"]
BRAND_DELIVERABLES = ["Instagram Story", "Instagram Post", "Instagram Reel", "YouTube Video", "YouTube Short", "Facebook Post", "Event Appearance"]
BRAND_COMPENSATION_TYPES = ["Paid in INR", "Barter — product", "Credits", "Paid + Barter"]
DEFAULT_BRAND_COLLAB_CONFIG = {
    "locked": True,
    "unlocked_at": None,
    "teaser_headline": "Brand Collaborations — Coming Soon",
    "teaser_body": "Cross Media is bringing top brands to run paid + barter campaigns with our artists. Get notified the moment this opens up, and be first in line for the launch cohort.",
}


async def _brand_config():
    doc = await db.brand_collab_config.find_one({"_id": "singleton"})
    if not doc:
        doc = {"_id": "singleton", **DEFAULT_BRAND_COLLAB_CONFIG}
        await db.brand_collab_config.insert_one(doc)
    out = {k: v for k, v in doc.items() if k != "_id"}
    for k, v in DEFAULT_BRAND_COLLAB_CONFIG.items():
        out.setdefault(k, v)
    return out


def _brand_public_view(camp: Dict[str, Any]) -> Dict[str, Any]:
    """Strip brand contact details + hide brand name if flag set."""
    d = {k: v for k, v in camp.items() if k not in ("_id", "brand_contact")}
    if d.get("hide_brand_name"):
        d["brand_name"] = f"A leading {d.get('brand_category') or 'brand'} brand"
    return d


def _check_eligibility(user: Dict[str, Any], elig: Dict[str, Any], app_declared: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return {eligible: bool, reasons: [str]}. app_declared may override followers when supplied."""
    reasons: List[str] = []
    elig = elig or {}
    user_roles = set(user.get("artist_roles") or [])
    followers = int((app_declared or {}).get("followers") or 0)
    subs = int((app_declared or {}).get("subscribers") or 0)
    min_fol = int(elig.get("min_followers") or 0)
    plat = (elig.get("platform") or "").lower()
    if min_fol:
        if plat == "youtube":
            if subs < min_fol:
                reasons.append(f"Needs {min_fol:,}+ YouTube subscribers")
        elif plat == "both":
            if followers < min_fol and subs < min_fol:
                reasons.append(f"Needs {min_fol:,}+ Instagram followers or YouTube subscribers")
        else:
            if followers < min_fol:
                reasons.append(f"Needs {min_fol:,}+ Instagram followers")
    req_langs = set([s.lower() for s in (elig.get("languages") or [])])
    user_langs = set([s.lower() for s in (user.get("languages") or [])])
    if req_langs and not (req_langs & user_langs) and app_declared:
        app_langs = set([s.lower() for s in (app_declared.get("languages") or [])])
        if not (req_langs & app_langs):
            reasons.append(f"Languages: {', '.join(sorted(req_langs))}")
    req_cities = set([s.lower() for s in (elig.get("cities") or [])])
    ucity = str(user.get("city") or "").lower()
    if req_cities and ucity and ucity not in req_cities:
        acity = str((app_declared or {}).get("city") or "").lower()
        if not acity or acity not in req_cities:
            reasons.append(f"City: {', '.join(sorted(req_cities))}")
    req_roles = set(elig.get("artist_roles") or [])
    if req_roles and not (req_roles & user_roles):
        reasons.append(f"Artist role: {', '.join(sorted(req_roles))}")
    return {"eligible": len(reasons) == 0, "reasons": reasons}


def _fmt_compensation(camp: Dict[str, Any]) -> str:
    t = camp.get("compensation_type") or ""
    parts = [t]
    if camp.get("compensation_amount"): parts.append(f"₹{camp['compensation_amount']}")
    if camp.get("compensation_description"): parts.append(camp["compensation_description"])
    return " · ".join([p for p in parts if p])


@api.get("/brand-collabs/config")
async def brand_collab_get_config(user: Dict = Depends(get_current_user)):
    cfg = await _brand_config()
    # Also include days since unlock, for the "NEW" badge
    return cfg


@api.put("/admin/brand-collabs/config")
async def brand_collab_set_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = set(DEFAULT_BRAND_COLLAB_CONFIG.keys())
    patch = {k: v for k, v in (data or {}).items() if k in allowed}
    prev = await _brand_config()
    was_locked = bool(prev.get("locked"))
    if "locked" in patch and not patch["locked"] and was_locked:
        patch["unlocked_at"] = now_iso()
    if "locked" in patch and patch["locked"] and not was_locked:
        patch["unlocked_at"] = None
    await db.brand_collab_config.update_one({"_id": "singleton"}, {"$set": patch}, upsert=True)
    return await _brand_config()


# ---- Interest capture (while locked) ----
@api.post("/brand-collabs/interest")
async def brand_collab_opt_in(user: Dict = Depends(require_role("artist"))):
    existing = await db.brand_collab_interest.find_one({"artist_id": user["id"]})
    if existing:
        return {"ok": True, "already": True}
    await db.brand_collab_interest.insert_one({
        "id": uid(), "artist_id": user["id"], "artist_name": user.get("name"),
        "artist_email": user.get("email"), "opted_in_at": now_iso(),
    })
    return {"ok": True, "already": False}


@api.get("/brand-collabs/interest/me")
async def brand_collab_opt_in_status(user: Dict = Depends(require_role("artist"))):
    existing = await db.brand_collab_interest.find_one({"artist_id": user["id"]}, {"_id": 0})
    return {"opted_in": bool(existing)}


@api.get("/admin/brand-collabs/interest")
async def brand_collab_list_interest(user: Dict = Depends(require_role("admin"))):
    rows = await db.brand_collab_interest.find({}, {"_id": 0}).sort("opted_in_at", -1).to_list(2000)
    return {"count": len(rows), "rows": rows}


# ---- Email prefs / unsubscribe ----
async def _ensure_prefs(u: Dict[str, Any]):
    prefs = u.get("email_prefs") or {}
    if "brand_collab" not in prefs:
        prefs["brand_collab"] = True
    if not u.get("unsubscribe_token"):
        u["unsubscribe_token"] = uid()
        await db.users.update_one({"id": u["id"]}, {"$set": {"unsubscribe_token": u["unsubscribe_token"], "email_prefs": prefs}})
    else:
        await db.users.update_one({"id": u["id"]}, {"$set": {"email_prefs": prefs}})
    return prefs


@api.get("/me/email-prefs")
async def get_email_prefs(user: Dict = Depends(get_current_user)):
    prefs = await _ensure_prefs(user)
    return {"prefs": prefs}


@api.put("/me/email-prefs")
async def set_email_prefs(data: Dict[str, Any], user: Dict = Depends(get_current_user)):
    prefs = user.get("email_prefs") or {}
    if "brand_collab" in (data or {}):
        prefs["brand_collab"] = bool(data["brand_collab"])
    await db.users.update_one({"id": user["id"]}, {"$set": {"email_prefs": prefs}})
    return {"prefs": prefs}


@api.get("/unsubscribe/brand-collab")
async def unsubscribe_brand_collab(token: str = Query(...)):
    u = await db.users.find_one({"unsubscribe_token": token})
    if not u:
        raise HTTPException(404, "Invalid unsubscribe link")
    prefs = u.get("email_prefs") or {}
    prefs["brand_collab"] = False
    await db.users.update_one({"id": u["id"]}, {"$set": {"email_prefs": prefs}})
    return {"ok": True, "message": "You've been unsubscribed from brand collaboration emails. You can turn them back on from account settings."}


# ---- Admin: campaigns CRUD ----
@api.get("/admin/brand-collabs/campaigns")
async def brand_admin_list(user: Dict = Depends(require_role("admin"))):
    rows = await db.brand_campaigns.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    # attach counts
    for r in rows:
        r["applications_count"] = await db.brand_applications.count_documents({"campaign_id": r["id"]})
        r["slots_filled"] = await db.brand_applications.count_documents({"campaign_id": r["id"], "status": {"$in": ["selected", "completed"]}})
    return rows


@api.post("/admin/brand-collabs/campaigns")
async def brand_admin_create(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    title = (data.get("title") or "").strip()
    if not title:
        raise HTTPException(400, "Title required")
    if not data.get("description"):
        raise HTTPException(400, "Description required")
    delivs = [d for d in (data.get("deliverables") or []) if d in BRAND_DELIVERABLES]
    if not delivs:
        raise HTTPException(400, "Pick at least one deliverable")
    comp_type = data.get("compensation_type")
    if comp_type not in BRAND_COMPENSATION_TYPES:
        raise HTTPException(400, "Invalid compensation type")
    try:
        slots = int(data.get("slots") or 0)
    except (TypeError, ValueError):
        slots = 0
    if slots <= 0:
        raise HTTPException(400, "Slots must be > 0")
    if not data.get("deadline"):
        raise HTTPException(400, "Deadline required")
    elig_in = data.get("eligibility") or {}
    eligibility = {
        "min_followers": int(elig_in.get("min_followers") or 0),
        "platform": (elig_in.get("platform") or "instagram").lower(),
        "languages": [s.strip() for s in (elig_in.get("languages") or []) if s and s.strip()],
        "cities": [s.strip() for s in (elig_in.get("cities") or []) if s and s.strip()],
        "states": [s.strip() for s in (elig_in.get("states") or []) if s and s.strip()],
        "genres": [s.strip() for s in (elig_in.get("genres") or []) if s and s.strip()],
        "artist_roles": [s for s in (elig_in.get("artist_roles") or []) if s in ("singer", "lyricist", "composer", "label")],
    }
    now = now_iso()
    doc = {
        "id": uid(),
        "title": title,
        "brand_name": (data.get("brand_name") or "").strip(),
        "hide_brand_name": bool(data.get("hide_brand_name")),
        "brand_category": (data.get("brand_category") or "").strip(),
        "description": data.get("description") or "",
        "deliverables": delivs,
        "guidelines": data.get("guidelines") or "",
        "compensation_type": comp_type,
        "compensation_amount": data.get("compensation_amount") or "",
        "compensation_description": data.get("compensation_description") or "",
        "eligibility": eligibility,
        "slots": slots,
        "deadline": data.get("deadline"),
        "campaign_start": data.get("campaign_start") or "",
        "campaign_end": data.get("campaign_end") or "",
        "image_key": "",
        "image_url": "",
        "brand_contact": {
            "name": (data.get("brand_contact") or {}).get("name", ""),
            "phone": optional_phone((data.get("brand_contact") or {}).get("phone", ""))[0],
            "email": (data.get("brand_contact") or {}).get("email", ""),
            "agency": (data.get("brand_contact") or {}).get("agency", ""),
        },
        "status": "draft",
        "created_at": now, "updated_at": now,
        "created_by": user["id"],
    }
    await db.brand_campaigns.insert_one(doc)
    return {k: v for k, v in doc.items() if k != "_id"}


@api.put("/admin/brand-collabs/campaigns/{cid}")
async def brand_admin_update(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"title", "brand_name", "hide_brand_name", "brand_category", "description", "deliverables",
               "guidelines", "compensation_type", "compensation_amount", "compensation_description",
               "eligibility", "slots", "deadline", "campaign_start", "campaign_end", "brand_contact"}
    patch = {k: v for k, v in (data or {}).items() if k in allowed}
    if "status" in (data or {}) and data["status"] in BRAND_CAMPAIGN_STATUSES:
        patch["status"] = data["status"]
    if not patch:
        raise HTTPException(400, "No fields to update")
    patch["updated_at"] = now_iso()
    r = await db.brand_campaigns.update_one({"id": cid}, {"$set": patch})
    if r.matched_count == 0:
        raise HTTPException(404, "Campaign not found")
    return await db.brand_campaigns.find_one({"id": cid}, {"_id": 0})


@api.post("/admin/brand-collabs/campaigns/{cid}/image")
async def brand_admin_upload_image(cid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    camp = await db.brand_campaigns.find_one({"id": cid})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    fname = file.filename or "image.jpg"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "Only jpg/png/webp allowed")
    ct = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "Image too large (max 5 MB)")
    key = f"brand-collabs/{cid}/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, data, ct)
    except Exception:
        logging.exception("brand image upload failed")
        raise HTTPException(500, "Upload failed")
    await db.brand_campaigns.update_one({"id": cid}, {"$set": {"image_key": key, "image_url": f"/api/brand-collabs/image?key={key}", "updated_at": now_iso()}})
    return {"ok": True, "image_key": key}


@api.get("/brand-collabs/image")
async def brand_get_image(key: str = Query(...), user: Dict = Depends(get_current_user)):
    from fastapi.responses import Response as FastAPIResponse
    if not key.startswith("brand-collabs/"):
        raise HTTPException(400, "Invalid key")
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        raise HTTPException(404, "Image not found")
    return FastAPIResponse(content=data, media_type=ct or "image/jpeg")


def _emails_batches(rows, chunk=25):
    for i in range(0, len(rows), chunk):
        yield rows[i:i + chunk]


@api.post("/admin/brand-collabs/campaigns/{cid}/publish")
async def brand_admin_publish(cid: str, user: Dict = Depends(require_role("admin"))):
    camp = await db.brand_campaigns.find_one({"id": cid})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    if camp.get("status") != "draft":
        raise HTTPException(400, f"Campaign is already {camp.get('status')}")
    cfg = await _brand_config()
    if cfg.get("locked"):
        raise HTTPException(400, "Unlock the Brand Collaborations feature before publishing")
    await db.brand_campaigns.update_one({"id": cid}, {"$set": {"status": "open", "updated_at": now_iso(), "published_at": now_iso()}})
    # Send emails + in-app notifications
    from email_util import brand_collab_html
    base_url = os.environ["SITE_URL"].rstrip("/")
    apply_url = f"{base_url}/artist/brand-collabs/{cid}"
    brand_display = camp.get("brand_name") or (f"A leading {camp.get('brand_category') or 'brand'} brand")
    if camp.get("hide_brand_name"):
        brand_display = f"A leading {camp.get('brand_category') or 'brand'} brand"
    reqs: List[str] = []
    elig = camp.get("eligibility") or {}
    if elig.get("min_followers"):
        reqs.append(f"{elig['min_followers']:,}+ {elig.get('platform', 'Instagram').title()} followers")
    if elig.get("languages"):
        reqs.append("Languages: " + ", ".join(elig["languages"]))
    if elig.get("cities"):
        reqs.append("Cities: " + ", ".join(elig["cities"]))
    if elig.get("artist_roles"):
        reqs.append("Artist roles: " + ", ".join(elig["artist_roles"]))
    compensation_str = _fmt_compensation(camp)
    artists = await db.users.find({"role": "artist"}, {"_id": 0, "id": 1, "email": 1, "name": 1, "email_prefs": 1, "unsubscribe_token": 1}).to_list(5000)
    sent = failed = opted_out = 0
    for a in artists:
        if not a.get("unsubscribe_token"):
            tok = uid()
            await db.users.update_one({"id": a["id"]}, {"$set": {"unsubscribe_token": tok}})
            a["unsubscribe_token"] = tok
    for batch in _emails_batches(artists):
        results = await _asyncio.gather(*[notify(a, "brand_collab_new", {
            "title": camp["title"], "brand": brand_display, "deadline": camp["deadline"], "link": apply_url, "_ref": {"campaign_id": cid},
            "_extra_html": brand_collab_html(deliverables=camp["deliverables"], compensation=compensation_str, requirements=reqs,
                                             unsubscribe_url=f"{base_url}/api/unsubscribe/brand-collab?token={a['unsubscribe_token']}"),
        }) for a in batch], return_exceptions=True)
        for r in results:
            st = r.get("email") if isinstance(r, dict) else "failed"
            if st == "sent":
                sent += 1
            elif st == "topic_off" or st == "user_off":
                opted_out += 1
            elif st == "failed":
                failed += 1
    summary = {"sent": sent, "failed": failed, "opted_out": opted_out, "total_artists": len(artists)}
    await db.brand_campaigns.update_one({"id": cid}, {"$set": {"last_publish_summary": summary}})
    return summary


@api.post("/admin/brand-collabs/campaigns/{cid}/test-email")
async def brand_admin_test_email(cid: str, user: Dict = Depends(require_role("admin"))):
    camp = await db.brand_campaigns.find_one({"id": cid})
    if not camp:
        raise HTTPException(404, "Campaign not found")
    from email_util import brand_collab_html
    base_url = os.environ["SITE_URL"].rstrip("/")
    brand_display = f"A leading {camp.get('brand_category') or 'brand'} brand" if camp.get("hide_brand_name") else (camp.get("brand_name") or "Brand")
    elig = camp.get("eligibility") or {}
    reqs = [f"{elig.get('min_followers', 0):,}+ followers"] if elig.get("min_followers") else []
    res = await notify({"email": user["email"], "name": user.get("name")}, "brand_collab_new", {
        "title": f"[TEST] {camp['title']}", "brand": brand_display, "deadline": camp["deadline"], "link": f"{base_url}/artist/brand-collabs/{cid}",
        "_extra_html": brand_collab_html(deliverables=camp["deliverables"], compensation=_fmt_compensation(camp), requirements=reqs,
                                         unsubscribe_url=f"{base_url}/api/unsubscribe/brand-collab?token=test"),
    })
    return {"ok": res.get("email") == "sent"}


# ---- Artist: browse + apply ----
@api.get("/brand-collabs/campaigns")
async def brand_list_campaigns(user: Dict = Depends(require_role("artist"))):
    cfg = await _brand_config()
    if cfg.get("locked"):
        return {"locked": True, "campaigns": []}
    rows = await db.brand_campaigns.find({"status": "open"}, {"_id": 0}).sort("created_at", -1).to_list(500)
    out = []
    for r in rows:
        v = _brand_public_view(r)
        v["eligibility_check"] = _check_eligibility(user, r.get("eligibility") or {})
        applied = await db.brand_applications.find_one({"campaign_id": r["id"], "artist_id": user["id"]}, {"_id": 0, "status": 1})
        v["my_application_status"] = applied.get("status") if applied else None
        v["slots_filled"] = await db.brand_applications.count_documents({"campaign_id": r["id"], "status": {"$in": ["selected", "completed"]}})
        out.append(v)
    return {"locked": False, "campaigns": out}


@api.get("/brand-collabs/campaigns/{cid}")
async def brand_get_campaign(cid: str, user: Dict = Depends(require_role("artist"))):
    cfg = await _brand_config()
    if cfg.get("locked"):
        raise HTTPException(403, "Locked")
    r = await db.brand_campaigns.find_one({"id": cid})
    if not r or r.get("status") not in ("open", "closed", "completed"):
        raise HTTPException(404, "Campaign not found")
    v = _brand_public_view(r)
    v["eligibility_check"] = _check_eligibility(user, r.get("eligibility") or {})
    applied = await db.brand_applications.find_one({"campaign_id": cid, "artist_id": user["id"]}, {"_id": 0})
    v["my_application"] = applied
    v["slots_filled"] = await db.brand_applications.count_documents({"campaign_id": cid, "status": {"$in": ["selected", "completed"]}})
    return v


@api.post("/brand-collabs/campaigns/{cid}/apply")
async def brand_apply(
    cid: str,
    file: UploadFile = File(...),
    payload: str = Query(...),   # JSON string of application fields
    user: Dict = Depends(require_role("artist")),
):
    cfg = await _brand_config()
    if cfg.get("locked"):
        raise HTTPException(403, "Locked")
    camp = await db.brand_campaigns.find_one({"id": cid})
    if not camp or camp.get("status") != "open":
        raise HTTPException(404, "Campaign not open")
    if camp.get("deadline"):
        # simple string compare on ISO date
        try:
            if str(camp["deadline"])[:10] < now_iso()[:10]:
                raise HTTPException(400, "Deadline has passed")
        except Exception:
            pass
    dup = await db.brand_applications.find_one({"campaign_id": cid, "artist_id": user["id"]})
    if dup:
        raise HTTPException(409, "You've already applied to this campaign")
    import json as _json
    try:
        p = _json.loads(payload or "{}")
    except Exception:
        raise HTTPException(400, "Invalid payload JSON")
    followers = int(p.get("followers") or 0)
    instagram = str(p.get("instagram") or "").strip()
    if not instagram:
        raise HTTPException(400, "Instagram handle required")
    if followers <= 0:
        raise HTTPException(400, "Follower count required")
    # Upload screenshot
    fname = file.filename or "insights.png"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "png"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "Screenshot must be jpg/png/webp")
    body = await file.read()
    if len(body) > 5 * 1024 * 1024:
        raise HTTPException(400, "Screenshot too large (max 5 MB)")
    ct = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
    key = f"brand-collabs/{cid}/apps/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, body, ct)
    except Exception:
        logging.exception("insights upload failed")
        raise HTTPException(500, "Upload failed")
    # Auto-flag ineligible
    elig = _check_eligibility(user, camp.get("eligibility") or {}, {
        "followers": followers, "subscribers": int(p.get("subscribers") or 0),
        "languages": p.get("languages") or [], "city": p.get("city") or "",
    })
    doc = {
        "id": uid(),
        "campaign_id": cid,
        "campaign_title": camp.get("title"),
        "artist_id": user["id"],
        "artist_name": user.get("name", ""),
        "artist_email": user.get("email", ""),
        "instagram": instagram,
        "followers": followers,
        "youtube_channel": p.get("youtube_channel") or "",
        "subscribers": int(p.get("subscribers") or 0),
        "insights_screenshot_key": key,
        "city": p.get("city") or "",
        "languages": p.get("languages") or [],
        "note": p.get("note") or "",
        "rate_expectation": p.get("rate_expectation") or "",
        "verified": False,
        "auto_flagged": not elig["eligible"],
        "auto_flag_reasons": elig["reasons"],
        "status": "applied",
        "reject_reason": "",
        "status_history": [{"status": "applied", "at": now_iso()}],
        "applied_at": now_iso(), "updated_at": now_iso(),
    }
    await db.brand_applications.insert_one(doc)
    # Notify admins
    await notify("admins", "admin_brand_application", {"artist": user.get("name") or "Someone", "campaign": camp.get("title"), "_ref": {"campaign_id": cid}})
    return {"ok": True, "id": doc["id"], "auto_flagged": doc["auto_flagged"]}


@api.get("/brand-collabs/applications")
async def brand_list_mine(user: Dict = Depends(require_role("artist"))):
    rows = await db.brand_applications.find({"artist_id": user["id"]}, {"_id": 0, "insights_screenshot_key": 0}).sort("applied_at", -1).to_list(500)
    return rows


@api.get("/admin/brand-collabs/campaigns/{cid}/applications")
async def brand_admin_apps(cid: str, user: Dict = Depends(require_role("admin"))):
    rows = await db.brand_applications.find({"campaign_id": cid}, {"_id": 0}).sort("applied_at", -1).to_list(2000)
    for r in rows:
        if r.get("insights_screenshot_key"):
            r["insights_screenshot_url"] = f"/api/admin/brand-collabs/applications/{r['id']}/screenshot"
    return rows


@api.get("/admin/brand-collabs/applications/{aid}/screenshot")
async def brand_admin_screenshot(aid: str, user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import Response as FastAPIResponse
    r = await db.brand_applications.find_one({"id": aid})
    if not r or not r.get("insights_screenshot_key"):
        raise HTTPException(404, "Not found")
    try:
        data, ct = await _asyncio.to_thread(get_object, r["insights_screenshot_key"])
    except Exception:
        raise HTTPException(500, "Fetch failed")
    return FastAPIResponse(content=data, media_type=ct or "image/png")


@api.put("/admin/brand-collabs/applications/{aid}")
async def brand_admin_app_update(aid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    r = await db.brand_applications.find_one({"id": aid})
    if not r:
        raise HTTPException(404, "Application not found")
    updates: Dict[str, Any] = {"updated_at": now_iso()}
    notify_msg = None
    if "verified" in (data or {}):
        updates["verified"] = bool(data["verified"])
    if "reject_reason" in (data or {}):
        updates["reject_reason"] = str(data["reject_reason"] or "")
    if "status" in (data or {}):
        st = data["status"]
        if st not in BRAND_APP_STATUSES:
            raise HTTPException(400, "Invalid status")
        if st != r.get("status"):
            updates["status"] = st
            hist = r.get("status_history") or []
            hist.append({"status": st, "at": now_iso()})
            updates["status_history"] = hist
            pretty = {"applied": "Received", "shortlisted": "Shortlisted", "selected": "Selected 🎉",
                      "not_selected": "Not Selected", "completed": "Marked Completed"}
            notify_msg = {"campaign": r.get("campaign_title"), "status": pretty.get(st, st), "note": ""}
            if st == "not_selected" and updates.get("reject_reason", r.get("reject_reason")):
                notify_msg["note"] = f"Note: {updates.get('reject_reason', r.get('reject_reason'))}"
    await db.brand_applications.update_one({"id": aid}, {"$set": updates})
    if notify_msg:
        await notify(r["artist_id"], "brand_app_update", notify_msg)
    return await db.brand_applications.find_one({"id": aid}, {"_id": 0})


@api.get("/admin/brand-collabs/campaigns/{cid}/applications.csv")
async def brand_admin_apps_csv(cid: str, user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import Response as FastAPIResponse
    rows = await db.brand_applications.find({"campaign_id": cid}, {"_id": 0}).sort("applied_at", -1).to_list(5000)
    header = ["applied_at", "artist_name", "artist_email", "instagram", "followers", "youtube_channel", "subscribers", "city", "languages", "verified", "auto_flagged", "status", "reject_reason", "note", "rate_expectation"]
    lines = [",".join(header)]
    def _c(v):
        s = str(v if v is not None else "").replace('"', '""')
        return f'"{s}"' if any(ch in s for ch in [",", '"', "\n"]) else s
    for r in rows:
        lines.append(",".join([
            _c(r.get("applied_at")), _c(r.get("artist_name")), _c(r.get("artist_email")),
            _c(r.get("instagram")), _c(r.get("followers")), _c(r.get("youtube_channel")),
            _c(r.get("subscribers")), _c(r.get("city")), _c("; ".join(r.get("languages") or [])),
            _c(r.get("verified")), _c(r.get("auto_flagged")), _c(r.get("status")),
            _c(r.get("reject_reason")), _c(r.get("note")), _c(r.get("rate_expectation")),
        ]))
    return FastAPIResponse(
        content="\n".join(lines).encode("utf-8"), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="applications-{cid}.csv"'},
    )


# ============ NEWS & EVENTS ============
NEWS_TYPES = ["event", "launch", "award", "deadline", "workshop", "industry_news"]


def _news_public_view(d: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in d.items() if k != "_id"}
    return out


def _news_is_past(d: Dict[str, Any]) -> bool:
    try:
        return str(d.get("event_date") or "")[:10] < now_iso()[:10]
    except Exception:
        return False


@api.get("/news")
async def artist_list_news(
    type: Optional[str] = None,
    city: Optional[str] = None,
    scope: Optional[str] = None,   # upcoming | past | all
    user: Dict = Depends(get_current_user),
):
    q: Dict[str, Any] = {"status": "published"}
    if type: q["type"] = type
    if city: q["city"] = city
    rows = await db.news_updates.find(q, {"_id": 0}).to_list(500)
    today = now_iso()[:10]
    for r in rows:
        r["is_past"] = _news_is_past(r)
    if scope == "upcoming":
        rows = [r for r in rows if not r["is_past"]]
    elif scope == "past":
        rows = [r for r in rows if r["is_past"]]
    # pinned first, then upcoming (soonest), then past (most recent), then created
    def _key(r):
        pinned = 0 if r.get("pinned") else 1
        past = 1 if r["is_past"] else 0
        dt = r.get("event_date") or r.get("created_at") or ""
        return (pinned, past, dt if not r["is_past"] else "", "" if not r["is_past"] else "".join(chr(255 - ord(c)) for c in str(dt)[:10]))
    rows.sort(key=_key)
    return rows[:200]


@api.get("/news/{nid}")
async def artist_get_news(nid: str, user: Dict = Depends(get_current_user)):
    d = await db.news_updates.find_one({"id": nid, "status": "published"}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Not found")
    d["is_past"] = _news_is_past(d)
    return d


@api.get("/news/{nid}/ics")
async def artist_news_ics(nid: str, user: Dict = Depends(get_current_user)):
    from fastapi.responses import Response as FastAPIResponse
    d = await db.news_updates.find_one({"id": nid, "status": "published"}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Not found")
    dt = (d.get("event_date") or "").replace("-", "").replace(":", "").replace("T", "")
    if "T" not in (d.get("event_date") or ""):
        dt += "T090000"
    clean = lambda s: _re.sub(r"[^\w\s\-]", "", s or "")
    summary = clean(d.get("title", ""))[:80]
    venue_clean = clean(d.get("venue", "")) or "Online"
    desc_clean = clean(d.get("summary", ""))[:200]
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Cross Media//News//EN",
        "BEGIN:VEVENT", f"UID:{d['id']}@crossmedia", f"DTSTART:{dt}Z",
        f"SUMMARY:{summary}", f"LOCATION:{venue_clean}",
        f"DESCRIPTION:{desc_clean}",
        "END:VEVENT", "END:VCALENDAR",
    ])
    return FastAPIResponse(content=ics, media_type="text/calendar", headers={"Content-Disposition": f'attachment; filename="{d["id"]}.ics"'})


@api.get("/admin/news")
async def admin_list_news(user: Dict = Depends(require_role("admin"))):
    rows = await db.news_updates.find({}, {"_id": 0}).to_list(500)
    today = now_iso()[:10]
    for r in rows:
        r["is_past"] = _news_is_past(r)
    rows.sort(key=lambda r: (0 if r.get("pinned") else 1, r.get("order") or 100, r.get("created_at") or ""))
    return rows


class NewsIn(BaseModel):
    type: str
    title: str
    summary: str
    description: Optional[str] = ""
    event_date: Optional[str] = ""
    venue: Optional[str] = ""
    city: Optional[str] = ""
    external_url: Optional[str] = ""
    organiser: Optional[str] = ""
    pinned: Optional[bool] = False
    status: Optional[str] = "draft"
    publish_at: Optional[str] = ""
    email_immediately: Optional[bool] = False
    order: Optional[int] = 100


@api.post("/admin/news")
async def admin_create_news(data: NewsIn, user: Dict = Depends(require_role("admin"))):
    if data.type not in NEWS_TYPES:
        raise HTTPException(400, "Invalid type")
    if not data.title or not data.summary:
        raise HTTPException(400, "Title and summary required")
    now = now_iso()
    doc = {
        "id": uid(), "type": data.type, "title": data.title.strip(), "summary": data.summary.strip(),
        "description": data.description or "", "event_date": data.event_date or "",
        "venue": data.venue or "", "city": data.city or "", "external_url": data.external_url or "",
        "organiser": data.organiser or "", "pinned": bool(data.pinned),
        "status": data.status if data.status in ("draft", "published") else "draft",
        "publish_at": data.publish_at or "", "image_key": "", "order": data.order or 100,
        "created_at": now, "updated_at": now, "published_at": now if data.status == "published" else "",
    }
    await db.news_updates.insert_one(doc)
    if doc["status"] == "published":
        await _notify_news(doc, email=bool(data.email_immediately))
    return {k: v for k, v in doc.items() if k != "_id"}


@api.put("/admin/news/{nid}")
async def admin_update_news(nid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    d = await db.news_updates.find_one({"id": nid})
    if not d:
        raise HTTPException(404, "Not found")
    allowed = {"type", "title", "summary", "description", "event_date", "venue", "city", "external_url", "organiser", "pinned", "status", "publish_at", "order"}
    patch = {k: v for k, v in (data or {}).items() if k in allowed}
    patch["updated_at"] = now_iso()
    just_published = d.get("status") != "published" and patch.get("status") == "published"
    if just_published:
        patch["published_at"] = now_iso()
    await db.news_updates.update_one({"id": nid}, {"$set": patch})
    if just_published:
        fresh = await db.news_updates.find_one({"id": nid}, {"_id": 0})
        await _notify_news(fresh, email=bool((data or {}).get("email_immediately")))
    return await db.news_updates.find_one({"id": nid}, {"_id": 0})


@api.delete("/admin/news/{nid}")
async def admin_delete_news(nid: str, user: Dict = Depends(require_role("admin"))):
    await db.news_updates.delete_one({"id": nid})
    return {"ok": True}


@api.post("/admin/news/{nid}/image")
async def admin_news_image(nid: str, file: UploadFile = File(...), user: Dict = Depends(require_role("admin"))):
    d = await db.news_updates.find_one({"id": nid})
    if not d:
        raise HTTPException(404, "Not found")
    fname = file.filename or "img.jpg"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "Only images")
    body = await file.read()
    if len(body) > 5 * 1024 * 1024:
        raise HTTPException(400, "Image too large (max 5 MB)")
    key = f"news/{nid}/{uid()}.{ext}"
    await _asyncio.to_thread(put_object, key, body, f"image/{ext if ext != 'jpg' else 'jpeg'}")
    await db.news_updates.update_one({"id": nid}, {"$set": {"image_key": key, "updated_at": now_iso()}})
    return {"ok": True, "image_key": key}


@api.get("/news-image")
async def get_news_image(key: str = Query(...)):
    from fastapi.responses import Response as FastAPIResponse
    if not key.startswith("news/"):
        raise HTTPException(400, "Invalid key")
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        raise HTTPException(404, "Image not found")
    return FastAPIResponse(content=data, media_type=ct or "image/jpeg")


async def _notify_news(doc: Dict[str, Any], email: bool = False):
    artists = await db.users.find({"role": "artist"}, {"_id": 0, "id": 1}).to_list(5000)
    data = {"kind": doc.get("type", "update").replace("_", " ").title(), "title": doc.get("title"), "summary": doc.get("summary", ""),
            "link": f"/artist/news/{doc['id']}", "_ref": {"news_id": doc["id"]}, "_skip": [] if email else ["email", "whatsapp"]}
    for a in artists:
        await notify(a, "news_published", data)


@api.post("/admin/news/digest")
async def admin_send_news_digest(user: Dict = Depends(require_role("admin"))):
    """Send weekly digest of published updates from the last 7 days."""
    from datetime import timedelta
    base_url = os.environ["SITE_URL"].rstrip("/")
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    items = await db.news_updates.find({"status": "published", "created_at": {"$gte": since}}, {"_id": 0}).sort("created_at", -1).to_list(50)
    artists = await db.users.find({"role": "artist"}, {"_id": 0, "id": 1, "email": 1, "name": 1, "email_prefs": 1, "unsubscribe_token": 1}).to_list(5000)
    if not items:
        return {"ok": True, "sent": 0, "skipped_optout": 0, "note": "No updates this week"}
    items_html = "".join(
        f'<p style="margin:8px 0"><b style="color:#0f172a">{i["title"]}</b> '
        f'<span style="color:#ec4899;font-size:11px">{i.get("type","").replace("_"," ").title()}</span><br/>'
        f'<span style="color:#64748b;font-size:13px">{i.get("summary","")}</span><br/>'
        f'<a href="{base_url}/artist/news/{i["id"]}" style="color:#ec4899;font-size:12px">Read more</a></p><hr style="border:0;border-top:1px solid #e2e8f0;margin:10px 0" />'
        for i in items
    )
    sent = skipped = 0
    for a in artists:
        if not a.get("unsubscribe_token"):
            tok = uid()
            await db.users.update_one({"id": a["id"]}, {"$set": {"unsubscribe_token": tok}})
            a["unsubscribe_token"] = tok
        unsub = f"{base_url}/api/unsubscribe/industry-updates?token={a['unsubscribe_token']}"
        res = await notify(a, "news_digest", {"count": len(items), "_skip": ["in_app", "whatsapp"],
                                              "_extra_html": f'{items_html}<p style="color:#64748b;font-size:12px;margin-top:16px"><a href="{unsub}" style="color:#64748b">Unsubscribe from industry updates</a></p>'})
        if res.get("email") == "sent":
            sent += 1
        elif res.get("email") in ("topic_off", "user_off"):
            skipped += 1
    return {"ok": True, "sent": sent, "skipped_optout": skipped, "items": len(items)}


@api.get("/unsubscribe/industry-updates")
async def unsub_industry_updates(token: str = Query(...)):
    u = await db.users.find_one({"unsubscribe_token": token})
    if not u:
        raise HTTPException(404, "Invalid link")
    prefs = u.get("email_prefs") or {}
    prefs["industry_updates"] = False
    await db.users.update_one({"id": u["id"]}, {"$set": {"email_prefs": prefs}})
    return {"ok": True, "message": "You've been unsubscribed from industry update emails."}


# ============ SITE SETTINGS (WhatsApp / Response time) ============
from legal_seed import COMPANY_DEFAULTS as LEGAL_COMPANY_DEFAULTS  # noqa: E402
from legal_routes import privacy_consent  # noqa: E402


async def _require_privacy(accepted) -> Dict:
    if accepted is not True:
        raise HTTPException(400, "Please agree to the Privacy Policy")
    return await privacy_consent(db, now_iso)


DEFAULT_SITE_SETTINGS = {
    "id": "site_settings",
    "whatsapp": {
        "primary": "+919988744577",
        "secondary": "+917986937423",
        "mode": "primary",  # "primary" | "roundrobin"
        "rr_index": 0,
    },
    "hours": {
        "days": [1, 2, 3, 4, 5, 6],  # Mon..Sat (Mon=1, Sun=7 iso)
        "open": "10:00",
        "close": "19:00",
        "tz_offset_min": 330,  # IST
    },
    "prefills": {
        "home": "Hi Cross Media, I'd like to know more about your services.",
        "services": "Hi Cross Media, I'm interested in {service}.",
        "pricing": "Hi Cross Media, I have a question about your credit packages.",
        "show_bookings": "Hi Cross Media, I want to know about getting show bookings.",
        "free_services": "Hi Cross Media, I want to know about your free services for artists.",
        "calculator": "Hi Cross Media, I used the marketing calculator and want to discuss my plan.",
        "default": "Hi Cross Media, I'd like to know more.",
    },
    "enquiry": {
        "response_time_text": "Our team will reach out within 24 business hours.",
        "in_hours_text": "Usually replies in a few minutes",
        "out_hours_prefix": "We'll reply when we're back, usually by",
    },
    "legal": dict(LEGAL_COMPANY_DEFAULTS),
}

async def _get_site_settings() -> Dict:
    doc = await db.settings.find_one({"id": "site_settings"}, {"_id": 0})
    if not doc:
        await db.settings.update_one({"id": "site_settings"}, {"$set": DEFAULT_SITE_SETTINGS}, upsert=True)
        return DEFAULT_SITE_SETTINGS
    # backfill missing keys
    out = dict(DEFAULT_SITE_SETTINGS)
    out.update(doc)
    for k, v in DEFAULT_SITE_SETTINGS.items():
        if isinstance(v, dict):
            out[k] = {**v, **(doc.get(k) or {})}
    return out


def _wa_pick_number(s: Dict) -> str:
    wa = s.get("whatsapp") or {}
    mode = (wa.get("mode") or "primary").lower()
    p = wa.get("primary") or ""
    sec = wa.get("secondary") or ""
    if mode == "roundrobin" and sec:
        idx = int(wa.get("rr_index") or 0)
        return sec if idx % 2 == 1 else p
    return p


def _wa_next_index(s: Dict) -> int:
    wa = s.get("whatsapp") or {}
    return (int(wa.get("rr_index") or 0) + 1) % 2


def _digits_only(s: str) -> str:
    return "".join(c for c in (s or "") if c.isdigit())


def _in_business_hours(s: Dict) -> bool:
    try:
        hours = s.get("hours") or {}
        tz_off = int(hours.get("tz_offset_min", 330))
        now_local = datetime.now(timezone.utc) + timedelta(minutes=tz_off)
        iso_wd = now_local.isoweekday()
        if iso_wd not in (hours.get("days") or []):
            return False
        oh, om = [int(x) for x in (hours.get("open") or "10:00").split(":")]
        ch, cm = [int(x) for x in (hours.get("close") or "19:00").split(":")]
        cur = now_local.hour * 60 + now_local.minute
        return oh * 60 + om <= cur <= ch * 60 + cm
    except Exception:
        return True


@api.get("/public/site-settings")
async def get_public_site_settings():
    s = await _get_site_settings()
    return {
        "whatsapp": {
            "number": _digits_only(_wa_pick_number(s)),
            "display_primary": (s.get("whatsapp") or {}).get("primary"),
            "display_secondary": (s.get("whatsapp") or {}).get("secondary"),
        },
        "prefills": s.get("prefills") or {},
        "enquiry": s.get("enquiry") or {},
        "company": {k: (s.get("legal") or {}).get(k, "") for k in ("entity_name", "trading_name", "entity_address", "email", "phones")},
        "hours": {
            "in_hours": _in_business_hours(s),
            "days": (s.get("hours") or {}).get("days"),
            "open": (s.get("hours") or {}).get("open"),
            "close": (s.get("hours") or {}).get("close"),
        },
    }


@api.get("/admin/site-settings")
async def admin_get_site_settings(user: Dict = Depends(require_role("admin"))):
    return await _get_site_settings()


@api.put("/admin/site-settings")
async def admin_update_site_settings(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"whatsapp", "hours", "prefills", "enquiry", "legal"}
    if "legal" in (data or {}):
        data["legal"] = {k: str((data["legal"] or {}).get(k) or "").strip()[:300] for k in LEGAL_COMPANY_DEFAULTS}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    updates["updated_at"] = now_iso()
    await db.settings.update_one({"id": "site_settings"}, {"$set": updates}, upsert=True)
    if "legal" in updates:
        from email_util import set_company_line
        set_company_line(updates["legal"])
    return await _get_site_settings()


# ============ WHATSAPP CLICK TRACKING ============
@api.post("/public/whatsapp-clicks")
async def log_whatsapp_click(data: Dict[str, Any], request: Request):
    s = await _get_site_settings()
    number = _wa_pick_number(s)
    # rotate for next click if roundrobin
    if ((s.get("whatsapp") or {}).get("mode") or "primary") == "roundrobin":
        await db.settings.update_one(
            {"id": "site_settings"},
            {"$set": {"whatsapp.rr_index": _wa_next_index(s)}},
        )
    doc = {
        "id": uid(),
        "page": (data or {}).get("page") or "",
        "page_key": (data or {}).get("page_key") or "",
        "service_name": (data or {}).get("service_name") or "",
        "number": _digits_only(number),
        "utm": (data or {}).get("utm") or {},
        "referrer": (data or {}).get("referrer") or "",
        "user_agent": request.headers.get("user-agent", "")[:200],
        "ip": request.client.host if request.client else "unknown",
        "created_at": now_iso(),
    }
    await db.whatsapp_clicks.insert_one(doc)
    return {"ok": True, "number": _digits_only(number)}


@api.get("/admin/whatsapp-stats")
async def admin_whatsapp_stats(user: Dict = Depends(require_role("admin"))):
    now = datetime.now(timezone.utc)
    today = (now - timedelta(days=1)).isoformat()
    week = (now - timedelta(days=7)).isoformat()
    today_c = await db.whatsapp_clicks.count_documents({"created_at": {"$gte": today}})
    week_c = await db.whatsapp_clicks.count_documents({"created_at": {"$gte": week}})
    total_c = await db.whatsapp_clicks.count_documents({})
    # by page
    pipeline = [
        {"$match": {"created_at": {"$gte": week}}},
        {"$group": {"_id": "$page_key", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 20},
    ]
    by_page = await db.whatsapp_clicks.aggregate(pipeline).to_list(50)
    by_page_list = [{"page_key": r["_id"] or "unknown", "count": r["count"]} for r in by_page]
    return {"today": today_c, "week": week_c, "total": total_c, "by_page": by_page_list}


# ============ LEAD CAPTURE / ENQUIRIES ============
ENQUIRY_STATUSES = ["Partial", "New", "Contacted", "Qualified", "Proposal Sent", "Won", "Lost"]

class EnquiryStep1In(BaseModel):
    name: str
    phone_code: Optional[str] = "+91"
    phone: str
    i_am_a: str
    services_wanted: List[str] = []
    entry_point: str
    page_url: Optional[str] = ""
    referrer: Optional[str] = ""
    utm: Dict[str, Any] = {}
    website: Optional[str] = ""  # honeypot
    recaptcha_token: Optional[str] = ""


class EnquiryStep2In(BaseModel):
    enquiry_id: str
    budget_range: Optional[str] = ""
    email: Optional[str] = ""
    song_name: Optional[str] = ""
    song_link: Optional[str] = ""
    release_stage: Optional[str] = ""  # "unreleased"|"releasing_soon"|"already_released"|"not_decided"
    message: Optional[str] = ""


class EnquiryAdminUpdate(BaseModel):
    status: Optional[str] = None
    lost_reason: Optional[str] = None
    assignee: Optional[str] = None
    admin_note: Optional[str] = None  # append


class ManualWhatsAppLogIn(BaseModel):
    name: str
    phone: str
    services_wanted: List[str] = []
    budget_range: Optional[str] = ""
    message: Optional[str] = ""
    entry_point: Optional[str] = "WhatsApp Manual"


async def _rate_limit_public(ip: str, key: str, max_n: int = 8, window_sec: int = 600):
    since = (datetime.now(timezone.utc) - timedelta(seconds=window_sec)).isoformat()
    count = await db.public_rate_hits.count_documents({"ip": ip, "key": key, "at": {"$gte": since}})
    if count >= max_n:
        raise HTTPException(429, "Too many requests. Please try again later.")
    await db.public_rate_hits.insert_one({"ip": ip, "key": key, "at": now_iso()})


async def _find_duplicate_link(phone_digits: str, since_days: int = 30) -> Optional[str]:
    if not phone_digits:
        return None
    since = (datetime.now(timezone.utc) - timedelta(days=since_days)).isoformat()
    prior = await db.enquiries.find_one(
        {"phone_digits": phone_digits, "created_at": {"$gte": since}},
        {"_id": 0, "id": 1},
        sort=[("created_at", -1)],
    )
    return prior["id"] if prior else None


async def _notify_admins_new_enquiry(doc: Dict, partial: bool = False):
    if partial:
        return  # daily digest handles partials
    lines = [
        ("Name", doc.get("name", "")), ("Phone", doc.get("phone", "")), ("I am a", doc.get("i_am_a", "")),
        ("Services", ", ".join(doc.get("services_wanted") or [])), ("Budget", doc.get("budget_range") or "—"),
        ("Entry", doc.get("entry_point", "")), ("Page", doc.get("page_url", "")),
    ]
    extra = '<p style="color:#334155;line-height:1.7">' + "<br>".join(f"<b>{k}:</b> {_html.escape(str(v))}" for k, v in lines) + "</p>"
    await notify("admins", "admin_new_enquiry", {"visitor": doc.get("name", ""), "entry": doc.get("entry_point", ""),
                                                 "services": ", ".join(doc.get("services_wanted") or []) or "—", "budget": doc.get("budget_range") or "—",
                                                 "_extra_html": extra})


@api.post("/public/enquiries/step1")
async def enquiries_step1(data: EnquiryStep1In, request: Request):
    ip = request.client.host if request.client else "unknown"
    if data.website:
        raise HTTPException(400, "Invalid submission")
    await _rate_limit_public(ip, "enquiry")
    ok, score = await verify_recaptcha(data.recaptcha_token or "", ip)
    # allow if recaptcha not configured (score=1.0) or passes; be lenient in dev
    if not ok and RECAPTCHA_SECRET_KEY:
        logging.info(f"[ENQUIRY] recaptcha low score={score}")
        # do not block — leads are precious; just tag it
    e164, pc = require_phone(data.phone, data.phone_code)
    phone_digits = _digits_only(e164)
    linked = await _find_duplicate_link(phone_digits, 30)
    now = now_iso()
    doc = {
        "id": uid(),
        "name": data.name.strip()[:120],
        "phone": e164,
        "phone_country": pc,
        "phone_digits": phone_digits,
        "i_am_a": data.i_am_a,
        "services_wanted": data.services_wanted or [],
        "budget_range": "",
        "email": "",
        "song_name": "",
        "song_link": "",
        "release_stage": "",
        "message": "",
        "entry_point": data.entry_point,
        "page_url": (data.page_url or "")[:400],
        "referrer": (data.referrer or "")[:400],
        "utm": data.utm or {},
        "status": "Partial",
        "assignee": "",
        "lost_reason": "",
        "linked_prior_id": linked,
        "recaptcha_score": score,
        "notes": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.enquiries.insert_one(doc)
    return {"ok": True, "id": doc["id"], "linked_prior_id": linked}


@api.post("/public/enquiries/step2")
async def enquiries_step2(data: EnquiryStep2In):
    exist = await db.enquiries.find_one({"id": data.enquiry_id})
    if not exist:
        raise HTTPException(404, "Enquiry not found")
    updates = {
        "budget_range": data.budget_range or "",
        "email": (data.email or "").strip().lower(),
        "song_name": (data.song_name or "").strip(),
        "song_link": (data.song_link or "").strip(),
        "release_stage": data.release_stage or "",
        "message": (data.message or "").strip(),
        "status": "New" if exist.get("status") == "Partial" else exist.get("status"),
        "updated_at": now_iso(),
    }
    await db.enquiries.update_one({"id": data.enquiry_id}, {"$set": updates})
    doc = await db.enquiries.find_one({"id": data.enquiry_id}, {"_id": 0})
    # notify admins on graduation to New
    if exist.get("status") == "Partial":
        await _notify_admins_new_enquiry(doc, partial=False)
        # confirmation email to visitor if provided
        if doc.get("email"):
            s = await _get_site_settings()
            rt = (s.get("enquiry") or {}).get("response_time_text") or "Our team will reach out shortly."
            await notify({"email": doc["email"], "name": doc.get("name", "")}, "enquiry_received_visitor", {"response_time": rt})
    return {"ok": True}


@api.post("/public/enquiries")
async def enquiries_single_shot(data: Dict[str, Any], request: Request):
    """Single-shot submit — used by Contact page and prefilled flows."""
    ip = request.client.host if request.client else "unknown"
    if (data or {}).get("website"):
        raise HTTPException(400, "Invalid submission")
    await _rate_limit_public(ip, "enquiry")
    name = (data.get("name") or "").strip()
    phone_code = data.get("phone_code") or "+91"
    phone = (data.get("phone") or "").strip()
    if not name or not phone:
        raise HTTPException(400, "Name and phone are required")
    consent = await _require_privacy(data.get("privacy_accepted")) if data.get("entry_point") == "Contact Page" else None
    e164, pc = require_phone(phone, phone_code)
    phone_digits = _digits_only(e164)
    linked = await _find_duplicate_link(phone_digits, 30)
    now = now_iso()
    doc = {
        "id": uid(),
        "privacy_consent": consent,
        "name": name[:120],
        "phone": e164,
        "phone_country": pc,
        "phone_digits": phone_digits,
        "i_am_a": data.get("i_am_a") or "Other",
        "services_wanted": data.get("services_wanted") or [],
        "budget_range": data.get("budget_range") or "",
        "email": (data.get("email") or "").strip().lower(),
        "song_name": data.get("song_name") or "",
        "song_link": data.get("song_link") or "",
        "release_stage": data.get("release_stage") or "",
        "message": data.get("message") or "",
        "entry_point": data.get("entry_point") or "Direct",
        "page_url": (data.get("page_url") or "")[:400],
        "referrer": (data.get("referrer") or "")[:400],
        "utm": data.get("utm") or {},
        "status": "New",
        "assignee": "",
        "lost_reason": "",
        "linked_prior_id": linked,
        "notes": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.enquiries.insert_one(doc)
    await _notify_admins_new_enquiry(doc, partial=False)
    return {"ok": True, "id": doc["id"]}


@api.get("/admin/enquiries")
async def admin_list_enquiries(
    status_filter: Optional[str] = Query(None, alias="status"),
    service: Optional[str] = None,
    budget: Optional[str] = None,
    entry: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 200,
    user: Dict = Depends(require_role("admin")),
):
    query: Dict[str, Any] = {}
    if status_filter:
        query["status"] = status_filter
    if service:
        query["services_wanted"] = service
    if budget:
        query["budget_range"] = budget
    if entry:
        query["entry_point"] = entry
    date_q: Dict[str, Any] = {}
    if date_from:
        date_q["$gte"] = date_from
    if date_to:
        date_q["$lte"] = date_to
    if date_q:
        query["created_at"] = date_q
    if q:
        _sq = _re.escape(q)
        query["$or"] = [
            {"name": {"$regex": _sq, "$options": "i"}},
            {"phone_digits": {"$regex": _digits_only(q) or _sq, "$options": "i"}},
        ]
    items = await db.enquiries.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    # counters
    now = datetime.now(timezone.utc)
    today = (now - timedelta(days=1)).isoformat()
    week = (now - timedelta(days=7)).isoformat()
    new_today = await db.enquiries.count_documents({"status": {"$in": ["New", "Contacted", "Qualified"]}, "created_at": {"$gte": today}})
    new_week = await db.enquiries.count_documents({"status": {"$in": ["New", "Contacted", "Qualified"]}, "created_at": {"$gte": week}})
    total_new = await db.enquiries.count_documents({"status": "New"})
    total_won = await db.enquiries.count_documents({"status": "Won"})
    total_pipeline = await db.enquiries.count_documents({"status": {"$in": ENQUIRY_STATUSES}})
    conv = round((total_won / total_pipeline) * 100, 1) if total_pipeline else 0.0
    return {"items": items, "counters": {"today": new_today, "week": new_week, "conversion_rate": conv, "won": total_won, "total": total_pipeline}}


@api.patch("/admin/enquiries/{eid}")
async def admin_update_enquiry(eid: str, data: EnquiryAdminUpdate, user: Dict = Depends(require_role("admin"))):
    updates: Dict[str, Any] = {}
    if data.status:
        if data.status not in ENQUIRY_STATUSES:
            raise HTTPException(400, "Invalid status")
        updates["status"] = data.status
        if data.status == "Lost" and data.lost_reason:
            updates["lost_reason"] = data.lost_reason
    if data.assignee is not None:
        updates["assignee"] = data.assignee
    if data.admin_note:
        note = {"by": user.get("name") or user.get("email"), "at": now_iso(), "text": data.admin_note}
        await db.enquiries.update_one({"id": eid}, {"$push": {"notes": note}})
    if updates:
        updates["updated_at"] = now_iso()
        r = await db.enquiries.update_one({"id": eid}, {"$set": updates})
        if r.matched_count == 0:
            raise HTTPException(404, "Enquiry not found")
    return await db.enquiries.find_one({"id": eid}, {"_id": 0})


@api.get("/admin/enquiries/export.csv")
async def admin_export_enquiries(user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import StreamingResponse
    import csv
    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Name", "Phone", "Type", "Services", "Budget", "Entry", "Status", "Page URL", "UTM Source", "UTM Medium", "UTM Campaign", "Assignee", "Lost Reason"])
    async for e in db.enquiries.find({}, {"_id": 0}).sort("created_at", -1):
        utm = e.get("utm") or {}
        w.writerow([
            e.get("created_at", "")[:19], e.get("name", ""), e.get("phone", ""),
            e.get("i_am_a", ""), "; ".join(e.get("services_wanted") or []),
            e.get("budget_range", ""), e.get("entry_point", ""), e.get("status", ""),
            e.get("page_url", ""), utm.get("source", ""), utm.get("medium", ""),
            utm.get("campaign", ""), e.get("assignee", ""), e.get("lost_reason", ""),
        ])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=enquiries.csv"})


@api.post("/admin/enquiries/whatsapp-log")
async def admin_log_whatsapp_enquiry(data: ManualWhatsAppLogIn, user: Dict = Depends(require_role("admin"))):
    e164, pc = require_phone(data.phone)
    phone_digits = _digits_only(e164)
    linked = await _find_duplicate_link(phone_digits, 30)
    now = now_iso()
    doc = {
        "id": uid(),
        "name": data.name[:120],
        "phone": e164,
        "phone_country": pc,
        "phone_digits": phone_digits,
        "i_am_a": "Other",
        "services_wanted": data.services_wanted or [],
        "budget_range": data.budget_range or "",
        "email": "",
        "song_name": "",
        "song_link": "",
        "release_stage": "",
        "message": data.message or "",
        "entry_point": data.entry_point or "WhatsApp Manual",
        "page_url": "",
        "referrer": "",
        "utm": {"source": "whatsapp"},
        "status": "New",
        "assignee": user.get("name") or user.get("email") or "",
        "lost_reason": "",
        "linked_prior_id": linked,
        "notes": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.enquiries.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


# ============ MUSIC MARKETING CALCULATOR ============
DEFAULT_CALC_CONFIG = {
    "id": "calculator_config",
    "min_viable_budget": 25000,
    "min_viable_message": "At this budget we'd suggest starting with our free services and a focused single-service campaign.",
    "min_viable_service": "Influencer Marketing",
    "disclaimer": "These are estimates based on past campaigns. Actual results depend on the song, the audience and the season. Nothing here is a guaranteed outcome.",
    "duration_days": {"Song Launch": [14, 21], "Grow Followers": [21, 30], "More Streams": [21, 45], "Get Show Bookings": [30, 45], "Brand Awareness": [21, 30]},
    "reach_per_rupee": [8, 15],  # range multiplier
    # allocation[goal][release_stage] = list of {service, pct, deliverable_per_rupee: [min,max], unit}
    "allocation": {
        "Song Launch": {
            "unreleased": [
                {"service": "Free Distribution", "pct": 0, "free": True},
                {"service": "Influencer Marketing", "pct": 45, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"},
                {"service": "UGC Playlisting", "pct": 20, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"},
                {"service": "YouTube Ads", "pct": 15, "deliverable_per_rupee": [40, 70], "unit": "views"},
                {"service": "Meta Ads", "pct": 15, "deliverable_per_rupee": [80, 140], "unit": "reach"},
                {"service": "TV & Radio Pitching", "pct": 5, "deliverable_per_rupee": [0.00004, 0.00008], "unit": "media placements"},
            ],
            "releasing_soon": [
                {"service": "Free Distribution", "pct": 0, "free": True},
                {"service": "Influencer Marketing", "pct": 40, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"},
                {"service": "UGC Playlisting", "pct": 25, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"},
                {"service": "YouTube Ads", "pct": 15, "deliverable_per_rupee": [40, 70], "unit": "views"},
                {"service": "Meta Ads", "pct": 15, "deliverable_per_rupee": [80, 140], "unit": "reach"},
                {"service": "TV & Radio Pitching", "pct": 5, "deliverable_per_rupee": [0.00004, 0.00008], "unit": "media placements"},
            ],
            "already_released": [
                {"service": "Free Distribution", "pct": 0, "free": True},
                {"service": "Influencer Marketing", "pct": 35, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"},
                {"service": "UGC Playlisting", "pct": 25, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"},
                {"service": "YouTube Ads", "pct": 20, "deliverable_per_rupee": [40, 70], "unit": "views"},
                {"service": "Meta Ads", "pct": 20, "deliverable_per_rupee": [80, 140], "unit": "reach"},
            ],
        },
        "Grow Followers": {
            "unreleased": [{"service": "Influencer Marketing", "pct": 60, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Meta Ads", "pct": 40, "deliverable_per_rupee": [3, 6], "unit": "new followers"}],
            "releasing_soon": [{"service": "Influencer Marketing", "pct": 55, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Meta Ads", "pct": 45, "deliverable_per_rupee": [3, 6], "unit": "new followers"}],
            "already_released": [{"service": "Influencer Marketing", "pct": 50, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Meta Ads", "pct": 50, "deliverable_per_rupee": [3, 6], "unit": "new followers"}],
        },
        "More Streams": {
            "unreleased": [{"service": "Free Distribution", "pct": 0, "free": True}, {"service": "UGC Playlisting", "pct": 45, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"}, {"service": "YouTube Ads", "pct": 30, "deliverable_per_rupee": [40, 70], "unit": "views"}, {"service": "Influencer Marketing", "pct": 25, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}],
            "releasing_soon": [{"service": "Free Distribution", "pct": 0, "free": True}, {"service": "UGC Playlisting", "pct": 40, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"}, {"service": "YouTube Ads", "pct": 35, "deliverable_per_rupee": [40, 70], "unit": "views"}, {"service": "Influencer Marketing", "pct": 25, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}],
            "already_released": [{"service": "UGC Playlisting", "pct": 45, "deliverable_per_rupee": [0.0003, 0.0006], "unit": "playlist placements"}, {"service": "YouTube Ads", "pct": 35, "deliverable_per_rupee": [40, 70], "unit": "views"}, {"service": "Influencer Marketing", "pct": 20, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}],
        },
        "Get Show Bookings": {
            "unreleased": [{"service": "Meta Ads", "pct": 50, "deliverable_per_rupee": [0.00004, 0.00010], "unit": "qualified show leads"}, {"service": "Influencer Marketing", "pct": 30, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Live Show Bookings Setup", "pct": 20, "deliverable_per_rupee": [0.00002, 0.00005], "unit": "booking enquiries"}],
            "releasing_soon": [{"service": "Meta Ads", "pct": 55, "deliverable_per_rupee": [0.00004, 0.00010], "unit": "qualified show leads"}, {"service": "Influencer Marketing", "pct": 25, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Live Show Bookings Setup", "pct": 20, "deliverable_per_rupee": [0.00002, 0.00005], "unit": "booking enquiries"}],
            "already_released": [{"service": "Meta Ads", "pct": 60, "deliverable_per_rupee": [0.00004, 0.00010], "unit": "qualified show leads"}, {"service": "Live Show Bookings Setup", "pct": 25, "deliverable_per_rupee": [0.00002, 0.00005], "unit": "booking enquiries"}, {"service": "Influencer Marketing", "pct": 15, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}],
        },
        "Brand Awareness": {
            "unreleased": [{"service": "Meta Ads", "pct": 45, "deliverable_per_rupee": [80, 140], "unit": "reach"}, {"service": "Influencer Marketing", "pct": 35, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Creative Studio", "pct": 20, "deliverable_per_rupee": [0.00004, 0.00009], "unit": "creative assets"}],
            "releasing_soon": [{"service": "Meta Ads", "pct": 45, "deliverable_per_rupee": [80, 140], "unit": "reach"}, {"service": "Influencer Marketing", "pct": 35, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Creative Studio", "pct": 20, "deliverable_per_rupee": [0.00004, 0.00009], "unit": "creative assets"}],
            "already_released": [{"service": "Meta Ads", "pct": 45, "deliverable_per_rupee": [80, 140], "unit": "reach"}, {"service": "Influencer Marketing", "pct": 35, "deliverable_per_rupee": [0.0006, 0.0009], "unit": "creator Reels"}, {"service": "Creative Studio", "pct": 20, "deliverable_per_rupee": [0.00004, 0.00009], "unit": "creative assets"}],
        },
    },
    "free_included": ["Free Distribution", "Expert Talk", "TV & Radio Pitching", "Legal Resources"],
    "change_log": [],
}


async def _get_calc_config() -> Dict:
    doc = await db.settings.find_one({"id": "calculator_config"}, {"_id": 0})
    if not doc:
        await db.settings.update_one({"id": "calculator_config"}, {"$set": DEFAULT_CALC_CONFIG}, upsert=True)
        return DEFAULT_CALC_CONFIG
    out = dict(DEFAULT_CALC_CONFIG)
    out.update(doc)
    return out


def _fmt_range(a: float, b: float, unit: str) -> str:
    def r(x):
        if x >= 1000000:
            return f"{x/1000000:.1f}M".rstrip("0").rstrip(".")
        if x >= 1000:
            return f"{int(round(x/1000))}K"
        return str(int(round(x)))
    return f"{r(a)}–{r(b)} {unit}"


def _compute_plan(cfg: Dict, budget: int, goal: str, stage: str, language: str) -> Dict:
    alloc = ((cfg.get("allocation") or {}).get(goal) or {}).get(stage) or []
    below_min = budget < int(cfg.get("min_viable_budget") or 25000)
    lines: List[Dict[str, Any]] = []
    if not below_min:
        for a in alloc:
            pct = int(a.get("pct") or 0)
            amt = int(round(budget * pct / 100))
            if a.get("free"):
                lines.append({
                    "service": a.get("service"),
                    "pct": 0,
                    "amount": 0,
                    "free": True,
                    "deliverable": "Included at no cost",
                })
            else:
                drange = a.get("deliverable_per_rupee") or [0, 0]
                lo = amt * float(drange[0])
                hi = amt * float(drange[1])
                lines.append({
                    "service": a.get("service"),
                    "pct": pct,
                    "amount": amt,
                    "free": False,
                    "deliverable": _fmt_range(lo, hi, a.get("unit") or ""),
                })
    reach = cfg.get("reach_per_rupee") or [8, 15]
    reach_low = int(round(budget * float(reach[0])))
    reach_high = int(round(budget * float(reach[1])))
    dur = ((cfg.get("duration_days") or {}).get(goal) or [14, 21])
    return {
        "below_min": below_min,
        "min_viable_budget": int(cfg.get("min_viable_budget") or 25000),
        "min_viable_message": cfg.get("min_viable_message") or "",
        "min_viable_service": cfg.get("min_viable_service") or "",
        "lines": lines,
        "reach_range": [reach_low, reach_high],
        "reach_label": _fmt_range(reach_low, reach_high, "estimated reach"),
        "duration_days": dur,
        "duration_label": f"{dur[0]}–{dur[1]} days",
        "free_included": cfg.get("free_included") or [],
        "disclaimer": cfg.get("disclaimer") or "",
    }


# Old calculator routes retired 2026-10-16; see calculator_routes.py.
async def public_calc_config_old():
    cfg = await _get_calc_config()
    # trim to what the frontend actually needs
    return {
        "min_viable_budget": cfg.get("min_viable_budget"),
        "min_viable_message": cfg.get("min_viable_message"),
        "goals": list((cfg.get("allocation") or {}).keys()),
        "stages": ["unreleased", "releasing_soon", "already_released"],
        "languages": ["Punjabi", "Hindi", "Haryanvi", "English", "Other"],
        "disclaimer": cfg.get("disclaimer"),
        "free_included": cfg.get("free_included"),
    }


async def public_calc_run(data: Dict[str, Any]):
    cfg = await _get_calc_config()
    budget = int(data.get("budget") or 0)
    goal = data.get("goal") or "Song Launch"
    stage = data.get("release_stage") or "unreleased"
    language = data.get("language") or "Other"
    plan = _compute_plan(cfg, budget, goal, stage, language)
    doc = {
        "id": uid(),
        "budget": budget, "goal": goal, "release_stage": stage, "language": language,
        "plan": plan,
        "logged_in": bool(data.get("logged_in")),
        "converted_to_enquiry_id": None,
        "utm": data.get("utm") or {},
        "created_at": now_iso(),
    }
    await db.calculator_saves.insert_one(doc)
    return {"id": doc["id"], "plan": plan}


async def public_calc_pdf(data: Dict[str, Any]):
    """Generates a simple PDF of the plan AND records a lead."""
    from fastapi.responses import StreamingResponse
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen import canvas as pdfcanvas

    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    phone_code = data.get("phone_code") or "+91"
    if not name or not phone:
        raise HTTPException(400, "Name and phone required for PDF download")

    budget = int(data.get("budget") or 0)
    goal = data.get("goal") or "Song Launch"
    stage = data.get("release_stage") or "unreleased"
    language = data.get("language") or "Other"
    cfg = await _get_calc_config()
    plan = _compute_plan(cfg, budget, goal, stage, language)

    # Save as enquiry
    e164, pc = require_phone(phone, phone_code)
    phone_digits = _digits_only(e164)
    linked = await _find_duplicate_link(phone_digits, 30)
    now = now_iso()
    services_w = [l.get("service") for l in plan.get("lines", []) if not l.get("free")]
    enq = {
        "id": uid(),
        "name": name[:120],
        "phone": e164,
        "phone_country": pc,
        "phone_digits": phone_digits,
        "i_am_a": data.get("i_am_a") or "Artist",
        "services_wanted": services_w,
        "budget_range": f"Around Rs. {budget:,}",
        "email": (data.get("email") or "").strip().lower(),
        "song_name": "",
        "song_link": "",
        "release_stage": stage,
        "message": f"Calculator plan · Goal: {goal} · Language: {language}",
        "entry_point": "Calculator PDF",
        "page_url": "/calculator",
        "referrer": "",
        "utm": data.get("utm") or {},
        "status": "New",
        "assignee": "",
        "lost_reason": "",
        "linked_prior_id": linked,
        "notes": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.enquiries.insert_one(enq)
    await _notify_admins_new_enquiry(enq, partial=False)

    # Build PDF
    buf = _io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=A4)
    W, H = A4
    c.setFillColor(HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 22)
    c.drawString(20 * mm, H - 25 * mm, "Cross Media")
    c.setFont("Helvetica", 10)
    c.setFillColor(HexColor("#64748b"))
    c.drawString(20 * mm, H - 32 * mm, "Music Marketing Calculator — Recommended Plan")

    c.setFillColor(HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 14)
    y = H - 45 * mm
    c.drawString(20 * mm, y, f"Prepared for: {name}"); y -= 6 * mm
    c.setFont("Helvetica", 11)
    c.drawString(20 * mm, y, f"Budget: Rs. {budget:,}    Goal: {goal}    Stage: {stage.replace('_',' ').title()}    Language: {language}"); y -= 10 * mm

    c.setFont("Helvetica-Bold", 12)
    c.drawString(20 * mm, y, "Recommended structure"); y -= 6 * mm
    c.setFont("Helvetica", 10)
    for l in plan.get("lines", []):
        share = f"{l.get('pct',0)}%"
        amt = f"Rs. {l.get('amount',0):,}" if not l.get("free") else "Included free"
        c.setFillColor(HexColor("#0f172a"))
        c.drawString(22 * mm, y, f"• {l.get('service','')}  —  {share}  —  {amt}")
        y -= 5 * mm
        c.setFillColor(HexColor("#475569"))
        c.drawString(26 * mm, y, f"  {l.get('deliverable','')}")
        y -= 7 * mm
        if y < 60 * mm:
            c.showPage(); y = H - 30 * mm
    y -= 4 * mm
    c.setFillColor(HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, y, f"Estimated reach: {plan.get('reach_label','')}"); y -= 5 * mm
    c.drawString(20 * mm, y, f"Estimated duration: {plan.get('duration_label','')}"); y -= 5 * mm
    c.setFont("Helvetica", 10)
    c.setFillColor(HexColor("#64748b"))
    c.drawString(20 * mm, y, "Included free with every Cross Media account:"); y -= 5 * mm
    for f in plan.get("free_included", []):
        c.drawString(24 * mm, y, f"• {f}  (Rs. 0)"); y -= 4 * mm
    y -= 4 * mm
    c.setFillColor(HexColor("#334155"))
    c.setFont("Helvetica-Oblique", 9)
    from textwrap import wrap
    for line in wrap(plan.get("disclaimer", ""), 100):
        c.drawString(20 * mm, y, line); y -= 4 * mm
    c.showPage()
    c.save()
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=cross-media-plan.pdf"})


async def admin_get_calc_config(user: Dict = Depends(require_role("admin"))):
    return await _get_calc_config()


async def admin_update_calc_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"min_viable_budget", "min_viable_message", "min_viable_service", "disclaimer", "duration_days", "reach_per_rupee", "allocation", "free_included"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    log_entry = {"by": user.get("name") or user.get("email"), "at": now_iso(), "fields": list(updates.keys())}
    updates["updated_at"] = now_iso()
    await db.settings.update_one(
        {"id": "calculator_config"},
        {"$set": updates, "$push": {"change_log": {"$each": [log_entry], "$slice": -100}}},
        upsert=True,
    )
    return await _get_calc_config()


async def admin_calc_stats(user: Dict = Depends(require_role("admin"))):
    total = await db.calculator_saves.count_documents({})
    converted = await db.calculator_saves.count_documents({"converted_to_enquiry_id": {"$ne": None}})
    conv_rate = round((converted / total) * 100, 1) if total else 0.0
    # top budget ranges
    async def _range_label(b):
        if b < 25000: return "Below 25K"
        if b < 50000: return "25K–50K"
        if b < 100000: return "50K–1L"
        if b < 200000: return "1L–2L"
        if b < 500000: return "2L–5L"
        return "5L+"
    buckets: Dict[str, int] = {}
    goals: Dict[str, int] = {}
    async for s in db.calculator_saves.find({}, {"_id": 0, "budget": 1, "goal": 1}).sort("created_at", -1).limit(2000):
        b = int(s.get("budget") or 0)
        rl = await _range_label(b)
        buckets[rl] = buckets.get(rl, 0) + 1
        g = s.get("goal") or "Other"
        goals[g] = goals.get(g, 0) + 1
    return {
        "total": total, "converted": converted, "conversion_rate": conv_rate,
        "buckets": sorted([{"label": k, "count": v} for k, v in buckets.items()], key=lambda x: -x["count"]),
        "goals": sorted([{"goal": k, "count": v} for k, v in goals.items()], key=lambda x: -x["count"]),
    }


# ============ LEGAL TEMPLATES — extras (preview, zip, download count) ============
@api.get("/free-services/legal-templates/{tid}/preview")
async def artist_preview_legal_template(tid: str, user: Dict = Depends(require_role("artist"))):
    t = await db.legal_templates.find_one({"id": tid}, {"_id": 0})
    if not t or t.get("hidden"):
        raise HTTPException(404, "Template not found")
    key = t.get("storage_key")
    if not key:
        raise HTTPException(404, "Template file not uploaded yet")
    from fastapi.responses import Response as FastAPIResponse
    try:
        data, ct = await _asyncio.to_thread(get_object, key)
    except Exception:
        raise HTTPException(500, "Preview failed")
    fname = t.get("file_name") or f"{t.get('title', 'template')}.{t.get('format', 'docx')}"
    await db.legal_templates.update_one({"id": tid}, {"$inc": {"preview_count": 1}})
    return FastAPIResponse(
        content=data,
        media_type=ct or "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'inline; filename="{fname}"'},
    )


@api.get("/free-services/legal-templates.zip")
async def artist_download_all_legal_templates(user: Dict = Depends(require_role("artist"))):
    import zipfile
    from fastapi.responses import StreamingResponse
    templates = await db.legal_templates.find(
        {"hidden": {"$ne": True}, "storage_key": {"$ne": ""}},
        {"_id": 0},
    ).sort([("order", 1)]).to_list(500)
    if not templates:
        raise HTTPException(404, "No templates available")
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for t in templates:
            try:
                data, _ct = await _asyncio.to_thread(get_object, t["storage_key"])
                fname = t.get("file_name") or f"{t.get('title', 'template')}.docx"
                cat = (t.get("category") or "Other").replace("/", "-")
                zf.writestr(f"{cat}/{fname}", data)
            except Exception:
                logging.exception(f"zip fetch failed for {t.get('id')}")
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="cross-media-legal-templates.zip"'})


# increment download_count on the existing download endpoint via a wrapper
@api.post("/free-services/legal-templates/{tid}/track-download")
async def artist_track_legal_download(tid: str, user: Dict = Depends(require_role("artist"))):
    await db.legal_templates.update_one({"id": tid}, {"$inc": {"download_count": 1}})
    return {"ok": True}


# ============ LEGAL CATEGORIES (admin) ============
DEFAULT_LEGAL_CATEGORIES = [
    {"id": "collaboration", "name": "Collaboration", "order": 1, "hidden": False},
    {"id": "release", "name": "Release & Rights", "order": 2, "hidden": False},
    {"id": "production", "name": "Production & Shoots", "order": 3, "hidden": False},
    {"id": "promotion", "name": "Promotion", "order": 4, "hidden": False},
]


@api.get("/free-services/legal-categories")
async def public_legal_categories():
    docs = await db.legal_categories.find({"hidden": {"$ne": True}}, {"_id": 0}).sort([("order", 1)]).to_list(50)
    return docs or DEFAULT_LEGAL_CATEGORIES


@api.get("/admin/legal-categories")
async def admin_legal_categories(user: Dict = Depends(require_role("admin"))):
    docs = await db.legal_categories.find({}, {"_id": 0}).sort([("order", 1)]).to_list(50)
    return docs or DEFAULT_LEGAL_CATEGORIES


@api.post("/admin/legal-categories")
async def admin_add_legal_category(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    name = (data.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "Name required")
    cid = data.get("id") or _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or uid()
    order = int(data.get("order") or 100)
    doc = {"id": cid, "name": name, "order": order, "hidden": False}
    await db.legal_categories.update_one({"id": cid}, {"$set": doc}, upsert=True)
    return doc


@api.put("/admin/legal-categories/{cid}")
async def admin_update_legal_category(cid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"name", "order", "hidden"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    await db.legal_categories.update_one({"id": cid}, {"$set": updates}, upsert=True)
    return await db.legal_categories.find_one({"id": cid}, {"_id": 0})


@api.delete("/admin/legal-categories/{cid}")
async def admin_delete_legal_category(cid: str, user: Dict = Depends(require_role("admin"))):
    await db.legal_categories.delete_one({"id": cid})
    return {"ok": True}


# ============ SERVICE PAGES (rich detail + admin editable) ============
FREE_SERVICE_PAGES = [
    {
        "slug": "free-distribution",
        "name": "Free Distribution",
        "one_liner": "Release everywhere. Keep 100% royalty & 100% ownership.",
        "is_free": True,
        "price_label": "FREE",
        "hero_note": "100% Royalty & 100% Ownership",
        "what_this_is": "Release your music on 150+ platforms at no cost. You keep 100% of your royalties and full ownership of your master.",
        "how_it_works": [
            {"title": "Submit your song and artwork", "desc": ""},
            {"title": "We check your files and metadata", "desc": ""},
            {"title": "We deliver to all platforms", "desc": ""},
            {"title": "Live in 7 to 10 days", "desc": ""},
        ],
        "what_you_get": [
            "150+ platforms, including Spotify, Apple Music and JioSaavn",
            "Instagram and Facebook audio library",
            "100% royalty, paid to you",
            "Full ownership of your master",
            "ISRC code and Content ID setup",
        ],
        "good_to_know": "Your song must be fully cleared. Platforms take 7 to 10 days after approval.",
        "faq": [
            {"q": "Is it really free?", "a": "Yes — no fee, no revenue share, no rights transfer. You keep 100% of royalties and your masters."},
            {"q": "How long does it take?", "a": "7 to 10 days from approval to going live."},
            {"q": "Which platforms are covered?", "a": "Spotify, Apple Music, YouTube Music, JioSaavn, Gaana, Amazon Music, IG/FB audio libraries and more."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": "Free with Every Account",
        "order": 1,
    },
    {
        "slug": "expert-talk",
        "name": "Expert Talk",
        "one_liner": "A free one-to-one conversation about your music, career, branding or rights.",
        "is_free": True,
        "price_label": "FREE",
        "what_this_is": "A free call with our team about your music, branding, career or rights.",
        "how_it_works": [
            {"title": "Pick your topic", "desc": ""},
            {"title": "Choose call, WhatsApp or video", "desc": ""},
            {"title": "Tell us when to call", "desc": ""},
            {"title": "We call you and send a written summary", "desc": ""},
        ],
        "what_you_get": [
            "A clear next step, not guesswork",
            "An honest opinion before you spend money",
            "Release strategy and timing advice",
            "Answers on rights and royalties",
        ],
        "good_to_know": "General guidance, not formal legal advice. For a specific contract, use Connect to a Lawyer.",
        "faq": [
            {"q": "Is this really free?", "a": "Yes. No credits deducted, no obligation to buy anything afterwards."},
            {"q": "How long is the call?", "a": "Usually 20–30 minutes. Longer if the topic calls for it."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": "Free with Every Account",
        "order": 2,
    },
    {
        "slug": "media-pitching",
        "name": "TV & Radio Pitching",
        "one_liner": "We take your song to television channels and radio stations across India.",
        "is_free": True,
        "price_label": "FREE",
        "what_this_is": "We take your song to TV channels and radio stations across India.",
        "how_it_works": [],
        "what_you_get": [],
        "good_to_know": "",
        "faq": [
            {"q": "Can you guarantee free coverage?", "a": "No — free pitching is an editorial decision by the outlet. For confirmed plays choose Paid Pitching."},
            {"q": "How soon should I submit?", "a": "Ideally 2–3 weeks before your release date."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": "Free with Every Account",
        "order": 3,
    },
    {
        "slug": "free-artist-audit",
        "name": "Free Artist Audit",
        "one_liner": "A professional review of your Instagram, YouTube and streaming profiles.",
        "is_free": True,
        "price_label": "FREE",
        "what_this_is": "We study your profiles and your catalogue, and send you a report on where you stand and what to fix.",
        "how_it_works": [
            {"title": "Share your profiles and songs", "desc": ""},
            {"title": "Upload your analytics screenshots", "desc": ""},
            {"title": "Our team reviews everything", "desc": ""},
            {"title": "Your report arrives in a few working days", "desc": ""},
        ],
        "what_you_get": [
            "Where your listeners actually are",
            "Which of your songs performs best",
            "What's working on each platform, and what isn't",
            "A priority list of what to fix",
            "A plan for your next release",
        ],
        "good_to_know": "Audience detail needs your analytics screenshots. We never ask for passwords.",
        "faq": [
            {"q": "Do you need my login?", "a": "No — the audit is based on public data and the analytics screenshots you upload."},
            {"q": "How long does it take?", "a": "You'll receive the report within a few working days."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": "Free with Every Account",
        "order": 4,
    },
    {
        "slug": "legal-resources",
        "name": "Legal Resources",
        "one_liner": "Ready-to-use contracts and NOCs in Word format. Free to download.",
        "is_free": True,
        "price_label": "FREE",
        "what_this_is": "Ready-to-use contracts and NOCs in Word format. Free to download and fill in yourself.",
        "how_it_works": [
            {"title": "Pick a template", "desc": ""},
            {"title": "Download the Word file", "desc": ""},
            {"title": "Fill in your details", "desc": ""},
            {"title": "Print and sign", "desc": ""},
        ],
        "what_you_get": [
            "Agreements for composers, lyricists, singers and producers",
            "Split sheet to record ownership shares",
            "NOCs for music and video use",
            "Releases for models and crew",
            "Contracts for influencers, brands and shows",
        ],
        "good_to_know": "General templates, not legal advice. Have a lawyer review before signing.",
        "faq": [
            {"q": "Are these legally valid in India?", "a": "Written for Indian law but tailor them to your situation. Have a lawyer review before signing."},
            {"q": "Can I edit the Word file?", "a": "Yes — every blank line is for you to fill in. Delete any clause that doesn't apply."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": "Free with Every Account",
        "order": 5,
    },
]


def _default_paid_page(s: Dict) -> Dict:
    name = s.get("name") or "Service"
    desc = s.get("description") or ""
    return {
        "slug": s.get("id") or _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
        "name": name,
        "one_liner": desc,
        "is_free": False,
        "cta_mode": "get_started",
        "price_label": f"From {s.get('credits', 0)} credits" if s.get("credits") else "Custom",
        "what_this_is": desc,
        "how_it_works": [
            {"title": "Tell us the brief", "desc": "Share your song, goal and audience."},
            {"title": "We propose a plan", "desc": "Our team builds a plan matched to your budget."},
            {"title": "You approve", "desc": "Confirm the plan and pay via credits or INR."},
            {"title": "Launch & report", "desc": "We run the campaign and share a delivery report."},
        ],
        "what_you_get": [
            "A campaign built for your specific song and audience",
            "Transparent delivery with weekly progress updates",
            "A final performance report you can share with your team",
        ],
        "who_this_is_for": "Artists and labels ready to invest in promotion for a specific release.",
        "good_to_know": "Timelines and outcomes depend on the song, the audience and the season. We share honest projections at the start.",
        "faq": [
            {"q": "How long does a campaign take?", "a": "Usually 2–4 weeks from approval, depending on scope."},
            {"q": "Can I pay in INR?", "a": "Most paid services accept credits by default; some also accept INR. Ask our team."},
        ],
        "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
        "category": s.get("category") or "Paid Service",
        "order": 100,
    }


SHOW_BOOKINGS_PAGE = {
    "slug": "show-bookings",
    "name": "Show Bookings",
    "one_liner": "Meta ads that put your show in front of the right promoters and the right city.",
    "is_free": False,
    "price_label": "",
    "what_this_is": "Targeted Meta campaigns built specifically to generate show and event enquiries — aimed at promoters, event organisers and audiences in the cities you want to play. Not generic awareness ads: the campaign is built around getting booking enquiries into your inbox.",
    "how_it_works": [],
    "what_you_get": [
        "Campaign setup and audience targeting by city and region",
        "Creative built from your existing performance footage and artwork",
        "Enquiry capture — every lead comes to you with name, city and contact",
        "Daily budget managed and adjusted through the run",
        "A report at the end of the campaign",
    ],
    "good_to_know": "",
    "faq": [],
    "cta": {"type": "request_call", "label": "Get Started", "enabled": True},
    "cta_mode": "show_bookings",
    "cta_label": "Get Started",
    "cta_target": "/artist/show-bookings",
    "category": "Paid Ads",
    "order": 303,
}


_SPOTIFY_RENAMES = {
    "spotify_pitch": {"name": "Pitch Directly to Curators", "one_liner": "We pitch your song to independent playlist curators", "what_this_is": "We pitch your song to independent playlist curators", "description": "We pitch your song to independent playlist curators"},
    "spotify_ugc": {"name": "UGC Playlistings", "one_liner": "Get placed on user-curated playlists", "what_this_is": "Get placed on user-curated playlists", "description": "Get placed on user-curated playlists"},
}


async def _rename_spotify_services():
    for slug, f in _SPOTIFY_RENAMES.items():
        await db.service_pages.update_one({"slug": slug}, {"$set": {"name": f["name"], "one_liner": f["one_liner"], "what_this_is": f["what_this_is"], "category": "UGC Playlisting", "cta_label": "Request a Call"}})
        await db.services.update_one({"id": slug}, {"$set": {"name": f["name"], "description": f["description"], "category": "UGC Playlisting"}})
    await db.service_pages.update_many({"category": "Spotify Playlisting"}, {"$set": {"category": "UGC Playlisting"}})
    await db.services.update_many({"category": "Spotify Playlisting"}, {"$set": {"category": "UGC Playlisting"}})
    await db.service_pages.update_one({"slug": "free-artist-audit", "one_liner": {"$regex": "Spotify"}},
                                      {"$set": {"one_liner": "A professional review of your Instagram, YouTube and streaming profiles."}})
    order = await db.settings.find_one({"id": "service_group_order"})
    if order and "Spotify Playlisting" in (order.get("groups") or []):
        await db.settings.update_one({"id": "service_group_order"}, {"$set": {"groups": ["UGC Playlisting" if g == "Spotify Playlisting" else g for g in order["groups"]]}})
    cfg = await db.settings.find_one({"id": "calculator_config"}, {"_id": 0})
    if cfg and "Spotify Playlisting" in str(cfg.get("allocation")):
        import json as _json
        alloc = _json.loads(_json.dumps(cfg["allocation"]).replace("Spotify Playlisting", "UGC Playlisting"))
        await db.settings.update_one({"id": "calculator_config"}, {"$set": {"allocation": alloc}})


async def _seed_service_pages():
    for p in FREE_SERVICE_PAGES + [SHOW_BOOKINGS_PAGE]:
        exist = await db.service_pages.find_one({"slug": p["slug"]})
        if not exist:
            await db.service_pages.insert_one({**p, "id": uid(), "created_at": now_iso(), "updated_at": now_iso()})
    # Free Artist Audit retired: hide the page, keep the record
    await db.service_pages.update_one({"slug": "free-artist-audit"}, {"$set": {"published": False}})
    await db.settings.update_many({"free_included": "Artist Audit"}, {"$pull": {"free_included": "Artist Audit"}})
    # Backfill for any existing paid service
    async for s in db.services.find({}, {"_id": 0}):
        slug = s.get("id")
        if not slug:
            continue
        exist = await db.service_pages.find_one({"slug": slug})
        if not exist:
            page = _default_paid_page(s)
            await db.service_pages.insert_one({**page, "id": uid(), "created_at": now_iso(), "updated_at": now_iso()})
    # Backfill CTA mode: free pages -> detail page, paid pages -> get started
    await db.service_pages.update_many({"cta_mode": {"$exists": False}, "is_free": True}, {"$set": {"cta_mode": "learn_more"}})
    await db.service_pages.update_many({"cta_mode": {"$exists": False}, "is_free": {"$ne": True}}, {"$set": {"cta_mode": "get_started"}})


@api.get("/services/{slug}")
async def get_service_page(slug: str):
    doc = await db.service_pages.find_one({"slug": slug, "published": {"$ne": False}}, {"_id": 0})
    if not doc:
        # try match on paid services
        s = await db.services.find_one({"id": slug}, {"_id": 0})
        if s and not await db.service_pages.find_one({"slug": slug}, {"_id": 1}):
            return _default_paid_page(s)
        raise HTTPException(404, "Service not found")
    return public_service_page(doc, await _cr.rates())


@api.get("/service-pages")
async def list_service_pages():
    docs = await db.service_pages.find({"published": {"$ne": False}}, {"_id": 0}).sort([("order", 1), ("name", 1)]).to_list(200)
    rt = await _cr.rates()
    return [public_service_page(d, rt) for d in docs]


@api.get("/admin/service-pages")
async def admin_list_service_pages(user: Dict = Depends(require_role("admin"))):
    return await db.service_pages.find({}, {"_id": 0}).sort([("order", 1), ("name", 1)]).to_list(200)


@api.put("/admin/service-pages/{slug}")
async def admin_update_service_page(slug: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"name", "one_liner", "is_free", "price_label", "hero_note", "what_this_is", "how_it_works", "what_you_get", "who_this_is_for", "good_to_know", "faq", "cta", "cta_mode", "cta_target", "cta_label", "category", "order"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    updates["updated_at"] = now_iso()
    r = await db.service_pages.update_one({"slug": slug}, {"$set": updates}, upsert=False)
    if r.matched_count == 0:
        raise HTTPException(404, "Service page not found")
    return await db.service_pages.find_one({"slug": slug}, {"_id": 0})


# ---- Service group & card ordering (public + artist Our Services pages) ----
SERVICE_GROUP_SEED = [
    "Free with Every Account",
    "Music Marketing & Growth",
    "Paid Ads",
    "UGC Playlisting",
    "AI Production Studio",
    "Creative Studio",
    "YouTube Growth & Monetisation",
    "Movie Marketing",
    "Rights & Royalties",
]
SERVICE_CARD_SEED = {
    "free-distribution": 101, "expert-talk": 102, "media-pitching": 103, "free-artist-audit": 104, "legal-resources": 105,
    "influencer_marketing": 201, "pages_marketing": 202,
    "youtube_ads": 301, "meta_ads": 302,
    "spotify_pitch": 401, "spotify_ads": 402, "spotify_ugc": 403,
    "ai_music_video": 501, "ai_vfx": 502,
    "creative_visualiser": 601, "creative_posters": 602,
    "yt_growth": 701,
    "movie_marketing": 801,
    "rights_iprs": 901,
}


async def _seed_service_order():
    meta = await db.settings.find_one({"id": "service_order_meta"})
    if meta and meta.get("seeded_v1"):
        return
    await db.service_pages.update_one({"slug": "yt_growth"}, {"$set": {"category": "YouTube Growth & Monetisation"}})
    async for p in db.service_pages.find({}, {"_id": 0, "slug": 1}):
        await db.service_pages.update_one({"slug": p["slug"]}, {"$set": {"order": SERVICE_CARD_SEED.get(p.get("slug"), 1000)}})
    await db.settings.update_one({"id": "service_group_order"}, {"$set": {"groups": SERVICE_GROUP_SEED, "updated_at": now_iso()}}, upsert=True)
    await db.settings.update_one({"id": "service_order_meta"}, {"$set": {"seeded_v1": True, "at": now_iso()}}, upsert=True)


async def _seed_service_ctas_v2():
    """Reset CTA modes: free → learn_more, influencer/pages → direct_link, all other paid → request_call.
    Also rename Media Pitching → TV & Radio Pitching."""
    meta = await db.settings.find_one({"id": "service_cta_v2"})
    if meta and meta.get("seeded"):
        return
    await db.service_pages.update_one({"slug": "media-pitching"}, {"$set": {
        "name": "TV & Radio Pitching",
        "one_liner": "We take your song to television channels and radio stations across India.",
    }})
    await db.service_pages.update_many({"is_free": True}, {"$set": {"cta_mode": "learn_more"}, "$unset": {"cta_target": "", "cta_label": ""}})
    await db.service_pages.update_one({"slug": "influencer_marketing"}, {"$set": {"cta_mode": "direct_link", "cta_target": "/artist/influencers", "cta_label": "Browse Creators"}})
    await db.service_pages.update_one({"slug": "pages_marketing"}, {"$set": {"cta_mode": "direct_link", "cta_target": "/artist/pages", "cta_label": "Browse Pages"}})
    await db.service_pages.update_many(
        {"is_free": {"$ne": True}, "slug": {"$nin": ["influencer_marketing", "pages_marketing"]}},
        {"$set": {"cta_mode": "request_call"}, "$unset": {"cta_target": "", "cta_label": ""}},
    )
    await db.settings.update_one({"id": "service_cta_v2"}, {"$set": {"seeded": True, "at": now_iso()}}, upsert=True)


# ============ PAID SERVICES SUITE (Reels & Design, Creative Studio, 360° Management) ============

NEW_PAID_SERVICE_PAGES_V3 = [
    {"slug": "reels_editing", "name": "Reels Editing", "one_liner": "Edited reels for Instagram and YouTube Shorts, delivered on a fixed timeline.", "category": "Reels & Design Studio", "cta_mode": "packages", "order": 501},
    {"slug": "thumbnail_design", "name": "Thumbnail Design", "one_liner": "Click-worthy YouTube and video thumbnails, designed for your song.", "category": "Reels & Design Studio", "cta_mode": "packages", "order": 503},
    {"slug": "youtube_cover_art", "name": "YouTube Cover Art & Channel Branding", "one_liner": "Banner, profile image and end screens designed as one pack.", "category": "Reels & Design Studio", "cta_mode": "packages", "order": 504},
    {"slug": "music_video_editing", "name": "Music Video Editing", "one_liner": "Turn your footage into a finished music video, edited and colour graded.", "category": "Creative Studio", "cta_mode": "packages", "order": 602},
    {"slug": "yt_channel_setup", "name": "YouTube Channel Setup", "one_liner": "Channel creation, banner, About section, playlists, and basic SEO.", "category": "Creative Studio", "cta_mode": "packages", "order": 603},
    {"slug": "yt_channel_management", "name": "YouTube Channel Management", "one_liner": "Monthly uploads, thumbnails, titles, descriptions, SEO and community posts.", "category": "Creative Studio", "cta_mode": "request_call", "order": 604},
    {"slug": "logo_design", "name": "Logo Design", "one_liner": "3 concepts, 2 revisions, final files in PNG, SVG and PDF.", "category": "Creative Studio", "cta_mode": "packages", "order": 605},
    {"slug": "brand_identity", "name": "Brand Identity Pack", "one_liner": "Logo, colour palette, fonts and a social media kit — a full brand look.", "category": "Creative Studio", "cta_mode": "packages", "order": 606},
    {"slug": "artist_press_kit", "name": "Artist Press Kit", "one_liner": "Bio, photos and a one-pager PDF — everything a journalist or booker will ask for.", "category": "Creative Studio", "cta_mode": "packages", "order": 607},
    {"slug": "mgmt_360", "name": "360° Artist Management", "one_liner": "Your full team. Releases, content, promotion and opportunities, managed for you.", "category": "360° Artist Management", "cta_mode": "mgmt_360", "order": 1101, "hero_note": "Starting from Rs. 30,000 / month"},
]

SEED_PACKAGES_V3 = {
    "reels_editing": [
        {"slug": "reels-single", "name": "Single Reel", "credits": 1200, "delivery_days": 5, "revisions": 1, "scope": ["1 fully edited reel", "Captions and cover frame included", "Optimised for Reels and Shorts"]},
        {"slug": "reels-5", "name": "5 Reels Package", "badge": "MOST POPULAR", "credits": 5000, "delivery_days": 7, "revisions": 2, "scope": ["5 fully edited reels", "Captions and cover frames included", "Optimised for Reels and Shorts"]},
        {"slug": "reels-10", "name": "10 Reels Package", "credits": 9000, "delivery_days": 10, "revisions": 2, "scope": ["10 fully edited reels", "Captions and cover frames included", "Optimised for Reels and Shorts"]},
    ],
    "creative_posters": [
        {"slug": "poster-single", "name": "Single Poster", "credits": 800, "delivery_days": 3, "revisions": 2, "scope": ["1 poster or artwork in your chosen aspect ratio", "Print-ready file"]},
        {"slug": "poster-pack", "name": "Poster & Artwork Pack", "badge": "MOST POPULAR", "credits": 3500, "delivery_days": 5, "revisions": 2, "scope": ["5 designs (poster / social / cover)", "Aspect ratios of your choice", "Print-ready files"]},
    ],
    "thumbnail_design": [
        {"slug": "thumb-single", "name": "Single Thumbnail", "credits": 600, "delivery_days": 2, "revisions": 2, "scope": ["1 click-worthy YouTube thumbnail"]},
        {"slug": "thumb-5", "name": "Pack of 5 Thumbnails", "badge": "MOST POPULAR", "credits": 2500, "delivery_days": 4, "revisions": 2, "scope": ["5 thumbnails", "Two variations per thumbnail to A/B test"]},
    ],
    "youtube_cover_art": [
        {"slug": "yt-brand-pack", "name": "YouTube Cover Art & Branding Pack", "credits": 4000, "delivery_days": 5, "revisions": 2, "scope": ["Channel banner", "Profile image", "End-screen templates", "Community banner"]},
    ],
    "creative_visualiser": [
        {"slug": "vis-standard", "name": "Album Visualiser", "credits": 4500, "delivery_days": 7, "revisions": 2, "scope": ["Visualiser for one track", "Lyric or waveform animation", "1080p, optimised for YouTube"]},
    ],
    "music_video_editing": [
        {"slug": "mve-standard", "name": "Music Video Edit", "credits": 12000, "delivery_days": 10, "revisions": 2, "scope": ["Editing from your raw footage", "Colour graded and audio synced", "Delivered in 1080p and 4K"]},
    ],
    "yt_channel_setup": [
        {"slug": "yt-setup", "name": "YouTube Channel Setup", "credits": 5000, "delivery_days": 5, "revisions": 1, "scope": ["Channel creation and verification", "Banner and profile image", "About section and playlists", "Basic SEO setup"]},
    ],
    "logo_design": [
        {"slug": "logo-standard", "name": "Logo Design", "credits": 4000, "delivery_days": 7, "revisions": 2, "scope": ["3 initial concepts", "2 rounds of revisions", "Final files in PNG, SVG and PDF"]},
    ],
    "brand_identity": [
        {"slug": "brand-pack", "name": "Brand Identity Pack", "credits": 9000, "delivery_days": 10, "revisions": 2, "scope": ["Logo (3 concepts, final files)", "Colour palette and typography", "Social media kit (5 templates)"]},
    ],
    "artist_press_kit": [
        {"slug": "epk-standard", "name": "Artist Press Kit", "credits": 3500, "delivery_days": 5, "revisions": 2, "scope": ["Artist bio (short + long)", "Curated press photos", "One-pager PDF for press and bookers"]},
    ],
}


async def _seed_paid_services_v3():
    meta = await db.settings.find_one({"id": "paid_services_v3"})
    if meta and meta.get("seeded"):
        return
    await db.service_pages.update_one({"slug": "creative_posters"}, {"$set": {
        "name": "Poster & Artwork",
        "category": "Reels & Design Studio",
        "one_liner": "High-impact posters and social artwork designed around your release.",
        "cta_mode": "packages",
        "order": 502,
    }})
    for page in NEW_PAID_SERVICE_PAGES_V3:
        exist = await db.service_pages.find_one({"slug": page["slug"]})
        if exist:
            await db.service_pages.update_one({"slug": page["slug"]}, {"$set": page})
            continue
        defaults = {
            "id": uid(),
            "is_free": False,
            "price_label": "Paid",
            "hero_note": page.get("hero_note", ""),
            "what_this_is": "",
            "how_it_works": [],
            "what_you_get": [],
            "good_to_know": "",
            "faq": [],
            "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        defaults.update(page)
        await db.service_pages.insert_one(defaults)
    new_groups = [
        "Free with Every Account", "Music Marketing & Growth", "Paid Ads", "UGC Playlisting",
        "Reels & Design Studio", "Creative Studio", "AI Production Studio",
        "YouTube Growth & Monetisation", "Movie Marketing", "Rights & Royalties",
        "360° Artist Management",
    ]
    await db.settings.update_one({"id": "service_group_order"}, {"$set": {"groups": new_groups, "updated_at": now_iso()}}, upsert=True)
    for service_slug, pkgs in (SEED_PACKAGES_V3.items() if SEED_DEMO_CATALOG else []):
        for i, p in enumerate(pkgs):
            exist = await db.service_packages.find_one({"slug": p["slug"]})
            if exist:
                continue
            await db.service_packages.insert_one({
                "id": uid(),
                "service_slug": service_slug,
                "slug": p["slug"],
                "name": p["name"],
                "badge": p.get("badge"),
                "credits": p["credits"],
                "delivery_days": p["delivery_days"],
                "revisions": p["revisions"],
                "scope": p.get("scope", []),
                "instant_checkout_enabled": True,
                "monthly_order_cap": 0,
                "sort_order": i * 10,
                "created_at": now_iso(),
                "updated_at": now_iso(),
            })
    await db.settings.update_one({"id": "mgmt_360_config"}, {"$set": {
        "starting_price_inr": 30000,
        "base_tier_label": "What's included at the base plan",
        "headline": "Or let us handle all of it",
        "sub_line": "Your full team. Releases, content, promotion and opportunities, managed for you.",
        "button_label": "Apply for Management",
        "hero_note": "Starting from Rs. 30,000 / month",
        "footer_note": "This is what the base plan covers. Your final plan and price depend on your scale and what you need, and we'll agree it on the call.",
        "included": [
            "Release planning and calendar",
            "Marketing and PR",
            "Rights and royalty tracking",
            "Show bookings pipeline",
            "Brand deals and partnerships",
            "Monthly performance report",
        ],
        "updated_at": now_iso(),
    }}, upsert=True)
    await db.settings.update_one({"id": "paid_services_v3"}, {"$set": {"seeded": True, "at": now_iso()}}, upsert=True)


# ---- Public packages endpoint ----
@api.get("/paid-services/{service_slug}/packages")
async def public_packages(service_slug: str):
    docs = await db.service_packages.find({"service_slug": service_slug, "cost_inr": {"$gt": 0}, "published": {"$ne": False}}, {"_id": 0}).sort("sort_order", 1).to_list(200)
    return await _priced(docs, "credits", hide_cost=True)


# ---- Artist checkout ----
class PaidCheckoutIn(BaseModel):
    package_id: str


@api.post("/artist/paid-services/checkout")
async def artist_paid_checkout(data: PaidCheckoutIn, user: Dict = Depends(require_role("artist"))):
    pkg = await db.service_packages.find_one({"id": data.package_id}, {"_id": 0})
    rates = await _cr.rates()
    if not pkg or _cr.cost_credits(pkg.get("cost_inr"), rates) is None:
        raise HTTPException(404, "Package not found")
    pkg["credits"] = _cr.cost_credits(pkg["cost_inr"], rates)
    pkg["rates"] = _cr.snapshot(rates)
    pkg.pop("cost_inr", None)
    if not pkg.get("instant_checkout_enabled", True):
        raise HTTPException(400, "Instant checkout is paused for this package. Please Request a Call.")
    cap = int(pkg.get("monthly_order_cap") or 0)
    if cap > 0:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        count = await db.service_orders.count_documents({"package_id": pkg["id"], "created_at": {"$gte": cutoff}, "status": {"$ne": "cancelled"}})
        if count >= cap:
            raise HTTPException(400, "This service is at capacity this month. Please Request a Call.")
    need = int(pkg["credits"])
    so_blocked = await _ws.is_blocked(db, pkg["service_slug"])
    so_split = await _ws.charge(db, user["id"], need if so_blocked else 0, 0 if so_blocked else need)
    order = {
        "id": uid(),
        "user_id": user["id"],
        "service_slug": pkg["service_slug"],
        "package_id": pkg["id"],
        "package_snapshot": pkg,
        "credits_charged": need,
        "paid_split": so_split,
        "status": "paid_pending_brief",
        "brief": None,
        "created_at": now_iso(),
    }
    await db.service_orders.insert_one(order)
    await _ws.log_tx(db, uid, now_iso, user["id"], "service_order", so_split, -1, pkg.get("name") or "Service order", order_id=order["id"])
    return {"order_id": order["id"], "status": order["status"], "credits_charged": need}


class BriefIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    footage_urls: List[str] = []
    reference_urls: List[str] = []
    references_text: Optional[str] = None
    deadline: Optional[str] = None
    notes: Optional[str] = None


@api.post("/artist/paid-services/orders/{order_id}/brief")
async def submit_brief(order_id: str, data: BriefIn, user: Dict = Depends(require_role("artist"))):
    order = await db.service_orders.find_one({"id": order_id})
    if not order or order["user_id"] != user["id"]:
        raise HTTPException(404, "Order not found")
    if order["status"] != "paid_pending_brief":
        raise HTTPException(400, "Brief already submitted")
    await db.service_orders.update_one({"id": order_id}, {"$set": {
        "brief": data.model_dump(),
        "status": "brief_submitted",
        "brief_submitted_at": now_iso(),
    }})
    return {"ok": True}


@api.get("/artist/paid-services/orders")
async def my_paid_orders(user: Dict = Depends(require_role("artist"))):
    return await db.service_orders.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/artist/paid-services/orders/{order_id}")
async def my_paid_order(order_id: str, user: Dict = Depends(require_role("artist"))):
    order = await db.service_orders.find_one({"id": order_id}, {"_id": 0})
    if not order or order["user_id"] != user["id"]:
        raise HTTPException(404, "Order not found")
    return order


# ---- 360° Artist Management ----
class Mgmt360In(BaseModel):
    model_config = ConfigDict(extra="ignore")
    artist_name: str
    contact_phone: str
    current_situation: str
    goals: str
    monthly_listeners: Optional[str] = None
    notable_releases: Optional[str] = None
    social_links: Optional[str] = None


MGMT_ALLOWED_STATUSES = ("applied", "under_review", "call_scheduled", "onboarded", "not_a_fit")


@api.get("/mgmt-360/config")
async def get_mgmt_config():
    doc = await db.settings.find_one({"id": "mgmt_360_config"}, {"_id": 0}) or {}
    # Artists and visitors see credits only.
    cr = _cr.price_credits(doc.get("starting_price_inr"), await _cr.rates())
    out = {k: v for k, v in doc.items() if k != "starting_price_inr"}
    if cr:
        out["hero_note"] = f"Starting from {cr:,} credits / month"
    return out


@api.get("/admin/mgmt-360/config")
async def admin_get_mgmt_config(user: Dict = Depends(require_role("admin"))):
    return await db.settings.find_one({"id": "mgmt_360_config"}, {"_id": 0}) or {}


@api.put("/admin/mgmt-360/config")
async def update_mgmt_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"starting_price_inr", "base_tier_label", "hero_note", "included", "sub_line", "headline", "button_label", "footer_note"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No fields to update")
    updates["updated_at"] = now_iso()
    await db.settings.update_one({"id": "mgmt_360_config"}, {"$set": updates}, upsert=True)
    return await db.settings.find_one({"id": "mgmt_360_config"}, {"_id": 0})


@api.post("/artist/mgmt-360/apply")
async def apply_mgmt(data: Mgmt360In, user: Dict = Depends(require_role("artist"))):
    existing = await db.mgmt_applications.find_one({"user_id": user["id"], "status": {"$in": ["applied", "under_review", "call_scheduled"]}})
    if existing:
        raise HTTPException(400, "You already have an application in progress")
    doc = {
        "id": uid(),
        "user_id": user["id"],
        **data.model_dump(),
        "contact_phone": require_phone(data.contact_phone)[0],
        "status": "applied",
        "created_at": now_iso(),
    }
    await db.mgmt_applications.insert_one(doc)
    return {"application_id": doc["id"], "status": doc["status"]}


@api.get("/artist/mgmt-360/status")
async def get_mgmt_status(user: Dict = Depends(require_role("artist"))):
    return await db.mgmt_applications.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(50)


@api.get("/admin/mgmt-360/applications")
async def list_mgmt_apps(user: Dict = Depends(require_role("admin"))):
    docs = await db.mgmt_applications.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        u = await db.users.find_one({"id": d["user_id"]}, {"_id": 0, "email": 1, "name": 1, "phone": 1})
        d["applicant"] = u
    return docs


class MgmtUpdateIn(BaseModel):
    status: str
    call_scheduled_at: Optional[str] = None
    admin_note: Optional[str] = None


@api.put("/admin/mgmt-360/applications/{app_id}")
async def update_mgmt_app(app_id: str, data: MgmtUpdateIn, user: Dict = Depends(require_role("admin"))):
    if data.status not in MGMT_ALLOWED_STATUSES:
        raise HTTPException(400, "Invalid status")
    updates = {"status": data.status, "updated_at": now_iso()}
    if data.call_scheduled_at:
        updates["call_scheduled_at"] = data.call_scheduled_at
    if data.admin_note is not None:
        updates["admin_note"] = data.admin_note
    r = await db.mgmt_applications.update_one({"id": app_id}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Application not found")
    return await db.mgmt_applications.find_one({"id": app_id}, {"_id": 0})


# ---- Admin packages & orders ----
@api.get("/admin/service-packages")
async def admin_list_packages(user: Dict = Depends(require_role("admin"))):
    return await _priced(await db.service_packages.find({}, {"_id": 0}).sort([("service_slug", 1), ("sort_order", 1)]).to_list(500), "credits")


class PackageUpdateIn(BaseModel):
    description: Optional[str] = None
    published: Optional[bool] = None
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    badge: Optional[str] = None
    cost_inr: Optional[float] = None
    delivery_days: Optional[int] = None
    revisions: Optional[int] = None
    scope: Optional[List[str]] = None
    instant_checkout_enabled: Optional[bool] = None
    monthly_order_cap: Optional[int] = None
    sort_order: Optional[int] = None


@api.post("/admin/service-packages")
async def admin_create_service_package(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    data = _clean_price_input(data)
    if data.get("service_slug") not in SEED_PACKAGES_V3 or not (data.get("name") or "").strip() or not data.get("cost_inr"):
        raise HTTPException(400, "Service, name and rupee cost are required")
    doc = {"id": uid(), "service_slug": data["service_slug"], "slug": f"{data['service_slug']}-{uid()[:6]}", "name": data["name"].strip(),
           "description": data.get("description") or "", "scope": [s for s in (data.get("scope") or []) if str(s).strip()], "cost_inr": data["cost_inr"],
           "published": bool(data.get("published")), "sort_order": int(data.get("sort_order") or 0), "delivery_days": data.get("delivery_days"),
           "instant_checkout_enabled": True, "created_at": now_iso(), "updated_at": now_iso()}
    await db.service_packages.insert_one(dict(doc))
    return doc


@api.delete("/admin/service-packages/{pkg_id}")
async def admin_delete_service_package(pkg_id: str, user: Dict = Depends(require_role("admin"))):
    await db.service_packages.delete_one({"id": pkg_id})
    return {"ok": True}


@api.get("/admin/service-slugs")
async def admin_service_slugs(user: Dict = Depends(require_role("admin"))):
    return [{"slug": s, "name": s.replace("_", " ").title()} for s in SEED_PACKAGES_V3]


@api.put("/admin/service-packages/{pkg_id}")
async def admin_update_service_package(pkg_id: str, data: PackageUpdateIn, user: Dict = Depends(require_role("admin"))):
    updates = _clean_price_input({k: v for k, v in data.model_dump(exclude_unset=True).items()})
    if not updates:
        raise HTTPException(400, "No fields to update")
    updates["updated_at"] = now_iso()
    r = await db.service_packages.update_one({"id": pkg_id}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Package not found")
    return await db.service_packages.find_one({"id": pkg_id}, {"_id": 0})


@api.get("/admin/service-orders")
async def admin_list_orders(service_slug: Optional[str] = None, status_filter: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
    q: Dict[str, Any] = {}
    if service_slug: q["service_slug"] = service_slug
    if status_filter: q["status"] = status_filter
    docs = await db.service_orders.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        u = await db.users.find_one({"id": d["user_id"]}, {"_id": 0, "email": 1, "name": 1, "phone": 1})
        d["customer"] = u
    return docs


class OrderStatusIn(BaseModel):
    status: str
    admin_note: Optional[str] = None


@api.put("/admin/service-orders/{order_id}")
async def admin_update_order(order_id: str, data: OrderStatusIn, user: Dict = Depends(require_role("admin"))):
    valid = {"paid_pending_brief", "brief_submitted", "in_progress", "delivered", "cancelled"}
    if data.status not in valid:
        raise HTTPException(400, "Invalid status")
    updates = {"status": data.status, "updated_at": now_iso()}
    if data.admin_note is not None:
        updates["admin_note"] = data.admin_note
    r = await db.service_orders.update_one({"id": order_id}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Order not found")
    if data.status == "cancelled":
        o = await db.service_orders.find_one_and_update({"id": order_id, "refunded": {"$ne": True}}, {"$set": {"refunded": True}})
        if o and o.get("credits_charged"):
            back = await _ws.refund(db, o["user_id"], o.get("paid_split"), int(o["credits_charged"]))
            await db.service_orders.update_one({"id": order_id}, {"$set": {"refund_split": back, "refunded_at": now_iso()}})
            await _ws.log_tx(db, uid, now_iso, o["user_id"], "order_refund", back, 1, "Service order cancelled — refund", order_id=order_id)
    return await db.service_orders.find_one({"id": order_id}, {"_id": 0})



async def _seed_free_service_copy_v2():
    """Overwrite the 5 free service pages with the shorter user-approved copy and drop who_this_is_for."""
    meta = await db.settings.find_one({"id": "free_service_copy_v2"})
    if meta and meta.get("seeded"):
        return
    fields = ("what_this_is", "how_it_works", "what_you_get", "good_to_know", "faq", "one_liner", "name", "hero_note")
    for page in FREE_SERVICE_PAGES:
        patch = {k: page[k] for k in fields if k in page}
        # Cap FAQ to 4 items just in case
        if isinstance(patch.get("faq"), list):
            patch["faq"] = patch["faq"][:4]
        await db.service_pages.update_one({"slug": page["slug"]}, {"$set": patch, "$unset": {"who_this_is_for": ""}})
    await db.settings.update_one({"id": "free_service_copy_v2"}, {"$set": {"seeded": True, "at": now_iso()}}, upsert=True)


async def _seed_auth_provider_backfill():
    """Backfill auth_provider on users predating the Google Sign-In field."""
    meta = await db.settings.find_one({"id": "auth_provider_backfill_v1"})
    if meta and meta.get("seeded"):
        return
    await db.users.update_many({"auth_provider": {"$exists": False}}, {"$set": {"auth_provider": "email"}})
    await db.settings.update_one({"id": "auth_provider_backfill_v1"}, {"$set": {"seeded": True, "at": now_iso()}}, upsert=True)



async def _get_service_groups() -> List[str]:
    doc = await db.settings.find_one({"id": "service_group_order"}, {"_id": 0})
    return (doc or {}).get("groups") or SERVICE_GROUP_SEED


@api.get("/service-groups")
async def public_service_groups():
    return {"groups": await _get_service_groups()}


@api.put("/admin/service-groups")
async def admin_update_service_groups(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    groups = (data or {}).get("groups")
    if not isinstance(groups, list) or not groups or not all(isinstance(g, str) and g.strip() for g in groups):
        raise HTTPException(400, "groups must be a non-empty list of names")
    await db.settings.update_one({"id": "service_group_order"}, {"$set": {"groups": [g.strip() for g in groups], "updated_at": now_iso()}}, upsert=True)
    return {"groups": await _get_service_groups()}


# ============ REQUEST A CALL (public) ============
class RequestCallIn2(BaseModel):
    slug: str
    service_name: str
    name: str
    phone_code: Optional[str] = "+91"
    phone: str
    preferred_time: Optional[str] = ""
    email: Optional[str] = ""
    message: Optional[str] = ""
    page_url: Optional[str] = ""
    referrer: Optional[str] = ""
    utm: Dict[str, Any] = {}
    website: Optional[str] = ""
    recaptcha_token: Optional[str] = ""
    privacy_accepted: bool = False


@api.post("/public/request-call")
async def public_request_call(data: RequestCallIn2, request: Request):
    from referral_routes import client_ip
    ip = client_ip(request) or "unknown"
    if data.website:
        raise HTTPException(400, "Invalid submission")
    await _rate_limit_public(ip, "request_call")
    svc = await db.service_pages.find_one({"slug": data.slug, "published": {"$ne": False}}, {"_id": 0, "name": 1})
    data.service_name = svc["name"] if svc else (data.service_name or "")[:120]
    if not data.name.strip() or not data.phone.strip():
        raise HTTPException(400, "Name and phone required")
    if not _re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (data.email or "").strip()):
        raise HTTPException(400, "Enter a valid email")
    consent = await _require_privacy(data.privacy_accepted)
    e164, pc = require_phone(data.phone, data.phone_code)
    phone_digits = _digits_only(e164)
    # 24-hour duplicate block per service + phone
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    prior = await db.enquiries.find_one({
        "phone_digits": phone_digits,
        "entry_point": "Request a Call",
        "song_link": data.slug,  # we store slug in song_link for compatibility, but let's use a dedicated field
        "created_at": {"$gte": since},
    })
    if prior:
        raise HTTPException(409, "You already requested a call for this service in the last 24 hours. Our team will reach you soon.")
    linked = await _find_duplicate_link(phone_digits, 30)
    signed = await _optional_user(request)
    now = now_iso()
    doc = {
        "id": uid(),
        "name": data.name.strip()[:120],
        "phone": e164,
        "phone_country": pc,
        "phone_digits": phone_digits,
        "i_am_a": "Artist",
        "services_wanted": [data.service_name],
        "budget_range": "",
        "email": (data.email or "").strip().lower(),
        "song_name": "",
        "song_link": data.slug,  # reused field for service slug — future refactor: add service_slug field
        "release_stage": "",
        "message": data.message or "",
        "entry_point": "Request a Call",
        "privacy_consent": consent,
        "service_slug": data.slug,
        "service_name": data.service_name,
        "preferred_time": data.preferred_time or "",
        "page_url": (data.page_url or "")[:400],
        "referrer": (data.referrer or "")[:400],
        "utm": data.utm or {},
        "status": "New",
        "call_status": "New",
        "signed_in": bool(signed),
        "user_id": signed["id"] if signed else None,
        "user_email": signed.get("email") if signed else None,
        "user_role": signed.get("role") if signed else None,
        "assignee": "",
        "lost_reason": "",
        "linked_prior_id": linked,
        "notes": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.enquiries.insert_one(doc)
    await _notify_admins_new_enquiry(doc, partial=False)
    return {"ok": True, "id": doc["id"]}


# ============ DISTRIBUTION SUITE ============
DIST_STATUSES = ["submitted", "under_review", "approved", "delivered", "live", "needs_fixing"]
DIST_AUDIO_MAX = 120 * 1024 * 1024  # 100 MB nominal, small overhead
DIST_ART_MAX = 10 * 1024 * 1024

DEFAULT_DIST_CONFIG = {
    "id": "distribution_config",
    "platforms_major": ["Spotify", "Apple Music", "YouTube Music", "JioSaavn", "Gaana", "Amazon Music", "Wynk", "Hungama", "Resso", "Deezer", "Tidal", "Instagram Audio", "Facebook Audio"],
    "platforms_all": [
        "Spotify", "Apple Music", "iTunes", "YouTube Music", "YouTube Content ID", "JioSaavn", "Gaana", "Amazon Music", "Wynk", "Hungama", "Resso", "Deezer", "Tidal", "Instagram Audio", "Facebook Audio",
        "Spotify India", "Boomplay", "Anghami", "Audiomack", "Pandora", "iHeartRadio", "Napster", "KKBox", "NetEase", "Tencent Music", "JOOX", "SoundCloud", "Mixcloud", "Twitch Soundtrack",
        "Snapchat Sounds", "TikTok / Resso Sounds", "Triller", "Claro Música", "Qobuz", "Beatport", "Bandcamp", "Shazam", "7digital", "Saavn (legacy)", "Times Music", "SaReGaMa",
        "Zee Music", "Sony Music India store", "Hungama Artist Aloud", "Wynk Studio", "Gaana Originals", "Amazon Music India", "JioSaavn ArtistOne", "Spotify for Artists", "Apple Music for Artists",
        "TikTok Music", "Instagram Reels Audio", "Facebook Reels Audio", "YouTube Shorts Audio", "ShareChat Audio", "Moj Audio", "Josh Audio", "Chingari Audio", "Roposo Audio",
    ],
    "royalty_empty_message": "Your first report will appear after your release completes a full reporting cycle, usually 60 to 90 days after going live.",
}


async def _get_dist_config() -> Dict:
    doc = await db.settings.find_one({"id": "distribution_config"}, {"_id": 0})
    if not doc:
        await db.settings.update_one({"id": "distribution_config"}, {"$set": DEFAULT_DIST_CONFIG}, upsert=True)
        return dict(DEFAULT_DIST_CONFIG)
    out = dict(DEFAULT_DIST_CONFIG)
    out.update(doc)
    return out


def _dist_clean(doc: Dict) -> Dict:
    d = {k: v for k, v in doc.items() if k != "_id"}
    return d


@api.get("/artist/distribution/config")
async def artist_dist_config(user: Dict = Depends(require_role("artist"))):
    cfg = await _get_dist_config()
    free_cfg = await db.free_service_config.find_one({"id": "free_config"}, {"_id": 0})
    cfg["terms"] = (free_cfg or {}).get("distribution_terms", "")
    return cfg


@api.get("/admin/distribution/config")
async def admin_dist_config(user: Dict = Depends(require_role("admin"))):
    return await _get_dist_config()


@api.put("/admin/distribution/config")
async def admin_update_dist_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"platforms_major", "platforms_all", "royalty_empty_message"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    updates["updated_at"] = now_iso()
    await db.settings.update_one({"id": "distribution_config"}, {"$set": updates}, upsert=True)
    return await _get_dist_config()


@api.post("/artist/distribution/requests")
async def artist_create_dist_request(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    required = ["song_title", "release_type", "primary_artist", "language", "primary_genre", "release_date"]
    missing = [k for k in required if not (data.get(k) or "").strip()]
    if missing:
        raise HTTPException(400, f"Missing: {', '.join(missing)}")
    if not data.get("confirm_rights"):
        raise HTTPException(400, "Rights confirmation is required")
    data["release_date"] = _dops.check_release_date(data.get("release_date"))
    open_exist = await db.free_service_requests.find_one({
        "artist_id": user["id"], "request_type": "distribution",
        "dist_status": {"$in": ["submitted", "under_review", "approved"]},
    })
    if open_exist:
        raise HTTPException(409, "You already have an open distribution request. Track or fix it below.")
    payload = {
        "song_title": data.get("song_title", "").strip()[:200],
        "release_type": data.get("release_type"),
        "primary_artist": data.get("primary_artist", "").strip()[:200],
        "featured_artists": [x for x in (data.get("featured_artists") or []) if x][:20],
        "featured_profiles": [{"name": n, **{k: str((fp or {}).get(k) or "").strip()[:300] for k in ("spotify_profile", "apple_profile", "instagram", "youtube_channel")}}
                              for n, fp in zip([x for x in (data.get("featured_artists") or []) if x][:20], (data.get("featured_profiles") or []) + [{}] * 20)],
        "explicit_answered": data.get("explicit_answered", True) is not False,
        "language": data.get("language"),
        "primary_genre": data.get("primary_genre"),
        "secondary_genre": data.get("secondary_genre") or "",
        "release_date": data.get("release_date"),
        "explicit": bool(data.get("explicit")),
        "isrc": (data.get("isrc") or "").strip(),
        "previously_released": bool(data.get("previously_released")),
        "original_release_date": data.get("original_release_date") or "",
        "singers": [x for x in (data.get("singers") or []) if x][:20],
        "lyricists": [x for x in (data.get("lyricists") or []) if x][:20],
        "composers": [x for x in (data.get("composers") or []) if x][:20],
        "music_directors": [x for x in (data.get("music_directors") or []) if x][:20],
        "producer_engineer": data.get("producer_engineer") or "",
        "label_name": data.get("label_name", "").strip()[:200],
        "p_line": data.get("p_line", "").strip()[:200],
        "c_line": data.get("c_line", "").strip()[:200],
        "instagram": data.get("instagram", "").strip()[:200],
        "spotify_profile": data.get("spotify_profile") or "",
        "apple_profile": data.get("apple_profile") or "",
        "youtube_channel": data.get("youtube_channel") or "",
        "platforms": await _dstores.release_platforms(),
        "audio": None,
        "artwork": None,
        "reports": [],
    }
    doc = {
        "id": uid(),
        "artist_id": user["id"],
        "artist_name": user.get("name"),
        "artist_email": user.get("email"),
        "request_type": "distribution",
        "status": "new",
        "dist_status": "submitted",
        "fix_reason": "",
        "payload": payload,
        "admin_notes": "",
        "assignee": "",
        "status_history": [{"status": "submitted", "at": now_iso(), "by": user.get("name")}],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.free_service_requests.insert_one(doc)
    await notify("admins", "admin_distribution_request", {"song": payload["song_title"], "artist": user.get("name"), "release_type": payload["release_type"],
                                                          "language": payload["language"], "date": _dops.fmt_date(payload["release_date"])})
    return {"ok": True, "id": doc["id"]}


@api.get("/artist/distribution/requests")
async def artist_list_dist_requests(user: Dict = Depends(require_role("artist"))):
    rows = await db.free_service_requests.find(
        {"artist_id": user["id"], "request_type": "distribution"}, {"_id": 0}
    ).sort("created_at", -1).to_list(50)
    return [{**x, "release_info": _dops.release_info(x)} for x in rows]


async def _get_dist_request(rid: str, user: Dict, admin_ok: bool = False) -> Dict:
    q = {"id": rid, "request_type": "distribution"}
    doc = await db.free_service_requests.find_one(q)
    if not doc:
        raise HTTPException(404, "Request not found")
    if user["role"] != "admin" and doc.get("artist_id") != user["id"]:
        raise HTTPException(403, "Not your request")
    return doc


@api.get("/artist/distribution/requests/{rid}")
async def artist_get_dist_request(rid: str, user: Dict = Depends(get_current_user)):
    return _dist_clean(await _get_dist_request(rid, user))


@api.patch("/artist/distribution/requests/{rid}")
async def artist_patch_dist_request(rid: str, data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    doc = await _get_dist_request(rid, user)
    if doc.get("dist_status") != "needs_fixing":
        raise HTTPException(400, "Edits are only allowed while the request is marked Needs Fixing")
    allowed = set(data.keys()) & {"song_title", "primary_artist", "release_date", "isrc", "instagram", "label_name", "p_line", "c_line", "explicit", "explicit_answered"}
    if "release_date" in allowed:
        data["release_date"] = _dops.check_release_date(data["release_date"])
    payload = doc.get("payload") or {}
    for k in allowed:
        payload[k] = data[k]
    await db.free_service_requests.update_one({"id": rid}, {"$set": {"payload": payload, "updated_at": now_iso()}})
    return _dist_clean(await db.free_service_requests.find_one({"id": rid}))


async def _upload_dist_file(rid: str, file: UploadFile, kind: str, max_bytes: int, exts: tuple, extra_meta: Dict):
    doc = await db.free_service_requests.find_one({"id": rid})
    if not doc:
        raise HTTPException(404, "Request not found")
    fname = file.filename or f"{kind}.bin"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext not in exts:
        raise HTTPException(400, f"Only {', '.join(exts)} allowed")
    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 512)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > max_bytes:
            raise HTTPException(400, f"File too large (max {max_bytes // (1024 * 1024)} MB)")
    key = f"dist-{kind}/{rid}/{uid()}.{ext}"
    if kind == "artwork":
        extra_meta = {**(extra_meta or {}), **_dops.check_artwork(bytes(chunks))}
    ct = file.content_type or "application/octet-stream"
    try:
        await _asyncio.to_thread(put_object, key, bytes(chunks), ct)
    except Exception:
        logging.exception("dist upload failed")
        raise HTTPException(500, "Upload failed")
    meta = {"key": key, "name": fname, "size": len(chunks), "uploaded_at": now_iso(), **(extra_meta or {})}
    await db.free_service_requests.update_one({"id": rid}, {"$set": {f"payload.{kind}": meta, "updated_at": now_iso()}})
    return meta


@api.post("/artist/distribution/requests/{rid}/audio")
async def artist_upload_dist_audio(
    rid: str, file: UploadFile = File(...),
    duration: float = Form(0), sample_rate: Optional[float] = Form(None),
    user: Dict = Depends(require_role("artist")),
):
    doc = await _get_dist_request(rid, user)
    if not (doc.get("dist_status") == "needs_fixing" or (doc.get("dist_status") == "submitted" and not doc.get("checks"))):
        raise HTTPException(400, "Files can only be changed while the release needs fixing")
    meta = await _upload_dist_file(rid, file, "audio", DIST_AUDIO_MAX, ("wav", "mp3"), {"duration": duration, "sample_rate": sample_rate})
    return {"ok": True, "audio": meta}


@api.post("/artist/distribution/requests/{rid}/artwork")
async def artist_upload_dist_artwork(
    rid: str, file: UploadFile = File(...),
    width: int = Form(0), height: int = Form(0),
    user: Dict = Depends(require_role("artist")),
):
    doc = await _get_dist_request(rid, user)
    if not (doc.get("dist_status") == "needs_fixing" or (doc.get("dist_status") == "submitted" and not doc.get("checks"))):
        raise HTTPException(400, "Files can only be changed while the release needs fixing")
    meta = await _upload_dist_file(rid, file, "artwork", DIST_ART_MAX, ("jpg", "jpeg", "png"), {"width": width, "height": height})
    return {"ok": True, "artwork": meta}


@api.post("/artist/distribution/requests/{rid}/resubmit")
async def artist_resubmit_dist(rid: str, user: Dict = Depends(require_role("artist"))):
    doc = await _get_dist_request(rid, user)
    if doc.get("dist_status") != "needs_fixing":
        raise HTTPException(400, "Nothing to resubmit")
    hist = (doc.get("status_history") or []) + [{"status": "submitted", "at": now_iso(), "by": user.get("name"), "note": "resubmitted after fix"}]
    await db.free_service_requests.update_one({"id": rid}, {"$set": {
        "dist_status": "submitted", "fix_reason": "", "status_history": hist, "updated_at": now_iso(),
    }})
    await _start_dist_checks(rid)
    return {"ok": True}


async def _start_dist_checks(rid: str):
    await db.free_service_requests.update_one({"id": rid}, {"$set": {"checks": {"state": "running", "started_at": now_iso()}}})

    async def go():
        try:
            await _dchk.run(db, rid, get_object, now_iso, notify, DIST_ART_MAX)
        except Exception:
            logging.exception("distribution checks failed to run")
            await db.free_service_requests.update_one({"id": rid}, {"$set": {"checks": {"state": "error", "finished_at": now_iso()}}})
    _asyncio.create_task(go())


@api.post("/artist/distribution/requests/{rid}/run-checks")
async def artist_run_dist_checks(rid: str, user: Dict = Depends(require_role("artist"))):
    doc = await _get_dist_request(rid, user)
    ch = doc.get("checks") or {}
    stale = ch.get("state") == "running" and (ch.get("started_at") or "") < (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    if doc.get("dist_status") != "submitted" or (ch.get("state") == "running" and not stale):
        return {"ok": True}
    await _start_dist_checks(rid)
    return {"ok": True}


@api.get("/admin/contacts/{cuid}")
async def admin_contact(cuid: str, user: Dict = Depends(require_role("admin"))):
    u = await db.users.find_one({"id": cuid}, {"_id": 0, "id": 1, "name": 1, "email": 1, "phone": 1, "country": 1, "phone_country": 1, "role": 1})
    if not u:
        raise HTTPException(404, "Not found")
    return {**u, "country": u.get("country") or u.get("phone_country")}


@api.get("/artist/distribution/requests/{rid}/audio")
async def artist_stream_dist_audio(rid: str, user: Dict = Depends(get_current_user)):
    doc = await _get_dist_request(rid, user)
    audio = (doc.get("payload") or {}).get("audio") or {}
    if not audio.get("key"):
        raise HTTPException(404, "No audio uploaded")
    from fastapi.responses import Response as FastAPIResponse
    data, ct = await _asyncio.to_thread(get_object, audio["key"])
    return FastAPIResponse(content=data, media_type=ct or "audio/mpeg", headers={"Content-Disposition": f'inline; filename="{audio.get("name", "audio")}"'})


@api.get("/artist/distribution/requests/{rid}/artwork")
async def artist_get_dist_artwork(rid: str, user: Dict = Depends(get_current_user)):
    doc = await _get_dist_request(rid, user)
    art = (doc.get("payload") or {}).get("artwork") or {}
    if not art.get("key"):
        raise HTTPException(404, "No artwork uploaded")
    from fastapi.responses import Response as FastAPIResponse
    data, ct = await _asyncio.to_thread(get_object, art["key"])
    return FastAPIResponse(content=data, media_type=ct or "image/jpeg", headers={"Content-Disposition": f'inline; filename="{art.get("name", "artwork")}"'})


@api.get("/artist/distribution/requests/{rid}/reports/{idx}")
async def artist_download_dist_report(rid: str, idx: int, user: Dict = Depends(get_current_user)):
    doc = await _get_dist_request(rid, user)
    reports = (doc.get("payload") or {}).get("reports") or []
    if idx < 0 or idx >= len(reports):
        raise HTTPException(404, "Report not found")
    rep = reports[idx]
    from fastapi.responses import Response as FastAPIResponse
    data, ct = await _asyncio.to_thread(get_object, rep["key"])
    return FastAPIResponse(content=data, media_type=ct or "application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{rep.get("name", "report")}"'})


# ---- Admin: distribution ops ----
@api.get("/admin/distribution/requests")
async def admin_list_dist_requests(
    dist_status: Optional[str] = Query(None, alias="status"),
    language: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    early_live: bool = False,
    user: Dict = Depends(require_role("admin")),
):
    query: Dict[str, Any] = {"request_type": "distribution"}
    if dist_status:
        query["dist_status"] = dist_status
    if language:
        query["payload.language"] = language
    if q:
        _sq = _re.escape(q)
        query["$or"] = [
            {"payload.song_title": {"$regex": _sq, "$options": "i"}},
            {"payload.primary_artist": {"$regex": _sq, "$options": "i"}},
            {"artist_name": {"$regex": _sq, "$options": "i"}},
        ]
    date_q: Dict[str, Any] = {}
    if date_from:
        date_q["$gte"] = date_from
    if date_to:
        date_q["$lte"] = date_to
    if date_q:
        query["payload.release_date"] = date_q
    rows = await db.free_service_requests.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)
    rows = [{**x, "release_info": _dops.release_info(x)} for x in rows]
    return [x for x in rows if x["release_info"]["early_live"]] if early_live else rows


@api.patch("/admin/distribution/requests/{rid}")
async def admin_update_dist_request(rid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    doc = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution"})
    if not doc:
        raise HTTPException(404, "Request not found")
    updates: Dict[str, Any] = {"updated_at": now_iso()}
    new_status = data.get("dist_status")
    if new_status:
        if new_status not in DIST_STATUSES:
            raise HTTPException(400, "Invalid status")
        updates["dist_status"] = new_status
        if new_status == "needs_fixing":
            reason = (data.get("fix_reason") or "").strip()
            if not reason:
                raise HTTPException(400, "A fix reason is required for Needs Fixing")
            updates["fix_reason"] = reason
        elif data.get("fix_reason") is not None:
            updates["fix_reason"] = data.get("fix_reason")
        hist = (doc.get("status_history") or []) + [{"status": new_status, "at": now_iso(), "by": user.get("name"), "note": data.get("fix_reason") or ""}]
        updates["status_history"] = hist
    if data.get("assignee") is not None:
        updates["assignee"] = data.get("assignee")
    if data.get("admin_notes") is not None:
        updates["admin_notes"] = data.get("admin_notes")
    if "live_date" in data:
        ld = (data.get("live_date") or "").strip()[:10] or None
        if ld:
            if (new_status or doc.get("dist_status")) != "live":
                raise HTTPException(400, "Set the status to Live first. The go-live date is only recorded once the song is actually live.")
            try:
                date.fromisoformat(ld)
            except ValueError:
                raise HTTPException(400, "Go-live date must be YYYY-MM-DD")
        updates["live_date"] = ld
    elif new_status == "live" and not doc.get("live_date"):
        updates["live_date"] = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
    if new_status and new_status != "live":
        updates["live_date"] = None
    final = new_status or doc.get("dist_status")
    if final == "live" and (new_status == "live" or "live_date" in data):
        eff = updates.get("live_date") or doc.get("live_date") or datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
        msg = _dstores.early_message((doc.get("payload") or {}).get("release_date"), eff)
        if msg and not data.get("confirm_early"):
            raise HTTPException(409, {"code": "confirm_early", "message": msg})
        if msg:
            updates["live_early_confirmed"] = {"by": user.get("name"), "at": now_iso(), "message": msg}
    await db.free_service_requests.update_one({"id": rid}, {"$set": updates})
    if new_status and new_status != doc.get("dist_status"):
        song = (doc.get("payload") or {}).get("song_title", "")
        if new_status == "live":
            await _dstores.send_live_once(doc)
        elif new_status == "needs_fixing":
            await notify(doc["artist_id"], "distribution_needs_fixing", {"song": song, "reason": updates.get("fix_reason") or "Please review and fix the flagged item, then resubmit."})
        else:
            await notify(doc["artist_id"], "distribution_status", {"song": song, "status": new_status.replace("_", " ").title()})
    return _dist_clean(await db.free_service_requests.find_one({"id": rid}))


@api.post("/admin/distribution/requests/{rid}/royalty-report")
async def admin_upload_royalty_report(
    rid: str, file: UploadFile = File(...),
    period: str = Form(""), total_streams: Optional[float] = Form(None),
    total_earnings: Optional[float] = Form(None),
    payout_status: str = Form("pending"), payout_date: str = Form(""),
    payout_amount: Optional[float] = Form(None),
    user: Dict = Depends(require_role("admin")),
):
    doc = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution"})
    if not doc:
        raise HTTPException(404, "Request not found")
    fname = file.filename or "report.csv"
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "csv"
    if ext not in ("csv", "pdf"):
        raise HTTPException(400, "Only CSV or PDF reports")
    chunks = bytearray()
    while True:
        chunk = await file.read(1024 * 512)
        if not chunk:
            break
        chunks.extend(chunk)
        if len(chunks) > 25 * 1024 * 1024:
            raise HTTPException(400, "File too large")
    key = f"dist-reports/{rid}/{uid()}.{ext}"
    try:
        await _asyncio.to_thread(put_object, key, bytes(chunks), file.content_type or "application/octet-stream")
    except Exception:
        raise HTTPException(500, "Upload failed")
    rep = {
        "id": uid(), "key": key, "name": fname, "size": len(chunks),
        "period": period, "total_streams": total_streams, "total_earnings": total_earnings,
        "payout_status": payout_status, "payout_date": payout_date, "payout_amount": payout_amount,
        "uploaded_at": now_iso(), "uploaded_by": user.get("name"),
    }
    await db.free_service_requests.update_one({"id": rid}, {"$push": {"payload.reports": rep}, "$set": {"updated_at": now_iso()}})
    await notify(doc["artist_id"], "royalty_report_ready", {"period": period or "your release", "song": (doc.get("payload") or {}).get("song_title", "your release")})
    return {"ok": True, "report": rep}


@api.get("/admin/distribution/requests/{rid}/export.csv")
async def admin_export_dist_csv(rid: str, user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import StreamingResponse
    doc = await db.free_service_requests.find_one({"id": rid, "request_type": "distribution"})
    if not doc:
        raise HTTPException(404, "Request not found")
    p = doc.get("payload") or {}
    fname = _re.sub(r"[^a-z0-9]+", "-", (p.get("song_title") or "release").lower()).strip("-")
    return StreamingResponse(iter([_dist_csv_text(doc)]), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{fname}-metadata.csv"'})


def _dist_csv_text(doc: Dict) -> str:
    import csv
    p = doc.get("payload") or {}
    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["field", "value"])
    rows = [
        ("song_title", p.get("song_title")), ("release_type", p.get("release_type")),
        ("primary_artist", p.get("primary_artist")), ("featured_artists", "; ".join(p.get("featured_artists") or [])),
        ("language", p.get("language")), ("primary_genre", p.get("primary_genre")), ("secondary_genre", p.get("secondary_genre")),
        ("release_date", _dops.fmt_date(p.get("release_date"))), ("explicit", "Yes" if p.get("explicit") else "No"),
        ("isrc", p.get("isrc")), ("previously_released", "Yes" if p.get("previously_released") else "No"),
        ("original_release_date", _dops.fmt_date(p.get("original_release_date"))),
        ("singers", "; ".join(p.get("singers") or [])), ("lyricists", "; ".join(p.get("lyricists") or [])),
        ("composers", "; ".join(p.get("composers") or [])), ("music_directors", "; ".join(p.get("music_directors") or [])),
        ("producer_engineer", p.get("producer_engineer")), ("label_name", p.get("label_name")),
        ("p_line", p.get("p_line")), ("c_line", p.get("c_line")),
        ("instagram", p.get("instagram")), ("spotify_profile", p.get("spotify_profile")),
        ("apple_profile", p.get("apple_profile")), ("youtube_channel", p.get("youtube_channel")),
        ("featured_profiles", "; ".join(f"{x['name']}: " + ", ".join(v for k, v in x.items() if k != "name" and v) for x in (p.get("featured_profiles") or []))),
        ("audio_file", (p.get("audio") or {}).get("name")), ("artwork_file", (p.get("artwork") or {}).get("name")),
        ("status", doc.get("dist_status")), ("submitted_at", _dops.fmt_date(doc.get("created_at"))),
        ("went_live", _dops.fmt_date(doc.get("live_date"))),
    ]
    for k, v in rows:
        w.writerow([k, v or ""])
    return buf.getvalue()


# ============ EXPERT TALK SUITE ============
import creator_onboarding as _onb  # noqa: E402
ET_STATUSES = ["new", "scheduled", "closed"]
ET_OUTCOMES = {"spoke": "Spoke to the artist", "not_reached": "Could not reach them"}
ET_ARTIST_LABEL = {"new": "Requested", "scheduled": "Scheduled", "closed": "Closed"}
ET_INTERNAL = ("needs_note", "close_outcome", "assignee", "admin_notes", "summary_text", "report_key", "report_file_name", "status_history")


def _et_public(d: Dict) -> Dict:
    if d.get("request_type") != "expert_talk":
        return d
    return {k: v for k, v in d.items() if k not in ET_INTERNAL}


async def _migrate_expert_talk():
    base = {"request_type": "expert_talk"}
    async for d in db.free_service_requests.find({**base, "et_status": {"$in": ["completed", "could_not_reach"]}}, {"_id": 0, "id": 1, "et_status": 1}):
        out = "spoke" if d["et_status"] == "completed" else "not_reached"
        await db.free_service_requests.update_one({"id": d["id"]}, {"$set": {"et_status": "closed", "status": "closed", "close_outcome": out}})
    async for d in db.free_service_requests.find({**base, "needs_note": {"$exists": False}}, {"_id": 0, "id": 1, "summary_text": 1, "admin_notes": 1}):
        note = "\n\n".join(x for x in (d.get("admin_notes"), d.get("summary_text")) if x)
        await db.free_service_requests.update_one({"id": d["id"]}, {"$set": {"needs_note": note}})

DEFAULT_ET_CONFIG = {
    "id": "expert_talk_config",
    "response_time_text": "Our team usually calls back within 1 working day.",
    "topics": [
        {"group": "Marketing & Promotion", "items": ["Music Marketing & Growth", "Influencer / Reels Campaign Planning", "UGC Playlisting & Streams", "YouTube Ads", "Meta Ads (Instagram & Facebook)", "Movie / Album Marketing", "Post-Release Promotion (song already out)"]},
        {"group": "Release & Distribution", "items": ["Release Planning & Timing", "Music Distribution", "YouTube Release Plan & Channel Strategy", "Metadata, ISRC & Credits", "Content ID & Copyright Claims"]},
        {"group": "Rights, Legal & Royalties", "items": ["Royalties & Publishing (IPRS)", "Contracts & Agreements", "Rights & Ownership Issues", "Copyright Strike or Takedown"]},
        {"group": "Career & Branding", "items": ["Artist Branding & Positioning", "Career Direction & Long-term Plan", "Social Media Strategy", "Live Shows & Bookings", "Brand Collaborations"]},
        {"group": "Business & Budget", "items": ["Budget Planning — where to spend", "Choosing the Right Service or Package", "Something Else"]},
    ],
    "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
    "closed_days": ["Sunday"],
    "time_slots": ["10:00 AM – 12:00 PM", "12:00 PM – 2:00 PM", "2:00 PM – 4:00 PM", "4:00 PM – 6:00 PM", "6:00 PM – 8:00 PM", "Anytime"],
    "message_placeholder": "Tell us your situation in a few lines. For example: my song releases next month and I don't know where to spend my budget.",
}


async def _get_et_config() -> Dict:
    doc = await db.settings.find_one({"id": "expert_talk_config"}, {"_id": 0})
    if not doc:
        await db.settings.update_one({"id": "expert_talk_config"}, {"$set": DEFAULT_ET_CONFIG}, upsert=True)
        return dict(DEFAULT_ET_CONFIG)
    out = dict(DEFAULT_ET_CONFIG)
    out.update(doc)
    return out


@api.get("/artist/expert-talk/config")
async def artist_et_config(user: Dict = Depends(require_role("artist"))):
    cfg = await _get_et_config()
    free_cfg = await db.free_service_config.find_one({"id": "free_config"}, {"_id": 0})
    if free_cfg and free_cfg.get("expert_talk_response_time"):
        cfg["response_time_text"] = free_cfg["expert_talk_response_time"]
    return cfg


@api.get("/admin/expert-talk/config")
async def admin_et_config(user: Dict = Depends(require_role("admin"))):
    return await _get_et_config()


@api.put("/admin/expert-talk/config")
async def admin_update_et_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"response_time_text", "topics", "days", "closed_days", "time_slots", "message_placeholder"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    if not updates:
        raise HTTPException(400, "No valid fields")
    updates["updated_at"] = now_iso()
    await db.settings.update_one({"id": "expert_talk_config"}, {"$set": updates}, upsert=True)
    return await _get_et_config()


@api.post("/artist/expert-talk/requests")
async def artist_create_et_request(data: Dict[str, Any], user: Dict = Depends(require_role("artist"))):
    topic = (data.get("topic") or "").strip()
    if not topic:
        raise HTTPException(400, "Please pick a topic")
    if not (data.get("message") or "").strip():
        raise HTTPException(400, "Tell us briefly what you need help with")
    open_exist = await db.free_service_requests.find_one({
        "artist_id": user["id"], "request_type": "expert_talk",
        "status": {"$in": ["new", "in_progress"]},
    })
    if open_exist:
        raise HTTPException(409, "You already have an open Expert Talk request.")
    doc = {
        "id": uid(),
        "artist_id": user["id"],
        "artist_name": user.get("name"),
        "artist_email": user.get("email"),
        "artist_phone": user.get("phone") or "",
        "request_type": "expert_talk",
        "status": "new",
        "et_status": "new",
        "payload": {
            "topic": topic,
            "extra_topics": [x for x in (data.get("extra_topics") or []) if x and x != topic][:2],
            "project_name": (data.get("project_name") or "").strip()[:200],
            "project_link": (data.get("project_link") or "").strip()[:400],
            "release_stage": data.get("release_stage") or "",
            "days": (data.get("days") or [])[:6],
            "slots": (data.get("slots") or [])[:6],
            "contact_method": data.get("contact_method") or "Call",
            "message": (data.get("message") or "").strip()[:2000],
        },
        "scheduled_at": "",
        "summary_text": "",
        "assignee": "",
        "admin_notes": "",
        "status_history": [{"status": "new", "at": now_iso(), "by": user.get("name")}],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.free_service_requests.insert_one(doc)
    await notify("admins", "admin_expert_talk_request", {"topic": topic, "artist": user.get("name"), "method": doc["payload"]["contact_method"],
                                                         "days": ", ".join(doc["payload"]["days"]) or "any day"})
    return {"ok": True, "id": doc["id"]}


@api.get("/artist/expert-talk/requests")
async def artist_list_et_requests(user: Dict = Depends(require_role("artist"))):
    rows = await db.free_service_requests.find(
        {"artist_id": user["id"], "request_type": "expert_talk"}, {"_id": 0}
    ).sort("created_at", -1).to_list(50)
    return [_et_public(r) for r in rows]


@api.post("/artist/expert-talk/requests/{rid}/cancel")
async def artist_cancel_et_request(rid: str, user: Dict = Depends(require_role("artist"))):
    doc = await db.free_service_requests.find_one({"id": rid, "request_type": "expert_talk", "artist_id": user["id"]})
    if not doc:
        raise HTTPException(404, "Request not found")
    if doc.get("status") not in ("new", "in_progress"):
        raise HTTPException(400, "Only open requests can be cancelled")
    hist = (doc.get("status_history") or []) + [{"status": "closed", "at": now_iso(), "by": user.get("name"), "note": "cancelled by artist"}]
    await db.free_service_requests.update_one({"id": rid}, {"$set": {
        "status": "closed", "et_status": "closed", "status_history": hist, "updated_at": now_iso(),
    }})
    return {"ok": True}


@api.get("/admin/expert-talk/requests")
async def admin_list_et_requests(
    topic: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    day: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    q: Optional[str] = None,
    user: Dict = Depends(require_role("admin")),
):
    query: Dict[str, Any] = {"request_type": "expert_talk"}
    if topic:
        query["payload.topic"] = topic
    if status_filter:
        query["et_status"] = status_filter
    if day:
        query["payload.days"] = day
    if q:
        _sq = _re.escape(q)
        query["$or"] = [{"artist_name": {"$regex": _sq, "$options": "i"}}, {"artist_phone": {"$regex": _sq, "$options": "i"}}]
    date_q: Dict[str, Any] = {}
    if date_from:
        date_q["$gte"] = date_from
    if date_to:
        date_q["$lte"] = date_to
    if date_q:
        query["created_at"] = date_q
    return await db.free_service_requests.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.patch("/admin/expert-talk/requests/{rid}")
async def admin_update_et_request(rid: str, data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    doc = await db.free_service_requests.find_one({"id": rid, "request_type": "expert_talk"})
    if not doc:
        raise HTTPException(404, "Request not found")
    updates: Dict[str, Any] = {"updated_at": now_iso()}
    notify_msg = None
    if doc.get("et_status") == "closed":
        if set(data) - {"needs_note"}:
            raise HTTPException(400, "This request is closed")
    new_status = data.get("status")
    sched = data.get("scheduled_at") if data.get("scheduled_at") is not None else doc.get("scheduled_at")
    if data.get("scheduled_at") is not None:
        updates["scheduled_at"] = data["scheduled_at"].strip()
    if new_status and new_status != doc.get("et_status"):
        if new_status not in ET_STATUSES:
            raise HTTPException(400, "Invalid status")
        if new_status == "scheduled" and not (sched or "").strip():
            raise HTTPException(400, "Set the date and time before marking it Scheduled")
        if new_status == "closed":
            if data.get("close_outcome") not in ET_OUTCOMES:
                raise HTTPException(400, "Choose whether you spoke to the artist")
            updates["close_outcome"] = data["close_outcome"]
        updates["et_status"] = new_status
        updates["status"] = {"new": "new", "scheduled": "in_progress", "closed": "closed"}[new_status]
        updates["status_history"] = (doc.get("status_history") or []) + [{"status": new_status, "at": now_iso(), "by": user.get("name")}]
        topic = (doc.get("payload") or {}).get("topic", "Expert Talk")
        notify_msg = ("expert_talk_status", {"topic": topic, "status": ET_ARTIST_LABEL[new_status]})
    if (new_status == "scheduled" or (doc.get("et_status") == "scheduled" and new_status in (None, "scheduled"))) and data.get("scheduled_at") and data["scheduled_at"].strip() != (doc.get("scheduled_at") or ""):
        notify_msg = ("expert_talk_scheduled", {"time": data["scheduled_at"].strip(), "method": (doc.get("payload") or {}).get("contact_method", "Call")})
    if data.get("needs_note") is not None:
        updates["needs_note"] = str(data["needs_note"])[:5000]
    await db.free_service_requests.update_one({"id": rid}, {"$set": updates})
    if notify_msg:
        await notify(doc["artist_id"], notify_msg[0], notify_msg[1])
    return await db.free_service_requests.find_one({"id": rid}, {"_id": 0})


@api.get("/admin/expert-talk/stats")
async def admin_et_stats(user: Dict = Depends(require_role("admin"))):
    pipeline = [
        {"$match": {"request_type": "expert_talk"}},
        {"$group": {"_id": "$payload.topic", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    rows = await db.free_service_requests.aggregate(pipeline).to_list(100)
    total = await db.free_service_requests.count_documents({"request_type": "expert_talk"})
    return {"total": total, "by_topic": [{"topic": r["_id"] or "Unknown", "count": r["count"]} for r in rows]}


@api.get("/admin/expert-talk/requests.csv")
async def admin_export_et_csv(user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import StreamingResponse
    import csv
    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Artist", "Phone", "Topic", "Extra Topics", "Days", "Slots", "Contact", "Status", "Scheduled At", "Outcome", "What the artist needs"])
    async for r in db.free_service_requests.find({"request_type": "expert_talk"}, {"_id": 0}).sort("created_at", -1):
        p = r.get("payload") or {}
        w.writerow([
            r.get("created_at", "")[:19], r.get("artist_name", ""), r.get("artist_phone", ""),
            p.get("topic", ""), "; ".join(p.get("extra_topics") or []),
            "; ".join(p.get("days") or []), "; ".join(p.get("slots") or []),
            p.get("contact_method", ""), r.get("et_status", r.get("status", "")),
            r.get("scheduled_at", ""), ET_OUTCOMES.get(r.get("close_outcome") or "", ""), r.get("needs_note", ""),
        ])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=expert-talk-requests.csv"})


app.include_router(api)
app.include_router(_pb_router, prefix="/api")
import site_settings_routes as _site  # noqa: E402
app.include_router(_site.build(db, require_role, uid, now_iso))

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============ SEED DATA ============
async def seed():
    # Indexes
    try:
        await db.users.drop_index("email_1")
    except Exception:
        pass
    await db.users.create_index("email", unique=True, name="email_unique_str", partialFilterExpression={"email": {"$type": "string"}})
    await db.users.create_index("id", unique=True)
    await db.influencers.create_index("id", unique=True)
    await db.uploads.create_index("storage_path", unique=True)

    # Admin
    # Admin bootstrap: only on a brand-new database with no admin at all. Never recreates or resets an existing admin.
    if not await db.users.find_one({"role": "admin"}, {"_id": 1}):
        admin_email = os.environ["ADMIN_EMAIL"].lower()
        await db.users.insert_one({
            "id": uid(), "email": admin_email, "password_hash": hash_password(os.environ["ADMIN_PASSWORD"]),
            "name": "Cross Media Admin", "role": "admin", "admin_role": "owner", "verification_status": "verified",
            "created_at": now_iso(),
        })
        logger.warning("Bootstrap: created first admin %s (no admin existed)", admin_email)
    await db.users.update_many({"role": "admin", "admin_role": {"$exists": False}}, {"$set": {"admin_role": "owner"}})
    await db.admin_invites.create_index("token_hash", unique=True)
    await db.invoices.create_index("session_id", unique=True)
    await db.invoices.create_index("number", unique=True, partialFilterExpression={"number": {"$type": "string"}})
    await db.credit_notes.create_index("number", unique=True)

    # Demo accounts (artist/creator/enterprise @demo.com) were removed on 2026-10-16; never re-create them.

    # Credit Packages
    if SEED_DEMO_CATALOG and await db.credit_packages.count_documents({}) == 0:
        pkgs = [
            {"id": "launch", "name": "Launch", "badge": "Starter Artists", "price_inr": 10000,
             "purchased_credits": 10000, "bonus_credits": 1000, "is_popular": False, "active": True,
             "description": "Ideal for independent singles & debut music releases.",
             "features": ["Access all services", "1,000 bonus credits", "Email support"]},
            {"id": "growth", "name": "Growth", "badge": "Rising Talent", "price_inr": 25000,
             "purchased_credits": 25000, "bonus_credits": 2500, "is_popular": False, "active": True,
             "description": "Accelerate multi-song rollouts and reel campaigns.",
             "features": ["Everything in Launch", "2,500 bonus credits", "Priority support"]},
            {"id": "pro", "name": "Pro", "badge": "Most Popular", "price_inr": 50000,
             "purchased_credits": 50000, "bonus_credits": 5000, "is_popular": True, "active": True,
             "description": "Full EP marketing, influencer blasts & playlisting.",
             "features": ["Everything in Growth", "5,000 bonus credits", "Dedicated account manager"]},
            {"id": "scale", "name": "Scale", "badge": "Label & Enterprise", "price_inr": 100000,
             "purchased_credits": 100000, "bonus_credits": 10000, "is_popular": False, "active": True,
             "description": "Massive album rollouts, movie promo & custom strategy.",
             "features": ["Everything in Pro", "10,000 bonus credits", "Custom strategy sessions"]},
        ]
        await db.credit_packages.insert_many(pkgs)

    # Services
    if await db.services.count_documents({}) == 0:
        services = [
            {"id": "influencer_marketing", "name": "Influencer Marketing", "category": "Music Marketing & Growth",
             "checkout_mode": "direct_credit", "bonus_allowed": False, "icon": "Users",
             "description": "5000+ creators to promote your music", "credit_price": 0, "active": True},
            {"id": "pages_marketing", "name": "Pages Marketing", "category": "Music Marketing & Growth",
             "checkout_mode": "direct_credit", "bonus_allowed": False, "icon": "Instagram",
             "description": "Curated meme, edit, lyrical & fan pages", "credit_price": 0, "active": True},
            {"id": "spotify_ugc", "name": "UGC Playlistings", "category": "UGC Playlisting",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Music",
             "description": "Get placed on user-curated playlists", "credit_price": 0, "active": True},
            {"id": "spotify_pitch", "name": "Pitch Directly to Editorial", "category": "UGC Playlisting",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Music",
             "description": "Editorial pitch strategy", "credit_price": 0, "active": True},
            {"id": "youtube_ads", "name": "YouTube Ads", "category": "Paid Ads",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Youtube",
             "description": "Precision-targeted video reach", "credit_price": 0, "active": True},
            {"id": "meta_ads", "name": "Meta Ads (Insta & FB)", "category": "Paid Ads",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Megaphone",
             "description": "Precision-targeted paid reach", "credit_price": 0, "active": True},
            {"id": "movie_marketing", "name": "Movie Marketing", "category": "Movie Marketing",
             "checkout_mode": "request_call", "bonus_allowed": False, "icon": "Film",
             "description": "End-to-end film promotion", "credit_price": 0, "active": True},
            {"id": "ai_music_video", "name": "AI Music Videos", "category": "AI Production Studio",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Sparkles",
             "description": "AI-generated music videos", "credit_price": 0, "active": True},
            {"id": "ai_vfx", "name": "AI VFX & Web Series", "category": "AI Production Studio",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Wand2",
             "description": "AI VFX, movie & vertical episodes", "credit_price": 0, "active": True},
            {"id": "creative_posters", "name": "Posters & Artwork", "category": "Creative Studio",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Image",
             "description": "Poster, album art, cover design", "credit_price": 0, "active": True},
            {"id": "creative_visualiser", "name": "Album Visualisers", "category": "Creative Studio",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Video",
             "description": "Lyric videos & visualisers", "credit_price": 0, "active": True},
            {"id": "rights_iprs", "name": "IPRS / ISAMRA / PRS", "category": "Rights & Royalties",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "ShieldCheck",
             "description": "Rights & royalty registration assistance", "credit_price": 0, "active": True},
            {"id": "yt_growth", "name": "YouTube Growth & Monetisation", "category": "YouTube Growth",
             "checkout_mode": "request_call", "bonus_allowed": True, "icon": "Youtube",
             "description": "Channel monetisation & channel purchase", "credit_price": 0, "active": True},
        ]
        await db.services.insert_many(services)

    # Testimonials seed
    if await db.testimonials.count_documents({}) == 0:
        quotes = [
            {"id": uid(), "order": 0, "active": True,
             "quote": "Cross Media turned my single into a movement. 200+ creators posted in under a week — my streams doubled overnight.",
             "author_name": "Aarav Malhotra", "author_role": "Independent Artist",
             "author_image": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=200"},
            {"id": uid(), "order": 1, "active": True,
             "quote": "From poster art to playlisting to reels — every service under one roof. Their AI production studio saved us months of work.",
             "author_name": "Meera Pillai", "author_role": "Recording Artist",
             "author_image": "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=200"},
            {"id": uid(), "order": 2, "active": True,
             "quote": "As a label, we run five releases a month. Cross Media's dashboard is the only place my team actually enjoys logging into.",
             "author_name": "Rohan Kapoor", "author_role": "Head of Marketing, Zenith Records",
             "author_image": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=200"},
            {"id": uid(), "order": 3, "active": True,
             "quote": "The rush campaign delivered in 36 hours. That's not marketing — that's a superpower.",
             "author_name": "Zara Khan", "author_role": "Punjabi Vocalist",
             "author_image": "https://images.unsplash.com/photo-1438761681033-6461ffad8d80?w=200"},
            {"id": uid(), "order": 4, "active": True,
             "quote": "Transparent credit wallet, real-time delivery tracker, verified creator posts. Finally, an agency that doesn't hide behind spreadsheets.",
             "author_name": "Arjun Reddy", "author_role": "Music Producer",
             "author_image": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=200"},
        ]
        await db.testimonials.insert_many(quotes)

    # Success Stories seed
    if await db.success_stories.count_documents({}) == 0:
        stories = [
            {"id": uid(), "order": 0, "active": True,
             "title": "Kulbir Jhinjer — Punjabi Release",
             "artist_or_project": "Kulbir Jhinjer",
             "campaign_type": "Influencer Marketing",
             "result_metric": "120M+ views · 70+ creator Reels",
             "kind": "song",
             "video_url": "https://customer-assets-0z36b82j.emergentagent.net/job_create-promote-grow/artifacts/y9gz2sqh_kulbir%20jhinjer%20render%20.mp4",
             "poster_url": "/posters/story-song.jpg",
             "created_at": now_iso()},
            {"id": uid(), "order": 1, "active": True,
             "title": "Cross Media Movie Promo",
             "artist_or_project": "In-house Promo Reel",
             "campaign_type": "Movie Marketing + Digital Ads",
             "result_metric": "50M+ reach · Pan-India rollout",
             "kind": "movie",
             "video_url": "https://customer-assets-0z36b82j.emergentagent.net/job_create-promote-grow/artifacts/37aycp7g_crossmediaproduction_1784892058_3948279996506099930_42270618421%20%281%29.mp4",
             "poster_url": "/posters/story-movie.jpg",
             "created_at": now_iso()},
            {"id": uid(), "order": 2, "active": True,
             "title": "Raw Footage → Realistic AI Render",
             "artist_or_project": "In-house AI Production Sample",
             "campaign_type": "AI Production Studio",
             "result_metric": "AI-Generated Music Video",
             "kind": "ai",
             "video_url": "https://customer-assets-0z36b82j.emergentagent.net/job_create-promote-grow/artifacts/v7fiyl0d_%F0%9F%8E%AC%20RAW%20vs%20FINAL%20%E2%80%94%20See%20the%20Difference.%E2%AC%86%EF%B8%8F%20Top%20Half-%20Raw%20Video%E2%AC%87%EF%B8%8F%20Bottom%20Half-%20Final%20Realistic%20AI%20Re.mp4",
             "poster_url": "/posters/story-ai.jpg",
             "created_at": now_iso()},
        ]
        await db.success_stories.insert_many(stories)

    # Pricing settings
    if not await db.settings.find_one({"id": "pricing"}):
        await db.settings.insert_one({"id": "pricing", "withdrawal_frequency_days": 7})

    # Influencers seed (24 sample creators)
    if SEED_DEMO_CATALOG and await db.influencers.count_documents({}) == 0:
        cities = ["Mumbai", "Delhi", "Chandigarh", "Punjab", "Bangalore", "Hyderabad", "Pan India"]
        cats = ["Lifestyle", "Music", "Comedy", "Dance", "Fashion", "Fitness", "Food", "Travel"]
        genders = ["Male", "Female"]
        photos = [
            "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=400",
            "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400",
            "https://images.unsplash.com/photo-1438761681033-6461ffad8d80?w=400",
            "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=400",
            "https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=400",
            "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=400",
            "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=400",
            "https://images.unsplash.com/photo-1489424731084-a5d8b219a5bb?w=400",
        ]
        names = [
            ("Priya Kapoor", "priyakapoor"), ("Arjun Reddy", "arjunreddy"), ("Zara Khan", "zarakhan"),
            ("Vikram Singh", "vikramsingh"), ("Neha Sharma", "nehasharma"), ("Rohit Verma", "rohitv"),
            ("Sana Ali", "sanaali"), ("Karan Malhotra", "karanm"), ("Ishita Roy", "ishitaroy"),
            ("Aditya Bose", "adityab"), ("Pooja Nair", "poojanair"), ("Rahul Mehta", "rahulm"),
            ("Anaya Gupta", "anayag"), ("Siddharth Iyer", "sidiyer"), ("Kavya Menon", "kavyam"),
            ("Aryan Chopra", "aryanc"), ("Divya Rao", "divyar"), ("Nikhil Joshi", "nikhilj"),
            ("Meera Pillai", "meerap"), ("Yash Bhatia", "yashb"), ("Riya Sen", "riyasen"),
            ("Kunal Desai", "kunald"), ("Simran Gill", "simrang"), ("Aryan Punjabi", "aryanpb"),
        ]
        follower_bands = [15000, 30000, 60000, 85000, 120000, 250000, 420000, 750000, 1200000]
        docs = []
        for i, (n, u) in enumerate(names):
            f = follower_bands[i % len(follower_bands)]
            gender = "Female" if i % 2 == 0 else "Male"
            city = cities[i % len(cities)]
            cat = cats[i % len(cats)]
            # Credit price roughly scales with followers
            credit_price = int(300 + (f / 1000) * 2.5)
            docs.append({
                "id": uid(), "name": n, "username": f"@{u}", "platform": "Instagram",
                "profile_url": f"https://instagram.com/{u}",
                "profile_image": photos[i % len(photos)],
                "bio": f"{cat} creator based in {city}. Music & lifestyle content.",
                "followers": f, "following": int(f * 0.05), "posts": 300 + i * 12,
                "avg_likes": int(f * 0.045), "avg_comments": int(f * 0.002),
                "gender": gender, "location": city,
                "primary_category": cat, "secondary_category": cats[(i + 1) % len(cats)],
                "verification_status": "verified" if i % 3 == 0 else "unverified",
                "data_source": "Instagram Insights API", "last_data_updated": now_iso(),
                "vendor_cost": credit_price * 5, "gateway_cost": 50, "margin_pct": 30, "gst_pct": 18,
                "customer_price": credit_price * 8, "credit_price": credit_price,
                "deliverables": ["1 Reel", "1 Story"], "status": "active",
                "created_at": now_iso(), "updated_at": now_iso(),
            })
        await db.influencers.insert_many(docs)

    # Pages packages
    if SEED_DEMO_CATALOG and await db.pages_packages.count_documents({}) == 0:
        cats = [
            ("Lyrical Pages", "Standard lyrical page network"),
            ("High Reach Lyrical Pages", "Top-tier lyrical pages with massive reach"),
            ("Budget Lyrical Pages", "Budget-friendly lyrical network"),
            ("Fan Pages", "Fan-run pages for artist promotion"),
            ("High Reach Fan Pages", "Premium fan pages, top artist coverage"),
            ("Premium Fan Pages", "Highly curated premium fan pages"),
            ("Edit Pages", "Video edit & tribute pages"),
            ("Meme Pages", "Trending meme pages"),
            ("Music Pages", "Music discovery pages"),
            ("Regional Pages", "Regional-language music pages"),
        ]
        docs = []
        for i, (cat, desc) in enumerate(cats):
            docs.append({
                "id": uid(), "title": f"{cat} — Bundle", "category": cat, "description": desc,
                "num_pages": 20 + i * 5, "credits": 2500 + i * 500,
                "excel_file": None, "status": "active", "created_at": now_iso(),
            })
        await db.pages_packages.insert_many(docs)

    # Portfolio
    if await db.portfolio.count_documents({}) == 0:
        portfolio = [
            {"id": uid(), "project_name": "Meri Kahaani — Album Launch", "client": "Zenith Records",
             "category": "Movie Marketing", "cover_image": "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo1", "description": "Full 360° album launch campaign covering 200+ creators across India.",
             "services": ["Influencer Marketing", "UGC Playlisting", "YouTube Ads"], "year": 2024, "featured": True, "created_at": now_iso()},
            {"id": uid(), "project_name": "Neon Nights — AI Music Video", "client": "Aarav Malhotra",
             "category": "AI Production Studio", "cover_image": "https://images.unsplash.com/photo-1518972559570-7cc1309f3229?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo2", "description": "Fully AI-generated cinematic music video with custom VFX.",
             "services": ["AI Music Video", "VFX", "Post-Production"], "year": 2024, "featured": True, "created_at": now_iso()},
            {"id": uid(), "project_name": "The Punjab Wave", "client": "Independent",
             "category": "Movie Marketing", "cover_image": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo3", "description": "Regional Punjabi track viral campaign — 50M+ reach.",
             "services": ["Influencer Marketing", "Pages Network", "Regional PR"], "year": 2023, "featured": True, "created_at": now_iso()},
            {"id": uid(), "project_name": "Echoes — EP Rollout", "client": "Meera Pillai",
             "category": "Creative Studio", "cover_image": "https://images.unsplash.com/photo-1571330735066-03aaa9429d89?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo4", "description": "Creative direction, cover art & lyric videos for 6-track EP.",
             "services": ["Cover Art", "Lyric Videos", "Reels"], "year": 2024, "featured": True, "created_at": now_iso()},
            {"id": uid(), "project_name": "Bollywood Beats", "client": "Zenith Records",
             "category": "Movie Marketing", "cover_image": "https://images.unsplash.com/photo-1516280440614-37939bbacd81?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo5", "description": "Movie soundtrack pre-release influencer blast.",
             "services": ["Influencer Marketing", "PR", "Digital Ads"], "year": 2023, "featured": False, "created_at": now_iso()},
            {"id": uid(), "project_name": "AI Web Series — Chapter One", "client": "Independent Studio",
             "category": "AI Production Studio", "cover_image": "https://images.unsplash.com/photo-1478720568477-152d9b164e26?w=800",
             "youtube_link": "https://youtube.com/watch?v=demo6", "description": "10-episode AI-generated web series with custom characters.",
             "services": ["AI Web-Series", "Sound Design", "Distribution"], "year": 2025, "featured": True, "created_at": now_iso()},
        ]
        await db.portfolio.insert_many(portfolio)

    # Showcase Artists
    if await db.showcase_artists.count_documents({}) == 0:
        artists = [
            {"id": uid(), "name": "Aarav Malhotra", "image": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=400",
             "instagram": "@aaravmusic", "spotify": "https://spotify.com/aarav", "featured": True},
            {"id": uid(), "name": "Meera Pillai", "image": "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=400",
             "instagram": "@meerapmusic", "spotify": "https://spotify.com/meera", "featured": True},
            {"id": uid(), "name": "Arjun Reddy", "image": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400",
             "instagram": "@arjunreddy", "spotify": "https://spotify.com/arjun", "featured": True},
            {"id": uid(), "name": "Zara Khan", "image": "https://images.unsplash.com/photo-1438761681033-6461ffad8d80?w=400",
             "instagram": "@zarakhan", "spotify": "https://spotify.com/zara", "featured": True},
        ]
        await db.showcase_artists.insert_many(artists)

    if await db.showcase_labels.count_documents({}) == 0:
        labels = [
            {"id": uid(), "name": "Zenith Records", "logo": "https://via.placeholder.com/200x80/0F172A/FFFFFF?text=Zenith", "website": "https://zenith.example.com", "featured": True},
            {"id": uid(), "name": "Nova Music", "logo": "https://via.placeholder.com/200x80/0F172A/FFFFFF?text=Nova", "website": "https://nova.example.com", "featured": True},
            {"id": uid(), "name": "Skyline Beats", "logo": "https://via.placeholder.com/200x80/0F172A/FFFFFF?text=Skyline", "website": "https://skyline.example.com", "featured": True},
            {"id": uid(), "name": "Prism Audio", "logo": "https://via.placeholder.com/200x80/0F172A/FFFFFF?text=Prism", "website": "https://prism.example.com", "featured": True},
        ]
        await db.showcase_labels.insert_many(labels)

    await _seed_service_pages()
    await _notifications.seed_templates()
    await _rename_spotify_services()
    await _seed_service_order()
    await _seed_service_ctas_v2()
    await _seed_free_service_copy_v2()
    await _seed_auth_provider_backfill()
    await _seed_paid_services_v3()
    await _seed_talent_terms()

    # Legal templates seed (metadata + files where available)
    _seed_templates_v2 = [
        ("Collaboration", "Music Director / Composer Agreement", "For commissioning original music for a song or project", "01-Music-Director-Composer-Agreement.docx"),
        ("Collaboration", "Lyricist Agreement", "For commissioning original lyrics, rap verses or a rewrite", "02-Lyricist-Agreement.docx"),
        ("Collaboration", "Featured Artist / Duet Agreement", "For a collaboration where a second singer features on a track", "03-Featured-Artist-Duet-Agreement.docx"),
        ("Collaboration", "Music Producer Agreement", "For engaging a producer to produce, mix or master a recording", "04-Producer-Agreement.docx"),
        ("Collaboration", "Session Musician Release", "A short release for a musician playing on a recording for a one-time fee", "05-Session-Musician-Release.docx"),
        ("Collaboration", "Split Sheet — Ownership and Royalty Shares", "Records who wrote what and who owns what percentage", "06-Split-Sheet.docx"),
        ("Release & Rights", "Label / Distribution Agreement", "For releasing a track or catalogue through a label or distributor", "07-Label-Distribution-Agreement.docx"),
        ("Release & Rights", "Master Rights Assignment", "For transferring ownership of a sound recording", "08-Master-Rights-Assignment.docx"),
        ("Release & Rights", "NOC — Music Usage", "A permission letter allowing another party to use a song", "09-NOC-Music-Usage.docx"),
        ("Release & Rights", "NOC — Video and Content Usage", "For permitting use of footage, photographs or artwork", "10-NOC-Video-Content-Usage.docx"),
        ("Release & Rights", "Synchronisation Licence", "For licensing a song to a film, advertisement or web series", "11-Sync-Licence.docx"),
        ("Production & Shoots", "Model / Talent Release for Shoots", "Signed by a model or performer appearing in a shoot", "12-Model-Talent-Release.docx"),
        ("Production & Shoots", "Video Director Agreement", "For engaging a director to make a music video", "13-Video-Director-Agreement.docx"),
        ("Production & Shoots", "Studio Booking Agreement", "For booking a recording studio or shoot floor", "14-Studio-Booking-Agreement.docx"),
        ("Production & Shoots", "Crew Work-for-Hire Agreement", "For a cinematographer, editor, choreographer or stylist", "15-Crew-Work-for-Hire.docx"),
        ("Promotion", "Influencer / Creator Content Agreement", "For engaging a creator to post promotional content", "16-Influencer-Creator-Agreement.docx"),
        ("Promotion", "Brand Collaboration Agreement", "For an artist partnering with a brand on a campaign", "17-Brand-Collaboration-Agreement.docx"),
        ("Promotion", "Event / Show Performance Contract", "For booking an artist to perform at an event", "18-Event-Show-Performance-Contract.docx"),
    ]
    seed_dir = ROOT_DIR / "seed_docs"
    for i, (cat, title, desc, expected_fname) in enumerate(_seed_templates_v2):
        existing = await db.legal_templates.find_one({"order": i})
        base_doc = {
            "id": existing.get("id") if existing else uid(),
            "category": cat, "title": title, "description": desc,
            "format": "docx", "order": i, "hidden": False,
            "storage_key": (existing or {}).get("storage_key", ""),
            "file_name": (existing or {}).get("file_name", ""),
            "size": (existing or {}).get("size", 0),
            "download_count": (existing or {}).get("download_count", 0),
            "preview_count": (existing or {}).get("preview_count", 0),
            "last_reviewed": (existing or {}).get("last_reviewed"),
            "updated_at": now_iso(),
        }
        if not existing:
            base_doc["created_at"] = now_iso()
        # upload file if we have it locally and template lacks storage_key
        local_path = seed_dir / expected_fname
        if local_path.exists() and not base_doc.get("storage_key"):
            try:
                with open(local_path, "rb") as fp:
                    data = fp.read()
                key = f"legal-templates/{base_doc['id']}/{uid()}.docx"
                await _asyncio.to_thread(
                    put_object, key, data,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                base_doc.update({"storage_key": key, "file_name": expected_fname, "size": len(data)})
            except Exception as e:
                logging.warning(f"seed upload skipped for {expected_fname}: {e}")
        await db.legal_templates.update_one({"order": i}, {"$set": base_doc}, upsert=True)
    # Remove any legacy duplicate template docs beyond order 17
    await db.legal_templates.delete_many({"order": {"$gte": 18}})
    # Also clear the older mismatched titles (idempotent — matched by title not in new set)
    _new_titles = [t for _, t, _, _ in _seed_templates_v2]
    await db.legal_templates.delete_many({"title": {"$nin": _new_titles}})

    # Legal categories seed
    if await db.legal_categories.count_documents({}) == 0:
        await db.legal_categories.insert_many([
            {"id": "collaboration", "name": "Collaboration", "order": 1, "hidden": False},
            {"id": "release", "name": "Release & Rights", "order": 2, "hidden": False},
            {"id": "production", "name": "Production & Shoots", "order": 3, "hidden": False},
            {"id": "promotion", "name": "Promotion", "order": 4, "hidden": False},
        ])

@app.on_event("startup")
async def _startup():
    try:
        await seed()
        logger.info("Seed complete")
        await _migrate_expert_talk()
        logger.info("Instagram clean-up: %s", await _onb.clean_instagram(db))
    except Exception as e:
        logger.exception("Seed error: %s", e)
    try:
        await referrals.backfill()
        from legal_routes import seed_legal, company_details
        await seed_legal(db, now_iso)
        from email_util import set_company_line
        set_company_line(await company_details(db))
    except Exception as e:
        logger.exception("Referral backfill error: %s", e)
    try:
        init_storage()
    except Exception as e:
        logger.warning("Object storage init failed (uploads will retry lazily): %s", e)

# ============================================================
# HOME LEAD CARDS — Promotion + AI Video enquiries (Feb 2026)
# ============================================================
home_leads_api = APIRouter(prefix="/api")

DEFAULT_HOME_LEAD_CONFIG = {
    "id": "home_lead_cards",
    "section": {
        "kicker": "TWO WAYS TO START",
        "headline": "Tell us what you need.",
        "headline_gradient": "We'll come back with a plan.",
        "subline": "Share a few details and our team will come back within 24 hours with a plan built around your song and your budget.",
    },
    "cards": {
        "promotion": {
            "enabled": True,
            "icon": "speaker",
            "title": "Need Promotion?",
            "body": "Tell us about your release and your budget. We'll send back a campaign plan and exactly what it can achieve.",
            "pills": ["3 quick steps", "Reply within 24 hours", "No cost to ask"],
            "button": "Get a Campaign Plan",
        },
        "ai_video": {
            "enabled": True,
            "icon": "play_sparkle",
            "title": "Need a Realistic AI Music Video?",
            "body": "Cinematic AI music videos, lyrical videos and visualisers. Tell us about your song and we'll send back a concept and a quote.",
            "pills": ["Share your release date", "Rights checked upfront", "Concept before you pay"],
            "button": "Start Your Video",
        },
    },
    "promotion_budgets": [
        "Under \u20b925,000", "\u20b925,000 \u2013 \u20b950,000", "\u20b950,000 \u2013 \u20b91,00,000",
        "\u20b91,00,000 \u2013 \u20b93,00,000", "Above \u20b93,00,000", "Not decided yet",
    ],
    "ai_video_budgets": [
        "Under \u20b915,000", "\u20b915,000 \u2013 \u20b930,000", "\u20b930,000 \u2013 \u20b960,000",
        "\u20b960,000 \u2013 \u20b91,20,000", "Above \u20b91,20,000", "Not decided yet",
    ],
    "promotion_channels": [
        {"key": "instagram", "title": "Instagram", "options": [
            "Reels by creators", "Posts on music pages", "Instagram / Meta ads", "Artist profile setup & verification",
        ]},
        {"key": "youtube", "title": "YouTube", "options": [
            "Music video promotion", "Shorts by creators", "YouTube ads", "Official artist channel setup",
        ]},
        {"key": "audio_streaming", "title": "Audio Streaming Platforms", "options": [
            "Editorial & UGC playlisting", "Streaming growth campaign", "Artist profile setup & verification", "Looping visuals for streaming apps",
        ]},
        {"key": "radio", "title": "Radio", "options": [
            "FM radio pitching", "Online & digital radio",
        ]},
        {"key": "television", "title": "Television", "options": [
            "Music TV channel pitching", "TV interviews & features",
        ]},
        {"key": "everything_else", "title": "Everything Else", "options": [
            "Press & blog coverage", "Live show bookings", "Brand collaborations",
        ]},
    ],
    "ai_video_types": [
        "Full realistic AI music video",
        "Lyrical video",
        "Audio visualiser",
        "AI + real footage mix",
        "Short concept teaser",
    ],
}


async def _get_home_lead_config() -> Dict:
    doc = await db.site_config.find_one({"id": "home_lead_cards"}, {"_id": 0})
    if not doc:
        doc = {**DEFAULT_HOME_LEAD_CONFIG, "created_at": now_iso()}
        await db.site_config.insert_one(doc)
        doc.pop("_id", None)
    merged = {**DEFAULT_HOME_LEAD_CONFIG, **doc}
    return merged


@home_leads_api.get("/public/home-lead-config")
async def public_home_lead_config():
    return await _get_home_lead_config()


@home_leads_api.put("/admin/home-lead-config")
async def admin_update_home_lead_config(data: Dict[str, Any], user: Dict = Depends(require_role("admin"))):
    allowed = {"section", "cards", "promotion_budgets", "ai_video_budgets", "promotion_channels", "ai_video_types"}
    updates = {k: v for k, v in (data or {}).items() if k in allowed}
    updates["updated_at"] = now_iso()
    await db.site_config.update_one({"id": "home_lead_cards"}, {"$set": updates}, upsert=True)
    return await _get_home_lead_config()


# ---- File upload (private) ----
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_AUDIO_BYTES = 30 * 1024 * 1024
ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "heic", "heif"}
ALLOWED_AUDIO_EXT = {"mp3", "wav"}


def _strip_exif(data: bytes, content_type: str) -> bytes:
    try:
        from PIL import Image
        import io as _pio
        if content_type.startswith("image/") and content_type not in ("image/heic", "image/heif"):
            img = Image.open(_pio.BytesIO(data))
            fmt = img.format or "JPEG"
            out = _pio.BytesIO()
            params = {}
            if fmt == "JPEG":
                if img.mode == "RGBA":
                    img = img.convert("RGB")
                params["quality"] = 90
            img.save(out, format=fmt, **params)
            return out.getvalue()
    except Exception:
        logging.exception("EXIF strip failed; keeping original")
    return data


@home_leads_api.post("/public/home-enquiries/upload")
async def home_enquiry_upload(file: UploadFile = File(...), kind: str = Form("image"), request: Request = None):
    ip = request.client.host if request and request.client else "unknown"
    await _rate_limit_public(ip, "home_enquiry_upload", max_n=30, window_sec=3600)
    data = await file.read()
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    ctype = (file.content_type or "").lower()
    if kind == "image":
        if ext not in ALLOWED_IMAGE_EXT:
            raise HTTPException(400, "Only JPG, PNG, WEBP or HEIC images are allowed")
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(400, "Image is larger than 10MB")
        data = _strip_exif(data, ctype or "image/jpeg")
    elif kind == "audio":
        if ext not in ALLOWED_AUDIO_EXT:
            raise HTTPException(400, "Only MP3 or WAV audio is allowed")
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(400, "Audio is larger than 30MB")
    else:
        raise HTTPException(400, "Invalid kind")

    file_id = uid()
    safe_name = _re.sub(r"[^\w.-]+", "_", file.filename or f"file.{ext}")[:120]
    path = f"home_enquiries/pending/{file_id}/{safe_name}"
    final_ctype = ctype or ("image/jpeg" if kind == "image" else "audio/mpeg")
    try:
        put_object(path, data, final_ctype)
    except Exception:
        logging.exception("home enquiry upload: object storage write failed")
        raise HTTPException(500, "Could not save the file. Please try again.")
    return {"ok": True, "file_id": file_id, "key": path, "name": safe_name, "size": len(data), "content_type": final_ctype}


# ---- Submit ----
HOME_ENQ_STATUSES = ["New", "Contacted", "Quoted", "Won", "Lost"]


async def _home_spam_checks(payload: Dict, ip: str, bucket: str):
    if (payload or {}).get("website"):
        raise HTTPException(400, "Invalid submission")
    try:
        started_at = int(payload.get("started_at") or 0)
        if started_at and (int(_time.time() * 1000) - started_at) < 3000:
            raise HTTPException(400, "Please take a moment to review and resubmit")
    except (ValueError, TypeError):
        pass
    await _rate_limit_public(ip, bucket, max_n=3, window_sec=3600)


def _looks_like_url(s: str) -> bool:
    low = (s or "").strip().lower()
    if not low:
        return False
    if low.startswith(("http://", "https://", "www.")):
        return True
    return bool(_re.match(r"^[a-z0-9-]+\.[a-z]{2,}", low))


def _render_answers_table(answers: Dict) -> str:
    rows = []
    for k, v in (answers or {}).items():
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v) or "\u2014"
        elif isinstance(v, dict):
            v = ", ".join(f"{a}: {b}" for a, b in v.items()) or "\u2014"
        if v in (None, ""):
            v = "\u2014"
        rows.append(
            f'<tr><td style="padding:7px 10px;color:#64748b;font-size:12px;width:42%;vertical-align:top;border-top:1px solid #e2e8f0">{_html.escape(str(k))}</td>'
            f'<td style="padding:7px 10px;color:#0f172a;font-size:14px;border-top:1px solid #e2e8f0">{_html.escape(str(v))}</td></tr>'
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border-collapse:collapse;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden">'
        + "".join(rows) + "</table>"
    )


def _admin_enquiry_email(doc: Dict, needs_rc: bool) -> str:
    files_html = ""
    if doc.get("files"):
        files_html = "<br>".join(f"\u2022 {_html.escape(f.get('name',''))}" for f in doc["files"])
    banner = ""
    if needs_rc:
        banner = ('<div style="background:#fff1f2;border:1px solid #fecdd3;color:#9f1239;'
                  'padding:12px 14px;border-radius:12px;margin:0 0 14px;font-weight:800">'
                  '\u26a0 NEEDS RIGHTS CHECK \u2014 review ownership/consent before production</div>')
    return (
        f'{banner}'
        f'{_render_answers_table(doc.get("answers") or {})}'
        + (f'<p style="color:#334155;line-height:1.6;margin:16px 0 6px"><b>Files uploaded:</b></p>'
           f'<p style="color:#334155;line-height:1.6;margin:0">{files_html}</p>' if files_html else "")
    )


async def _notify_home_enquiry(doc: Dict, needs_rc: bool):
    label = "AI Video" if doc.get("kind") == "ai_video" else "Promotion"
    answers = doc.get("answers") or {}
    contact = doc.get("contact") or {}
    await notify("admins", "admin_home_enquiry", {
        "flag": "⚠ NEEDS RIGHTS CHECK — " if needs_rc else "", "service": label, "artist": answers.get("Artist name") or contact.get("name", ""),
        "budget": answers.get("Budget range") or "—", "visitor": contact.get("name", ""), "phone": contact.get("phone", ""),
        "_extra_html": _admin_enquiry_email(doc, needs_rc),
    })
    if contact.get("email"):
        song = answers.get("Song title") or answers.get("Song / release title") or "song"
        await notify({"email": contact["email"], "name": contact.get("name", "")}, "home_enquiry_received_visitor", {
            "song": song, "service": "AI Music Video" if doc.get("kind") == "ai_video" else "Promotion", "_extra_html": _render_answers_table(answers)})


class HomeEnquiryIn(BaseModel):
    kind: str
    answers: Dict[str, Any] = {}
    files: List[Dict[str, Any]] = []
    contact: Dict[str, Any] = {}
    phone_country: Optional[str] = ""
    website: Optional[str] = ""
    started_at: Optional[int] = 0
    page_url: Optional[str] = ""
    referrer: Optional[str] = ""
    privacy_accepted: bool = False


@home_leads_api.post("/public/home-enquiries")
async def submit_home_enquiry(data: HomeEnquiryIn, request: Request):
    ip = request.client.host if request.client else "unknown"
    await _home_spam_checks(data.dict(), ip, f"home_enquiry_{data.kind}")
    if data.kind not in ("promotion", "ai_video"):
        raise HTTPException(400, "Invalid kind")
    consent = await _require_privacy(data.privacy_accepted)
    answers = data.answers or {}
    for k in ("Song / release title", "Song title", "Artist name"):
        if _looks_like_url(answers.get(k, "")):
            raise HTTPException(400, "Please enter a title, not a link")
    contact = data.contact or {}
    name = (contact.get("name") or "").strip()
    phone = (contact.get("phone") or "").strip()
    email = (contact.get("email") or "").strip().lower()
    if not name or not phone:
        raise HTTPException(400, "Name and phone are required")
    phone, _pc = require_phone(phone)
    needs_rc = False
    if data.kind == "ai_video":
        own = str(answers.get("Who owns this song?", "")).lower()
        faces = str(answers.get("Faces in the video", "")).lower()
        if "not sure" in own:
            needs_rc = True
        if "other people" in faces or "not sure yet" in faces:
            needs_rc = True
    now = now_iso()
    doc = {
        "id": uid(),
        "kind": data.kind,
        "status": "New",
        "answers": answers,
        "contact": {"name": name[:120], "phone": phone[:40], "email": email[:160]},
        "phone_digits": _digits_only(phone),
        "phone_country": _pc,
        "files": [{"key": f.get("key"), "name": f.get("name"), "size": f.get("size"), "content_type": f.get("content_type")}
                  for f in (data.files or [])[:12] if f.get("key")],
        "needs_rights_check": needs_rc,
        "privacy_consent": consent,
        "notes": [], "assignee": "", "lost_reason": "",
        "page_url": (data.page_url or "")[:400],
        "referrer": (data.referrer or "")[:400],
        "ip": ip,
        "unread": True,
        "created_at": now, "updated_at": now,
    }
    await db.home_enquiries.insert_one(doc)
    try:
        await _notify_home_enquiry(doc, needs_rc)
    except Exception:
        logging.exception("home enquiry notify failed")
    return {"ok": True, "id": doc["id"]}


# ---- Admin: list, view, update, files, delete ----
@home_leads_api.get("/admin/home-enquiries")
async def admin_list_home_enquiries(
    kind: Optional[str] = None, enq_status: Optional[str] = Query(None, alias="status"),
    rights_check: Optional[bool] = None, q: Optional[str] = None,
    limit: int = 300,
    user: Dict = Depends(require_role("admin")),
):
    query: Dict[str, Any] = {}
    if kind: query["kind"] = kind
    if enq_status: query["status"] = enq_status
    if rights_check is not None: query["needs_rights_check"] = rights_check
    if q:
        _sq = _re.escape(q)
        query["$or"] = [
            {"contact.name": {"$regex": _sq, "$options": "i"}},
            {"phone_digits": {"$regex": _digits_only(q) or _sq, "$options": "i"}},
            {"answers.Song title": {"$regex": _sq, "$options": "i"}},
            {"answers.Song / release title": {"$regex": _sq, "$options": "i"}},
            {"answers.Artist name": {"$regex": _sq, "$options": "i"}},
        ]
    items = await db.home_enquiries.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    unread = await db.home_enquiries.count_documents({"unread": True})
    rc = await db.home_enquiries.count_documents({"needs_rights_check": True, "status": {"$nin": ["Won", "Lost"]}})
    return {"items": items, "unread": unread, "needs_rights_check": rc}


@home_leads_api.get("/admin/home-enquiries/unread-count")
async def admin_home_unread_count(user: Dict = Depends(require_role("admin"))):
    return {"unread": await db.home_enquiries.count_documents({"unread": True})}


class HomeEnquiryAdminUpdateIn(BaseModel):
    status: Optional[str] = None
    lost_reason: Optional[str] = None
    assignee: Optional[str] = None
    admin_note: Optional[str] = None
    mark_read: Optional[bool] = None


@home_leads_api.patch("/admin/home-enquiries/{eid}")
async def admin_update_home_enquiry(eid: str, data: HomeEnquiryAdminUpdateIn, user: Dict = Depends(require_role("admin"))):
    exist = await db.home_enquiries.find_one({"id": eid})
    if not exist:
        raise HTTPException(404, "Enquiry not found")
    updates: Dict[str, Any] = {}
    if data.status:
        if data.status not in HOME_ENQ_STATUSES:
            raise HTTPException(400, "Invalid status")
        updates["status"] = data.status
        if data.status == "Lost" and data.lost_reason:
            updates["lost_reason"] = data.lost_reason
    if data.assignee is not None:
        updates["assignee"] = data.assignee
    if data.mark_read:
        updates["unread"] = False
    if data.admin_note:
        note = {"by": user.get("name") or user.get("email"), "at": now_iso(), "text": data.admin_note}
        await db.home_enquiries.update_one({"id": eid}, {"$push": {"notes": note}})
    if updates:
        updates["updated_at"] = now_iso()
        await db.home_enquiries.update_one({"id": eid}, {"$set": updates})
    return await db.home_enquiries.find_one({"id": eid}, {"_id": 0})


@home_leads_api.get("/admin/home-enquiries/{eid}/file")
async def admin_home_file(eid: str, key: str, user: Dict = Depends(require_role("admin"))):
    from fastapi.responses import Response as FResponse
    doc = await db.home_enquiries.find_one({"id": eid}, {"_id": 0, "files": 1})
    if not doc:
        raise HTTPException(404, "Enquiry not found")
    allowed = {f.get("key") for f in (doc.get("files") or [])}
    if key not in allowed:
        raise HTTPException(404, "File not part of this enquiry")
    try:
        data, ctype = get_object(key)
    except Exception:
        raise HTTPException(404, "File not available (may have been deleted)")
    return FResponse(content=data, media_type=ctype)


@home_leads_api.delete("/admin/home-enquiries/{eid}/files")
async def admin_home_delete_files(eid: str, user: Dict = Depends(require_role("admin"))):
    doc = await db.home_enquiries.find_one({"id": eid}, {"_id": 0, "files": 1})
    if not doc:
        raise HTTPException(404, "Enquiry not found")
    await db.home_enquiries.update_one(
        {"id": eid},
        {"$set": {"files": [], "files_deleted_at": now_iso(), "updated_at": now_iso()}},
    )
    return {"ok": True}


@app.on_event("shutdown")
async def _shutdown():
    client.close()


app.include_router(home_leads_api)

from portfolio_routes import build_portfolio_router  # noqa: E402
app.include_router(build_portfolio_router(db, require_role, uid, now_iso))

from whats_on_routes import build_whats_on_router  # noqa: E402
app.include_router(build_whats_on_router(db, require_role, uid, now_iso))


from audit_routes import build_audit_router  # noqa: E402
app.include_router(build_audit_router(db, require_role, uid, now_iso))

from support_query_routes import build_support_query_router  # noqa: E402
app.include_router(build_support_query_router(db, require_role, get_current_user, uid, now_iso, ADMIN_DIGEST_EMAIL))

from referral_routes import Referrals, build_referral_router  # noqa: E402
referrals = Referrals(db, uid, now_iso)
from billing_routes import Billing, build_billing_router  # noqa: E402
billing = Billing(db, uid, now_iso)
_billing_router = build_billing_router(db, require_role, uid, now_iso, billing, referrals)
app.include_router(_billing_router)
from payments_rzp import build as _build_payments  # noqa: E402
_payments_router = _build_payments(db, require_role=require_role, uid=uid, now_iso=now_iso, billing=billing, grant_purchase=_grant_purchase, referrals=referrals,
                                   notify=notify, build_tax_pdf=build_tax_pdf, ensure_account_ready=ensure_account_ready, billing_router=_billing_router)
app.include_router(_payments_router)
import promo_routes as _promo_mod  # noqa: E402
_promo_mod.EXTRA_SWEEPS.append(_payments_router.test_watch)
import notifications as _notifications  # noqa: E402
_notifications.init(db, uid, now_iso)
app.include_router(_notifications.build_notifications_router(db, require_role, get_current_user, now_iso, uid))
app.include_router(build_referral_router(db, require_role, get_current_user, referrals, now_iso, uid))

from creator_wallet_core import CreatorWallet  # noqa: E402
from creator_wallet_routes import build_creator_wallet_router  # noqa: E402
from payout_routes import build_payout_router  # noqa: E402
creator_bonus = CreatorWallet(db, uid, now_iso, ADMIN_DIGEST_EMAIL)
from redraft_routes import Redrafts, build_redraft_router  # noqa: E402
redrafts = Redrafts(db, uid, now_iso, creator_bonus)
app.include_router(build_redraft_router(db, require_role, uid, now_iso, redrafts))
app.include_router(_cr.build_rates_router(db, require_role, now_iso, uid))
app.include_router(build_creator_wallet_router(db, require_role, creator_bonus, now_iso))
import balance_adjust_routes as _adj  # noqa: E402
app.include_router(_adj.build_balance_adjust_router(db, require_role, uid, now_iso, creator_bonus))
import talent_listing_routes as _tl  # noqa: E402
import dist_report_routes as _dr  # noqa: E402
app.include_router(_tl.build_talent_listing_router(db, require_role, uid, now_iso))
app.include_router(_dr.build_dist_report_router(db, require_role, uid, now_iso))
import audit_log_routes as _alog  # noqa: E402
app.include_router(_alog.build_audit_log_router(db, require_role))
import cart_routes as _cart  # noqa: E402
app.include_router(_cart.build_cart_router(db, require_role, now_iso))
app.include_router(build_payout_router(db, require_role, creator_bonus, uid, now_iso))
from promo_routes import build_promo_router  # noqa: E402
import payout_routes as _payout_mod  # noqa: E402
_promo_router = build_promo_router(db, require_role, uid, now_iso, creator_bonus)
app.include_router(_promo_router)
app.include_router(_drv.build_draft_review_router(db, require_role, uid, now_iso))
app.include_router(_cat.build_catalogue_router(db, require_role, uid, now_iso))
app.include_router(_dops.build_dist_ops_router(db, require_role, get_object, now_iso, uid, _dist_csv_text))
app.include_router(_dstores.build_dist_stores_router(db, require_role, now_iso))
from creator_profile_routes import build_creator_profile_router  # noqa: E402
_cp_router = build_creator_profile_router(db, require_role, uid, now_iso)
app.include_router(_cp_router)
_promo_router.hooks["extra_sweeps"].append(_cp_router.sweep)
PROMO = _promo_router.hooks
_payout_mod.HOOKS.update({"gate": PROMO["withdraw_gate"], "after": PROMO["on_withdrawal"]})

from photo_routes import build_photo_router, make_store  # noqa: E402
app.include_router(build_photo_router(db, require_role, uid, now_iso))
from photo_batch_routes import build_photo_batch_router  # noqa: E402
app.include_router(build_photo_batch_router(db, require_role, uid, now_iso))
from calculator_routes import build_calculator_router  # noqa: E402
app.include_router(build_calculator_router(db, require_role, uid, now_iso))
from service_admin_routes import build_service_admin_router  # noqa: E402
app.include_router(build_service_admin_router(db, require_role, now_iso))

from creator_admin_routes import build_creator_admin_router  # noqa: E402
app.include_router(build_creator_admin_router(db, require_role, uid, now_iso, make_store(db, uid, now_iso)))

from legal_routes import build_legal_router  # noqa: E402
app.include_router(build_legal_router(db, require_role, get_current_user, uid, now_iso))

from admin_team_routes import build_admin_team_router  # noqa: E402
app.include_router(build_admin_team_router(db, require_role, uid, now_iso, hash_password, app=app))
from creator_desk import build_creator_desk_router  # noqa: E402
app.include_router(build_creator_desk_router(db, require_role, uid, now_iso))
from creator_removal import build_creator_removal_router  # noqa: E402
_removal_router = build_creator_removal_router(db, require_role, uid, now_iso)
app.include_router(_removal_router)
_promo_mod.EXTRA_SWEEPS.append(_removal_router.purge)
from bulk_followers import build_bulk_followers_router  # noqa: E402
app.include_router(build_bulk_followers_router(db, require_role, uid, now_iso))
from password_reset import build_password_reset_router  # noqa: E402
app.add_middleware(_acc.AccessMiddleware, db=db, jwt_secret=JWT_SECRET, jwt_alg=JWT_ALG, clean=clean, notify=notify, uid=uid, now_iso=now_iso)

from two_factor_routes import build_two_factor_router  # noqa: E402
_tf_router, two_factor_challenge = build_two_factor_router(db, require_role, uid, now_iso, create_token, clean, JWT_SECRET, JWT_ALG)
app.include_router(build_password_reset_router(db, hash_password, create_token, clean, uid, now_iso, two_factor_challenge))
app.include_router(_tf_router)

from signup_routes import build_signup_router  # noqa: E402
app.include_router(build_signup_router(db, uid, now_iso, create_token, clean, get_current_user, hash_password, require_role, referrals, creator_bonus))

from phone_review_routes import build_phone_review_router  # noqa: E402
app.include_router(build_phone_review_router(db, require_role, now_iso))

import legal_consult_routes as _lc  # noqa: E402
app.include_router(_lc.build_legal_consult_router(db, require_role, uid, now_iso))
from business_routes import build_business_router  # noqa: E402
app.include_router(build_business_router(db, require_role, uid, now_iso))
from people_routes import build_people_router  # noqa: E402
app.include_router(build_people_router(db, require_role, uid, now_iso))


@app.on_event("startup")
async def _lc_indexes():
    await _lc.ensure_indexes(db)
    await _cat.migrate(db, now_iso)
    if await db.influencers.count_documents({"$or": [{"engagement_rate": {"$exists": True}}, {"imported_engagement_rate": {"$exists": True}}]}):
        n = await db.influencers.count_documents({"$or": [{"engagement_rate": {"$nin": [None, ""]}}, {"imported_engagement_rate": {"$nin": [None, ""]}}]})
        await db.settings.update_one({"id": "migration_engagement_cleared"}, {"$setOnInsert": {"records_with_value": n, "at": now_iso()}}, upsert=True)
        await db.influencers.update_many({}, {"$unset": {"engagement_rate": "", "imported_engagement_rate": ""}})
    await _adj.ensure_indexes(db)
    await _tl.ensure_indexes(db)
    await _dr.ensure_indexes(db)
