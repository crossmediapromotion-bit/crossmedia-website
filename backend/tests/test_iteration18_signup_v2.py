"""Iteration 18 — signup v2 paths (artist/business/creator) + serviceable countries toggles."""
import os
import re
import uuid
import pytest
import requests

def _frontend_url():
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("REACT_APP_BACKEND_URL not found")

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _frontend_url()).rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASSWORD = "CrossMedia@2020"
DEFAULT_7 = ["IN", "AE", "GB", "US", "CA", "AU", "NZ"]


def _email(tag):
    return f"test_{tag}_{uuid.uuid4().hex[:8]}@example.com"


@pytest.fixture(scope="module")
def s():
    return requests.Session()


@pytest.fixture(scope="module")
def admin_token(s):
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


# ---------- Serviceable countries ----------
class TestCountries:
    def test_default_7_countries(self, s):
        r = s.get(f"{API}/settings/countries")
        assert r.status_code == 200
        enabled = r.json()["enabled"]
        for iso in DEFAULT_7:
            assert iso in enabled, f"missing {iso} in {enabled}"

    def test_admin_add_and_remove_country(self, s, admin_headers):
        new_list = DEFAULT_7 + ["DE"]
        r = s.put(f"{API}/admin/settings/countries", json={"enabled": new_list}, headers=admin_headers)
        assert r.status_code == 200
        assert "DE" in r.json()["enabled"]
        g = s.get(f"{API}/settings/countries").json()["enabled"]
        assert "DE" in g

        # restore
        r2 = s.put(f"{API}/admin/settings/countries", json={"enabled": DEFAULT_7}, headers=admin_headers)
        assert r2.status_code == 200
        assert set(r2.json()["enabled"]) == set(DEFAULT_7)

    def test_countries_rejects_empty(self, s, admin_headers):
        r = s.put(f"{API}/admin/settings/countries", json={"enabled": []}, headers=admin_headers)
        assert r.status_code == 400


# ---------- Register V2 — path-aware validation ----------
BASE_PROFILE = {
    "phone": "+919876500001",
    "whatsapp": "",
    "country": "IN",
    "city": "Mumbai",
    "terms_accepted": True,
    "password": "Password123!",
}


def _artist(**over):
    d = {
        **BASE_PROFILE,
        "path": "artist",
        "name": "TEST Artist",
        "email": _email("art"),
        "stage_name": "TEST Stage",
        "instagram": "@test_stage",
        "music_language": "Hindi",
    }
    d.update(over)
    return d


def _business(**over):
    d = {
        **BASE_PROFILE,
        "path": "business",
        "name": "TEST Biz",
        "email": _email("biz"),
        "company_name": "TEST Co",
    }
    d.update(over)
    return d


def _creator(**over):
    d = {
        **BASE_PROFILE,
        "path": "creator",
        "name": "TEST Creator",
        "email": _email("cre"),
        "instagram": "@test_creator",
        "follower_range": "10K–50K",
        "content_types": ["Comedy"],
        "audience_region": "India",
    }
    d.update(over)
    return d


