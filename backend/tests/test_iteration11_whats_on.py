"""Iteration 11 — What's On band moved out of hero into full-width 44px band under nav.
Backend: validate 110-char headline limit, settings 'pages' field (all/home), public response includes pages."""
import os
import pytest
import requests

def _load_backend_url():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if not v:
        try:
            with open("/app/frontend/.env") as fh:
                for line in fh:
                    if line.startswith("REACT_APP_BACKEND_URL="):
                        v = line.split("=", 1)[1].strip()
                        break
        except Exception:
            pass
    return v.rstrip("/")


BASE_URL = _load_backend_url()
ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASS = "CrossMedia@2020"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASS},
                      timeout=20)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok, f"no token in {r.json()}"
    return tok


@pytest.fixture
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


def test_public_whats_on_includes_pages_field():
    r = requests.get(f"{BASE_URL}/api/public/whats-on", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert "pages" in data, f"missing 'pages' in {data}"
    assert data["pages"] in ("all", "home")
    assert "label" in data and "speed" in data and "items" in data
    # Seed headlines should have no link
    for item in data["items"]:
        assert "headline" in item
        assert "id" in item
        # link may be empty string
        assert item.get("link", "") == ""


def test_headline_110_accepted(admin_headers):
    h = "A" * 110
    r = requests.post(f"{BASE_URL}/api/admin/whats-on",
                      headers=admin_headers,
                      json={"headline": h, "published": False},
                      timeout=15)
    assert r.status_code == 200, f"{r.status_code} {r.text}"
    iid = r.json()["id"]
    # cleanup
    requests.delete(f"{BASE_URL}/api/admin/whats-on/{iid}", headers=admin_headers, timeout=15)


def test_headline_111_rejected(admin_headers):
    h = "A" * 111
    r = requests.post(f"{BASE_URL}/api/admin/whats-on",
                      headers=admin_headers,
                      json={"headline": h, "published": False},
                      timeout=15)
    assert r.status_code in (400, 422), f"expected 400/422 got {r.status_code}"


def test_settings_pages_accepts_all_and_home(admin_headers):
    # Fetch current
    cur = requests.get(f"{BASE_URL}/api/admin/whats-on", headers=admin_headers, timeout=15).json()["settings"]
    try:
        for v in ("all", "home"):
            payload = {"enabled": cur.get("enabled", True),
                       "label": cur.get("label", "WHAT'S ON"),
                       "speed": cur.get("speed", 60),
                       "pages": v}
            r = requests.put(f"{BASE_URL}/api/admin/whats-on-settings",
                             headers=admin_headers, json=payload, timeout=15)
            assert r.status_code == 200, f"pages={v} rejected: {r.status_code} {r.text}"
            assert r.json()["pages"] == v
            # verify public reflects it
            pub = requests.get(f"{BASE_URL}/api/public/whats-on", timeout=15).json()
            assert pub["pages"] == v
    finally:
        # restore
        requests.put(f"{BASE_URL}/api/admin/whats-on-settings", headers=admin_headers,
                     json={"enabled": True, "label": "WHAT'S ON", "speed": 60, "pages": "all"}, timeout=15)


def test_settings_pages_rejects_invalid(admin_headers):
    r = requests.put(f"{BASE_URL}/api/admin/whats-on-settings",
                     headers=admin_headers,
                     json={"enabled": True, "label": "WHAT'S ON", "speed": 60, "pages": "about"},
                     timeout=15)
    assert r.status_code in (400, 422), f"invalid pages must be rejected, got {r.status_code}"


def test_master_toggle_hides_items(admin_headers):
    try:
        r = requests.put(f"{BASE_URL}/api/admin/whats-on-settings", headers=admin_headers,
                         json={"enabled": False, "label": "WHAT'S ON", "speed": 60, "pages": "all"}, timeout=15)
        assert r.status_code == 200
        pub = requests.get(f"{BASE_URL}/api/public/whats-on", timeout=15).json()
        assert pub["items"] == []
    finally:
        requests.put(f"{BASE_URL}/api/admin/whats-on-settings", headers=admin_headers,
                     json={"enabled": True, "label": "WHAT'S ON", "speed": 60, "pages": "all"}, timeout=15)
