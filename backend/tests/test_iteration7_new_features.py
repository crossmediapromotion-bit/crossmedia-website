"""
Iteration 7: Public Lead Capture, WhatsApp FAB, Music Marketing Calculator, Legal Templates.
Backend-only tests. Uses REACT_APP_BACKEND_URL for public API access.
"""
import os
import re
import io
import time
import zipfile
import pytest
import requests

def _load_base_url():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if v:
        return v.rstrip("/")
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip().rstrip("/")
    except Exception:
        pass
    raise RuntimeError("REACT_APP_BACKEND_URL not configured")

BASE_URL = _load_base_url()
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASS = "CrossMedia@2020"
ARTIST_EMAIL = "artist@demo.com"
ARTIST_PASS = "Artist@123"


# --------- Fixtures ---------
@pytest.fixture(scope="session")
def sess():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def admin_headers():
    tok = _login(ADMIN_EMAIL, ADMIN_PASS)
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def artist_headers():
    tok = _login(ARTIST_EMAIL, ARTIST_PASS)
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


# --------- Site Settings (Public) ---------
class TestSiteSettings:
    def test_public_site_settings(self):
        r = requests.get(f"{API}/public/site-settings", timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert "whatsapp" in d and "number" in d["whatsapp"]
        assert "prefills" in d
        assert "hours" in d and "in_hours" in d["hours"]
        assert isinstance(d["hours"]["in_hours"], bool)


# --------- Enquiries (Public) ---------
UNIQUE_PHONE = f"9{int(time.time())%10**9:09d}"


class TestEnquiries:
    step1_id = None

    def test_step1_creates_partial(self):
        payload = {
            "name": "TEST_Lead One",
            "phone_code": "+91",
            "phone": UNIQUE_PHONE,
            "i_am_a": "Artist",
            "services_wanted": ["Influencer Marketing"],
            "entry_point": "Have a Song CTA",
            "page_url": "/",
            "referrer": "",
            "utm": {"source": "test"},
        }
        r = requests.post(f"{API}/public/enquiries/step1", json=payload, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("ok") is True
        assert d.get("id")
        assert "linked_prior_id" in d
        TestEnquiries.step1_id = d["id"]

    def test_step1_honeypot_rejected(self):
        r = requests.post(f"{API}/public/enquiries/step1", json={
            "name": "Bot", "phone": "9999999991", "i_am_a": "Artist",
            "entry_point": "Have a Song CTA", "website": "http://spam",
        }, timeout=30)
        assert r.status_code == 400

    def test_step1_missing_fields_rejected(self):
        # missing phone
        r = requests.post(f"{API}/public/enquiries/step1", json={
            "name": "NoPhone", "i_am_a": "Artist", "entry_point": "Have a Song CTA",
        }, timeout=30)
        assert r.status_code in (400, 422)

    def test_step2_upgrades_to_new(self, admin_headers):
        assert TestEnquiries.step1_id, "step1 must run first"
        r = requests.post(f"{API}/public/enquiries/step2", json={
            "enquiry_id": TestEnquiries.step1_id,
            "budget_range": "25K-50K",
            "email": "test_lead@example.com",
            "song_name": "Test Song",
            "release_stage": "unreleased",
            "message": "hello",
        }, timeout=30)
        assert r.status_code == 200, r.text
        # Verify status is New via admin
        r2 = requests.get(f"{API}/admin/enquiries?status=New", headers=admin_headers, timeout=30)
        assert r2.status_code == 200
        items = r2.json().get("items") or []
        assert any(it.get("id") == TestEnquiries.step1_id and it.get("status") == "New" for it in items)

    def test_duplicate_phone_within_30_days_links(self):
        # second submission with same phone
        payload = {
            "name": "TEST_Lead One Again",
            "phone_code": "+91",
            "phone": UNIQUE_PHONE,
            "i_am_a": "Artist",
            "services_wanted": [],
            "entry_point": "Need Promotion CTA",
        }
        r = requests.post(f"{API}/public/enquiries/step1", json=payload, timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert d.get("linked_prior_id"), f"Expected non-null linked_prior_id, got {d}"

    def test_single_shot_contact_page(self, admin_headers):
        phone = f"8{int(time.time())%10**9:09d}"
        r = requests.post(f"{API}/public/enquiries", json={
            "name": "TEST_Contact User",
            "phone_code": "+91",
            "phone": phone,
            "email": "contact@example.com",
            "entry_point": "Contact Page",
            "message": "reach me",
        }, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        eid = d.get("id")
        assert eid
        # verify created as New via admin
        r2 = requests.get(f"{API}/admin/enquiries?entry=Contact Page", headers=admin_headers, timeout=30)
        assert r2.status_code == 200
        items = r2.json().get("items") or []
        assert any(it.get("id") == eid and it.get("status") == "New" for it in items)


# --------- WhatsApp Clicks ---------
class TestWhatsApp:
    def test_click_returns_number_and_increments(self, admin_headers):
        # baseline stats
        r0 = requests.get(f"{API}/admin/whatsapp-stats", headers=admin_headers, timeout=30)
        assert r0.status_code == 200
        before = r0.json().get("today", 0)

        r = requests.post(f"{API}/public/whatsapp-clicks", json={
            "page": "Home", "page_key": "home", "referrer": "",
        }, timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert d.get("ok") is True
        assert d.get("number")

        r1 = requests.get(f"{API}/admin/whatsapp-stats", headers=admin_headers, timeout=30)
        after = r1.json().get("today", 0)
        assert after >= before + 1

    def test_roundrobin_alternates(self, admin_headers):
        # Get current settings
        r = requests.get(f"{API}/admin/site-settings", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        s = r.json()
        original = s.get("whatsapp") or {}
        # Set roundrobin with two distinct numbers
        new_wa = {
            "mode": "roundrobin",
            "primary": original.get("primary") or "+91 90000 00001",
            "secondary": original.get("secondary") or "+91 90000 00002",
            "rr_index": 0,
        }
        rp = requests.put(f"{API}/admin/site-settings", headers=admin_headers,
                          json={"whatsapp": new_wa}, timeout=30)
        assert rp.status_code == 200, rp.text

        try:
            nums = []
            for _ in range(4):
                r2 = requests.post(f"{API}/public/whatsapp-clicks", json={"page": "Test"}, timeout=30)
                assert r2.status_code == 200
                nums.append(r2.json().get("number"))
            # Should alternate — at least two distinct values seen
            distinct = set(nums)
            assert len(distinct) >= 2, f"Expected round-robin alternation, got {nums}"
        finally:
            # Restore mode to primary
            requests.put(f"{API}/admin/site-settings", headers=admin_headers,
                         json={"whatsapp": {**new_wa, "mode": original.get("mode") or "primary"}},
                         timeout=30)


# --------- Calculator ---------
class TestCalculator:
    def test_public_config(self):
        r = requests.get(f"{API}/public/calculator/config", timeout=30)
        assert r.status_code == 200
        d = r.json()
        for k in ("goals", "stages", "languages", "disclaimer", "min_viable_budget"):
            assert k in d, f"Missing {k}"
        assert "Song Launch" in d["goals"]
        assert "unreleased" in d["stages"]

    def test_calc_normal_budget(self):
        r = requests.post(f"{API}/public/calculator/calc", json={
            "budget": 50000, "goal": "Song Launch", "release_stage": "unreleased", "language": "Hindi",
        }, timeout=30)
        assert r.status_code == 200, r.text
        plan = r.json().get("plan")
        assert plan
        lines = plan.get("lines") or []
        assert len(lines) >= 4, f"Expected >=4 lines, got {len(lines)}"
        # deliverable ranges contain en-dash
        deliverables = [l.get("deliverable", "") for l in lines if not l.get("free")]
        assert any("–" in d or "-" in d for d in deliverables), f"No range dash found: {deliverables}"
        assert plan.get("reach_label")
        assert plan.get("below_min") is False

    def test_calc_below_min_budget(self):
        r = requests.post(f"{API}/public/calculator/calc", json={
            "budget": 5000, "goal": "Song Launch", "release_stage": "unreleased", "language": "Hindi",
        }, timeout=30)
        assert r.status_code == 200
        plan = r.json().get("plan")
        assert plan.get("below_min") is True
        assert plan.get("min_viable_message")

    def test_calc_pdf_creates_enquiry(self, admin_headers):
        phone = f"7{int(time.time())%10**9:09d}"
        r = requests.post(f"{API}/public/calculator/pdf", json={
            "name": "TEST_Calc User", "phone_code": "+91", "phone": phone,
            "budget": 75000, "goal": "Song Launch", "release_stage": "unreleased", "language": "Hindi",
        }, timeout=60)
        assert r.status_code == 200, r.text
        assert "application/pdf" in r.headers.get("content-type", "")
        assert r.content[:4] == b"%PDF"
        # verify enquiry created with entry_point Calculator PDF
        r2 = requests.get(f"{API}/admin/enquiries?entry=Calculator PDF", headers=admin_headers, timeout=30)
        assert r2.status_code == 200
        items = r2.json().get("items") or []
        assert any(re.sub(r"\D", "", it.get("phone_digits", "")) == re.sub(r"\D", "", "91" + phone) for it in items), \
            f"Calculator PDF enquiry not found for phone {phone}"

    def test_admin_calc_config_change(self, admin_headers):
        # save original
        r = requests.get(f"{API}/admin/calculator/config", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        original_mvb = r.json().get("min_viable_budget")

        try:
            rp = requests.put(f"{API}/admin/calculator/config", headers=admin_headers,
                              json={"min_viable_budget": 15000}, timeout=30)
            assert rp.status_code == 200
            # verify public reflects
            r2 = requests.get(f"{API}/public/calculator/config", timeout=30)
            assert r2.json().get("min_viable_budget") == 15000
        finally:
            requests.put(f"{API}/admin/calculator/config", headers=admin_headers,
                         json={"min_viable_budget": original_mvb or 25000}, timeout=30)

    def test_admin_calc_stats(self, admin_headers):
        r = requests.get(f"{API}/admin/calculator/stats", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        d = r.json()
        for k in ("total", "converted", "conversion_rate", "buckets", "goals"):
            assert k in d


# --------- Admin Enquiries ---------
class TestAdminEnquiries:
    def test_list_with_counters(self, admin_headers):
        r = requests.get(f"{API}/admin/enquiries", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert "items" in d and "counters" in d
        c = d["counters"]
        for k in ("today", "week", "conversion_rate"):
            assert k in c

    def test_filter_and_search(self, admin_headers):
        r = requests.get(f"{API}/admin/enquiries?q=TEST_Lead", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        items = r.json().get("items") or []
        assert any("TEST_Lead" in (it.get("name") or "") for it in items)

    def test_patch_status_and_note(self, admin_headers):
        # Create a lead
        r0 = requests.post(f"{API}/public/enquiries", json={
            "name": "TEST_PatchLead", "phone": f"6{int(time.time())%10**9:09d}",
            "entry_point": "Test",
        }, timeout=30)
        eid = r0.json()["id"]

        r = requests.patch(f"{API}/admin/enquiries/{eid}", headers=admin_headers, json={
            "status": "Lost", "lost_reason": "Budget", "admin_note": "Called, no response",
        }, timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert d.get("status") == "Lost"
        assert d.get("lost_reason") == "Budget"
        notes = d.get("notes") or []
        assert len(notes) >= 1
        assert notes[-1].get("text") == "Called, no response"
        assert "by" in notes[-1] and "at" in notes[-1]

    def test_export_csv(self, admin_headers):
        r = requests.get(f"{API}/admin/enquiries/export.csv", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        body = r.text
        assert body.startswith("Date,Name,Phone") or "Name" in body.split("\n")[0]

    def test_whatsapp_manual_log(self, admin_headers):
        r = requests.post(f"{API}/admin/enquiries/whatsapp-log", headers=admin_headers, json={
            "name": "TEST_WAManual", "phone": "+91 5555555555",
            "services_wanted": [], "budget_range": "", "message": "manual",
        }, timeout=30)
        assert r.status_code == 200
        eid = r.json()["id"]
        r2 = requests.get(f"{API}/admin/enquiries?entry=WhatsApp Manual", headers=admin_headers, timeout=30)
        items = r2.json().get("items") or []
        assert any(it.get("id") == eid for it in items)


# --------- Legal Templates ---------
class TestLegalTemplates:
    def test_list_18_templates_with_storage_key(self, artist_headers):
        r = requests.get(f"{API}/free-services/legal-templates", headers=artist_headers, timeout=30)
        assert r.status_code == 200
        items = r.json()
        assert isinstance(items, list)
        assert len(items) >= 18, f"Expected >=18 templates, got {len(items)}"
        with_storage = [t for t in items if t.get("storage_key")]
        assert len(with_storage) >= 18, f"Only {len(with_storage)} templates have storage_key"
        TestLegalTemplates.tid = with_storage[0]["id"]

    def test_download_docx(self, artist_headers):
        r = requests.get(f"{API}/free-services/legal-templates/{TestLegalTemplates.tid}/download",
                         headers=artist_headers, timeout=30)
        assert r.status_code == 200
        ct = r.headers.get("content-type", "")
        assert "wordprocessingml" in ct or "docx" in ct or "octet-stream" in ct, f"CT={ct}"
        assert "attachment" in r.headers.get("content-disposition", "").lower()

    def test_preview_inline(self, artist_headers):
        r = requests.get(f"{API}/free-services/legal-templates/{TestLegalTemplates.tid}/preview",
                         headers=artist_headers, timeout=30)
        assert r.status_code == 200
        assert "inline" in r.headers.get("content-disposition", "").lower()

    def test_zip_all_templates(self, artist_headers):
        r = requests.get(f"{API}/free-services/legal-templates.zip", headers=artist_headers, timeout=60)
        assert r.status_code == 200
        assert "application/zip" in r.headers.get("content-type", "")
        z = zipfile.ZipFile(io.BytesIO(r.content))
        names = z.namelist()
        assert len(names) >= 18, f"Zip contained {len(names)} files"
        # Should be under category folders
        assert any("/" in n for n in names), "Expected category folder structure"

    def test_track_download_increments(self, artist_headers):
        r1 = requests.get(f"{API}/free-services/legal-templates", headers=artist_headers, timeout=30)
        tid = TestLegalTemplates.tid
        before = next((t.get("download_count") or 0 for t in r1.json() if t["id"] == tid), 0)
        r = requests.post(f"{API}/free-services/legal-templates/{tid}/track-download",
                          headers=artist_headers, timeout=30)
        assert r.status_code == 200
        r2 = requests.get(f"{API}/free-services/legal-templates", headers=artist_headers, timeout=30)
        after = next((t.get("download_count") or 0 for t in r2.json() if t["id"] == tid), 0)
        assert after == before + 1, f"download_count did not increment: {before}->{after}"