class TestRegisterPaths:
    def test_artist_happy(self, s):
        r = s.post(f"{API}/auth/v2/register", json=_artist())
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["role"] == "artist"
        assert u["signup_path"] == "artist"
        assert u["stage_name"] == "TEST Stage"
        assert u["phone"].startswith("+91")
        assert u.get("email_verified") is False

    def test_artist_missing_instagram_400(self, s):
        r = s.post(f"{API}/auth/v2/register", json=_artist(instagram=""))
        assert r.status_code == 400
        assert "instagram" in r.json()["detail"].lower() or "stage" in r.json()["detail"].lower()

    def test_business_only_company_name(self, s):
        r = s.post(f"{API}/auth/v2/register", json=_business())
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["role"] == "artist"  # business path => artist role
        assert u["signup_path"] == "business"
        assert u["company_name"] == "TEST Co"
        # hidden-field proof: artist/creator fields NOT required and NOT stored
        assert not u.get("stage_name")
        assert not u.get("follower_range")

    def test_business_missing_company_400(self, s):
        r = s.post(f"{API}/auth/v2/register", json=_business(company_name=""))
        assert r.status_code == 400

    def test_creator_without_content_language_succeeds(self, s):
        # content_languages is optional — don't send it
        r = s.post(f"{API}/auth/v2/register", json=_creator())
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["role"] == "creator"
        assert u["signup_path"] == "creator"
        assert u.get("content_languages") == []

    def test_creator_missing_content_types_400(self, s):
        r = s.post(f"{API}/auth/v2/register", json=_creator(content_types=[]))
        assert r.status_code == 400

    def test_rejects_disabled_country(self, s):
        # DE is NOT in default 7
        r = s.post(f"{API}/auth/v2/register", json=_artist(country="DE", phone="+4915112345678"))
        assert r.status_code == 400
        assert "country" in r.json()["detail"].lower()

    def test_rejects_disabled_phone_region(self, s):
        # phone in DE (disabled) but country IN
        r = s.post(f"{API}/auth/v2/register", json=_artist(country="IN", phone="+4915112345678"))
        assert r.status_code == 400
        assert "phone" in r.json()["detail"].lower()

    def test_whatsapp_same_as_phone(self, s):
        phone = "+919876500055"
        r = s.post(f"{API}/auth/v2/register", json=_artist(phone=phone, whatsapp=phone))
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["phone"] == phone
        assert u["whatsapp"] == phone

    def test_uk_business_tax_label_backend_shape(self, s):
        # Backend side — just confirm UK business accepted with tax_id stored
        r = s.post(f"{API}/auth/v2/register", json=_business(
            email=_email("ukbiz"), country="GB", phone="+447400123456", tax_id="GB123456"))
        assert r.status_code == 200, r.text
        assert r.json()["user"]["tax_id"] == "GB123456"
        assert r.json()["user"]["country"] == "GB"


# ---------- Admin filters: path artist/business/creator ----------
class TestAdminFilters:
    def test_admin_filter_path_artist(self, s, admin_headers):
        r = s.get(f"{API}/admin/users/filtered?path=artist", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        # all should have signup_path=artist
        for u in data:
            assert u.get("signup_path") == "artist"
            assert "_id" not in u
            assert "password_hash" not in u

    def test_admin_filter_path_business(self, s, admin_headers):
        r = s.get(f"{API}/admin/users/filtered?path=business", headers=admin_headers)
        assert r.status_code == 200
        for u in r.json():
            assert u.get("signup_path") == "business"

    def test_admin_filter_path_creator(self, s, admin_headers):
        r = s.get(f"{API}/admin/users/filtered?path=creator", headers=admin_headers)
        assert r.status_code == 200
        for u in r.json():
            assert u.get("signup_path") == "creator"


# ---------- Cleanup ----------
def test_zz_cleanup_test_users():
    """Delete test_*@example.com users created in this run."""
    import pymongo
    import re as _re
    mongo = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("DB_NAME", "crossmedia_db")
    c = pymongo.MongoClient(mongo)[db_name]
    rx = _re.compile(r"^test_.*@example\.com$", _re.I)
    users = list(c.users.find({"email": rx}, {"id": 1, "_id": 0}))
    ids = [u["id"] for u in users]
    if ids:
        c.users.delete_many({"id": {"$in": ids}})
        c.artist_wallets.delete_many({"user_id": {"$in": ids}})
        c.creator_wallets.delete_many({"user_id": {"$in": ids}})
        c.email_verifications.delete_many({"user_id": {"$in": ids}})
    # Also assert serviceable countries ended up at default 7
    d = c.settings.find_one({"id": "serviceable_countries"}) or {}
    enabled = set(d.get("enabled") or DEFAULT_7)
    assert enabled >= set(DEFAULT_7), f"serviceable countries missing defaults: {enabled}"
    print(f"Cleaned up {len(ids)} test users")
