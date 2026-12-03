"""
Iteration 20 - Referral Program backend tests.

Covers:
- Referral code generation / backfill (artist@demo.com has one)
- GET /api/referrals/program and /api/referrals/check
- POST /api/auth/v2/register with/without referral_code (incl. pending_review / own-code blocks)
- Welcome credits paid only after email verification
- Referrals.on_purchase first-purchase reward + idempotency + monthly cap pending_review
- Admin list/filters/totals, approve/reject, payment-refunded reversal, manual adjust note required
- Non-admin RBAC 403
"""
import asyncio
import hashlib
import os
import re
import uuid
from datetime import datetime, timezone

import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient

from dotenv import load_dotenv
load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE}/api"
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "crossmedia_db")

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASS = "CrossMedia@2020"
ARTIST_EMAIL = "artist@demo.com"
ARTIST_PASS = "Artist@123"

RUN = uuid.uuid4().hex[:6]
PFX = f"test_i20_{RUN}_"


def mkemail(name):
    return f"{PFX}{name}@example.com"


def mkphone():
    # IN mobile, random to avoid collisions
    return "+9199" + "".join(str((int.from_bytes(os.urandom(1), 'big')) % 10) for _ in range(8))


ARTIST_PROFILE_DEFAULTS = {
    "path": "artist",
    "name": "TEST I20 Artist",
    "country": "IN",
    "city": "Mumbai",
    "terms_accepted": True,
    "stage_name": "T20",
    "instagram": "@t20stage",
    "music_language": "Hindi",
}


def mk_payload(email, phone=None, **overrides):
    body = {
        **ARTIST_PROFILE_DEFAULTS,
        "email": email,
        "password": "Password@123",
        "phone": phone or mkphone(),
    }
    body.update(overrides)
    return body


@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def admin_hdr(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def artist_token():
    r = requests.post(f"{API}/auth/login", json={"email": ARTIST_EMAIL, "password": ARTIST_PASS})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def artist_hdr(artist_token):
    return {"Authorization": f"Bearer {artist_token}"}


@pytest.fixture(scope="session")
def db():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    client = AsyncIOMotorClient(MONGO_URL)
    try:
        yield client[DB_NAME], loop
    finally:
        loop.close()


def run(loop, coro):
    return loop.run_until_complete(coro)


# -------- Settings management --------

ORIGINAL_SETTINGS = {}


@pytest.fixture(scope="session", autouse=True)
def preserve_settings(admin_hdr, db):
    database, loop = db
    r = requests.get(f"{API}/admin/referrals/settings", headers=admin_hdr)
    assert r.status_code == 200, r.text
    ORIGINAL_SETTINGS.update(r.json())
    yield
    # Restore defaults as per task note
    restore = {"enabled": True, "new_user_credits": 5, "referrer_credits": 50, "monthly_cap": 20}
    requests.put(f"{API}/admin/referrals/settings", headers=admin_hdr, json=restore)
    # Cleanup test users & artifacts
    emails_regex = f"^({PFX}|test20gmailref{RUN})"
    async def cleanup():
        users = await database.users.find({"email": {"$regex": emails_regex}}, {"_id": 0, "id": 1, "email": 1}).to_list(1000)
        ids = [u["id"] for u in users]
        if ids:
            await database.users.delete_many({"id": {"$in": ids}})
            await database.artist_wallets.delete_many({"user_id": {"$in": ids}})
            await database.creator_wallets.delete_many({"user_id": {"$in": ids}})
            await database.email_verifications.delete_many({"user_id": {"$in": ids}})
            await database.notifications.delete_many({"user_id": {"$in": ids}})
            await database.credit_transactions.delete_many({"user_id": {"$in": ids}})
            await database.referrals.delete_many({"$or": [{"referrer_id": {"$in": ids}}, {"referred_id": {"$in": ids}}]})
        # delete referral_log entries created by our admin actions during the test
        await database.referral_log.delete_many({"note": {"$regex": "^TEST_I20"}})
        # Delete any TEST_I20 credit_txns on artist@demo.com and reverse their bonus_credits
        artist = await database.users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "id": 1})
        if artist:
            txns = await database.credit_transactions.find({"user_id": artist["id"], "note": {"$regex": "TEST_I20"}}, {"_id": 0}).to_list(100)
            delta = sum(int(t.get("bonus_credits_added", 0)) for t in txns)
            if delta:
                await database.artist_wallets.update_one({"user_id": artist["id"]}, {"$inc": {"bonus_credits": -delta}})
            await database.credit_transactions.delete_many({"user_id": artist["id"], "note": {"$regex": "TEST_I20"}})
    run(loop, cleanup())


