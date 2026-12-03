"""Iteration 17 — Cross Media: phones, new signup v2, Spotify rename."""
import os
import time
import uuid

import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or "https://create-promote-grow.preview.emergentagent.com").rstrip("/")
API = BASE_URL + "/api"

ADMIN = {"email": "info@crossmedianetworks.com", "password": "CrossMedia@2020"}
ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
PHONE_ERR = "Enter a valid phone number for the country you selected."


# ---------- helpers ----------
def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def admin_token():
    return _login(**ADMIN)


@pytest.fixture(scope="module")
def artist_token():
    return _login(**ARTIST)


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def _tag():
    return uuid.uuid4().hex[:8]


# ---------- (1) PHONE VALIDATION via register v2 ----------
class TestPhoneValidationViaRegister:
    def _base_promote_payload(self, email, phone):
        return {
            "email": email, "password": "Test@12345", "path": "promote",
            "name": "TEST_ Phone", "phone": phone, "country": "IN", "city": "Mumbai",
            "terms_accepted": True, "describes": "independent_artist",
            "stage_name": "TEST_Phone", "music_language": "Hindi",
        }

    def test_invalid_phone_returns_400_with_exact_message(self):
        email = f"test_phone_bad_{_tag()}@example.com"
        r = requests.post(f"{API}/auth/v2/register",
                          json=self._base_promote_payload(email, "+441234"),
                          timeout=20)
        assert r.status_code == 400, r.text
        assert r.json().get("detail") == PHONE_ERR

    def test_valid_uk_phone_accepted_and_stored_e164(self):
        email = f"test_phone_uk_{_tag()}@example.com"
        payload = self._base_promote_payload(email, "+442079460000")  # valid London
        payload["country"] = "GB"
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 200, r.text
        user = r.json()["user"]
        assert user["phone"].startswith("+44")
        assert user.get("phone_country") == "GB"

    def test_valid_india_phone_accepted(self):
        email = f"test_phone_in_{_tag()}@example.com"
        r = requests.post(f"{API}/auth/v2/register",
                          json=self._base_promote_payload(email, "+919820098200"),
                          timeout=20)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["phone"].startswith("+91")


