"""Iteration 26 — Privacy Policy consent on enquiry forms + legal company details.

Tests:
- POST /api/public/home-enquiries (promotion, ai_video) with/without privacy_accepted
- POST /api/public/request-call with/without privacy_accepted
- POST /api/public/enquiries (Contact Page vs QuickEnquiryModal) privacy enforcement
- GET /api/legal/{slug} contact clause: phones, email, address, placeholders
- GET /api/legal/{slug}?raw=1 contains {{contact_block}}
- Admin PUT /api/admin/site-settings legal.* updates reflect in public legal pages; restored
"""
import os
import time
import re
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    # fallback: parse frontend/.env
    env_path = "/app/frontend/.env"
    if os.path.exists(env_path):
        for line in open(env_path):
            if line.startswith("REACT_APP_BACKEND_URL"):
                BASE_URL = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
BASE_URL = (BASE_URL or "").rstrip("/")

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASSWORD = "CrossMedia@2020"

ORIG_LEGAL = {
    "phones": "+91 99887 44577, +91 76268 00475",
    "email": "info@crossmedianetworks.com",
    "address": "Mohali, Punjab, India",
    "entity_name": "",
    "entity_address": "",
    "grievance_name": "",
    "grievance_email": "",
}


# ---------- fixtures ----------
@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def admin_token(session):
    r = session.post(f"{BASE_URL}/api/auth/login",
                     json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def privacy_version(session):
    r = session.get(f"{BASE_URL}/api/legal/privacy")
    assert r.status_code == 200
    return r.json().get("version", 1)


def _started_at_old():
    """Return a started_at well in the past so 3s guard passes."""
    return int(time.time() * 1000) - 10000


# ---------- Home enquiries (promotion / ai_video) ----------
class TestHomeEnquiriesPrivacy:
    def test_promotion_missing_privacy_400(self, session):
        payload = {
            "kind": "promotion",
            "answers": {"Song title": "TEST_PROM_Song"},
            "contact": {"name": "TEST_User_Prom1", "phone": "+919988123401", "email": "tp1@example.com"},
            "started_at": _started_at_old(),
            # privacy_accepted omitted
        }
        r = session.post(f"{BASE_URL}/api/public/home-enquiries", json=payload)
        assert r.status_code == 400, r.text
        assert "privacy" in r.text.lower()

    def test_promotion_with_privacy_200(self, session, privacy_version):
        payload = {
            "kind": "promotion",
            "answers": {"Song title": "TEST_PROM_Song2"},
            "contact": {"name": "TEST_User_Prom2", "phone": "+919988123402", "email": "tp2@example.com"},
            "started_at": _started_at_old(),
            "privacy_accepted": True,
        }
        r = session.post(f"{BASE_URL}/api/public/home-enquiries", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("ok") is True
        assert "id" in data

    def test_ai_video_missing_privacy_400(self, session):
        payload = {
            "kind": "ai_video",
            "answers": {"Song title": "TEST_AIV_Song"},
            "contact": {"name": "TEST_User_AIV1", "phone": "+919988123411", "email": "ta1@example.com"},
            "started_at": _started_at_old(),
        }
        r = session.post(f"{BASE_URL}/api/public/home-enquiries", json=payload)
        assert r.status_code == 400, r.text
        assert "privacy" in r.text.lower()

    def test_ai_video_with_privacy_200(self, session, admin_headers, privacy_version):
        payload = {
            "kind": "ai_video",
            "answers": {"Song title": "TEST_AIV_Song2"},
            "contact": {"name": "TEST_User_AIV2", "phone": "+919988123412", "email": "ta2@example.com"},
            "started_at": _started_at_old(),
            "privacy_accepted": True,
        }
        r = session.post(f"{BASE_URL}/api/public/home-enquiries", json=payload)
        assert r.status_code == 200, r.text
        enq_id = r.json()["id"]

        # Verify privacy_consent persisted via admin API
        r2 = requests.get(f"{BASE_URL}/api/admin/home-enquiries?kind=ai_video&limit=50",
                          headers=admin_headers)
        assert r2.status_code == 200
        docs = r2.json() if isinstance(r2.json(), list) else r2.json().get("items", [])
        match = next((d for d in docs if d.get("id") == enq_id), None)
        assert match is not None, "enquiry not found in admin list"
        pc = match.get("privacy_consent")
        assert pc, "privacy_consent not stored"
        assert pc.get("document") == "privacy"
        assert pc.get("version") == privacy_version
        assert pc.get("accepted_at")


# ---------- Request-call (Services page) ----------
class TestRequestCallPrivacy:
    def test_request_call_missing_privacy_400(self, session):
        payload = {
            "slug": "show-bookings",
            "service_name": "Show Bookings",
            "name": "TEST_RC_User1",
            "phone": "+919988123421",
            "email": "rc1@example.com",
            "message": "test",
        }
        r = session.post(f"{BASE_URL}/api/public/request-call", json=payload)
        assert r.status_code == 400, r.text
        assert "privacy" in r.text.lower()

    def test_request_call_with_privacy_200(self, session, admin_headers, privacy_version):
        payload = {
            "slug": "show-bookings",
            "service_name": "Show Bookings",
            "name": "TEST_RC_User2",
            "phone": "+919988123422",
            "email": "rc2@example.com",
            "message": "test",
            "privacy_accepted": True,
        }
        r = session.post(f"{BASE_URL}/api/public/request-call", json=payload)
        assert r.status_code == 200, r.text


# ---------- /api/public/enquiries (Contact vs QuickEnquiry) ----------
class TestEnquiriesSingleShot:
    def test_contact_page_missing_privacy_400(self, session):
        payload = {
            "name": "TEST_Contact1",
            "phone": "+919988123431",
            "email": "cc1@example.com",
            "message": "test",
            "entry_point": "Contact Page",
        }
        r = session.post(f"{BASE_URL}/api/public/enquiries", json=payload)
        assert r.status_code == 400
        assert "privacy" in r.text.lower()

    def test_contact_page_with_privacy_200(self, session):
        payload = {
            "name": "TEST_Contact2",
            "phone": "+919988123432",
            "email": "cc2@example.com",
            "message": "test",
            "entry_point": "Contact Page",
            "privacy_accepted": True,
        }
        r = session.post(f"{BASE_URL}/api/public/enquiries", json=payload)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True

    def test_quick_enquiry_modal_no_privacy_needed(self, session):
        payload = {
            "name": "TEST_Quick1",
            "phone": "+919988123433",
            "email": "cq1@example.com",
            "message": "test",
            "entry_point": "QuickEnquiryModal",
            # no privacy_accepted — should still work
        }
        r = session.post(f"{BASE_URL}/api/public/enquiries", json=payload)
        assert r.status_code == 200, r.text


# ---------- Legal doc contact clause ----------
class TestLegalContactBlock:
    @pytest.mark.parametrize("slug", ["terms", "privacy", "creator-terms", "nda"])
    def test_contact_clause_defaults(self, session, slug):
        r = session.get(f"{BASE_URL}/api/legal/{slug}")
        assert r.status_code == 200
        body = r.json().get("body", "")
        assert "+91 99887 44577" in body
        assert "+91 76268 00475" in body
        assert "info@crossmedianetworks.com" in body
        assert "Mohali, Punjab, India" in body
        assert "[TO BE CONFIRMED: registered legal entity name]" in body
        assert "[TO BE CONFIRMED: registered address]" in body
        # Must NOT substitute 'Cross Media Networks' into entity-name placeholder slot
        # (check that the registered legal entity line uses the placeholder)
        m = re.search(r"Registered legal entity:\s*(.+)", body)
        assert m is not None, "Contact block missing"
        assert "[TO BE CONFIRMED" in m.group(1)

    def test_privacy_grievance_placeholders(self, session):
        r = session.get(f"{BASE_URL}/api/legal/privacy")
        body = r.json()["body"]
        assert "[TO BE CONFIRMED: Grievance Officer name]" in body
        assert "[TO BE CONFIRMED: Grievance Officer email]" in body

    def test_raw_body_contains_token(self, session):
        r = session.get(f"{BASE_URL}/api/legal/terms?raw=1")
        assert r.status_code == 200
        assert "{{contact_block}}" in r.json()["body"]


# ---------- Admin company details ----------
class TestAdminCompanyDetails:
    def test_update_and_restore_company_details(self, session, admin_headers):
        # Fetch current
        r0 = requests.get(f"{BASE_URL}/api/admin/site-settings", headers=admin_headers)
        assert r0.status_code == 200
        current_legal = r0.json().get("legal") or {}

        # Save a test entity_name
        test_legal = {**ORIG_LEGAL, "entity_name": "TEST_Entity_Name_XYZ"}
        r1 = requests.put(f"{BASE_URL}/api/admin/site-settings",
                          headers=admin_headers, json={"legal": test_legal})
        assert r1.status_code == 200, r1.text
        saved = r1.json().get("legal", {})
        assert saved.get("entity_name") == "TEST_Entity_Name_XYZ"

        # Verify public legal reflects
        r2 = session.get(f"{BASE_URL}/api/legal/terms")
        assert r2.status_code == 200
        body = r2.json()["body"]
        assert "TEST_Entity_Name_XYZ" in body
        # entity_address was empty so placeholder should still show
        assert "[TO BE CONFIRMED: registered address]" in body

        # Restore to defaults
        r3 = requests.put(f"{BASE_URL}/api/admin/site-settings",
                          headers=admin_headers, json={"legal": ORIG_LEGAL})
        assert r3.status_code == 200
        restored = r3.json().get("legal", {})
        assert restored.get("entity_name") == ""
        assert restored.get("phones") == ORIG_LEGAL["phones"]
        assert restored.get("email") == ORIG_LEGAL["email"]
        assert restored.get("address") == ORIG_LEGAL["address"]

        # Verify public legal is restored
        r4 = session.get(f"{BASE_URL}/api/legal/terms")
        body4 = r4.json()["body"]
        assert "TEST_Entity_Name_XYZ" not in body4
        assert "[TO BE CONFIRMED: registered legal entity name]" in body4


# ---------- Cleanup: delete TEST_ enquiries ----------
def test_cleanup_test_enquiries(admin_headers):
    """Remove test enquiries we created."""
    # home-enquiries
    for kind in ("promotion", "ai_video"):
        r = requests.get(f"{BASE_URL}/api/admin/home-enquiries?kind={kind}&limit=200",
                         headers=admin_headers)
        if r.status_code != 200:
            continue
        docs = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
        for d in docs:
            name = (d.get("contact") or {}).get("name", "")
            if name.startswith("TEST_"):
                requests.delete(f"{BASE_URL}/api/admin/home-enquiries/{d.get('id')}",
                                headers=admin_headers)
    # enquiries (contact/request-call)
    r = requests.get(f"{BASE_URL}/api/admin/enquiries?limit=500", headers=admin_headers)
    if r.status_code == 200:
        docs = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
        for d in docs:
            if (d.get("name") or "").startswith("TEST_"):
                requests.delete(f"{BASE_URL}/api/admin/enquiries/{d.get('id')}",
                                headers=admin_headers)
