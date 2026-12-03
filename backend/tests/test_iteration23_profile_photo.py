"""Iteration 23 — Creator profile photo (upload, signup gate, admin remove)."""
import io
import os
import time
import uuid
import hashlib
import pytest
import requests
from PIL import Image

def _read_env(key, path):
    import pathlib
    p = pathlib.Path(path)
    if p.exists():
        for ln in p.read_text().splitlines():
            if ln.startswith(key + "="):
                return ln.split("=", 1)[1].strip()
    return None

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _read_env("REACT_APP_BACKEND_URL", "/app/frontend/.env")).rstrip("/")

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASS = "CrossMedia@2020"
CREATOR_EMAIL = "creator@demo.com"
CREATOR_PASS = "Creator@123"

RUN = uuid.uuid4().hex[:6]
CREATED_EMAILS = []


# ---------- helpers ----------
def _jpg_bytes(size=(1200, 1000), color=(200, 50, 80)):
    im = Image.new("RGB", size, color)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _png_bytes():
    im = Image.new("RGB", (900, 900), (10, 200, 90))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _login(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _ip():
    return f"10.{int(time.time()) % 250}.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"


# ---------- fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASS)


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def creator_token():
    return _login(CREATOR_EMAIL, CREATOR_PASS)


@pytest.fixture(scope="module")
def creator_headers(creator_token):
    return {"Authorization": f"Bearer {creator_token}"}


@pytest.fixture(scope="module", autouse=True)
def _cleanup():
    yield
    # Teardown via admin
    try:
        from motor.motor_asyncio import AsyncIOMotorClient
        import asyncio
        mongo = os.environ.get("MONGO_URL")
        db_name = os.environ.get("DB_NAME")
        if mongo and db_name:
            cli = AsyncIOMotorClient(mongo)
            db = cli[db_name]
            async def _run():
                emails = CREATED_EMAILS
                users = await db.users.find({"email": {"$in": emails}}, {"id": 1}).to_list(None)
                ids = [u["id"] for u in users]
                for coll in ("users", "creator_wallets", "creator_bonuses", "wallet_ledger",
                             "notifications", "email_verifications", "payout_details",
                             "payout_requests", "artist_wallets", "uploads", "talent"):
                    try:
                        if coll == "users":
                            await db[coll].delete_many({"email": {"$in": emails}})
                        elif coll == "uploads":
                            await db[coll].delete_many({"owner_id": {"$in": ids}, "kind": "profile_photo"})
                        else:
                            key = "user_id" if coll in ("notifications", "email_verifications", "talent") else "creator_id"
                            await db[coll].delete_many({key: {"$in": ids}})
                    except Exception:
                        pass
                # Restore creator@demo
                await db.users.update_one({"email": CREATOR_EMAIL},
                                          {"$set": {"profile_photo": None}, "$unset": {"photo_status": "", "photo_removed_reason": "", "photo_removed_by": "", "photo_removed_at": "", "photo_updated_at": ""}})
                # Delete uploads that reference creator@demo (owner_id)
                demo = await db.users.find_one({"email": CREATOR_EMAIL}, {"id": 1})
                if demo:
                    await db.uploads.delete_many({"owner_id": demo["id"], "kind": "profile_photo"})
                    await db.talent.update_many({"user_id": demo["id"]}, {"$set": {"photo_url": ""}})
            asyncio.get_event_loop().run_until_complete(_run())
    except Exception as e:
        print("cleanup error", e)


# ---------- 1. Upload endpoint ----------
class TestUpload:
    def test_jpg_upload_returns_profile_url(self):
        files = {"file": ("x.jpg", _jpg_bytes(), "image/jpeg")}
        r = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files=files, headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        assert url.startswith("/api/files/profile-photos/") and url.endswith(".jpg")
        # Fetch and verify
        g = requests.get(f"{BASE_URL}{url}")
        assert g.status_code == 200
        assert g.headers.get("content-type", "").startswith("image/jpeg")
        im = Image.open(io.BytesIO(g.content))
        assert im.size == (800, 800)
        assert not im.info.get("exif")

    def test_png_upload(self):
        files = {"file": ("x.png", _png_bytes(), "image/png")}
        r = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files=files, headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200, r.text
        assert r.json()["url"].endswith(".jpg")

    def test_bad_extension_txt(self):
        files = {"file": ("x.txt", b"hello", "text/plain")}
        r = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files=files, headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 400
        assert "JPG, PNG or HEIC" in r.text

    def test_too_large(self):
        big = b"\xff" * (11 * 1024 * 1024)
        files = {"file": ("big.jpg", big, "image/jpeg")}
        r = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files=files, headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 400
        assert "10 MB" in r.text

    def test_photo_preview_jpg(self):
        # preview just has to return a data_url
        files = {"file": ("x.jpg", _jpg_bytes((400, 400)), "image/jpeg")}
        r = requests.post(f"{BASE_URL}/api/uploads/photo-preview", files=files, headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200
        assert r.json()["data_url"].startswith("data:image/jpeg;base64,")


# ---------- 2. Signup gate ----------
class TestSignupGate:
    def _creator_payload(self, email, photo_url=""):
        return {
            "email": email, "password": "Secret@123", "name": "Test Creator",
            "country": "IN", "phone": "+919876500000", "terms_accepted": True,
            "path": "creator", "instagram": "@tc_" + RUN, "follower_range": "10K–50K",
            "content_types": ["Comedy"], "audience_region": "India",
            "content_languages": ["Hindi"], "profile_photo": photo_url,
        }

    def test_creator_signup_missing_photo_400(self):
        email = f"TEST_i23_nophoto_{RUN}@example.com"
        CREATED_EMAILS.append(email)
        r = requests.post(f"{BASE_URL}/api/auth/v2/register",
                          json=self._creator_payload(email, ""),
                          headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 400
        assert "Profile photo is required" in r.text

    def test_creator_signup_with_photo_ok(self):
        # upload photo first
        files = {"file": ("ok.jpg", _jpg_bytes(), "image/jpeg")}
        up = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files=files, headers={"X-Forwarded-For": _ip()})
        assert up.status_code == 200
        url = up.json()["url"]

        email = f"TEST_i23_photo_{RUN}@example.com"
        CREATED_EMAILS.append(email)
        r = requests.post(f"{BASE_URL}/api/auth/v2/register",
                          json=self._creator_payload(email, url),
                          headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200, r.text
        user = r.json()["user"]
        # BUG CHECK: profile_photo should be set, not None (regression - overridden by {"profile_photo": None, ...} in doc dict)
        assert user.get("profile_photo") == url, f"profile_photo not persisted; got {user.get('profile_photo')!r}"
        assert user.get("photo_status") == "ok"

    def test_creator_signup_bad_photo_path(self):
        email = f"TEST_i23_badpath_{RUN}@example.com"
        r = requests.post(f"{BASE_URL}/api/auth/v2/register",
                          json=self._creator_payload(email, "/evil/../path.jpg"),
                          headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 400

    def test_artist_signup_no_photo_required(self):
        email = f"TEST_i23_artist_{RUN}@example.com"
        CREATED_EMAILS.append(email)
        payload = {
            "email": email, "password": "Secret@123", "name": "Test Artist",
            "country": "IN", "phone": "+919876511000", "terms_accepted": True,
            "path": "artist", "stage_name": "StageA", "instagram": "@sa",
            "music_language": "Hindi",
        }
        r = requests.post(f"{BASE_URL}/api/auth/v2/register", json=payload,
                          headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200, r.text

    def test_business_signup_no_photo_required(self):
        email = f"TEST_i23_biz_{RUN}@example.com"
        CREATED_EMAILS.append(email)
        payload = {
            "email": email, "password": "Secret@123", "name": "Biz Owner",
            "country": "IN", "phone": "+919876522000", "terms_accepted": True,
            "path": "business", "company_name": "ACME Co", "business_kind": "Record label",
            "releases_per_year": "1–5", "job_role": "A&R", "website": "",
            "instagram": "@acme", "tax_id": "",
        }
        r = requests.post(f"{BASE_URL}/api/auth/v2/register", json=payload,
                          headers={"X-Forwarded-For": _ip()})
        assert r.status_code == 200, r.text


# ---------- 3. Creator profile endpoint ----------
class TestCreatorProfile:
    def test_profile_change_photo(self, creator_headers):
        files = {"file": ("new.jpg", _jpg_bytes(color=(10, 10, 200)), "image/jpeg")}
        r = requests.post(f"{BASE_URL}/api/creator/profile-photo", files=files, headers=creator_headers)
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        # verify via GET /creator/profile
        g = requests.get(f"{BASE_URL}/api/creator/profile", headers=creator_headers)
        assert g.status_code == 200
        body = g.json()
        assert body["profile_photo"] == url
        assert body["photo_status"] == "ok"
        assert body["directory_visible"] is True


# ---------- 4. Admin remove flow ----------
class TestAdminRemove:
    def test_admin_remove_requires_reason(self, admin_headers, creator_headers):
        # Ensure demo creator has a photo first
        files = {"file": ("new.jpg", _jpg_bytes(), "image/jpeg")}
        r = requests.post(f"{BASE_URL}/api/creator/profile-photo", files=files, headers=creator_headers)
        assert r.status_code == 200
        # Get creator id
        me = requests.get(f"{BASE_URL}/api/auth/me", headers=creator_headers)
        cid = me.json()["id"]

        bad = requests.post(f"{BASE_URL}/api/admin/creators/{cid}/remove-photo",
                            json={"reason": ""}, headers=admin_headers)
        assert bad.status_code == 400

        good = requests.post(f"{BASE_URL}/api/admin/creators/{cid}/remove-photo",
                             json={"reason": "Group photo, face not clear"}, headers=admin_headers)
        assert good.status_code == 200, good.text

        # After remove: directory_visible False, photo_status removed
        prof = requests.get(f"{BASE_URL}/api/creator/profile", headers=creator_headers).json()
        assert prof["photo_status"] == "removed"
        assert prof["directory_visible"] is False
        assert prof["profile_photo"] is None
        assert "Group photo" in prof["photo_removed_reason"]

    def test_admin_remove_unknown_404(self, admin_headers):
        r = requests.post(f"{BASE_URL}/api/admin/creators/nope-id/remove-photo",
                          json={"reason": "x"}, headers=admin_headers)
        assert r.status_code == 404

    def test_non_admin_cannot_remove(self, creator_headers):
        r = requests.post(f"{BASE_URL}/api/admin/creators/anything/remove-photo",
                          json={"reason": "x"}, headers=creator_headers)
        assert r.status_code in (401, 403)
