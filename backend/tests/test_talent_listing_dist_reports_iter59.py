# Iter59: Self-serve Talent Directory listing (artist form -> admin review -> Find Talent) + Distribution report requests
import os
import io
import uuid
from datetime import date, datetime, timedelta, timezone
import pytest
import requests
import bcrypt
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]
IST = timezone(timedelta(hours=5, minutes=30))
PW = "Test@12345"
CREATED = {"users": [], "rels": []}
CITY = f"TESTCity{uuid.uuid4().hex[:5]}"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


def _mk_user(tag, role="artist", admin_role=None):
    uid = str(uuid.uuid4())
    email = f"test_it59_{tag.lower()}_{uid[:6]}@example.com"
    doc = {"id": uid, "email": email, "name": f"TEST_ {tag}", "role": role, "auth_provider": "email",
           "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
           "email_verified": True, "phone": "+919999999999", "city": "Pune"}
    if admin_role:
        doc["admin_role"] = admin_role
    MONGO.users.insert_one(doc)
    CREATED["users"].append(uid)
    return uid, email


def login(email, pw=PW):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = CREATED["users"]
    lids = [d["id"] for d in MONGO.talent_listings.find({"user_id": {"$in": ids}}, {"id": 1})]
    MONGO.talent.delete_many({"$or": [{"listing_id": {"$in": lids}}, {"user_id": {"$in": ids}}]})
    MONGO.talent_listings.delete_many({"user_id": {"$in": ids}})
    MONGO.dist_report_requests.delete_many({"artist_id": {"$in": ids}})
    MONGO.free_service_requests.delete_many({"id": {"$in": CREATED["rels"]}})
    MONGO.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"message": {"$regex": CITY}}, {"title": {"$regex": "TEST_ "}}, {"message": {"$regex": "TEST_ "}}]})
    MONGO.notification_log.delete_many({"user_id": {"$in": ids}})
    MONGO.users.delete_many({"id": {"$in": ids}})
    MONGO.settings.delete_one({"id": "distribution_report_rules", "lock_months": 3, "repeat_days": 30})


@pytest.fixture(scope="module")
def admin_h():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def a1():
    uid, email = _mk_user("A1")
    return uid, login(email)


@pytest.fixture(scope="module")
def a2():
    uid, email = _mk_user("A2")
    return uid, login(email)


def _form(**kw):
    f = {"roles": ["lyricist", "model"], "display_name": "TEST_ Listing", "city": CITY, "languages": ["Hindi"],
         "about": "about me", "links": ["https://instagram.com/x"], "contact_preference": "ask_each_time", "accept_terms": True}
    f.update(kw)
    return f


