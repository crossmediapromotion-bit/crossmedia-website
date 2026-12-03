# Iteration 34: hidden shared profile details (gender/location/category) on imported creators + monthly stale-digest cron
import os
import uuid
import pytest
import requests
import yaml
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
LEAK = ["imported_gender", "imported_location", "imported_primary_category", "profile_unconfirmed", "cost_inr",
        "original_credit_price", "imported_followers", "rate_unconfirmed", "followers_unconfirmed"]


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


def _db():
    return MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]


def _login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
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


# Public list/detail: imported creators show null profile + no internal keys
class TestPublicHidden:
    def test_db_has_59_imported_with_imported_fields(self):
        db = _db()
        docs = list(db.influencers.find({"original_credit_price": {"$exists": True}}, {"_id": 0}))
        assert len(docs) == 59
        for d in docs:
            assert d.get("gender") is None and d.get("location") is None and d.get("primary_category") is None, d["name"]
            assert d.get("profile_unconfirmed") is True
            assert d.get("imported_gender") or d.get("imported_location") or d.get("imported_primary_category")

    def test_public_list(self):
        seen = []
        page = 1
        while True:
            r = requests.get(f"{BASE_URL}/api/influencers", params={"limit": 100, "page": page})
            assert r.status_code == 200
            j = r.json()
            seen += j["items"]
            if not j["has_more"]:
                break
            page += 1
        imported = {d["id"] for d in _db().influencers.find({"original_credit_price": {"$exists": True}}, {"id": 1})}
        assert len([i for i in seen if i["id"] in imported]) == 59
        for i in seen:
            for k in LEAK:
                assert k not in i, f"{k} leaked {i['name']}"
            if i["id"] in imported:
                assert i.get("gender") is None and i.get("location") is None and i.get("primary_category") is None

    def test_public_detail(self):
        imported = [d["id"] for d in _db().influencers.find({"original_credit_price": {"$exists": True}}, {"id": 1}).limit(5)]
        for iid in imported:
            r = requests.get(f"{BASE_URL}/api/influencers/{iid}")
            assert r.status_code == 200
            j = r.json()
            for k in LEAK:
                assert k not in j
            assert j["gender"] is None and j["location"] is None and j["primary_category"] is None

    def test_gender_filter_excludes_unconfirmed(self):
        r = requests.get(f"{BASE_URL}/api/influencers", params={"gender": "Male", "limit": 100}).json()
        imported = {d["id"] for d in _db().influencers.find({"original_credit_price": {"$exists": True}}, {"id": 1})}
        assert not any(i["id"] in imported for i in r["items"])

    def test_admin_rate_review_has_imported_values(self, admin):
        j = admin.get(f"{BASE_URL}/api/admin/rate-review").json()
        assert j["total"] == 59
        it = j["items"][0]
        assert any(it.get(k) for k in ("imported_gender", "imported_location", "imported_primary_category"))


# Confirm on a TEST_ creator: gender/location/category validation + public visibility
class TestConfirmProfile:
    @pytest.fixture(scope="class")
    def test_inf(self):
        db = _db()
        iid = "TEST_" + uuid.uuid4().hex[:8]
        db.influencers.insert_one({"id": iid, "name": "TEST_Creator34", "handle": "test_creator34", "status": "active",
                                   "cost_inr": 5000.0, "original_credit_price": 10, "rate_unconfirmed": True,
                                   "followers_unconfirmed": True, "profile_unconfirmed": True, "followers": None,
                                   "gender": None, "location": None, "primary_category": None,
                                   "imported_gender": "Female", "imported_location": "Pan India", "imported_primary_category": "Music",
                                   "created_at": "2026-01-01T00:00:00+00:00"})
        yield iid
        db.influencers.delete_one({"id": iid})

    def test_bad_gender(self, admin, test_inf):
        r = admin.post(f"{BASE_URL}/api/admin/rate-review/{test_inf}/confirm", json={"cost_inr": 4000, "followers": 1000, "gender": "Other"})
        assert r.status_code == 400 and "Male or Female" in r.text

    def test_blank_profile_keeps_null(self, admin, test_inf):
        r = admin.post(f"{BASE_URL}/api/admin/rate-review/{test_inf}/confirm", json={"cost_inr": 4000, "followers": 1000, "gender": "", "location": " ", "primary_category": None})
        assert r.status_code == 200
        pub = requests.get(f"{BASE_URL}/api/influencers/{test_inf}").json()
        assert pub["gender"] is None and pub["location"] is None and pub["primary_category"] is None
        assert pub["followers"] == 1000
        assert _db().influencers.find_one({"id": test_inf})["profile_unconfirmed"] is True

    def test_full_profile_public(self, admin, test_inf):
        r = admin.post(f"{BASE_URL}/api/admin/rate-review/{test_inf}/confirm",
                       json={"cost_inr": 4500, "followers": 2000, "gender": "Female", "location": "Mumbai", "primary_category": "Dance"})
        assert r.status_code == 200 and r.json()["ok"]
        pub = requests.get(f"{BASE_URL}/api/influencers/{test_inf}").json()
        assert pub["gender"] == "Female" and pub["location"] == "Mumbai" and pub["primary_category"] == "Dance"
        for k in LEAK:
            assert k not in pub
        assert _db().influencers.find_one({"id": test_inf})["profile_unconfirmed"] is False


# Cron auth + idempotency (one real email send via cron + none via run-now here)
class TestCron:
    def test_crons_yaml(self):
        y = yaml.safe_load(open("/app/.emergent/crons.yml"))
        c = next(x for x in y["crons"] if x["name"] == "stale-digest")
        assert c["cron"] == "30 4 1 * *" and c["method"] == "POST" and c["endpoint"].endswith("/api/cron/stale-digest")

    def test_no_auth(self):
        assert requests.post(f"{BASE_URL}/api/cron/stale-digest").status_code == 401
        assert requests.post(f"{BASE_URL}/api/cron/stale-digest", headers={"Authorization": "Bearer wrong"}).status_code == 401

    def test_auth_and_duplicate(self):
        wid = "TEST_wh_" + uuid.uuid4().hex[:8]
        h = {"Authorization": f"Bearer {_env('WEBHOOK_CRON_SECRET')}", "X-Webhook-Id": wid}
        r = requests.post(f"{BASE_URL}/api/cron/stale-digest", headers=h)
        assert r.status_code == 200 and r.json().get("queued") is True
        r2 = requests.post(f"{BASE_URL}/api/cron/stale-digest", headers=h)
        assert r2.status_code == 200 and r2.json().get("duplicate") is True
        _db().cron_runs.delete_many({"webhook_id": wid})

    def test_run_now_forbidden_for_artist(self, artist):
        assert artist.post(f"{BASE_URL}/api/admin/cron/stale-digest/run-now").status_code in (401, 403)

    def test_staleness_default(self, admin):
        assert admin.get(f"{BASE_URL}/api/admin/creator-staleness").json()["days"] == 180