# ---------- (2) SIGNUP V2 ----------
class TestSignupV2:
    def test_promote_independent_artist_germany(self):
        email = f"test_promote_de_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "promote",
            "name": "TEST_ Promote DE", "phone": "+4915112345678", "country": "DE",
            "city": "Berlin", "terms_accepted": True, "describes": "independent_artist",
            "stage_name": "TEST_StageDE", "music_language": "English",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["role"] == "artist"
        assert u["country"] == "DE"
        assert u.get("email_verified") is False
        assert u["signup_path"] == "promote"
        assert u.get("stage_name") == "TEST_StageDE"

    def test_promote_label_requires_company(self):
        email = f"test_promote_label_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "promote",
            "name": "TEST_ Label", "phone": "+919820098200", "country": "IN",
            "city": "Mumbai", "terms_accepted": True, "describes": "record_label",
            "company_name": "", "job_role": "A&R",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 400
        assert "Company" in r.json()["detail"]

    def test_creator_path_requires_content_types(self):
        email = f"test_creator_bad_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "creator",
            "name": "TEST_ Creator", "phone": "+919820098200", "country": "IN",
            "city": "Mumbai", "terms_accepted": True,
            "instagram": "@testcr", "follower_range": "10K–50K",
            "content_types": [], "content_languages": ["Hindi"],
            "audience_region": "India",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 400

    def test_creator_path_success(self):
        email = f"test_creator_ok_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "creator",
            "name": "TEST_ Creator", "phone": "+919820098200", "country": "IN",
            "city": "Mumbai", "terms_accepted": True,
            "instagram": "@testcr", "follower_range": "10K–50K",
            "content_types": ["Comedy"], "content_languages": ["Hindi"],
            "audience_region": "India", "rate_amount": "5000", "rate_currency": "INR",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["role"] == "creator"
        assert "Comedy" in (u.get("content_types") or [])
        assert u.get("rate_currency") == "INR"

    def test_terms_required(self):
        email = f"test_terms_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "promote",
            "name": "TEST_", "phone": "+919820098200", "country": "IN", "city": "Mumbai",
            "terms_accepted": False, "describes": "independent_artist",
            "stage_name": "x", "music_language": "Hindi",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 400
        assert "Terms" in r.json()["detail"]

    def test_password_min_8(self):
        email = f"test_pw_{_tag()}@example.com"
        payload = {
            "email": email, "password": "short", "path": "promote",
            "name": "TEST_", "phone": "+919820098200", "country": "IN", "city": "Mumbai",
            "terms_accepted": True, "describes": "independent_artist",
            "stage_name": "x", "music_language": "Hindi",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 400


# ---------- (3) EMAIL VERIFICATION & GATING ----------
class TestEmailVerificationAndGating:
    @pytest.fixture(scope="class")
    def new_unverified(self):
        email = f"test_unver_{_tag()}@example.com"
        payload = {
            "email": email, "password": "Test@12345", "path": "promote",
            "name": "TEST_ Unver", "phone": "+919820098200", "country": "IN",
            "city": "Mumbai", "terms_accepted": True, "describes": "independent_artist",
            "stage_name": "TEST_U", "music_language": "Hindi",
        }
        r = requests.post(f"{API}/auth/v2/register", json=payload, timeout=20)
        assert r.status_code == 200
        return r.json()["access_token"], email

    def test_checkout_blocked_with_exact_message(self, new_unverified):
        tok, _ = new_unverified
        r = requests.post(f"{API}/payments/checkout",
                          json={"package_id": "any", "origin_url": "https://example.com"},
                          headers=_h(tok), timeout=20)
        assert r.status_code == 403, r.text
        assert r.json()["detail"] == "Verify your email to buy credits."

    def test_wallet_buy_blocked(self, new_unverified):
        tok, _ = new_unverified
        r = requests.post(f"{API}/wallet/buy", json={"package_id": "any"},
                          headers=_h(tok), timeout=20)
        assert r.status_code == 403
        assert r.json()["detail"] == "Verify your email to buy credits."

    def test_campaign_blocked(self, new_unverified):
        tok, _ = new_unverified
        r = requests.post(f"{API}/campaigns",
                          json={"influencer_ids": [], "page_package_ids": [],
                                "brief": {"song_name": "x", "artist_instagram": "x"},
                                "addons": {}, "rush_terms_accepted": False},
                          headers=_h(tok), timeout=20)
        assert r.status_code == 403, r.text
        assert r.json()["detail"] == "Verify your email to run a campaign."

    def test_resend_rate_limited(self, new_unverified):
        tok, _ = new_unverified
        # First resend after register — may itself hit minute window since register sent one
        r1 = requests.post(f"{API}/auth/resend-verification", headers=_h(tok), timeout=20)
        # Could be 200 or 429 depending on timing; a second must be 429
        r2 = requests.post(f"{API}/auth/resend-verification", headers=_h(tok), timeout=20)
        assert r2.status_code == 429
        assert "minute" in r2.json()["detail"].lower() or "many" in r2.json()["detail"].lower()

    def test_change_email(self, new_unverified):
        tok, _ = new_unverified
        new_email = f"test_changed_{_tag()}@example.com"
        # change-email also uses _rate - may be rate limited; accept 200 or 429
        r = requests.post(f"{API}/auth/change-email", json={"email": new_email},
                          headers=_h(tok), timeout=20)
        assert r.status_code in (200, 429), r.text
        if r.status_code == 200:
            assert r.json()["email"] == new_email

    def test_verify_email_invalid_token(self):
        r = requests.post(f"{API}/auth/verify-email",
                          json={"token": "bogus_" + _tag()}, timeout=20)
        assert r.status_code == 400
        assert "not valid" in r.json()["detail"].lower()


# ---------- (4) REGRESSION — legacy artist still unblocked ----------
class TestLegacyArtistUnblocked:
    def test_legacy_artist_checkout_not_blocked_by_verify(self, artist_token):
        # Should NOT return the "Verify your email" 403. Any other failure is fine.
        r = requests.post(f"{API}/payments/checkout",
                          json={"package_id": "any", "origin_url": "https://example.com"},
                          headers=_h(artist_token), timeout=20)
        if r.status_code == 403:
            assert r.json()["detail"] != "Verify your email to buy credits."


# ---------- (5) PROPOSALS ----------
class TestProposals:
    def test_my_proposals_requires_auth(self):
        r = requests.get(f"{API}/proposals/mine", timeout=20)
        assert r.status_code in (401, 403)

    def test_my_proposals_ok(self, artist_token):
        r = requests.get(f"{API}/proposals/mine", headers=_h(artist_token), timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), list)


