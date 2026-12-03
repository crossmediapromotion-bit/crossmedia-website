"""Iteration 15 — Raise a Query backend + Show Bookings public page + admin RBAC."""
import io
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://create-promote-grow.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, f"login failed {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def artist_token():
    return _login("artist@demo.com", "Artist@123")


@pytest.fixture(scope="module")
def admin_token():
    return _login("info@crossmedianetworks.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def created_qids():
    ids = []
    yield ids


# ---------- Show Bookings public page ----------
def test_show_bookings_public_service_page():
    r = requests.get(f"{API}/services/show-bookings", timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["slug"] == "show-bookings"
    assert d["name"] == "Show Bookings"
    assert "Meta ads that put your show" in d["one_liner"]
    assert d.get("category") == "Paid Ads"
    assert d.get("cta_target") == "/artist/show-bookings"


# ---------- POST /api/support-queries ----------
def _mp(topic="Something else", message="TEST_ this is a long enough message for query validation", contact="WhatsApp",
        campaign_id="", website="", started_offset_ms=5000, files=None):
    data = {
        "topic": topic,
        "message": message,
        "contact_method": contact,
        "campaign_id": campaign_id,
        "website": website,
        "started_at": str(int(time.time() * 1000) - started_offset_ms),
    }
    fs = files or []
    return data, fs


def test_create_query_honeypot_blocks(artist_token):
    data, fs = _mp(website="http://spam.example")
    r = requests.post(f"{API}/support-queries", data=data, files=fs,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
    assert r.status_code == 400


def test_create_query_too_fast_blocks(artist_token):
    data, fs = _mp(started_offset_ms=500)
    r = requests.post(f"{API}/support-queries", data=data, files=fs,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
    assert r.status_code == 400
    assert "moment" in r.text.lower() or "take" in r.text.lower()


def test_create_query_short_message(artist_token):
    data, fs = _mp(message="too short")
    r = requests.post(f"{API}/support-queries", data=data,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
    assert r.status_code == 400


def test_create_query_bad_topic(artist_token):
    data, fs = _mp(topic="Nope")
    r = requests.post(f"{API}/support-queries", data=data,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
    assert r.status_code == 400


def test_create_query_too_many_files(artist_token):
    data, _ = _mp()
    files = [("files", (f"a{i}.png", io.BytesIO(b"\x89PNG\r\n\x1a\nhello"), "image/png")) for i in range(4)]
    r = requests.post(f"{API}/support-queries", data=data, files=files,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=25)
    assert r.status_code == 400


def test_create_query_success_with_image(artist_token, created_qids, admin_token):
    data, _ = _mp(topic="Something else", message="TEST_ query with image attachment, please verify end-to-end")
    files = [("files", ("probe.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"x" * 100), "image/png"))]
    r = requests.post(f"{API}/support-queries", data=data, files=files,
                      headers={"Authorization": f"Bearer {artist_token}"}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json().get("ok") is True

    # Verify via admin list
    lst = requests.get(f"{API}/admin/support-queries",
                       headers={"Authorization": f"Bearer {admin_token}"}, timeout=20)
    assert lst.status_code == 200
    arr = lst.json()
    assert isinstance(arr, list) and len(arr) >= 1
    mine = [q for q in arr if q.get("message", "").startswith("TEST_ query with image")]
    assert mine, "newly created test query not in admin list"
    q = mine[0]
    assert q["status"] == "new"
    assert q["topic"] == "Something else"
    assert q["contact_method"] == "WhatsApp"
    assert q.get("user_email") == "artist@demo.com"
    assert len(q.get("attachments") or []) == 1
    created_qids.append(q["id"])


def test_admin_file_fetch(admin_token, created_qids):
    assert created_qids, "need a created query"
    qid = created_qids[0]
    r = requests.get(f"{API}/admin/support-queries/{qid}/files/0",
                     headers={"Authorization": f"Bearer {admin_token}"}, timeout=20)
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("image/")


def test_admin_status_update(admin_token, created_qids):
    qid = created_qids[0]
    r = requests.patch(f"{API}/admin/support-queries/{qid}", json={"status": "contacted"},
                       headers={"Authorization": f"Bearer {admin_token}"}, timeout=20)
    assert r.status_code == 200
    # Verify persistence
    lst = requests.get(f"{API}/admin/support-queries",
                       headers={"Authorization": f"Bearer {admin_token}"}, timeout=20).json()
    doc = next((q for q in lst if q["id"] == qid), None)
    assert doc and doc["status"] == "contacted"


def test_artist_cannot_access_admin_queries(artist_token):
    r = requests.get(f"{API}/admin/support-queries",
                     headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
    assert r.status_code == 403


def test_rate_limit_429(artist_token):
    """Within 6 attempts in the same hour we must see a 429 (5/hour cap)."""
    got_429 = False
    for i in range(6):
        data, _ = _mp(message=f"TEST_ rate-limit filler #{i} with enough chars to pass the min length check")
        r = requests.post(f"{API}/support-queries", data=data,
                          headers={"Authorization": f"Bearer {artist_token}"}, timeout=20)
        if r.status_code == 429:
            got_429 = True
            break
        assert r.status_code == 200, f"unexpected {r.status_code}: {r.text}"
    assert got_429, "expected a 429 within 6 attempts"


# ---------- Cleanup ----------
def test_zz_cleanup_test_queries(admin_token):
    """Delete all TEST_-prefixed support queries by directly connecting to mongo via admin not available —
    use admin status to 'closed' as a mark, then rely on mongo cleanup (fallback)."""
    import pymongo
    mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("DB_NAME", "test_database")
    client = pymongo.MongoClient(mongo_url)
    res = client[db_name].support_queries.delete_many({"message": {"$regex": "^TEST_"}})
    print(f"Deleted {res.deleted_count} TEST_ support_queries")
    client.close()
