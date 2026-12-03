# Avg views (replaces Engagement) — band for artists, admin exact, creator self-update, review queue, migration
import os
import io
import uuid
import pytest
import requests
import bcrypt
from pymongo import MongoClient
from openpyxl import Workbook, load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
ARTIST = ("tdtest@example.com", "Test@12345")
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]

CREATED = {"users": [], "influencers": []}


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin_h():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def artist_h():
    return login(*ARTIST)


def _mk_creator(tag):
    uid = str(uuid.uuid4())
    email = f"test_avg_{tag}_{uid[:6]}@example.com"
    MONGO.users.insert_one({"id": uid, "email": email, "name": f"TEST_Creator {tag}", "role": "creator", "auth_provider": "email",
                            "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
                            "email_verified": True, "phone": "+919999999999"})
    CREATED["users"].append(uid)
    return uid, email


def _mk_inf(creator_uid=None, **kw):
    iid = str(uuid.uuid4())
    doc = {"id": iid, "name": f"TEST_Inf {iid[:6]}", "handle": f"test_inf_{iid[:6]}", "instagram": f"test_inf_{iid[:6]}", "status": "active",
           "followers": 50000, "cost_inr": 5000, "platform": "Instagram", "created_at": "2026-01-01T00:00:00+00:00", **kw}
    if creator_uid:
        doc["creator_user_id"] = creator_uid
    MONGO.influencers.insert_one(doc)
    CREATED["influencers"].append(iid)
    return iid


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    MONGO.influencers.delete_many({"id": {"$in": CREATED["influencers"]}})
    MONGO.users.delete_many({"id": {"$in": CREATED["users"]}})
    MONGO.profile_change_log.delete_many({"user_id": {"$in": CREATED["users"]}}) if "profile_change_log" in MONGO.list_collection_names() else None


# --- artist-facing list/detail hide exact numbers
class TestArtistView:
    def test_list_no_exact(self, artist_h):
        iid = _mk_inf(avg_views=12400, avg_views_pending=99999, avg_views_updated_at="2026-01-01T00:00:00+00:00")
        r = requests.get(f"{API}/influencers", params={"search": "TEST_Inf", "limit": 100}, headers=artist_h)
        assert r.status_code == 200
        it = next(x for x in r.json()["items"] if x["id"] == iid)
        assert it["avg_views_band"] == "10K – 15K"
        for k in ("avg_views", "avg_views_pending", "engagement_rate", "cost_inr"):
            assert k not in it, k
        d = requests.get(f"{API}/influencers/{iid}", headers=artist_h).json()
        assert d["avg_views_band"] == "10K – 15K"
        for k in ("avg_views", "avg_views_pending", "engagement_rate"):
            assert k not in d, k

    def test_real_list_no_leaks(self, artist_h):
        r = requests.get(f"{API}/influencers", params={"limit": 100}, headers=artist_h)
        for it in r.json()["items"]:
            assert "avg_views" not in it and "engagement_rate" not in it and "avg_views_pending" not in it
            assert "avg_views_band" in it


# --- admin PATCH stats -> band mapping
class TestAdminStats:
    @pytest.mark.parametrize("v,band", [(12400, "10K – 15K"), (23800, "20K – 25K"), (4100, "3K – 5K"), (500, "Under 1K"),
                                        (1000, "1K – 3K"), (999999, "500K – 1M"), (1000000, "1M+"), (250000, "250K – 500K")])
    def test_patch_band(self, admin_h, artist_h, v, band):
        iid = _mk_inf()
        r = requests.patch(f"{API}/admin/influencers/{iid}/stats", json={"avg_views": v}, headers=admin_h)
        assert r.status_code == 200, r.text
        doc = MONGO.influencers.find_one({"id": iid})
        assert doc["avg_views"] == v and doc.get("avg_views_updated_at")
        d = requests.get(f"{API}/influencers/{iid}", headers=artist_h).json()
        assert d["avg_views_band"] == band

    def test_patch_clear(self, admin_h, artist_h):
        iid = _mk_inf(avg_views=5000)
        r = requests.patch(f"{API}/admin/influencers/{iid}/stats", json={"avg_views": None}, headers=admin_h)
        assert r.status_code == 200
        assert requests.get(f"{API}/influencers/{iid}").json()["avg_views_band"] is None

    def test_admin_list_has_exact(self, admin_h):
        iid = _mk_inf(avg_views=12400)
        docs = requests.get(f"{API}/admin/influencers", headers=admin_h).json()
        docs = docs if isinstance(docs, list) else docs.get("items", [])
        d = next(x for x in docs if x["id"] == iid)
        assert d["avg_views"] == 12400

    def test_artist_cannot_patch(self, artist_h):
        iid = _mk_inf()
        r = requests.patch(f"{API}/admin/influencers/{iid}/stats", json={"avg_views": 1}, headers=artist_h)
        assert r.status_code in (401, 403)