def set_settings(admin_hdr, **kw):
    base = {"enabled": True, "new_user_credits": 5, "referrer_credits": 50, "monthly_cap": 20}
    base.update(kw)
    r = requests.put(f"{API}/admin/referrals/settings", headers=admin_hdr, json=base)
    assert r.status_code == 200, r.text
    return r.json()


# -------- Tests --------

class TestProgramEndpoints:
    def test_program_enabled_defaults(self, admin_hdr):
        set_settings(admin_hdr)
        r = requests.get(f"{API}/referrals/program")
        assert r.status_code == 200
        d = r.json()
        assert d["enabled"] is True
        assert d["new_user_credits"] == 5
        assert d["referrer_credits"] == 50
        assert "monthly_cap" not in d  # intentionally hidden from public

    def test_check_invalid_code(self, admin_hdr):
        set_settings(admin_hdr)
        r = requests.get(f"{API}/referrals/check", params={"code": "NOPE1234"})
        assert r.status_code == 200
        d = r.json()
        assert d["valid"] is False
        assert "doesn't exist" in d["message"]

    def test_check_valid_code_uses_artist(self, db):
        database, loop = db
        async def get_code():
            u = await database.users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "referral_code": 1})
            return u.get("referral_code") if u else None
        code = run(loop, get_code())
        assert code and re.fullmatch(r"[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}", code), f"Artist referral code invalid: {code}"
        r = requests.get(f"{API}/referrals/check", params={"code": code})
        assert r.status_code == 200
        d = r.json()
        assert d["valid"] is True
        assert d["code"] == code
        assert d["new_user_credits"] == 5

    def test_program_off_hides_check(self, admin_hdr, db):
        set_settings(admin_hdr, enabled=False)
        r = requests.get(f"{API}/referrals/program")
        assert r.json()["enabled"] is False
        # Even with valid code, check returns valid=False when paused
        database, loop = db
        code = run(loop, database.users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "referral_code": 1}))["referral_code"]
        r2 = requests.get(f"{API}/referrals/check", params={"code": code})
        assert r2.json()["valid"] is False
        # Register with code should 400
        r3 = requests.post(f"{API}/auth/v2/register", json=mk_payload(mkemail("off"), referral_code=code))
        assert r3.status_code == 400
        assert "paused" in r3.text
        set_settings(admin_hdr)  # restore


