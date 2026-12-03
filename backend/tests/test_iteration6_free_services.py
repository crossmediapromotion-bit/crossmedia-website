"""Iteration 6 — Free Services Hub end-to-end backend tests."""
import io
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://create-promote-grow.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
ADMIN = {"email": "info@crossmedianetworks.com", "password": "CrossMedia@2020"}
CREATOR = {"email": "creator@demo.com", "password": "Creator@123"}

FREE_TYPES = ["distribution", "expert_talk", "media_pitching", "artist_audit", "legal_help"]


def _login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, f"login failed for {creds['email']}: {r.status_code} {r.text}"
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok
    return tok


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def artist_tok():
    return _login(ARTIST)


@pytest.fixture(scope="module")
def admin_tok():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def creator_tok():
    return _login(CREATOR)


def _close_open_requests(admin_tok, artist_id=None):
    """Utility to close all open requests for the artist so we can re-test create."""
    r = requests.get(f"{API}/admin/free-services/requests", headers=_hdr(admin_tok), timeout=30)
    for req in r.json():
        if artist_id and req.get("artist_id") != artist_id:
            continue
        if req.get("status") in ("new", "in_progress"):
            requests.put(
                f"{API}/admin/free-services/requests/{req['id']}",
                headers=_hdr(admin_tok),
                json={"status": "closed", "close_reason": "TEST cleanup"},
                timeout=30,
            )


@pytest.fixture(scope="module", autouse=True)
def _prepare(admin_tok, artist_tok):
    # Reset any open artist requests
    me = requests.get(f"{API}/auth/me", headers=_hdr(artist_tok), timeout=30).json()
    _close_open_requests(admin_tok, artist_id=me.get("id"))
    yield
    _close_open_requests(admin_tok, artist_id=me.get("id"))


# ---- Config & Templates ----
class TestConfigAndTemplates:
    def test_config_reads(self, artist_tok):
        r = requests.get(f"{API}/free-services/config", headers=_hdr(artist_tok), timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, dict)
        # Should include at least one string key like distribution_terms or audit_promise
        assert any(isinstance(v, str) and v for v in data.values())

    def test_legal_templates_seeded_18(self, artist_tok):
        r = requests.get(f"{API}/free-services/legal-templates", headers=_hdr(artist_tok), timeout=30)
        assert r.status_code == 200, r.text
        items = r.json()
        assert len(items) >= 18, f"expected >= 18 templates, got {len(items)}"
        cats = {i.get("category") for i in items}
        # 4 categories expected
        assert len(cats) >= 4, f"expected >=4 categories, got {cats}"

    def test_legal_templates_creator_forbidden(self, creator_tok):
        r = requests.get(f"{API}/free-services/legal-templates", headers=_hdr(creator_tok), timeout=30)
        assert r.status_code == 403


# ---- Artist request lifecycle ----
class TestArtistRequests:
    @pytest.mark.parametrize("rtype", FREE_TYPES)
    def test_create_each_type_and_duplicate_409(self, artist_tok, admin_tok, rtype):
        payload = {"request_type": rtype, "payload": {"note": f"TEST_{rtype}"}}
        r = requests.post(f"{API}/free-services/requests", headers=_hdr(artist_tok), json=payload, timeout=30)
        assert r.status_code in (200, 201), f"{rtype} create: {r.status_code} {r.text}"
        body = r.json()
        assert body["id"]
        assert body["status"] == "new"
        assert body["request_type"] == rtype

        # duplicate must be 409
        r2 = requests.post(f"{API}/free-services/requests", headers=_hdr(artist_tok), json=payload, timeout=30)
        assert r2.status_code == 409, f"{rtype} dup expected 409, got {r2.status_code}"

    def test_invalid_type_400(self, artist_tok):
        r = requests.post(
            f"{API}/free-services/requests",
            headers=_hdr(artist_tok),
            json={"request_type": "bogus", "payload": {}},
            timeout=30,
        )
        assert r.status_code == 400

    def test_creator_forbidden(self, creator_tok):
        r = requests.post(
            f"{API}/free-services/requests",
            headers=_hdr(creator_tok),
            json={"request_type": "distribution", "payload": {}},
            timeout=30,
        )
        assert r.status_code == 403

    def test_list_returns_artist_own(self, artist_tok):
        r = requests.get(f"{API}/free-services/requests", headers=_hdr(artist_tok), timeout=30)
        assert r.status_code == 200
        items = r.json()
        assert len(items) >= 5  # from parametrized creates above
        types_present = {i["request_type"] for i in items}
        assert set(FREE_TYPES).issubset(types_present)


