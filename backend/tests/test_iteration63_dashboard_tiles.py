# Iteration 63: Admin dashboard clickable tiles — stats counts must match the filtered destination lists; audit-log owner-only.
import os
import uuid
from datetime import datetime, timezone, timedelta

import bcrypt
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]


@pytest.fixture(scope="module")
def H():
    r = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def seeded():
    now = datetime.now(timezone.utc).isoformat()
    ids = [f"TEST_camp_{uuid.uuid4().hex[:8]}", f"TEST_camp_{uuid.uuid4().hex[:8]}"]
    mdb.campaigns.insert_many([
        {"id": ids[0], "status": "pending_review", "artist_name": "TEST_artist", "brief": {"song_name": "TEST_Pending Song"}, "deliveries": [], "drafts": [], "addons": [], "total_credits": 10, "created_at": now},
        {"id": ids[1], "status": "approved", "artist_name": "TEST_artist", "brief": {"song_name": "TEST_Approved Song"}, "deliveries": [], "drafts": [], "addons": [], "total_credits": 20, "created_at": now},
    ])
    yield ids
    mdb.campaigns.delete_many({"id": {"$in": ids}})


def _stats(H):
    r = requests.get(f"{BASE_URL}/api/admin/stats", headers=H)
    assert r.status_code == 200
    return r.json()


class TestStatsMatchLists:
    def test_stats_keys(self, H):
        s = _stats(H)
        for k in ["pending_campaigns", "total_campaigns", "total_influencers", "active_influencers", "total_pages", "open_queries",
                  "withdrawal_requests", "total_artists", "total_creators", "total_enterprises", "call_requests", "proposals", "creators_need_recheck"]:
            assert isinstance(s[k], int), k

    def test_campaigns_pending_and_total(self, H, seeded):
        s = _stats(H)
        assert s["pending_campaigns"] >= 1 and s["total_campaigns"] >= 2
        lst = requests.get(f"{BASE_URL}/api/campaigns", headers=H).json()
        assert len(lst) == s["total_campaigns"]
        pend = [c for c in lst if c["status"] == "pending_review"]
        assert len(pend) == s["pending_campaigns"]
        assert seeded[0] in [c["id"] for c in pend]
        assert seeded[1] not in [c["id"] for c in pend]

    def test_influencers(self, H):
        s = _stats(H)
        lst = requests.get(f"{BASE_URL}/api/admin/influencers", headers=H).json()
        lst = lst if isinstance(lst, list) else lst.get("items", [])
        assert len(lst) == s["total_influencers"]
        assert len([i for i in lst if i.get("status") == "active"]) == s["active_influencers"]
        assert len([i for i in lst if i.get("needs_recheck")]) == s["creators_need_recheck"]

    def test_pages(self, H):
        s = _stats(H)
        assert len(requests.get(f"{BASE_URL}/api/admin/pages-packages", headers=H).json()) == s["total_pages"]

    def test_open_queries(self, H):
        s = _stats(H)
        r = requests.get(f"{BASE_URL}/api/admin/support-queries?status=open", headers=H)
        assert r.status_code == 200 and len(r.json()) == s["open_queries"]

    def test_withdrawals_pending(self, H):
        s = _stats(H)
        r = requests.get(f"{BASE_URL}/api/admin/payout-requests?status=pending", headers=H)
        assert r.status_code == 200
        d = r.json()
        assert len(d["requests"]) == s["withdrawal_requests"] == d["pending"]

    @pytest.mark.parametrize("role,key", [("artist", "total_artists"), ("creator", "total_creators"), ("enterprise", "total_enterprises")])
    def test_users_by_role(self, H, role, key):
        s = _stats(H)
        r = requests.get(f"{BASE_URL}/api/admin/users?role={role}", headers=H)
        assert r.status_code == 200
        assert all(u["role"] == role for u in r.json())
        assert len(r.json()) == s[key]

    def test_call_requests_new(self, H):
        s = _stats(H)
        r = requests.get(f"{BASE_URL}/api/admin/call-requests?status=New", headers=H)
        assert r.status_code == 200, r.text
        assert len(r.json()["items"]) == s["call_requests"]

    def test_proposals_new(self, H):
        s = _stats(H)
        r = requests.get(f"{BASE_URL}/api/admin/business-enquiries?status=New&kind=proposal", headers=H)
        assert r.status_code == 200
        items = r.json()["items"]
        assert all(i.get("is_proposal") is True and i.get("status") == "New" for i in items)
        assert len(items) == s["proposals"]


class TestAuditLog:
    def test_owner_month_filter(self, H):
        m = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%Y-%m")
        r = requests.get(f"{BASE_URL}/api/admin/audit-log", params={"action": "balance_adjustment", "direction": "add", "month": m}, headers=H)
        assert r.status_code == 200
        d = r.json()
        assert isinstance(d["items"], list) and isinstance(d["actions"], list)
        assert all(i["action"] == "balance_adjustment" and i["direction"] == "add" for i in d["items"])

    def test_bad_month_400(self, H):
        r = requests.get(f"{BASE_URL}/api/admin/audit-log", params={"month": "bogus"}, headers=H)
        assert r.status_code == 400

    def test_unauth_401(self):
        assert requests.get(f"{BASE_URL}/api/admin/audit-log").status_code in (401, 403)

    def test_non_owner_admin_403(self):
        uid = f"TEST_admin_{uuid.uuid4().hex[:8]}"
        email = f"{uid.lower()}@example.com"
        pw = "Test@12345"
        mdb.users.insert_one({"id": uid, "email": email, "name": "TEST finance", "role": "admin", "admin_role": "finance", "auth_provider": "email",
                              "verification_status": "verified", "password_hash": bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode(),
                              "created_at": datetime.now(timezone.utc).isoformat()})
        try:
            r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
            assert r.status_code == 200, r.text
            h = {"Authorization": f"Bearer {r.json()['access_token']}"}
            r2 = requests.get(f"{BASE_URL}/api/admin/audit-log", headers=h)
            assert r2.status_code == 403
            assert requests.get(f"{BASE_URL}/api/admin/stats", headers=h).status_code == 200
        finally:
            mdb.users.delete_one({"id": uid})
            mdb.user_sessions.delete_many({"user_id": uid}) if "user_sessions" in mdb.list_collection_names() else None
