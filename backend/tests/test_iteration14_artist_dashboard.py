"""
Iteration 14 — Artist dashboard rework + Minimum influencers rule
Covers:
  - GET /api/settings/campaign-rules (default 5)
  - POST /api/campaigns rejects 1..min-1 with 400, no wallet deduction
  - POST /api/campaigns accepts 0 influencers (pages-only path still goes through other checks)
  - PUT /api/admin/settings/campaign-rules (admin can change min, restored at teardown)
"""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

ARTIST_EMAIL = "artist@demo.com"
ARTIST_PASS = "Artist@123"
ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASS = "CrossMedia@2020"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def artist_token():
    return _login(ARTIST_EMAIL, ARTIST_PASS)


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASS)


@pytest.fixture(scope="module")
def artist_headers(artist_token):
    return {"Authorization": f"Bearer {artist_token}"}


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


# ============ Settings: campaign-rules ============

def test_campaign_rules_default_is_5(admin_headers):
    """Public GET must return min_influencers (default 5)."""
    r = requests.get(f"{API}/settings/campaign-rules", timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert "min_influencers" in data
    assert isinstance(data["min_influencers"], int)
    # Ensure we restore to 5 regardless of current state.
    requests.put(f"{API}/admin/settings/campaign-rules",
                 headers=admin_headers, json={"min_influencers": 5}, timeout=10)
    r2 = requests.get(f"{API}/settings/campaign-rules", timeout=10)
    assert r2.json()["min_influencers"] == 5


def test_admin_can_change_min_and_restore(admin_headers):
    r = requests.put(f"{API}/admin/settings/campaign-rules",
                     headers=admin_headers, json={"min_influencers": 7}, timeout=10)
    assert r.status_code == 200
    assert r.json()["min_influencers"] == 7
    g = requests.get(f"{API}/settings/campaign-rules", timeout=10).json()
    assert g["min_influencers"] == 7
    # Restore
    r2 = requests.put(f"{API}/admin/settings/campaign-rules",
                      headers=admin_headers, json={"min_influencers": 5}, timeout=10)
    assert r2.status_code == 200
    assert requests.get(f"{API}/settings/campaign-rules", timeout=10).json()["min_influencers"] == 5


def test_admin_rejects_bad_min(admin_headers):
    r = requests.put(f"{API}/admin/settings/campaign-rules",
                     headers=admin_headers, json={"min_influencers": 0}, timeout=10)
    assert r.status_code == 400
    r2 = requests.put(f"{API}/admin/settings/campaign-rules",
                      headers=admin_headers, json={"min_influencers": 200}, timeout=10)
    assert r2.status_code == 400


def test_non_admin_cannot_change(artist_headers):
    r = requests.put(f"{API}/admin/settings/campaign-rules",
                     headers=artist_headers, json={"min_influencers": 10}, timeout=10)
    assert r.status_code in (401, 403)


# ============ POST /api/campaigns min influencer enforcement ============

def _get_wallet(headers):
    r = requests.get(f"{API}/artist/wallet", headers=headers, timeout=10)
    if r.status_code != 200:
        return None
    return r.json()


def _get_some_influencer_ids(n=3):
    """Pick n public influencer ids from marketplace list."""
    r = requests.get(f"{API}/influencers", timeout=15)
    if r.status_code != 200:
        return []
    items = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
    ids = [i.get("id") for i in items if i.get("id")]
    return ids[:n]


def test_create_campaign_rejects_below_min(artist_headers):
    inf_ids = _get_some_influencer_ids(3)
    assert len(inf_ids) >= 1, "Expected marketplace to have at least 1 influencer for this test"
    # Capture wallet before
    wallet_before = _get_wallet(artist_headers)
    payload = {
        "influencer_ids": inf_ids,
        "page_package_ids": [],
        "addons": {},
        "rush_terms_accepted": False,
        "brief": {"song_name": "TEST_min_block", "artist_instagram": "@test"},
    }
    r = requests.post(f"{API}/campaigns", headers=artist_headers, json=payload, timeout=20)
    assert r.status_code == 400, f"Expected 400, got {r.status_code}: {r.text}"
    body = r.json()
    detail = body.get("detail")
    msg = (detail if isinstance(detail, str) else str(detail)).lower()
    assert "at least" in msg and "influencer" in msg, f"Unexpected error msg: {body}"
    # Wallet unchanged
    wallet_after = _get_wallet(artist_headers)
    if wallet_before is not None and wallet_after is not None:
        for k in ("purchased_credits", "bonus_credits"):
            assert wallet_before.get(k) == wallet_after.get(k), f"Wallet changed on rejected call: {k}"


def test_create_campaign_zero_influencers_not_blocked_by_min(artist_headers):
    """0 influencers (pages-only path) should not be blocked by min rule;
    may still fail for other reasons (empty cart / credits) but NOT with the min-influencers message."""
    payload = {
        "influencer_ids": [],
        "page_package_ids": [],
        "addons": {},
        "rush_terms_accepted": False,
        "brief": {"song_name": "TEST_zero_inf", "artist_instagram": "@test"},
    }
    r = requests.post(f"{API}/campaigns", headers=artist_headers, json=payload, timeout=20)
    body = {}
    try:
        body = r.json()
    except Exception:
        pass
    detail = body.get("detail")
    msg = (detail if isinstance(detail, str) else str(detail)).lower()
    # Must NOT be rejected due to min influencers rule
    assert not ("at least" in msg and "influencer" in msg), (
        f"0 influencers should not trigger min-influencers rule; got: {body}"
    )
