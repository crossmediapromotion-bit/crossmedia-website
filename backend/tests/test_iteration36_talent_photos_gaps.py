# Iteration 36: talent photos own-storage only (admin create/update + artist self-serve), talent-enquiries route regression, data-gap counts
import io
import os
import uuid
import bcrypt
import pytest
import requests
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
TAG = uuid.uuid4().hex[:6]
ART_EMAIL = f"test_artist_{TAG}@example.com"
PW = "Test@12345"
OWN = "/api/files/profile-photos/x.jpg"


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


DB = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]


def _login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:100]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


def _jpeg():
    out = io.BytesIO()
    Image.new("RGB", (600, 600), (200, 30, 90)).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture(scope="module")
def admin():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def state():
    st = {"talent": [], "users": [], "urls": []}
    yield st
    for t in st["talent"]:
        DB.talent.delete_one({"id": t})
    for u in st["users"]:
        DB.talent.delete_many({"user_id": u})
        DB.users.delete_one({"id": u})
    for u in st["urls"]:
        DB.uploads.update_many({"storage_path": u.replace("/api/files/", "")}, {"$set": {"is_deleted": True}})


# Regression: stray decorator previously shadowed GET /admin/talent-enquiries
class TestTalentEnquiriesRoute:
    def test_admin_talent_enquiries_ok(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/talent-enquiries")
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), (list, dict))

    def test_admin_talent_enquiries_requires_auth(self):
        assert requests.get(f"{BASE_URL}/api/admin/talent-enquiries").status_code in (401, 403)


# Admin talent create/update drops external photos
class TestAdminTalentPhotos:
    def test_create_drops_external(self, admin, state):
        r = admin.post(f"{BASE_URL}/api/admin/talent", json={
            "name": f"TEST_Talent {TAG}", "category": "model", "city": "Mumbai", "instagram": f"@test_{TAG}",
            "status": "draft", "active": False,
            "photo_url": "https://example.com/a.jpg", "photos": ["https://x.com/b.jpg", OWN]})
        assert r.status_code == 200, r.text
        tid = r.json()["id"]
        state["talent"].append(tid)
        d = DB.talent.find_one({"id": tid})
        assert d["photo_url"] == "" and d["photos"] == [OWN]

    def test_update_drops_external(self, admin, state):
        tid = state["talent"][0]
        r = admin.put(f"{BASE_URL}/api/admin/talent/{tid}", json={
            "photo_url": "https://example.com/a.jpg", "photos": ["https://x.com/b.jpg", OWN, "http://dicebear.com/c.svg"]})
        assert r.status_code == 200, r.text
        d = DB.talent.find_one({"id": tid})
        assert d["photo_url"] == "" and d["photos"] == [OWN]

    def test_update_keeps_own(self, admin, state):
        tid = state["talent"][0]
        r = admin.put(f"{BASE_URL}/api/admin/talent/{tid}", json={"photo_url": OWN})
        assert r.status_code == 200
        assert DB.talent.find_one({"id": tid})["photo_url"] == OWN

    def test_admin_upload_endpoint_returns_own_url(self, admin, state):
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("a.jpg", _jpeg(), "image/jpeg")})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        state["urls"].append(url)
        assert url.startswith("/api/files/profile-photos/")


# Artist self-serve talent profile drops external photos
class TestArtistTalentPhotos:
    def test_artist_update_drops_external(self, state):
        uid_ = f"test-art-{TAG}"
        DB.users.insert_one({"id": uid_, "email": ART_EMAIL, "name": f"TEST_Artist {TAG}", "role": "artist",
                             "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "auth_provider": "email",
                             "email_verified": True, "created_at": "2026-01-01T00:00:00+00:00"})
        state["users"].append(uid_)
        tid = f"test-tal-{TAG}"
        DB.talent.insert_one({"id": tid, "user_id": uid_, "name": f"TEST_Artist {TAG}", "category": "model", "status": "draft",
                              "active": False, "photo_url": "", "photos": [], "created_at": "2026-01-01T00:00:00+00:00"})
        s = _login({"email": ART_EMAIL, "password": PW})
        r = s.put(f"{BASE_URL}/api/artist/talent-profile/{tid}", json={
            "photo_url": "https://example.com/a.jpg", "photos": ["https://x.com/b.jpg", OWN]})
        assert r.status_code == 200, r.text
        d = DB.talent.find_one({"id": tid})
        assert d["photo_url"] == "" and d["photos"] == [OWN]
        lst = s.get(f"{BASE_URL}/api/artist/talent-profiles").json()
        assert lst[0]["photos"] == [OWN]

    def test_artist_upload_profile_photo(self, state):
        r = requests.post(f"{BASE_URL}/api/uploads/profile-photo", files={"file": ("a.jpg", _jpeg(), "image/jpeg")})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        state["urls"].append(url)
        s = _login({"email": ART_EMAIL, "password": PW})
        tid = f"test-tal-{TAG}"
        assert s.put(f"{BASE_URL}/api/artist/talent-profile/{tid}", json={"photo_url": url, "photos": [url]}).status_code == 200
        d = DB.talent.find_one({"id": tid})
        assert d["photo_url"] == url and d["photos"] == [url]


# Data-gap counts on admin creator list (mirror DataGapChips.jsx logic)
class TestGapData:
    def test_gap_counts(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/influencers")
        assert r.status_code == 200
        body = r.json()
        rows = body if isinstance(body, list) else (body.get("items") or body.get("influencers") or [])
        own = lambda u: isinstance(u, str) and u.startswith("/api/files/")
        c = {
            "total": len(rows),
            "photo": sum(1 for i in rows if not own(i.get("photo_url") or i.get("profile_image"))),
            "rate": sum(1 for i in rows if not ((i.get("cost_inr") or 0) > 0)),
            "followers": sum(1 for i in rows if i.get("followers") is None or i.get("followers_unconfirmed")),
            "gender": sum(1 for i in rows if not i.get("gender")),
            "location": sum(1 for i in rows if not i.get("location")),
            "category": sum(1 for i in rows if not i.get("primary_category")),
            "unconfirmed": sum(1 for i in rows if i.get("rate_unconfirmed") or i.get("followers_unconfirmed") or i.get("profile_unconfirmed")),
        }
        print("GAP_COUNTS", c)
        assert c["total"] >= 59

    def test_admin_me_role(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/me/role")
        assert r.status_code == 200 and r.json()["admin_role"] == "owner"

    def test_credit_plans(self):
        r = requests.get(f"{BASE_URL}/api/credit-plans")
        assert r.status_code == 200
        assert r.json()["ai_video"]["credits"] == 1296