# ---------- Talent listing ----------
class TestTalentListing:
    def test_initial_not_listed(self, a1):
        r = requests.get(f"{API}/artist/my-talent-listing", headers=a1[1])
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "not_listed" and d["is_live"] is False
        assert d["form"]["display_name"] == "TEST_ A1"

    @pytest.mark.parametrize("kw,frag", [
        ({"roles": []}, "at least one"), ({"roles": ["dancer"]}, "at least one"), ({"city": "  "}, "city"),
        ({"links": [f"https://a.com/{i}" for i in range(6)]}, "5 links"), ({"links": ["ftp://x"]}, "https"),
        ({"accept_terms": False}, "18"), ({"contact_preference": "bogus"}, "reach"),
    ])
    def test_validation(self, a1, kw, frag):
        r = requests.put(f"{API}/artist/my-talent-listing", headers=a1[1], json=_form(**kw))
        assert r.status_code == 400, r.text
        assert frag.lower() in r.json()["detail"].lower()

    def test_photo_rules(self, a1):
        bad = requests.post(f"{API}/artist/my-talent-listing/photo", headers=a1[1], files={"file": ("x.gif", b"GIF89a", "image/gif")})
        assert bad.status_code == 400
        big = requests.post(f"{API}/artist/my-talent-listing/photo", headers=a1[1], files={"file": ("x.jpg", b"0" * (5 * 1024 * 1024 + 10), "image/jpeg")})
        assert big.status_code == 400
        ok = requests.post(f"{API}/artist/my-talent-listing/photo", headers=a1[1], files={"file": ("p.png", PNG, "image/png")})
        assert ok.status_code == 200
        g = requests.get(f"{API}/artist/my-talent-listing", headers=a1[1]).json()
        assert g["has_photo"] is True and g["status"] == "not_listed"  # draft
        assert requests.get(f"{API}/artist/my-talent-listing/photo", headers=a1[1]).content == PNG

    def test_submit_and_queue(self, a1, admin_h):
        r = requests.put(f"{API}/artist/my-talent-listing", headers=a1[1], json=_form())
        assert r.status_code == 200 and r.json()["status"] == "under_review"
        q = requests.get(f"{API}/admin/talent-listings?status=submitted", headers=admin_h).json()
        mine = [x for x in q if x["user_id"] == a1[0]]
        assert len(mine) == 1 and mine[0]["roles"] == ["model", "lyricist"]
        assert requests.get(f"{API}/admin/talent-listings/{mine[0]['id']}/photo", headers=admin_h).status_code == 200

    def test_artist_cannot_access_queue(self, a1):
        assert requests.get(f"{API}/admin/talent-listings", headers=a1[1]).status_code == 403

    def test_finance_admin_forbidden(self):
        _, email = _mk_user("Fin", role="admin", admin_role="finance")
        h = login(email)
        assert requests.get(f"{API}/admin/talent-listings", headers=h).status_code == 403
        assert requests.get(f"{API}/admin/distribution/report-requests", headers=h).status_code == 403

    def test_decline_needs_reason_then_shows(self, a1, admin_h):
        lid = MONGO.talent_listings.find_one({"user_id": a1[0]})["id"]
        assert requests.post(f"{API}/admin/talent-listings/{lid}/decline", headers=admin_h, json={"reason": " "}).status_code == 400
        assert requests.post(f"{API}/admin/talent-listings/{lid}/decline", headers=admin_h, json={"reason": "TEST_ fix photo"}).status_code == 200
        d = requests.get(f"{API}/artist/my-talent-listing", headers=a1[1]).json()
        assert d["status"] == "needs_changes" and d["decline_reason"] == "TEST_ fix photo"
        # cannot approve a declined listing
        assert requests.post(f"{API}/admin/talent-listings/{lid}/approve", headers=admin_h).status_code == 404

    def test_resubmit_approve_publish(self, a1, a2, admin_h):
        assert requests.put(f"{API}/artist/my-talent-listing", headers=a1[1], json=_form()).json()["status"] == "under_review"
        lid = MONGO.talent_listings.find_one({"user_id": a1[0]})["id"]
        assert requests.post(f"{API}/admin/talent-listings/{lid}/approve", headers=admin_h).status_code == 200
        d = requests.get(f"{API}/artist/my-talent-listing", headers=a1[1]).json()
        assert d["status"] == "live" and d["is_live"] is True and d["decline_reason"] is None
        assert MONGO.talent.count_documents({"listing_id": lid, "status": "live"}) == 2
        res = requests.get(f"{API}/talent", headers=a2[1], params={"category": "lyricist", "city": CITY.lower()}).json()
        assert len(res) == 1 and res[0]["name"] == "TEST_ Listing" and res[0]["instagram"] == "https://instagram.com/x"
        assert "photo_storage_key" not in res[0] and "contact_preference" not in res[0]
        assert res[0]["photo_url"] == f"/api/talent-photo/{res[0]['id']}"
        assert requests.get(f"{BASE_URL}{res[0]['photo_url']}", headers=a2[1]).status_code == 200
        assert len(requests.get(f"{API}/talent", headers=a2[1], params={"category": "model", "city": CITY}).json()) == 1

    def test_edit_live_keeps_public_version(self, a1, a2, admin_h):
        r = requests.put(f"{API}/artist/my-talent-listing", headers=a1[1], json=_form(roles=["lyricist"], display_name="TEST_ Renamed"))
        assert r.json()["status"] == "under_review" and r.json()["is_live"] is True
        res = requests.get(f"{API}/talent", headers=a2[1], params={"category": "lyricist", "city": CITY}).json()
        assert len(res) == 1 and res[0]["name"] == "TEST_ Listing"
        assert len(requests.get(f"{API}/talent", headers=a2[1], params={"category": "model", "city": CITY}).json()) == 1
        lid = MONGO.talent_listings.find_one({"user_id": a1[0]})["id"]
        old_id = res[0]["id"]
        assert requests.post(f"{API}/admin/talent-listings/{lid}/approve", headers=admin_h).status_code == 200
        res = requests.get(f"{API}/talent", headers=a2[1], params={"category": "lyricist", "city": CITY}).json()
        assert len(res) == 1 and res[0]["name"] == "TEST_ Renamed" and res[0]["id"] == old_id
        assert requests.get(f"{API}/talent", headers=a2[1], params={"category": "model", "city": CITY}).json() == []
        assert MONGO.talent.count_documents({"listing_id": lid}) == 1

    def test_remove_listing(self, a1, a2):
        r = requests.post(f"{API}/artist/my-talent-listing/remove", headers=a1[1])
        assert r.status_code == 200 and r.json()["status"] == "not_listed" and r.json()["is_live"] is False
        assert requests.get(f"{API}/talent", headers=a2[1], params={"category": "lyricist", "city": CITY}).json() == []

    def test_remove_without_listing_404(self, a2):
        assert requests.post(f"{API}/artist/my-talent-listing/remove", headers=a2[1]).status_code == 404


