# Iteration 77: forgot / reset password flow + regressions from iteration 76 (cart duplicates, non-Latin xlsx filenames)
import hashlib
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
db = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]
SAME = "If an account exists for that email, we have sent a reset link. Check your inbox and your spam folder."
ORIGIN = BASE_URL
RUN = uuid.uuid4().hex[:6]
CREATED_USERS, CREATED_EMAILS, CREATED_IPS = [], [], []


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def now():
    return datetime.now(timezone.utc)


def fake_ip():
    ip = f"10.77.{secrets.randbelow(250)}.{secrets.randbelow(250)}"
    CREATED_IPS.append(ip)
    return ip


S = requests.Session()


def forgot(email, ip=None):
    hdr = {"X-Forwarded-For": ip or fake_ip()}
    t = time.monotonic()
    r = S.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email, "origin_url": ORIGIN}, headers=hdr, timeout=30)
    return r, time.monotonic() - t


def make_user(role="artist", password="Orig@Pass77", google=False):
    uid = str(uuid.uuid4())
    email = f"test_{RUN}_{role}_{uid[:6]}@example.com"
    doc = {"id": uid, "email": email, "email_norm": email, "name": f"TEST_{role}", "role": role, "phone": "+919000000077",
           "auth_provider": "google" if google else "email", "verification_status": "verified", "created_at": now().isoformat()}
    if not google:
        doc["password_hash"] = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    if role == "admin":
        doc["admin_role"] = "manager"
    db.users.insert_one(doc)
    CREATED_USERS.append(uid)
    CREATED_EMAILS.append(email)
    return doc


def insert_token(user_id, minutes=30, used=None):
    tok = secrets.token_urlsafe(32)
    db.password_reset_tokens.insert_one({"id": str(uuid.uuid4()), "user_id": user_id, "token_hash": h(tok), "used_at": used,
                                         "created_at": now().isoformat(), "expires_at": (now() + timedelta(minutes=minutes)).isoformat()})
    return tok


