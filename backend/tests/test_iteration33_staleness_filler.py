# Iteration 33: hidden filler stats, creator staleness ("Needs rechecking"), Rate Review confirm w/ engagement+posts
import os
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
HIDDEN = ["imported_followers", "imported_engagement_rate", "imported_posts", "followers_unconfirmed", "rate_unconfirmed",
          "followers_updated_at", "rate_confirmed_at", "rate_confirmed_by", "rate_confirmed_by_name", "needs_recheck",
          "followers_stale", "rate_stale", "original_credit_price", "vendor_cost", "cost_inr"]


def _db():
    return MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]


def _login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:200]}")
    tok = r.json().get("token") or r.json().get("access_token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


@pytest.fixture(scope="module")
def admin():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def artist():
    return _login(ARTIST)


# Public listing hides filler and internal fields
class TestPublicListing:
    def test_public_list_hides_filler(self):
        r = requests.get(f"{BASE_URL}/api/influencers", params={"limit": 100})
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) > 0
        for i in items:
            for k in HIDDEN:
                assert k not in i, f"{k} leaked for {i.get('name')}"
            assert i.get("followers") is None
            assert i.get("engagement_rate") is None
            assert i.get("posts") is None
            assert isinstance(i.get("credit_price"), int)

    def test_public_detail_hides_filler(self):
        items = requests.get(f"{BASE_URL}/api/influencers", params={"limit": 1}).json()["items"]
        r = requests.get(f"{BASE_URL}/api/influencers/{items[0]['id']}")
        assert r.status_code == 200
        for k in HIDDEN:
            assert k not in r.json()


# Staleness setting
class TestStalenessSetting:
    def test_get_default(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/creator-staleness")
        assert r.status_code == 200 and r.json()["days"] == 180

    def test_put_invalid(self, admin):
        for v in (5, 2000, "abc", None):
            r = admin.put(f"{BASE_URL}/api/admin/creator-staleness", json={"days": v})
            assert r.status_code == 400, v

    def test_put_valid_and_restore(self, admin):
        r = admin.put(f"{BASE_URL}/api/admin/creator-staleness", json={"days": 30})
        assert r.status_code == 200 and r.json()["days"] == 30
        assert admin.get(f"{BASE_URL}/api/admin/creator-staleness").json()["days"] == 30
        r = admin.put(f"{BASE_URL}/api/admin/creator-staleness", json={"days": 180})
        assert r.json()["days"] == 180

    def test_non_admin_forbidden(self, artist):
        assert artist.get(f"{BASE_URL}/api/admin/creator-staleness").status_code in (401, 403)
        assert artist.put(f"{BASE_URL}/api/admin/creator-staleness", json={"days": 30}).status_code in (401, 403)


# Admin list staleness markers + stats
class TestAdminStaleness:
    def test_fields_and_zero_baseline(self, admin):
        docs = admin.get(f"{BASE_URL}/api/admin/influencers").json()
        assert len(docs) == 59
        for d in docs:
            assert {"needs_recheck", "followers_stale", "rate_stale"} <= d.keys()
            assert d["needs_recheck"] is False
        assert admin.get(f"{BASE_URL}/api/admin/influencers", params={"needs_recheck": "true"}).json() == []
        assert admin.get(f"{BASE_URL}/api/admin/stats").json()["creators_need_recheck"] == 0

    def test_one_stale_creator(self, admin):
        db = _db()
        docs = admin.get(f"{BASE_URL}/api/admin/influencers").json()
        iid = docs[-1]["id"]
        db.influencers.update_one({"id": iid}, {"$set": {"rate_unconfirmed": False, "followers_unconfirmed": False, "rate_confirmed_at": "2025-01-01T00:00:00+00:00"}})
        try:
            lst = admin.get(f"{BASE_URL}/api/admin/influencers").json()
            me = next(d for d in lst if d["id"] == iid)
            assert me["needs_recheck"] is True and me["rate_stale"] is True
            # followers_updated_at absent -> falls back to created_at (2026-09) -> not stale at 180d
            assert me["followers_stale"] is False
            f = admin.get(f"{BASE_URL}/api/admin/influencers", params={"needs_recheck": "true"}).json()
            assert [d["id"] for d in f] == [iid]
            assert admin.get(f"{BASE_URL}/api/admin/stats").json()["creators_need_recheck"] == 1
            pub = requests.get(f"{BASE_URL}/api/influencers/{iid}").json()
            for k in HIDDEN:
                assert k not in pub
        finally:
            db.influencers.update_one({"id": iid}, {"$set": {"rate_unconfirmed": True, "followers_unconfirmed": True}, "$unset": {"rate_confirmed_at": ""}})
        assert admin.get(f"{BASE_URL}/api/admin/stats").json()["creators_need_recheck"] == 0


# Rate confirm validation (no mutation)
class TestRateConfirmValidation:
    def test_missing_fields(self, admin):
        iid = admin.get(f"{BASE_URL}/api/admin/influencers").json()[0]["id"]
        assert admin.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm", json={"cost_inr": 4000}).status_code == 400
        assert admin.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm", json={"followers": 1000}).status_code == 400
        assert admin.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm", json={"cost_inr": 4000, "followers": 0}).status_code == 400
        assert admin.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm", json={"cost_inr": 4000, "followers": 1000, "posts": "x"}).status_code == 400

    def test_not_found(self, admin):
        r = admin.post(f"{BASE_URL}/api/admin/rate-review/nonexistent-id/confirm", json={"cost_inr": 4000, "followers": 1000})
        assert r.status_code == 404

    def test_rate_review_list(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/rate-review").json()
        assert r["total"] == 59 and r["confirmed"] == 0