# ---------- Distribution report requests ----------
def _mk_rel(artist_id, live_date, status="live"):
    rid = str(uuid.uuid4())
    MONGO.free_service_requests.insert_one({"id": rid, "request_type": "distribution", "artist_id": artist_id, "dist_status": status,
                                            "live_date": live_date, "payload": {"song_title": f"TEST_ Song {rid[:4]}"},
                                            "created_at": "2025-01-01T00:00:00+00:00", "status": "approved"})
    CREATED["rels"].append(rid)
    return rid


def _add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            pass


class TestDistReports:
    def test_rules_validation(self, admin_h):
        g = requests.get(f"{API}/admin/distribution/report-rules", headers=admin_h)
        assert g.status_code == 200 and g.json() == {"lock_months": 3, "repeat_days": 30}
        for body in ({"lock_months": 0, "repeat_days": 30}, {"lock_months": 25, "repeat_days": 30}, {"lock_months": 3, "repeat_days": -1}, {"lock_months": 3, "repeat_days": 366}):
            assert requests.put(f"{API}/admin/distribution/report-rules", headers=admin_h, json=body).status_code == 400
        assert requests.put(f"{API}/admin/distribution/report-rules", headers=admin_h, json={"lock_months": 3, "repeat_days": 30}).status_code == 200

    def test_locked_state(self, a1):
        today = datetime.now(IST).date()
        live = today - timedelta(days=20)
        rid = _mk_rel(a1[0], live.isoformat())
        s = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1]).json()
        assert s["rules"]["lock_months"] == 3
        st = s["states"][rid]
        assert st["state"] == "locked" and st["available_from"] == _add_months(live, 3).isoformat()
        r = requests.post(f"{API}/artist/distribution/requests/{rid}/report-request", headers=a1[1])
        assert r.status_code == 400

    def test_no_live_date(self, a1):
        rid = _mk_rel(a1[0], None, status="submitted")
        st = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1]).json()["states"][rid]
        assert st["state"] == "no_live_date"

    def test_full_flow(self, a1, a2, admin_h):
        rid = _mk_rel(a1[0], "2025-01-10")
        st = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1]).json()["states"][rid]
        assert st["state"] == "available"
        # other artist can't request on my release
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/report-request", headers=a2[1]).status_code == 404
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/report-request", headers=a1[1]).status_code == 200
        again = requests.post(f"{API}/artist/distribution/requests/{rid}/report-request", headers=a1[1])
        assert again.status_code in (400, 409)
        st = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1]).json()["states"][rid]
        assert st["state"] == "requested" and st["open"]["status"] == "requested"
        q = [x for x in requests.get(f"{API}/admin/distribution/report-requests", headers=admin_h).json() if x["release_id"] == rid]
        assert len(q) == 1 and q[0]["song_title"].startswith("TEST_ Song")
        qid = q[0]["id"]
        assert MONGO.notifications.count_documents({"event": "admin_distribution_report_request", "title": {"$regex": q[0]["song_title"]}}) >= 1
        team = requests.get(f"{API}/admin/distribution/report-team", headers=admin_h).json()
        assert any(x["name"] for x in team)
        p = requests.patch(f"{API}/admin/distribution/report-requests/{qid}", headers=admin_h, json={"status": "in_progress", "assignee_id": team[0]["id"], "notes": "TEST_ note"})
        assert p.status_code == 200
        assert requests.patch(f"{API}/admin/distribution/report-requests/{qid}", headers=admin_h, json={"status": "delivered"}).status_code == 400
        d = MONGO.dist_report_requests.find_one({"id": qid})
        assert d["status"] == "in_progress" and d["notes"] == "TEST_ note" and d["assignee_id"] == team[0]["id"]
        assert requests.post(f"{API}/admin/distribution/report-requests/{qid}/file", headers=admin_h, files={"file": ("r.txt", b"x", "text/plain")}).status_code == 400
        up = requests.post(f"{API}/admin/distribution/report-requests/{qid}/file", headers=admin_h, files={"file": ("TEST_report.pdf", b"%PDF-1.4 test", "application/pdf")})
        assert up.status_code == 200
        f = requests.get(f"{API}/artist/distribution/report-requests/{qid}/file", headers=a1[1])
        assert f.status_code == 200 and f.content == b"%PDF-1.4 test" and "TEST_report.pdf" in f.headers.get("content-disposition", "")
        assert requests.get(f"{API}/artist/distribution/report-requests/{qid}/file", headers=a2[1]).status_code == 404
        assert MONGO.notifications.count_documents({"user_id": a1[0], "event": "distribution_report_ready"}) >= 1
        st = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1]).json()["states"][rid]
        today = datetime.now(IST).date()
        assert st["state"] == "locked" and st["available_from"] == (today + timedelta(days=30)).isoformat()
        assert len(st["reports"]) == 1 and "file_key" not in st["reports"][0]
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/report-request", headers=a1[1]).status_code == 400

    def test_admin_live_date_patch(self, a1, admin_h):
        rid = _mk_rel(a1[0], None, status="processing")
        r = requests.patch(f"{API}/admin/distribution/requests/{rid}", headers=admin_h, json={"live_date": "2025-02-01"})
        assert r.status_code == 200, r.text
        assert MONGO.free_service_requests.find_one({"id": rid})["live_date"] == "2025-02-01"
        assert requests.patch(f"{API}/admin/distribution/requests/{rid}", headers=admin_h, json={"live_date": "bad"}).status_code == 400
        rid2 = _mk_rel(a1[0], None, status="processing")
        r = requests.patch(f"{API}/admin/distribution/requests/{rid2}", headers=admin_h, json={"dist_status": "live"})
        assert r.status_code == 200, r.text
        assert MONGO.free_service_requests.find_one({"id": rid2})["live_date"] == datetime.now(IST).date().isoformat()

    def test_live_date_datetime_string_does_not_break_states(self, a1, admin_h):
        rid = _mk_rel(a1[0], None, status="processing")
        r = requests.patch(f"{API}/admin/distribution/requests/{rid}", headers=admin_h, json={"live_date": "2025-02-01T10:00:00"})
        s = requests.get(f"{API}/artist/distribution/report-states", headers=a1[1])
        MONGO.free_service_requests.delete_one({"id": rid})
        assert s.status_code == 200, f"patch={r.status_code} stored datetime live_date breaks report-states: {s.status_code}"