def wait_tokens(user_id, n, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        if db.password_reset_tokens.count_documents({"user_id": user_id}) >= n:
            return
        time.sleep(0.3)


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    td = db.users.find_one({"email": "tdtest@example.com"}, {"_id": 0, "id": 1})
    start = now().isoformat()
    yield
    for uid in CREATED_USERS:
        db.users.delete_one({"id": uid})
        db.password_reset_tokens.delete_many({"user_id": uid})
        db.admin_sessions.delete_many({"user_id": uid})
        db.admin_audit_log.delete_many({"by": uid, "action": "admin_password_reset"})
    for e in CREATED_EMAILS + ["tdtest@example.com", f"test_{RUN}_nobody@example.com"]:
        db.password_reset_requests.delete_many({"email_hash": h(e), "at": {"$gte": start}})
    for ip in CREATED_IPS:
        db.password_reset_requests.delete_many({"ip": ip})
    if td:
        db.password_reset_tokens.delete_many({"user_id": td["id"], "created_at": {"$gte": start}})
        db.users.update_one({"id": td["id"]}, {"$set": {"password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode()}})


# --- forgot: identical answer + timing
class TestForgot:
    def test_identical_response_and_timing(self):
        S.get(f"{BASE_URL}/api/")  # warm the connection so TLS setup is not timed
        r1, t1 = forgot("tdtest@example.com")
        r2, t2 = forgot(f"test_{RUN}_nobody@example.com")
        assert r1.status_code == r2.status_code == 200
        assert r1.json() == r2.json() == {"message": SAME}
        print(f"timings existing={t1:.2f}s missing={t2:.2f}s")
        assert t1 >= 1.15 and t2 >= 1.15 and abs(t1 - t2) < 0.8

    def test_token_created_hashed_for_existing(self):
        u = make_user()
        forgot(u["email"])
        wait_tokens(u["id"], 1)
        toks = list(db.password_reset_tokens.find({"user_id": u["id"]}, {"_id": 0}))
        assert len(toks) == 1 and toks[0]["used_at"] is None
        assert len(toks[0]["token_hash"]) == 64 and "token" not in toks[0]

    def test_new_request_supersedes_old(self):
        u = make_user()
        old = insert_token(u["id"])
        forgot(u["email"])
        wait_tokens(u["id"], 2)
        assert db.password_reset_tokens.find_one({"token_hash": h(old)})["used_at"] == "superseded"
        assert requests.get(f"{BASE_URL}/api/auth/reset-password/{old}").json()["valid"] is False
        assert db.password_reset_tokens.count_documents({"user_id": u["id"], "used_at": None}) == 1

    def test_rate_limit_email_3_per_hour(self):
        u = make_user()
        for _ in range(3):
            forgot(u["email"])
        wait_tokens(u["id"], 3)
        assert db.password_reset_tokens.count_documents({"user_id": u["id"]}) == 3
        r, _ = forgot(u["email"])
        assert r.json() == {"message": SAME}
        time.sleep(2)
        assert db.password_reset_tokens.count_documents({"user_id": u["id"]}) == 3

    def test_rate_limit_ip_10_per_hour(self):
        ip = fake_ip()
        for i in range(10):
            forgot(f"test_{RUN}_ipfill{i}@example.com", ip)
            CREATED_EMAILS.append(f"test_{RUN}_ipfill{i}@example.com")
        u = make_user()
        r, _ = forgot(u["email"], ip)
        assert r.json() == {"message": SAME}
        time.sleep(2)
        assert db.password_reset_tokens.count_documents({"user_id": u["id"]}) == 0

    def test_google_only_account(self):
        u = make_user(google=True)
        r, _ = forgot(u["email"])
        assert r.json() == {"message": SAME}
        time.sleep(3)
        assert db.password_reset_tokens.count_documents({"user_id": u["id"]}) == 0
        n = db.notification_log.count_documents({"user_id": u["id"], "event": "password_reset_google"}) + \
            db.notifications.count_documents({"user_id": u["id"], "event": "password_reset_google"})
        assert n >= 1


# --- reset: token check, rules, one use, expiry, sessions
class TestReset:
    def test_invalid_and_expired(self):
        r = requests.get(f"{BASE_URL}/api/auth/reset-password/nonsense").json()
        assert r["valid"] is False and r["reason"]
        u = make_user()
        tok = insert_token(u["id"], minutes=-5)
        r = requests.get(f"{BASE_URL}/api/auth/reset-password/{tok}").json()
        assert r["valid"] is False and "expired" in r["reason"].lower()
        p = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": "Good#Pass9921"})
        assert p.status_code == 400

    def test_weak_passwords_rejected(self):
        u = make_user()
        tok = insert_token(u["id"])
        assert requests.get(f"{BASE_URL}/api/auth/reset-password/{tok}").json()["valid"] is True
        for pw in ("password", "short", "12345678", "aaaaaaaa"):
            r = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": pw})
            assert r.status_code == 400, pw
            assert isinstance(r.json()["detail"], str) and len(r.json()["detail"]) > 5
        assert requests.get(f"{BASE_URL}/api/auth/reset-password/{tok}").json()["valid"] is True

    def test_good_reset_once_and_sessions_cut(self):
        u = make_user(password="Orig@Pass77")
        a = requests.post(f"{BASE_URL}/api/auth/login", json={"email": u["email"], "password": "Orig@Pass77"}).json()["access_token"]
        assert requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {a}"}).status_code == 200
        time.sleep(1.1)
        tok = insert_token(u["id"])
        r = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": "Brand#New7788"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["access_token"] and d["user"]["role"] == "artist" and "password_hash" not in d["user"]
        assert requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {a}"}).status_code == 401
        assert requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {d['access_token']}"}).status_code == 200
        assert requests.get(f"{BASE_URL}/api/auth/reset-password/{tok}").json()["valid"] is False
        assert requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": "Other#New7788"}).status_code == 400
        assert requests.post(f"{BASE_URL}/api/auth/login", json={"email": u["email"], "password": "Orig@Pass77"}).status_code == 401
        assert requests.post(f"{BASE_URL}/api/auth/login", json={"email": u["email"], "password": "Brand#New7788"}).status_code == 200
        time.sleep(2)
        n = db.notification_log.count_documents({"user_id": u["id"], "event": "password_changed"})
        assert n >= 1

    def test_tdtest_sessions_and_restore(self):
        a = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tdtest@example.com", "password": "Test@12345"}).json()["access_token"]
        td = db.users.find_one({"email": "tdtest@example.com"})
        time.sleep(1.1)
        tok = insert_token(td["id"])
        r = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": "Temp#Reset9911"})
        assert r.status_code == 200
        assert requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {a}"}).status_code == 401
        tok2 = insert_token(td["id"])
        r2 = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok2, "password": "Test@12345"})
        assert r2.status_code == 200
        assert requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tdtest@example.com", "password": "Test@12345"}).status_code == 200

    def test_admin_reset_audit(self):
        u = make_user(role="admin", password="Admin#Orig77")
        tok = insert_token(u["id"])
        r = requests.post(f"{BASE_URL}/api/auth/reset-password", json={"token": tok, "password": "Admin#New7799"},
                          headers={"X-Forwarded-For": "10.77.1.1"})
        assert r.status_code == 200, r.text
        log = db.admin_audit_log.find_one({"action": "admin_password_reset", "by": u["id"]})
        assert log and log.get("ip")
        me = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
        assert me.status_code == 200

    def test_login_error_unchanged(self):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tdtest@example.com", "password": "Wrong#123"})
        assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"


# --- regression from iteration 76
class TestRegression76:
    def test_cart_keeps_duplicates(self):
        tok = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tdtest@example.com", "password": "Test@12345"}).json()["access_token"]
        H = {"Authorization": f"Bearer {tok}"}
        before = requests.get(f"{BASE_URL}/api/cart", headers=H).json()
        try:
            r = requests.put(f"{BASE_URL}/api/cart", headers=H, json={"influencers": [], "pages": ["P_TEST", "P_TEST"]})
            assert r.status_code == 200, r.text
            got = requests.get(f"{BASE_URL}/api/cart", headers=H).json()
            assert got.get("pages") == ["P_TEST", "P_TEST"]
            requests.put(f"{BASE_URL}/api/cart", headers=H, json={"influencers": [], "pages": ["P_TEST"] * 25})
            assert len(requests.get(f"{BASE_URL}/api/cart", headers=H).json().get("pages")) == 20
        finally:
            requests.put(f"{BASE_URL}/api/cart", headers=H, json={k: before.get(k) or d for k, d in (("influencers", []), ("pages", []), ("channels", {}), ("draft", {}))})

    def test_xlsx_hindi_titles_and_filenames(self):
        import io
        from openpyxl import Workbook
        adm = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}).json()
        if "access_token" not in adm:
            pytest.skip("admin login needs 2FA")
        AH = {"Authorization": f"Bearer {adm['access_token']}"}
        pid, cid = f"TEST_it77_pkg_{RUN}", f"TEST_it77_cmp_{RUN}"
        td = db.users.find_one({"email": "tdtest@example.com"})
        db.pages_packages.insert_one({"id": pid, "title": "TEST_हिंदी मीम पेज", "category": "Meme", "price": 1, "active": False, "created_at": now().isoformat()})
        db.campaigns.insert_one({"id": cid, "artist_id": td["id"], "page_package_ids": [pid, pid], "name": "TEST_it77", "created_at": now().isoformat()})
        try:
            wb = Workbook(); ws = wb.active
            ws.append(["Page Name", "Page Link", "Followers", "Category"]); ws.append(["टेस्ट पेज", "https://instagram.com/test77", "10K", "Meme"])
            buf = io.BytesIO(); wb.save(buf)
            up = requests.post(f"{BASE_URL}/api/admin/pages-packages/{pid}/sheet", headers=AH,
                               files={"file": ("हिंदी शीट.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
            assert up.status_code == 200, up.text
            sid = up.json()["sheet_id"]
            f = requests.get(f"{BASE_URL}/api/admin/pages-packages/{pid}/sheets/{sid}/file", headers=AH)
            assert f.status_code == 200 and f.content[:2] == b"PK"
            assert "filename*=UTF-8''" in f.headers["content-disposition"]
            tok = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "tdtest@example.com", "password": "Test@12345"}).json()["access_token"]
            x = requests.get(f"{BASE_URL}/api/campaigns/{cid}/bundles/{pid}/sheet.xlsx", headers={"Authorization": f"Bearer {tok}"})
            assert x.status_code == 200 and x.content[:2] == b"PK", x.text[:200]
            print("CD:", x.headers["content-disposition"])
        finally:
            db.pages_packages.delete_one({"id": pid}); db.campaigns.delete_one({"id": cid}); db.pages_bundle_sheets.delete_many({"bundle_id": pid})
