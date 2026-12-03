"""Iteration 10 — What's On news strip backend tests."""
import os
import datetime as dt
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://create-promote-grow.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASSWORD = "CrossMedia@2020"


@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=20)
    if r.status_code != 200:
        pytest.skip(f"admin login failed: {r.status_code} {r.text[:200]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


@pytest.fixture(scope="module")
def created_ids():
    ids = []
    yield ids


def _cleanup(session, ids):
    for i in ids:
        try:
            session.delete(f"{BASE}/api/admin/whats-on/{i}", timeout=10)
        except Exception:
            pass


# ---------- Public endpoint ----------

def test_public_whats_on_shape():
    r = requests.get(f"{BASE}/api/public/whats-on", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert set(["label", "speed", "items"]).issubset(data.keys())
    assert isinstance(data["items"], list)
    assert isinstance(data["speed"], int)
    for it in data["items"]:
        assert "id" in it and "headline" in it and "link" in it
        assert "category" not in it  # no category tags


def test_public_seed_present():
    r = requests.get(f"{BASE}/api/public/whats-on", timeout=15)
    heads = [i["headline"] for i in r.json()["items"]]
    assert any("Diljit" in h for h in heads)
    assert any("Thaapi" in h for h in heads)
    assert any("Shaktipeeths" in h for h in heads)


# ---------- Admin auth ----------

def test_admin_requires_auth():
    r = requests.get(f"{BASE}/api/admin/whats-on", timeout=15)
    assert r.status_code in (401, 403)


def test_admin_settings_requires_auth():
    r = requests.put(f"{BASE}/api/admin/whats-on-settings", json={"enabled": True, "label": "X", "speed": 60}, timeout=15)
    assert r.status_code in (401, 403)


# ---------- Admin list ----------

def test_admin_list(admin_session):
    r = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15)
    assert r.status_code == 200
    d = r.json()
    assert "items" in d and "settings" in d and "today" in d
    for it in d["items"]:
        assert "expired" in it and "scheduled" in it


# ---------- Validation ----------

def test_headline_too_long(admin_session, created_ids):
    r = admin_session.post(f"{BASE}/api/admin/whats-on", json={
        "headline": "x" * 91, "published": True
    }, timeout=15)
    assert r.status_code in (400, 422)


def test_show_until_before_show_from(admin_session, created_ids):
    r = admin_session.post(f"{BASE}/api/admin/whats-on", json={
        "headline": "TEST_ bad date range item",
        "show_from": "2026-01-10", "show_until": "2026-01-05",
        "published": True
    }, timeout=15)
    assert r.status_code == 400


# ---------- CRUD lifecycle ----------

def test_create_update_delete(admin_session, created_ids):
    # CREATE
    payload = {"headline": "TEST_ link headline", "link": "https://example.com", "published": True}
    r = admin_session.post(f"{BASE}/api/admin/whats-on", json=payload, timeout=15)
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["headline"] == payload["headline"]
    assert item["link"] == "https://example.com"
    iid = item["id"]
    created_ids.append(iid)

    # Verify appears in public (published, no dates)
    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert any(i["id"] == iid for i in pub["items"])

    # UPDATE unpublish
    r = admin_session.put(f"{BASE}/api/admin/whats-on/{iid}", json={
        "headline": "TEST_ link headline edited", "link": "https://example.com", "published": False
    }, timeout=15)
    assert r.status_code == 200
    assert r.json()["published"] is False

    # Now hidden publicly
    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert not any(i["id"] == iid for i in pub["items"])

    # DELETE
    r = admin_session.delete(f"{BASE}/api/admin/whats-on/{iid}", timeout=15)
    assert r.status_code == 200
    created_ids.remove(iid)


def test_expired_hidden_public_but_in_admin(admin_session, created_ids):
    yday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    long_ago = (dt.date.today() - dt.timedelta(days=5)).isoformat()
    r = admin_session.post(f"{BASE}/api/admin/whats-on", json={
        "headline": "TEST_ expired item", "show_from": long_ago, "show_until": yday, "published": True
    }, timeout=15)
    assert r.status_code == 200
    iid = r.json()["id"]
    created_ids.append(iid)

    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert not any(i["id"] == iid for i in pub["items"])

    adm = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15).json()
    row = next(i for i in adm["items"] if i["id"] == iid)
    assert row["expired"] is True

    admin_session.delete(f"{BASE}/api/admin/whats-on/{iid}", timeout=10)
    created_ids.remove(iid)


def test_future_scheduled_hidden_public(admin_session, created_ids):
    future = (dt.date.today() + dt.timedelta(days=5)).isoformat()
    r = admin_session.post(f"{BASE}/api/admin/whats-on", json={
        "headline": "TEST_ scheduled future", "show_from": future, "published": True
    }, timeout=15)
    assert r.status_code == 200
    iid = r.json()["id"]
    created_ids.append(iid)

    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert not any(i["id"] == iid for i in pub["items"])

    adm = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15).json()
    row = next(i for i in adm["items"] if i["id"] == iid)
    assert row["scheduled"] is True

    admin_session.delete(f"{BASE}/api/admin/whats-on/{iid}", timeout=10)
    created_ids.remove(iid)


# ---------- Settings ----------

def test_settings_validation(admin_session):
    # speed below range
    r = admin_session.put(f"{BASE}/api/admin/whats-on-settings", json={"enabled": True, "label": "WHAT'S ON", "speed": 10}, timeout=10)
    assert r.status_code in (400, 422)
    # speed above range
    r = admin_session.put(f"{BASE}/api/admin/whats-on-settings", json={"enabled": True, "label": "WHAT'S ON", "speed": 500}, timeout=10)
    assert r.status_code in (400, 422)


def test_master_toggle_hides_items(admin_session):
    # Turn off
    r = admin_session.put(f"{BASE}/api/admin/whats-on-settings", json={"enabled": False, "label": "WHAT'S ON", "speed": 60}, timeout=10)
    assert r.status_code == 200
    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert pub["items"] == []
    # Restore
    r = admin_session.put(f"{BASE}/api/admin/whats-on-settings", json={"enabled": True, "label": "WHAT'S ON", "speed": 60}, timeout=10)
    assert r.status_code == 200
    pub = requests.get(f"{BASE}/api/public/whats-on", timeout=15).json()
    assert len(pub["items"]) >= 3


# ---------- Reorder ----------

def test_reorder(admin_session):
    adm = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15).json()
    ids = [i["id"] for i in adm["items"]]
    if len(ids) < 2:
        pytest.skip("need 2+ items")
    reversed_ids = list(reversed(ids))
    r = admin_session.post(f"{BASE}/api/admin/whats-on/reorder", json={"ids": reversed_ids}, timeout=10)
    assert r.status_code == 200
    adm2 = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15).json()
    new_order = [i["id"] for i in adm2["items"]]
    assert new_order == reversed_ids
    # Restore
    admin_session.post(f"{BASE}/api/admin/whats-on/reorder", json={"ids": ids}, timeout=10)


# ---------- Final cleanup ----------

def test_zz_cleanup_test_items(admin_session, created_ids):
    _cleanup(admin_session, list(created_ids))
    # Belt-and-braces: scan admin list for anything prefixed TEST_
    adm = admin_session.get(f"{BASE}/api/admin/whats-on", timeout=15).json()
    for it in adm["items"]:
        if it["headline"].startswith("TEST_"):
            admin_session.delete(f"{BASE}/api/admin/whats-on/{it['id']}", timeout=10)
    created_ids.clear()
