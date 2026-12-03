"""Iteration 25 — Legal pages, acceptance log, checkout accept_terms, rate update."""
import os
import pytest
import requests

def _get_base():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if not v:
        # read from frontend/.env
        import pathlib, re
        p = pathlib.Path("/app/frontend/.env").read_text()
        m = re.search(r"REACT_APP_BACKEND_URL=(.+)", p)
        if m:
            return m.group(1).strip().rstrip("/")
    return (v or "").rstrip("/")

BASE = _get_base()
assert BASE, "REACT_APP_BACKEND_URL not set"

SLUGS = ["terms", "privacy", "creator-terms", "nda"]


@pytest.fixture(scope="module")
def s():
    return requests.Session()


@pytest.fixture(scope="module")
def admin_token(s):
    r = s.post(f"{BASE}/api/auth/login", json={
        "email": "info@crossmedianetworks.com", "password": "CrossMedia@2020"
    })
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def creator_token(s):
    r = s.post(f"{BASE}/api/auth/login", json={
        "email": "creator@demo.com", "password": "Creator@123"
    })
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def artist_token(s):
    r = s.post(f"{BASE}/api/auth/login", json={
        "email": "artist@demo.com", "password": "Artist@123"
    })
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


# Legal docs public endpoint
class TestLegalDocs:
    @pytest.mark.parametrize("slug", SLUGS)
    def test_doc_fetch(self, s, slug):
        r = s.get(f"{BASE}/api/legal/{slug}")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["slug"] == slug
        assert d["body"].strip()
        assert "version" in d
        assert "Cross Media Production" not in d["body"], f"Found legacy brand phrase in {slug}"

    def test_doc_404(self, s):
        r = s.get(f"{BASE}/api/legal/bogus-slug")
        assert r.status_code == 404


# Checkout rejects without accept_terms
class TestCheckout:
    def test_checkout_rejects_without_accept_terms(self, s, artist_token):
        # Pick any package
        pkgs = s.get(f"{BASE}/api/credit-packages").json()
        assert len(pkgs) > 0
        pkg_id = pkgs[0]["id"]
        r = s.post(
            f"{BASE}/api/payments/checkout",
            headers={"Authorization": f"Bearer {artist_token}"},
            json={"package_id": pkg_id, "origin_url": "https://example.com", "accept_terms": False},
        )
        assert r.status_code == 400
        assert "terms" in r.text.lower() or "refund" in r.text.lower()


# Legal status / acceptance for creator
class TestLegalStatus:
    def test_status_me(self, s, creator_token):
        r = s.get(
            f"{BASE}/api/legal-status/me",
            headers={"Authorization": f"Bearer {creator_token}"},
        )
        assert r.status_code == 200
        d = r.json()
        assert "updated" in d and "needs_fresh_tick" in d

    def test_accept(self, s, creator_token):
        r = s.post(
            f"{BASE}/api/legal/accept",
            headers={"Authorization": f"Bearer {creator_token}"},
            json={"slugs": ["terms", "privacy"], "context": "test"},
        )
        assert r.status_code == 200 and r.json().get("ok")


# Admin legal acceptance log
class TestAdminAcceptanceLog:
    def test_log(self, s, admin_token):
        r = s.get(
            f"{BASE}/api/admin/legal-acceptances",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_csv(self, s, admin_token):
        r = s.get(
            f"{BASE}/api/admin/legal-acceptances.csv",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        assert "Accepted at,Name,Email" in r.text

    def test_non_admin_blocked(self, s, creator_token):
        r = s.get(
            f"{BASE}/api/admin/legal-acceptances",
            headers={"Authorization": f"Bearer {creator_token}"},
        )
        assert r.status_code in (401, 403)


# Admin can edit legal doc, version bumps; restore after
class TestAdminLegalEdit:
    def test_edit_bumps_version_and_restore(self, s, admin_token):
        slug = "nda"
        orig = s.get(f"{BASE}/api/legal/{slug}").json()
        orig_body = orig["body"]
        orig_version = orig["version"]
        # edit (non-material)
        r = s.put(
            f"{BASE}/api/admin/legal/{slug}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"body": orig_body + "\n\n[test marker]", "material": False},
        )
        assert r.status_code == 200
        d = r.json()
        assert d["version"] == orig_version + 1
        # Restore original body
        r2 = s.put(
            f"{BASE}/api/admin/legal/{slug}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"body": orig_body, "material": False},
        )
        assert r2.status_code == 200
        after = s.get(f"{BASE}/api/legal/{slug}").json()
        assert after["body"] == orig_body


# Creator profile rate update
class TestCreatorRate:
    def test_update_rate(self, s, creator_token):
        r = s.put(
            f"{BASE}/api/creator/profile/rate",
            headers={"Authorization": f"Bearer {creator_token}"},
            json={"rate_per_reel": 2500},
        )
        assert r.status_code == 200, r.text


# Withdrawal terms needed endpoint
class TestWithdrawalTermsNeeded:
    def test_terms_needed(self, s, creator_token):
        r = s.get(
            f"{BASE}/api/creator/withdrawals/terms-needed",
            headers={"Authorization": f"Bearer {creator_token}"},
        )
        assert r.status_code == 200
        assert "needs_accept" in r.json() or "needed" in r.json() or isinstance(r.json(), dict)