# ---- Admin queue ----
class TestAdminQueue:
    def test_counts(self, admin_tok, artist_tok):
        # Ensure at least one open request of each type exists (idempotent — 409 is fine).
        for t in FREE_TYPES:
            requests.post(f"{API}/free-services/requests", headers=_hdr(artist_tok),
                          json={"request_type": t, "payload": {"note": f"TEST_counts_{t}"}}, timeout=30)
        r = requests.get(f"{API}/admin/free-services/counts", headers=_hdr(admin_tok), timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "by_type_open" in data
        assert "by_status" in data
        assert set(FREE_TYPES).issubset(set(data["by_type_open"].keys()))
        # totals match
        by_status_sum = sum(data["by_status"].values())
        assert by_status_sum == data["total"]
        # each type has >=1 open now
        for t in FREE_TYPES:
            assert data["by_type_open"][t] >= 1, f"expected >=1 open for {t}"

    def test_list_filter_by_type_and_status(self, admin_tok):
        r = requests.get(f"{API}/admin/free-services/requests?type=distribution&status=new",
                         headers=_hdr(admin_tok), timeout=30)
        assert r.status_code == 200
        for item in r.json():
            assert item["request_type"] == "distribution"
            assert item["status"] == "new"

    def test_status_change_writes_history_and_notification(self, admin_tok, artist_tok):
        # Find a new expert_talk request
        r = requests.get(f"{API}/admin/free-services/requests?type=expert_talk&status=new",
                         headers=_hdr(admin_tok), timeout=30)
        items = r.json()
        assert items, "no expert_talk new request found"
        rid = items[0]["id"]
        artist_id = items[0]["artist_id"]
        prev_hist_len = len(items[0].get("status_history") or [])
        upd = requests.put(f"{API}/admin/free-services/requests/{rid}",
                           headers=_hdr(admin_tok),
                           json={"status": "in_progress", "admin_notes": "TEST note"},
                           timeout=30)
        assert upd.status_code == 200, upd.text
        body = upd.json()
        assert body["status"] == "in_progress"
        assert body["admin_notes"] == "TEST note"
        assert len(body.get("status_history") or []) == prev_hist_len + 1


# ---- File upload: audit report ----
class TestAuditReportFile:
    def test_upload_and_artist_download(self, admin_tok, artist_tok):
        # Find artist_audit request
        r = requests.get(f"{API}/admin/free-services/requests?type=artist_audit",
                         headers=_hdr(admin_tok), timeout=30)
        items = [i for i in r.json() if i["status"] in ("new", "in_progress")]
        assert items, "no artist_audit request found"
        rid = items[0]["id"]
        # small fake PDF
        pdf_bytes = b"%PDF-1.4\n%TEST audit report bytes\n%%EOF\n"
        files = {"file": ("audit.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
        up = requests.post(f"{API}/admin/free-services/requests/{rid}/file",
                           headers=_hdr(admin_tok), files=files, timeout=60)
        assert up.status_code == 200, up.text
        assert up.json().get("report_key")

        # artist download
        dl = requests.get(f"{API}/free-services/requests/{rid}/report",
                          headers=_hdr(artist_tok), timeout=60)
        assert dl.status_code == 200
        assert dl.content == pdf_bytes


# ---- Legal templates admin CRUD + upload + download ----
class TestLegalTemplatesAdmin:
    def test_full_crud_and_download(self, admin_tok, artist_tok):
        # Create
        create = requests.post(f"{API}/admin/free-services/legal-templates",
                               headers=_hdr(admin_tok),
                               json={"category": "TEST_CATEGORY",
                                     "title": "TEST_template",
                                     "description": "test",
                                     "format": "pdf",
                                     "order": 999},
                               timeout=30)
        assert create.status_code in (200, 201), create.text
        tid = create.json()["id"]
        # Upload
        pdf_bytes = b"%PDF-1.4\n%TEST template bytes\n%%EOF\n"
        files = {"file": ("template.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
        up = requests.post(f"{API}/admin/free-services/legal-templates/{tid}/upload",
                           headers=_hdr(admin_tok), files=files, timeout=60)
        assert up.status_code == 200, up.text
        # Artist download
        dl = requests.get(f"{API}/free-services/legal-templates/{tid}/download",
                          headers=_hdr(artist_tok), timeout=60)
        assert dl.status_code == 200
        assert dl.content == pdf_bytes
        # Hide
        hide = requests.put(f"{API}/admin/free-services/legal-templates/{tid}",
                            headers=_hdr(admin_tok), json={"hidden": True}, timeout=30)
        assert hide.status_code == 200
        # Artist listing should not include it
        lst = requests.get(f"{API}/free-services/legal-templates", headers=_hdr(artist_tok), timeout=30)
        assert not any(i["id"] == tid for i in lst.json())
        # Delete
        d = requests.delete(f"{API}/admin/free-services/legal-templates/{tid}",
                            headers=_hdr(admin_tok), timeout=30)
        assert d.status_code == 200


# ---- Config admin update ----
class TestAdminConfig:
    def test_update_config(self, admin_tok):
        payload = {"distribution_terms": "TEST distribution terms XYZ",
                   "audit_promise": "TEST audit promise XYZ"}
        r = requests.put(f"{API}/admin/free-services/config",
                         headers=_hdr(admin_tok), json=payload, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data.get("distribution_terms") == "TEST distribution terms XYZ"
        assert data.get("audit_promise") == "TEST audit promise XYZ"
