# Iteration 75: admin RBAC (owner/team/finance), approval queue, suspend, record history, export log, secrets scrub,
# distribution release-date tones, stores bulk/mark-live/paste/include, store-list setting, one live notification.
import json
import os
import re
import subprocess
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL=")][0]
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"
ENV = {l.split("=", 1)[0]: l.split("=", 1)[1].strip().strip('"') for l in open("/app/backend/.env") if "=" in l}
DB = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
SEED = json.load(open("/tmp/seed75.json"))
R = SEED["releases"]


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def H(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def owner():
    return login("crossmediapromotion@gmail.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def team():
    return login("test_team@example.com", "Team@12345")


@pytest.fixture(scope="module")
def fin():
    return login("test_finance@example.com", "Team@12345")


# --- RBAC team member
class TestTeamRBAC:
    @pytest.mark.parametrize("path", ["admin/team", "admin/approvals", "admin/audit-log", "admin/finance/summary"])
    def test_team_get_forbidden(self, team, path):
        r = requests.get(f"{API}/{path}", headers=H(team))
        assert r.status_code == 403, (path, r.status_code, r.text[:200])

    def test_team_owner_only_mutations(self, team):
        for m, p in [("PUT", "admin/site-settings"), ("PUT", "admin/credit-rates"), ("DELETE", f"admin/distribution/requests/{R['10']}"),
                     ("PUT", "admin/distribution/stores")]:
            r = requests.request(m, f"{API}/{p}", headers=H(team), json={"stores": []})
            assert r.status_code == 403, (m, p, r.status_code, r.text[:200])
            assert r.json()["detail"] == "Only the Owner can do this.", (p, r.json())

    def test_team_dist_list_ok(self, team):
        r = requests.get(f"{API}/admin/distribution/requests", headers=H(team))
        assert r.status_code == 200 and isinstance(r.json(), list)

    def test_me_access(self, team):
        a = requests.get(f"{API}/admin/me/access", headers=H(team)).json()
        assert a["role"] == "team_member" and a["owner"] is False and "distribution" in a["edit"] and "products" not in a["view"]


# --- Finance read-only
class TestFinance:
    def test_finance_reads(self, fin):
        for p in ["admin/distribution/requests", "admin/distribution/stores"]:
            assert requests.get(f"{API}/{p}", headers=H(fin)).status_code == 200, p

    def test_finance_mutation_readonly(self, fin):
        r = requests.post(f"{API}/admin/distribution/requests/{R['10']}/stores/bulk", headers=H(fin), json={"status": "in_review"})
        assert r.status_code == 403 and r.json()["detail"] == "Read-only for Finance.", r.text


# --- Approval queue
class TestApprovals:
    def test_queue_and_decline(self, team, owner):
        rid = R["-2"]
        r = requests.post(f"{API}/admin/free-services/requests/{rid}/refund", headers=H(team), json={"reason": "TEST_it75"})
        assert r.status_code == 202 and r.json().get("queued") is True, r.text
        r404 = requests.post(f"{API}/admin/payout-requests/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/approve", headers=H(team), json={})
        assert r404.status_code == 404, r404.text
        acc = requests.get(f"{API}/admin/me/access", headers=H(owner)).json()
        assert acc["pending_approvals"] >= 1
        pend = requests.get(f"{API}/admin/approvals", headers=H(owner)).json()["pending"]
        mine = [a for a in pend if a["path"] == f"free-services/requests/{rid}/refund"]
        assert mine and mine[0]["requested_by_name"] == "TEST Priya" and mine[0]["kind"] == "refunds"
        aid = mine[0]["id"]
        r = requests.post(f"{API}/admin/approvals/{aid}/decide", headers=H(owner), json={"approve": False, "reason": ""})
        assert r.status_code == 400
        r = requests.post(f"{API}/admin/approvals/{aid}/decide", headers=H(owner), json={"approve": False, "reason": "TEST_it75 not needed"})
        assert r.status_code == 200 and r.json()["status"] == "declined"
        m = requests.get(f"{API}/admin/approvals/mine", headers=H(team)).json()
        got = [a for a in m if a["id"] == aid]
        assert got and got[0]["status"] == "declined" and got[0]["reason"] == "TEST_it75 not needed"
        DB.owner_approvals.delete_one({"id": aid})


# --- Team screen + exports + secrets
class TestTeamScreen:
    def test_team_payload(self, owner):
        d = requests.get(f"{API}/admin/team", headers=H(owner)).json()
        assert {"admins", "invites", "exports", "roles"} <= set(d)
        t = next(a for a in d["admins"] if a["email"] == "test_team@example.com")
        assert "actions_this_month" in t and "last_login_at" in t

    def test_invite_role_validation(self, owner):
        r = requests.post(f"{API}/admin/team/invite", headers=H(owner), json={"email": "x@example.com", "name": "X", "admin_role": "owner", "origin_url": BASE_URL})
        assert r.status_code == 400

    def test_export_logged_and_date_format(self, owner):
        r = requests.get(f"{API}/admin/distribution/requests/{R['10']}/export.csv", headers=H(owner))
        assert r.status_code == 200
        rd = date.fromisoformat((date.today() + timedelta(days=10)).isoformat())
        row = [l for l in r.text.splitlines() if l.startswith("release_date")][0]
        assert re.search(r"\d{1,2} [A-Z][a-z]{2} \d{4}", row), row
        ex = requests.get(f"{API}/admin/team", headers=H(owner)).json()["exports"]
        assert ex and ex[0]["path"].endswith("export.csv") and ex[0]["by_name"] and isinstance(ex[0]["records"], int)
        print("export records counted:", ex[0]["records"])

    def test_no_secrets(self, owner):
        secrets = [v for k, v in ENV.items() if re.search(r"SECRET|KEY|TOKEN|PASSWORD|PRIVATE", k) and len(v) >= 8]
        for p in ["admin/payments/mode", "admin/site-settings", "admin/team"]:
            r = requests.get(f"{API}/{p}", headers=H(owner))
            assert r.status_code == 200, p
            for s in secrets:
                assert s not in r.text, f"secret leaked in {p}"


# --- Release date tones
class TestReleaseTones:
    def test_tones(self, owner):
        rows = {x["id"]: x for x in requests.get(f"{API}/admin/distribution/requests", headers=H(owner)).json()}
        exp = {"10": "normal", "5": "amber", "1": "red", "-2": "overdue"}
        for k, t in exp.items():
            ri = rows[R[k]]["release_info"]
            assert ri.get("tone") == ("live" if rows[R[k]].get("dist_status") == "live" else t), (k, ri)
        print(rows[R["10"]]["release_info"])


# --- Stores
class TestStores:
    def test_bulk(self, team):
        r = requests.post(f"{API}/admin/distribution/requests/{R['5']}/stores/bulk", headers=H(team), json={"status": "delivered"})
        assert r.status_code == 200
        assert all(p["status"] == "delivered" for p in r.json()["payload"]["platforms"])
        h = requests.get(f"{API}/admin/history", params={"ids": R["5"]}, headers=H(team)).json()
        assert h and h[0]["by_name"] == "TEST Priya" and h[0]["action"] == "All stores set", h[:1]

    def test_mark_live_early_confirm(self, owner):
        rid = R["10"]
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/mark-live", headers=H(owner), json={})
        assert r.status_code == 409
        msg = r.json()["detail"]["message"]
        assert "ten days away. Mark it live anyway?" in msg and re.search(r"\d{1,2} [A-Z][a-z]{2} \d{4}", msg), msg
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/mark-live", headers=H(owner), json={"confirm_early": True})
        assert r.status_code == 200
        d = r.json()
        assert d["dist_status"] == "live" and d["live_date"] and all(p["status"] == "live" for p in d["payload"]["platforms"] if not p.get("excluded"))

    def test_paste_links_and_single_notification(self, owner):
        rid = R["10"]
        txt = "\n".join(["https://open.spotify.com/track/abc", "https://music.apple.com/in/album/x", "https://music.youtube.com/watch?v=1",
                         "https://www.jiosaavn.com/song/x", "https://gaana.com/song/x", "https://example.org/unknown"])
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/store-links", headers=H(owner), json={"text": txt})
        assert r.status_code == 200
        d = r.json()
        assert {m["key"] for m in d["matched"]} == {"spotify", "apple_music", "youtube_music", "jiosaavn", "gaana"}
        assert d["unmatched"] == ["https://example.org/unknown"]
        requests.patch(f"{API}/admin/distribution/requests/{rid}", headers=H(owner), json={"dist_status": "live", "confirm_early": True})
        n = DB.notifications.count_documents({"user_id": SEED["artist_id"], "title": {"$regex": "is live\\.$"}})
        print("live notifications:", n, list(DB.notifications.find({"user_id": SEED["artist_id"]}, {"_id": 0, "title": 1, "kind": 1, "type": 1})))
        assert n == 1

    def test_slipped_per_store(self, owner):
        rid = R["10"]
        r = requests.put(f"{API}/admin/free-services/requests/{rid}/platform", headers=H(owner), json={"key": "spotify", "status": "in_review"})
        assert r.status_code == 200, r.text
        doc = DB.free_service_requests.find_one({"id": rid})
        sp = next(p for p in doc["payload"]["platforms"] if p["key"] == "spotify")
        assert sp.get("slipped"), sp

    def test_include_toggle(self, owner):
        rid = R["1"]
        r = requests.put(f"{API}/admin/distribution/requests/{rid}/stores/gaana/include", headers=H(owner), json={"included": False})
        assert r.status_code == 200
        g = next(p for p in r.json()["payload"]["platforms"] if p["key"] == "gaana")
        assert g["excluded"] is True
        r = requests.put(f"{API}/admin/distribution/requests/{rid}/stores/gaana/include", headers=H(owner), json={"included": True})
        assert next(p for p in r.json()["payload"]["platforms"] if p["key"] == "gaana")["excluded"] is False

    def test_store_list_owner_save(self, owner):
        cur = requests.get(f"{API}/admin/distribution/stores", headers=H(owner)).json()["stores"]
        r = requests.put(f"{API}/admin/distribution/stores", headers=H(owner), json={"stores": cur})
        assert r.status_code == 200 and len(r.json()["stores"]) == len(cur)


# --- Suspend (run last)
class TestZSuspend:
    def test_suspend_flow(self, owner):
        t_old = login("test_team@example.com", "Team@12345")
        uid_ = DB.users.find_one({"email": "test_team@example.com"})["id"]
        assert requests.post(f"{API}/admin/team/{uid_}/suspend", headers=H(owner)).status_code == 200
        try:
            assert requests.get(f"{API}/admin/me/access", headers=H(t_old)).status_code == 401
            assert requests.get(f"{API}/auth/me", headers=H(t_old)).status_code == 401
            r = requests.post(f"{API}/auth/login", json={"email": "test_team@example.com", "password": "Team@12345"})
            assert r.status_code in (401, 403) and "suspended" in r.text.lower(), r.text
        finally:
            assert requests.post(f"{API}/admin/team/{uid_}/reactivate", headers=H(owner)).status_code == 200
        assert requests.get(f"{API}/admin/me/access", headers=H(t_old)).status_code == 401
        import time
        time.sleep(1.5)
        t_new = login("test_team@example.com", "Team@12345")
        assert requests.get(f"{API}/admin/me/access", headers=H(t_new)).status_code == 200