# --- rate-review confirm + Excel template/import
class TestRateReviewAndExcel:
    def test_rate_confirm_avg_views(self, admin_h):
        iid = _mk_inf(original_credit_price=5000, rate_unconfirmed=True)
        r = requests.post(f"{API}/admin/rate-review/{iid}/confirm", json={"cost_inr": 6000, "followers": 60000, "avg_views": 23800}, headers=admin_h)
        assert r.status_code == 200, r.text
        doc = MONGO.influencers.find_one({"id": iid})
        assert doc["avg_views"] == 23800 and doc.get("avg_views_updated_at")
        rr = requests.get(f"{API}/admin/rate-review", headers=admin_h).json()
        it = next(x for x in rr["items"] if x["id"] == iid)
        assert it["avg_views"] == 23800

    def test_rate_confirm_bad_avg(self, admin_h):
        iid = _mk_inf(original_credit_price=5000)
        r = requests.post(f"{API}/admin/rate-review/{iid}/confirm", json={"cost_inr": 6000, "followers": 60000, "avg_views": "abc"}, headers=admin_h)
        assert r.status_code == 400

    def test_template_header(self, admin_h):
        r = requests.get(f"{API}/admin/influencers/stats-template", headers=admin_h)
        assert r.status_code == 200
        ws = load_workbook(io.BytesIO(r.content)).active
        hdr = [c.value for c in ws[1]]
        assert "Avg views" in hdr and not any("ngagement" in str(h) for h in hdr)

    def test_import_stats(self, admin_h, artist_h):
        iid = _mk_inf()
        h = MONGO.influencers.find_one({"id": iid})["instagram"]
        wb = Workbook()
        ws = wb.active
        ws.append(["Name", "Instagram", "Followers", "Avg views", "Posts"])
        ws.append(["x", h, 70000, 4100, 10])
        buf = io.BytesIO()
        wb.save(buf)
        r = requests.post(f"{API}/admin/influencers/import-stats", headers=admin_h,
                          files={"file": ("s.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200, r.text
        doc = MONGO.influencers.find_one({"id": iid})
        assert doc["avg_views"] == 4100 and doc["followers"] == 70000
        assert requests.get(f"{API}/influencers/{iid}").json()["avg_views_band"] == "3K – 5K"


# --- creator self-update flow
class TestCreatorSelfEdit:
    def test_unlinked_400(self):
        uid, email = _mk_creator("unl")
        h = login(email, "Test@12345")
        r = requests.put(f"{API}/creator/my-profile/avg-views", json={"avg_views": 1000}, headers=h)
        assert r.status_code == 400

    def test_full_flow(self, admin_h, artist_h):
        uid, email = _mk_creator("lnk")
        iid = _mk_inf(creator_uid=uid)
        h = login(email, "Test@12345")
        put = lambda n: requests.put(f"{API}/creator/my-profile/avg-views", json={"avg_views": n}, headers=h)
        band = lambda: requests.get(f"{API}/influencers/{iid}", headers=artist_h).json()["avg_views_band"]
        # first entry -> pending
        r = put(10000)
        assert r.status_code == 200 and r.json()["status"] == "pending"
        assert band() is None
        mp = requests.get(f"{API}/creator/my-profile", headers=h).json()
        assert mp["avg_views"]["avg_views_pending"] == 10000 and mp["avg_views"]["listed"] is True
        q = requests.get(f"{API}/admin/avg-views-reviews", headers=admin_h).json()
        assert any(x["id"] == iid and x["avg_views_pending"] == 10000 for x in q)
        # artist can't access queue
        assert requests.get(f"{API}/admin/avg-views-reviews", headers=artist_h).status_code in (401, 403)
        r = requests.post(f"{API}/admin/avg-views-reviews/{iid}", json={"approve": True}, headers=admin_h)
        assert r.status_code == 200
        assert band() == "10K – 15K"
        assert MONGO.influencers.find_one({"id": iid})["avg_views"] == 10000
        # +20% -> live
        r = put(12000)
        assert r.json()["status"] == "live"
        assert MONGO.influencers.find_one({"id": iid})["avg_views"] == 12000
        # +25% exactly -> live
        r = put(15000)
        assert r.json()["status"] == "live"
        # +50% -> pending, live value unchanged
        r = put(22500)
        assert r.json()["status"] == "pending"
        d = MONGO.influencers.find_one({"id": iid})
        assert d["avg_views"] == 15000 and d["avg_views_pending"] == 22500
        assert band() == "15K – 20K"
        # reject clears pending
        r = requests.post(f"{API}/admin/avg-views-reviews/{iid}", json={"approve": False}, headers=admin_h)
        assert r.status_code == 200
        d = MONGO.influencers.find_one({"id": iid})
        assert d["avg_views"] == 15000 and not d.get("avg_views_pending")
        assert not any(x["id"] == iid for x in requests.get(f"{API}/admin/avg-views-reviews", headers=admin_h).json())
        # decrease -> live
        r = put(4100)
        assert r.json()["status"] == "live"
        assert band() == "3K – 5K"
        # zero/negative -> 400
        assert put(0).status_code == 400
        # second review of nothing -> 404
        assert requests.post(f"{API}/admin/avg-views-reviews/{iid}", json={"approve": True}, headers=admin_h).status_code == 404


# --- migration state
class TestMigration:
    def test_no_engagement_fields(self):
        assert MONGO.influencers.count_documents({"$or": [{"engagement_rate": {"$exists": True}}, {"imported_engagement_rate": {"$exists": True}}]}) == 0

    def test_settings_record(self):
        s = MONGO.settings.find_one({"id": "migration_engagement_cleared"})
        assert s and "records_with_value" in s