class TestSignupReferral:
    def _artist_code(self, db):
        database, loop = db
        return run(loop, database.users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "referral_code": 1}))["referral_code"]

    def test_register_without_code(self, admin_hdr):
        set_settings(admin_hdr)
        email = mkemail("noref")
        r = requests.post(f"{API}/auth/v2/register", json=mk_payload(email))
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u.get("referral_code") and len(u["referral_code"]) == 8

    def test_register_invalid_code_rejected(self, admin_hdr):
        r = requests.post(f"{API}/auth/v2/register", json=mk_payload(mkemail("bad"), referral_code="ZZZZZZZZ"))
        assert r.status_code == 400
        assert "doesn't exist" in r.text

    def test_register_with_valid_code_creates_doc(self, db, admin_hdr):
        set_settings(admin_hdr)
        code = self._artist_code(db)
        email = mkemail("refok")
        # Use custom IP to avoid same_ip flag (likely from our test runner IP)
        r = requests.post(f"{API}/auth/v2/register", headers={"X-Forwarded-For": "203.0.113.20"}, json=mk_payload(email, referral_code=code))
        assert r.status_code == 200, r.text
        database, loop = db
        doc = run(loop, database.referrals.find_one({"referred_email": email}, {"_id": 0}))
        assert doc is not None
        assert doc["code"] == code
        assert doc["status"] in ("signed_up", "pending_review")
        assert doc["welcome_credits"] == 5
        assert doc["referrer_credits"] == 50
        assert doc["welcome_paid"] is False  # not yet verified

    def test_welcome_credits_paid_after_verification(self, db, admin_hdr):
        set_settings(admin_hdr)
        code = self._artist_code(db)
        email = mkemail("verify")
        r = requests.post(f"{API}/auth/v2/register", headers={"X-Forwarded-For": "203.0.113.21"}, json=mk_payload(email, referral_code=code))
        assert r.status_code == 200, r.text
        database, loop = db

        async def inject_and_verify():
            # Find user & referral doc
            u = await database.users.find_one({"email": email}, {"_id": 0, "id": 1})
            ref = await database.referrals.find_one({"referred_id": u["id"]}, {"_id": 0})
            # If flagged pending_review, approve first via admin endpoint later; here we assume signed_up
            if ref["status"] == "pending_review":
                return ref, u, "pending"
            # Insert a known verification token
            token = "testi20_tok_" + uuid.uuid4().hex
            h = hashlib.sha256(token.encode()).hexdigest()
            await database.email_verifications.insert_one({
                "id": uuid.uuid4().hex, "user_id": u["id"], "email": email,
                "token_hash": h,
                "sent_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": "2099-01-01T00:00:00+00:00",
                "used": False,
            })
            return ref, u, token

        ref, u, tok = run(loop, inject_and_verify())
        if tok == "pending":
            pytest.skip("Referral was flagged pending_review (same IP) — tested in separate scenario")

        rv = requests.post(f"{API}/auth/verify-email", json={"token": tok})
        assert rv.status_code == 200, rv.text

        async def check():
            w = await database.artist_wallets.find_one({"user_id": u["id"]}, {"_id": 0})
            txns = await database.credit_transactions.find({"user_id": u["id"], "type": "referral_welcome"}, {"_id": 0}).to_list(10)
            ref2 = await database.referrals.find_one({"id": ref["id"]}, {"_id": 0})
            return w, txns, ref2

        w, txns, ref2 = run(loop, check())
        assert w and w.get("bonus_credits", 0) >= 5
        assert len(txns) == 1 and txns[0]["bonus_credits_added"] == 5
        assert ref2["welcome_paid"] is True

    def test_own_code_blocked_gmail_dot_variant(self, db, admin_hdr):
        """If referrer email == 'something@gmail.com', signing up with 's.o.m.e.thing@gmail.com' should 400."""
        set_settings(admin_hdr)
        database, loop = db

        async def make_gmail_referrer():
            uid = uuid.uuid4().hex
            email = f"test20gmailref{RUN}@gmail.com"
            await database.users.insert_one({
                "id": uid, "email": email, "email_norm": email, "role": "artist",
                "name": "TEST I20 Gmail", "phone": "+919000000000", "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "referral_code": "T20GMAIL" if not await database.users.find_one({"referral_code": "T20GMAIL"}) else uuid.uuid4().hex[:8].upper(),
                "password_hash": "x",
            })
            u = await database.users.find_one({"id": uid}, {"_id": 0})
            return u

        u = run(loop, make_gmail_referrer())
        dotted_email = f"test20.gmailref{RUN}@gmail.com"  # dot variant normalizes to same
        r = requests.post(f"{API}/auth/v2/register", json=mk_payload(dotted_email, referral_code=u["referral_code"]))
        assert r.status_code == 400
        assert "own referral code" in r.text

    def test_own_code_blocked_phone_match(self, db, admin_hdr):
        """Signup with referrer's phone number should block as own-code use."""
        code = run(db[1], db[0].users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "referral_code": 1, "phone": 1}))
        if not code.get("phone"):
            pytest.skip("artist@demo.com has no phone configured")
        r = requests.post(f"{API}/auth/v2/register", json=mk_payload(mkemail("ownphone"), phone=code["phone"], referral_code=code["referral_code"]))
        assert r.status_code == 400
        assert "own referral code" in r.text or "already linked" in r.text

    def test_phone_already_linked_rejected(self, db, admin_hdr):
        """Second user whose phone matches an existing (non-referrer) account cannot use referral code."""
        set_settings(admin_hdr)
        code = run(db[1], db[0].users.find_one({"email": ARTIST_EMAIL}, {"_id": 0, "referral_code": 1}))["referral_code"]
        # Create an unrelated account first
        shared_phone = mkphone()
        e1 = mkemail("sharedA")
        r1 = requests.post(f"{API}/auth/v2/register", headers={"X-Forwarded-For": "203.0.113.30"}, json=mk_payload(e1, phone=shared_phone))
        assert r1.status_code == 200, r1.text
        # Now try to register another account with the SAME phone and a referral code
        e2 = mkemail("sharedB")
        r2 = requests.post(f"{API}/auth/v2/register", headers={"X-Forwarded-For": "203.0.113.31"}, json=mk_payload(e2, phone=shared_phone, referral_code=code))
        assert r2.status_code == 400
        assert "already linked" in r2.text


