# Cart persistence (GET/PUT /api/cart) — per-user, survives logout/login, role-gated
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ARTIST = {"email": "tdtest@example.com", "password": "Test@12345"}
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
INF = ["bac4f255-6773-4a13-9975-b2b7ee2e66c4", "459f1639-b55b-4742-849b-bb5f403fa50f"]


def login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def artist():
    s = login(ARTIST)
    orig = s.get(f"{BASE_URL}/api/cart").json()
    yield s
    s.put(f"{BASE_URL}/api/cart", json={"influencers": [], "pages": [], "channels": {}, "draft": {}})


def test_unauth_rejected():
    assert requests.get(f"{BASE_URL}/api/cart").status_code in (401, 403)


def test_admin_forbidden():
    s = login(ADMIN)
    assert s.get(f"{BASE_URL}/api/cart").status_code == 403


def test_put_get_roundtrip(artist):
    body = {"influencers": INF + [INF[0]], "pages": [], "channels": {INF[0]: ["ig"]},
            "draft": {"brief": {"song_name": "TEST_song"}, "step": 2}}
    r = artist.put(f"{BASE_URL}/api/cart", json=body)
    assert r.status_code == 200 and r.json()["ok"] is True
    d = artist.get(f"{BASE_URL}/api/cart").json()
    assert d["influencers"] == INF  # de-duplicated
    assert d["channels"] == {INF[0]: ["ig"]}
    assert d["draft"]["brief"]["song_name"] == "TEST_song"
    assert "_id" not in d and "user_id" not in d


def test_survives_new_login(artist):
    s2 = login(ARTIST)  # fresh session == logout + login / new browser
    d = s2.get(f"{BASE_URL}/api/cart").json()
    assert d["influencers"] == INF


def test_invalid_payload(artist):
    r = artist.put(f"{BASE_URL}/api/cart", json={"influencers": "notalist"})
    assert r.status_code == 422


def test_clear(artist):
    artist.put(f"{BASE_URL}/api/cart", json={"influencers": [], "pages": [], "channels": {}, "draft": {}})
    d = artist.get(f"{BASE_URL}/api/cart").json()
    assert d["influencers"] == [] and d["pages"] == []