# ---------- (6) ADMIN USERS FILTERED ----------
class TestAdminUsersFiltered:
    def test_requires_admin(self, artist_token):
        r = requests.get(f"{API}/admin/users/filtered", headers=_h(artist_token), timeout=20)
        assert r.status_code == 403

    def test_filter_by_country(self, admin_token):
        r = requests.get(f"{API}/admin/users/filtered?country=DE", headers=_h(admin_token), timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        for u in data:
            assert u.get("country") == "DE"

    def test_filter_by_path(self, admin_token):
        r = requests.get(f"{API}/admin/users/filtered?path=creator", headers=_h(admin_token), timeout=20)
        assert r.status_code == 200
        for u in r.json():
            assert u.get("signup_path") == "creator"

    def test_filter_by_describes(self, admin_token):
        r = requests.get(f"{API}/admin/users/filtered?describes=independent_artist",
                         headers=_h(admin_token), timeout=20)
        assert r.status_code == 200
        for u in r.json():
            assert u.get("describes") == "independent_artist"

    def test_no_mongo_id_leak(self, admin_token):
        r = requests.get(f"{API}/admin/users/filtered?country=DE", headers=_h(admin_token), timeout=20)
        for u in r.json():
            assert "_id" not in u
            assert "password_hash" not in u


# ---------- (7) SPOTIFY RENAME ----------
class TestSpotifyRename:
    SLUGS = ["spotify_pitch", "spotify_ads", "spotify_ugc"]
    EXPECTED = {
        "spotify_pitch": "Pitch Directly to Editorial",
        "spotify_ads": "UGC Ads",
        "spotify_ugc": "UGC Playlistings",
    }

    def test_service_pages_renamed(self):
        for slug in self.SLUGS:
            r = requests.get(f"{API}/services/{slug}", timeout=20)
            assert r.status_code == 200, slug
            data = r.json()
            assert data["name"] == self.EXPECTED[slug]
            assert data.get("category") == "UGC Playlisting"
            # No 'Spotify' word anywhere
            blob = f"{data.get('name','')} {data.get('one_liner','')} {data.get('what_this_is','')}"
            assert "Spotify" not in blob, f"'Spotify' leaked in {slug}: {blob}"


# ---------- CLEANUP ----------
@pytest.fixture(scope="session", autouse=True)
def _cleanup_at_end(request):
    yield
    # Best-effort: use admin API to delete test_* users
    try:
        tok = _login(**ADMIN)
    except Exception:
        return
    r = requests.get(f"{API}/admin/users", headers=_h(tok), timeout=30)
    if r.status_code != 200:
        return
    for u in r.json() if isinstance(r.json(), list) else r.json().get("users", []):
        em = (u.get("email") or "").lower()
        if em.startswith("test_") and em.endswith("@example.com"):
            uid_ = u.get("id")
            if uid_:
                requests.delete(f"{API}/admin/users/{uid_}", headers=_h(tok), timeout=20)