class TestFirstPurchase:
    """Tests Referrals.on_purchase class behaviour directly (Stripe cannot run in test)."""

    def test_on_purchase_rewards_referrer_and_idempotent(self, db, admin_hdr):
        set_settings(admin_hdr)
        database, loop = db

        async def seed():
            # Fresh referrer + referred referral doc with signed_up status + verified
            referrer_id = uuid.uuid4().hex
            referred_id = uuid.uuid4().hex
            referrer_email = mkemail("purref")
            await database.users.insert_one({
                "id": referrer_id, "email": referrer_email, "email_norm": referrer_email,
                "name": "TEST I20 PurRef", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "referral_code": uuid.uuid4().hex[:8].upper(),
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            await database.artist_wallets.insert_one({"id": uuid.uuid4().hex, "user_id": referrer_id, "purchased_credits": 0, "bonus_credits": 0, "created_at": datetime.now(timezone.utc).isoformat()})
            await database.users.insert_one({
                "id": referred_id, "email": mkemail("purdee"), "email_norm": mkemail("purdee"),
                "name": "TEST I20 PurDee", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            rid = uuid.uuid4().hex
            await database.referrals.insert_one({
                "id": rid, "code": "X" * 8, "referrer_id": referrer_id,
                "referrer_email": referrer_email, "referrer_name": "TEST I20 PurRef",
                "referred_id": referred_id, "referred_email": mkemail("purdee"), "referred_email_norm": mkemail("purdee"),
                "referred_first_name": "PurDee", "referred_name": "TEST I20 PurDee",
                "status": "signed_up", "flags": [],
                "welcome_credits": 5, "referrer_credits": 50,
                "welcome_paid": False, "referrer_paid": False, "purchased": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return referrer_id, referred_id, rid

        referrer_id, referred_id, rid = run(loop, seed())

        # Import and call Referrals.on_purchase
        import sys
        sys.path.insert(0, "/app/backend")
        from referral_routes import Referrals

        now_iso = lambda: datetime.now(timezone.utc).isoformat()
        uid_fn = lambda: uuid.uuid4().hex
        refs = Referrals(database, uid_fn, now_iso)

        run(loop, refs.on_purchase(referred_id, "sess_test_i20_1"))

        async def check():
            r = await database.referrals.find_one({"id": rid}, {"_id": 0})
            w = await database.artist_wallets.find_one({"user_id": referrer_id}, {"_id": 0})
            txns = await database.credit_transactions.find({"user_id": referrer_id, "type": "referral_reward"}, {"_id": 0}).to_list(10)
            return r, w, txns

        r, w, txns = run(loop, check())
        assert r["status"] == "earned"
        assert r["referrer_paid"] is True
        assert r["purchased"] is True
        assert w["bonus_credits"] == 50
        assert len(txns) == 1 and txns[0]["bonus_credits_added"] == 50

        # Idempotency - call again
        run(loop, refs.on_purchase(referred_id, "sess_test_i20_2"))

        async def recheck():
            w2 = await database.artist_wallets.find_one({"user_id": referrer_id}, {"_id": 0})
            txns2 = await database.credit_transactions.find({"user_id": referrer_id, "type": "referral_reward"}, {"_id": 0}).to_list(10)
            return w2, txns2

        w2, txns2 = run(loop, recheck())
        assert w2["bonus_credits"] == 50, "double credit on repeat on_purchase"
        assert len(txns2) == 1

    def test_pending_review_does_not_pay_until_approved(self, db, admin_hdr):
        set_settings(admin_hdr)
        database, loop = db

        async def seed():
            referrer_id = uuid.uuid4().hex
            referred_id = uuid.uuid4().hex
            referrer_email = mkemail("prref")
            await database.users.insert_one({
                "id": referrer_id, "email": referrer_email, "email_norm": referrer_email,
                "name": "TEST I20 PRRef", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "referral_code": uuid.uuid4().hex[:8].upper(),
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            await database.artist_wallets.insert_one({"id": uuid.uuid4().hex, "user_id": referrer_id, "purchased_credits": 0, "bonus_credits": 0, "created_at": datetime.now(timezone.utc).isoformat()})
            await database.users.insert_one({
                "id": referred_id, "email": mkemail("prdee"), "email_norm": mkemail("prdee"),
                "name": "TEST I20 PRDee", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            rid = uuid.uuid4().hex
            await database.referrals.insert_one({
                "id": rid, "code": "Y" * 8, "referrer_id": referrer_id,
                "referrer_email": referrer_email, "referrer_name": "TEST I20 PRRef",
                "referred_id": referred_id, "referred_email": mkemail("prdee"), "referred_email_norm": mkemail("prdee"),
                "referred_first_name": "PRDee", "referred_name": "TEST I20 PRDee",
                "status": "pending_review", "flags": ["same_ip"],
                "welcome_credits": 5, "referrer_credits": 50,
                "welcome_paid": False, "referrer_paid": False, "purchased": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return referrer_id, rid, referred_id

        referrer_id, rid, referred_id = run(loop, seed())
        import sys
        sys.path.insert(0, "/app/backend")
        from referral_routes import Referrals
        refs = Referrals(database, lambda: uuid.uuid4().hex, lambda: datetime.now(timezone.utc).isoformat())
        run(loop, refs.on_purchase(referred_id, "sess_test_i20_pending"))

        async def check():
            r = await database.referrals.find_one({"id": rid}, {"_id": 0})
            w = await database.artist_wallets.find_one({"user_id": referrer_id}, {"_id": 0})
            return r, w

        r, w = run(loop, check())
        assert r["status"] == "pending_review"
        assert r["purchased"] is True
        assert r["referrer_paid"] is False
        assert w["bonus_credits"] == 0

        # Approve
        rv = requests.post(f"{API}/admin/referrals/{rid}/approve", headers={"Authorization": f"Bearer {_admin_token()}"}, json={"note": "TEST_I20 approve"})
        assert rv.status_code == 200, rv.text

        r2, w2 = run(loop, check())
        assert r2["status"] == "earned"
        assert r2["referrer_paid"] is True
        assert w2["bonus_credits"] == 50

    def test_monthly_cap_triggers_pending_review(self, db, admin_hdr):
        """With monthly_cap=1, second rewarded referral should go to pending_review."""
        set_settings(admin_hdr, monthly_cap=1)
        database, loop = db

        async def seed(code_suffix):
            referrer_id = uuid.uuid4().hex
            referred_id = uuid.uuid4().hex
            referrer_email = mkemail(f"capref{code_suffix}")
            await database.users.insert_one({
                "id": referrer_id, "email": referrer_email, "email_norm": referrer_email,
                "name": f"TEST I20 Cap{code_suffix}", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "referral_code": uuid.uuid4().hex[:8].upper(),
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            await database.artist_wallets.insert_one({"id": uuid.uuid4().hex, "user_id": referrer_id, "purchased_credits": 0, "bonus_credits": 0, "created_at": datetime.now(timezone.utc).isoformat()})
            # Create 2 referred users signed_up
            rids = []
            for i in range(2):
                rid_user = uuid.uuid4().hex
                await database.users.insert_one({
                    "id": rid_user, "email": mkemail(f"capdee{code_suffix}{i}"), "email_norm": mkemail(f"capdee{code_suffix}{i}"),
                    "name": f"TEST I20 CapDee{i}", "role": "artist", "phone": mkphone(), "country": "IN",
                    "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                    "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
                })
                rid = uuid.uuid4().hex
                await database.referrals.insert_one({
                    "id": rid, "code": "Z" * 8, "referrer_id": referrer_id,
                    "referrer_email": referrer_email, "referrer_name": f"TEST I20 Cap{code_suffix}",
                    "referred_id": rid_user, "referred_email": mkemail(f"capdee{code_suffix}{i}"), "referred_email_norm": mkemail(f"capdee{code_suffix}{i}"),
                    "referred_first_name": f"CapDee{i}", "referred_name": f"TEST I20 CapDee{i}",
                    "status": "signed_up", "flags": [],
                    "welcome_credits": 5, "referrer_credits": 50,
                    "welcome_paid": False, "referrer_paid": False, "purchased": False,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })
                rids.append((rid, rid_user))
            return referrer_id, rids

        referrer_id, rids = run(loop, seed("A"))
        import sys
        sys.path.insert(0, "/app/backend")
        from referral_routes import Referrals
        refs = Referrals(database, lambda: uuid.uuid4().hex, lambda: datetime.now(timezone.utc).isoformat())

        # First purchase - should earn
        run(loop, refs.on_purchase(rids[0][1], "sess_test_i20_cap1"))
        # Second purchase - should flip to pending_review
        run(loop, refs.on_purchase(rids[1][1], "sess_test_i20_cap2"))

        async def check():
            r0 = await database.referrals.find_one({"id": rids[0][0]}, {"_id": 0})
            r1 = await database.referrals.find_one({"id": rids[1][0]}, {"_id": 0})
            w = await database.artist_wallets.find_one({"user_id": referrer_id}, {"_id": 0})
            return r0, r1, w

        r0, r1, w = run(loop, check())
        assert r0["status"] == "earned"
        assert r0["referrer_paid"] is True
        assert r1["status"] == "pending_review"
        assert "monthly_cap" in r1.get("flags", [])
        assert r1["referrer_paid"] is False
        assert w["bonus_credits"] == 50  # only first earned

        set_settings(admin_hdr)  # restore


_ADMIN_TOKEN_CACHE = {"t": None}


def _admin_token():
    if _ADMIN_TOKEN_CACHE["t"]:
        return _ADMIN_TOKEN_CACHE["t"]
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    _ADMIN_TOKEN_CACHE["t"] = r.json()["access_token"]
    return _ADMIN_TOKEN_CACHE["t"]


class TestAdminEndpoints:
    def test_list_filters_and_totals(self, admin_hdr):
        r = requests.get(f"{API}/admin/referrals", headers=admin_hdr)
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(d.keys()) >= {"referrals", "totals", "log"}
        assert set(d["totals"].keys()) >= {"referrals_this_month", "credits_this_month", "pending_review"}
        # Filter by status
        r2 = requests.get(f"{API}/admin/referrals", headers=admin_hdr, params={"status": "pending_review"})
        assert r2.status_code == 200
        assert all(x["status"] == "pending_review" for x in r2.json()["referrals"])

    def test_adjust_requires_note(self, admin_hdr):
        r = requests.post(f"{API}/admin/referrals/adjust", headers=admin_hdr, json={"email": ARTIST_EMAIL, "amount": 1, "note": ""})
        assert r.status_code == 400
        assert "note" in r.text.lower()

    def test_adjust_success_and_log(self, admin_hdr, db):
        r = requests.post(f"{API}/admin/referrals/adjust", headers=admin_hdr, json={"email": ARTIST_EMAIL, "amount": 1, "note": "TEST_I20 adjust"})
        assert r.status_code == 200, r.text
        assert "balance" in r.json()

    def test_non_admin_forbidden(self, artist_hdr):
        r = requests.get(f"{API}/admin/referrals", headers=artist_hdr)
        assert r.status_code == 403
        r2 = requests.put(f"{API}/admin/referrals/settings", headers=artist_hdr, json={"enabled": True, "new_user_credits": 5, "referrer_credits": 50, "monthly_cap": 20})
        assert r2.status_code == 403

    def test_settings_validation(self, admin_hdr):
        r = requests.put(f"{API}/admin/referrals/settings", headers=admin_hdr,
                         json={"enabled": True, "new_user_credits": -1, "referrer_credits": 50, "monthly_cap": 20})
        assert r.status_code == 400
        # restore
        set_settings(admin_hdr)

    def test_payment_refunded_reverses(self, db, admin_hdr):
        """Create an earned referral then reverse via payment-refunded endpoint."""
        set_settings(admin_hdr)
        database, loop = db

        async def seed():
            referrer_id = uuid.uuid4().hex
            referred_id = uuid.uuid4().hex
            await database.users.insert_one({
                "id": referrer_id, "email": mkemail("revref"), "email_norm": mkemail("revref"),
                "name": "TEST I20 RevRef", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "referral_code": uuid.uuid4().hex[:8].upper(),
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            await database.artist_wallets.insert_one({"id": uuid.uuid4().hex, "user_id": referrer_id, "purchased_credits": 0, "bonus_credits": 50, "created_at": datetime.now(timezone.utc).isoformat()})
            await database.users.insert_one({
                "id": referred_id, "email": mkemail("revdee"), "email_norm": mkemail("revdee"),
                "name": "TEST I20 RevDee", "role": "artist", "phone": mkphone(), "country": "IN",
                "signup_path": "artist", "auth_provider": "email", "email_verified": True,
                "created_at": datetime.now(timezone.utc).isoformat(), "password_hash": "x",
            })
            rid = uuid.uuid4().hex
            await database.referrals.insert_one({
                "id": rid, "code": "R" * 8, "referrer_id": referrer_id,
                "referrer_email": mkemail("revref"), "referrer_name": "TEST I20 RevRef",
                "referred_id": referred_id, "referred_email": mkemail("revdee"), "referred_email_norm": mkemail("revdee"),
                "referred_first_name": "RevDee", "referred_name": "TEST I20 RevDee",
                "status": "earned", "flags": [],
                "welcome_credits": 5, "referrer_credits": 50,
                "welcome_paid": True, "referrer_paid": True, "purchased": True,
                "purchase_session_id": "sess_test_i20_rev",
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return referrer_id, rid

        referrer_id, rid = run(loop, seed())

        # Missing note -> 400
        r = requests.post(f"{API}/admin/referrals/{rid}/payment-refunded", headers=admin_hdr, json={"note": "", "kind": "refund"})
        assert r.status_code == 400

        # Valid refund
        r = requests.post(f"{API}/admin/referrals/{rid}/payment-refunded", headers=admin_hdr, json={"note": "TEST_I20 refund", "kind": "refund"})
        assert r.status_code == 200, r.text

        async def check():
            r2 = await database.referrals.find_one({"id": rid}, {"_id": 0})
            w = await database.artist_wallets.find_one({"user_id": referrer_id}, {"_id": 0})
            txns = await database.credit_transactions.find({"user_id": referrer_id, "type": "referral_reversal"}, {"_id": 0}).to_list(10)
            return r2, w, txns

        r2, w, txns = run(loop, check())
        assert r2["status"] == "reversed"
        assert w["bonus_credits"] == 0  # 50 - 50
        assert len(txns) == 1 and txns[0]["bonus_credits_added"] == -50
