# Iteration 68: Creator dashboard redesign — /api/creator/dashboard, /promos, /promos.csv, feature-interest sponsored
import concurrent.futures as cf
import os
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
BASE_URL = BASE_URL.rstrip("/")


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
TAG = uuid.uuid4().hex[:6]
PW = "Test@12345"
NOW = datetime.now(timezone.utc)
S = {}
ARTIST_PHONE = "+919876500068"
ARTIST_EMAIL = f"test_it68_art_{TAG}@example.com"
OTHER_CREATOR_NAME = f"TEST_It68 OtherCreator {TAG}"


def iso(d):
    return d.isoformat()


def _login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def cleanup(ids):
    users = [ids[k] for k in ("artist", "A", "B", "US")]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.influencers.delete_many({"creator_user_id": {"$in": users}})
    mdb.campaigns.delete_many({"artist_id": ids["artist"]})
    mdb.campaign_assignments.delete_many({"creator_user_id": {"$in": users}})
    mdb.campaign_drafts.delete_many({"creator_user_id": {"$in": users}})
    mdb.creator_wallets.delete_many({"user_id": {"$in": users}})
    mdb.payout_requests.delete_many({"creator_id": {"$in": users}})
    mdb.creator_promo_serials.delete_many({"creator_id": {"$in": users}})
    mdb.feature_interest.delete_many({"user_id": {"$in": users}})
    mdb.user_sessions.delete_many({"user_id": {"$in": users}})


@pytest.fixture(scope="module", autouse=True)
def setup():
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "A", "B", "US")}
    ids.update({f"card{k}": str(uuid.uuid4()) for k in ("A", "B", "US")})

    def u(k, role, extra=None):
        e = ARTIST_EMAIL if k == "artist" else f"test_it68_{k.lower()}_{TAG}@example.com"
        return {"id": ids[k], "email": e, "email_norm": e, "name": f"TEST_It68 {k} {TAG}" if k != "B" else OTHER_CREATOR_NAME, "role": role,
                "auth_provider": "email", "password_hash": h, "verification_status": "verified", "approval_status": "approved",
                "created_at": iso(NOW - timedelta(days=200)), **(extra or {})}
    mdb.users.insert_many([u("artist", "artist", {"phone": ARTIST_PHONE, "whatsapp": ARTIST_PHONE}),
                           u("A", "creator", {"country": "IN"}), u("B", "creator", {"country": "IN"}), u("US", "creator", {"country": "US"})])
    for k in ("A", "B", "US"):
        mdb.influencers.insert_one({"id": ids[f"card{k}"], "name": f"TEST_It68 Card{k} {TAG}", "username": f"test_it68_{k}_{TAG}", "status": "active",
                                    "availability": "available", "cost_inr": 3000, "followers": 15000, "platform": "Instagram",
                                    "creator_user_id": ids[k], "created_at": iso(NOW)})
    S["ids"] = ids
    S["emails"] = {k: f"test_it68_{k.lower()}_{TAG}@example.com" for k in ("A", "B", "US")}
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup(ids)


def H(k):
    if k not in S:
        S[k] = _login(S["emails"][k])
    return S[k]


def camp(card_ids, song, created, fee=3000, extra_li=None):
    cid = str(uuid.uuid4())
    li = [{"ref_id": c, "cost_inr": fee, "credits": 30, "name": "x", "kind": "influencer"} for c in card_ids] + (extra_li or [])
    mdb.campaigns.insert_one({"id": cid, "artist_id": S["ids"]["artist"], "brief": {"song_name": song}, "created_at": iso(created),
                              "line_items": li, "total_credits": 999, "budget_inr": 99999, "status": "active"})
    return cid


# --- Empty creator: no fake data
def test_01_empty_creator_dashboard():
    r = requests.get(f"{BASE_URL}/api/creator/dashboard", headers=H("A"))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["stats"]["completed"] == 0 and d["stats"]["requests"] == 0 and d["stats"]["on_time"] == 0
    assert d["stats"]["not_completed"] == {"declined": None, "expired": None, "cancelled": 0, "removed": 0}
    assert d["chart"] is None and d["has_promos"] is False and d["pending"] == []
    assert d["money"]["total"] == 0 and d["money"]["currency"] == "INR"
    assert d["gate"]["needed"] == 5 and d["gate"]["count"] == 0
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("A")).json()
    assert p["total"] == 0 and p["rows"] == []


def test_02_periods_and_invalid():
    for p in ("day", "week", "month", "year"):
        r = requests.get(f"{BASE_URL}/api/creator/dashboard", params={"period": p}, headers=H("A"))
        assert r.status_code == 200 and r.json()["period"] == p
    assert requests.get(f"{BASE_URL}/api/creator/dashboard", params={"period": "decade"}, headers=H("A")).status_code == 400


def test_03_sponsor_interest_persists_and_count():
    admin = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    c0 = requests.get(f"{BASE_URL}/api/admin/feature-interest/sponsored", headers=admin).json()["count"]
    for _ in range(2):  # idempotent
        assert requests.post(f"{BASE_URL}/api/creator/feature-interest/sponsored", headers=H("A")).json() == {"ok": True}
    assert requests.get(f"{BASE_URL}/api/creator/dashboard", headers=H("A")).json()["sponsor_interest"] is True
    c1 = requests.get(f"{BASE_URL}/api/admin/feature-interest/sponsored", headers=admin).json()["count"]
    assert c1 == c0 + 1
    assert requests.get(f"{BASE_URL}/api/admin/feature-interest/sponsored", headers=H("A")).status_code in (401, 403)
    assert requests.post(f"{BASE_URL}/api/creator/feature-interest/sponsored").status_code in (401, 403)


# --- Seed 3 campaigns across 3 months
def test_04_seed_and_serials():
    ids = S["ids"]
    cA = ids["cardA"]
    c1 = camp([cA], f"TEST_It68 Old Song {TAG}", NOW - timedelta(days=70), extra_li=[{"ref_id": ids["cardB"], "cost_inr": 5000, "name": OTHER_CREATOR_NAME}])
    c2 = camp([cA], f"TEST_It68 Mid Song {TAG}", NOW - timedelta(days=40))
    c3 = camp([cA], f"TEST_It68 New Song {TAG}", NOW - timedelta(days=5))
    S["c"] = [c1, c2, c3]
    # c1: verified, scheduled final 1500 in future
    mdb.campaign_assignments.insert_one({"id": str(uuid.uuid4()), "campaign_id": c1, "channel_id": None, "creator_user_id": ids["A"], "influencer_id": cA,
                                         "status": "accepted", "accepted_at": iso(NOW - timedelta(days=69))})
    mdb.campaign_drafts.insert_one({"id": str(uuid.uuid4()), "campaign_id": c1, "channel_id": None, "creator_user_id": ids["A"], "influencer_id": cA,
                                    "status": "approved", "submitted_at": iso(NOW - timedelta(days=68)), "approved_at": iso(NOW - timedelta(days=67)),
                                    "agreed_fee_inr": 3000, "final_status": "scheduled", "final_inr": 1500, "final_available_at": iso(NOW + timedelta(days=10)),
                                    "live": {"status": "verified", "url": "https://instagram.com/p/test68", "posted_at": iso(NOW - timedelta(days=66, hours=1)),
                                             "submitted_at": iso(NOW - timedelta(days=66)), "verified_at": iso(NOW - timedelta(days=5))},
                                    "created_at": iso(NOW - timedelta(days=68))})
    # c2: approved draft awaiting live link
    mdb.campaign_assignments.insert_one({"id": str(uuid.uuid4()), "campaign_id": c2, "channel_id": None, "creator_user_id": ids["A"], "influencer_id": cA,
                                         "status": "accepted", "accepted_at": iso(NOW - timedelta(days=3))})
    mdb.campaign_drafts.insert_one({"id": str(uuid.uuid4()), "campaign_id": c2, "channel_id": None, "creator_user_id": ids["A"], "influencer_id": cA,
                                    "status": "approved", "submitted_at": iso(NOW - timedelta(days=2)), "approved_at": iso(NOW - timedelta(hours=5)),
                                    "agreed_fee_inr": 3000, "created_at": iso(NOW - timedelta(days=2))})
    # c3: requested (nothing)
    mdb.creator_wallets.update_one({"user_id": ids["A"]}, {"$set": {"currency": "INR", "earnings_local": 1500.0, "bonus_local": 250.0,
                                                                    "earnings_processing_local": 0, "bonus_processing_local": 0}}, upsert=True)
    mdb.payout_requests.insert_one({"id": str(uuid.uuid4()), "creator_id": ids["A"], "status": "paid", "amount_local": 2000.0, "amount_inr": 2000.0,
                                    "currency": "INR", "created_at": iso(NOW - timedelta(days=20))})
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("A")).json()
    assert p["total"] == 3
    by = {x["campaign_id"]: x for x in p["rows"]}
    assert [by[c]["n"] for c in (c1, c2, c3)] == [1, 2, 3]
    assert [x["n"] for x in p["rows"]] == [3, 2, 1]  # newest first
    assert by[c1]["status"] == "verified" and by[c2]["status"] == "approved" and by[c3]["status"] == "requested"
    assert by[c1]["link"] == "https://instagram.com/p/test68" and by[c2]["link"] is None
    assert all(x["amount"] == 3000 and x["currency"] == "INR" for x in p["rows"])
    # reload stability
    p2 = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("A")).json()
    assert {x["campaign_id"]: x["n"] for x in p2["rows"]} == {x["campaign_id"]: x["n"] for x in p["rows"]}


def test_05_new_campaign_gets_next_serial():
    c4 = camp([S["ids"]["cardA"]], f"TEST_It68 Fourth Song {TAG}", NOW - timedelta(days=1))
    S["c"].append(c4)
    rows = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("A")).json()["rows"]
    by = {x["campaign_id"]: x["n"] for x in rows}
    assert by[c4] == 4 and [by[c] for c in S["c"][:3]] == [1, 2, 3]
    assert mdb.creator_promo_serials.count_documents({"creator_id": S["ids"]["A"]}) == 4


def test_06_dashboard_pending_hold_reconcile_chart():
    d = requests.get(f"{BASE_URL}/api/creator/dashboard", headers=H("A")).json()
    c1, c2, c3, c4 = S["c"]
    pend = {x["campaign_id"]: x for x in d["pending"]}
    assert set(pend) == {c2, c3, c4}
    assert pend[c2]["status"] == "approved" and pend[c2]["due_at"] and pend[c2]["due_kind"] == "live"
    m = d["money"]
    assert len(m["hold_items"]) == 1
    h = m["hold_items"][0]
    assert h["amount"] == 1500 and h["n"] == 1 and h["releases_at"] and "15 days" in h["reason"]
    assert m["on_hold"] == 1500 and m["available"] == 1750 and m["withdrawn"] == 2000
    assert m["total"] == round(m["withdrawn"] + m["available"] + m["on_hold"], 2) == 5250
    assert d["chart"] is not None and len(d["chart"]) == 6
    assert sum(x["count"] for x in d["chart"]) == 1
    assert d["stats"]["completed"] == 1 and d["stats"]["on_time"] == 1
    assert d["stats"]["requests"] >= 2


def _walk(o, keys, vals):
    if isinstance(o, dict):
        for k, v in o.items():
            assert k not in keys, f"forbidden key {k}"
            _walk(v, keys, vals)
    elif isinstance(o, list):
        for v in o:
            _walk(v, keys, vals)
    elif isinstance(o, str):
        for v in vals:
            assert v not in o, f"forbidden value {v}"


def test_07_server_side_stripping():
    keys = {"line_items", "credits", "total_credits", "budget_inr", "phone", "email", "whatsapp", "_a", "_d", "_id"}
    vals = [ARTIST_PHONE, ARTIST_EMAIL, OTHER_CREATOR_NAME, S["ids"]["cardB"], "5000"]
    for url in ("/api/creator/dashboard", "/api/creator/dashboard/promos"):
        r = requests.get(f"{BASE_URL}{url}", headers=H("A"))
        _walk(r.json(), keys, vals)


def test_08_csv():
    r = requests.get(f"{BASE_URL}/api/creator/dashboard/promos.csv", headers=H("A"))
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    lines = r.text.strip().splitlines()
    head = lines[0].lower()
    for col in ("#", "date", "song", "artist", "status", "amount", "link"):
        assert col in head
    for bad in ("credit", "phone", "email", "budget"):
        assert bad not in head
    assert len(lines) == 5
    assert ARTIST_PHONE not in r.text and ARTIST_EMAIL not in r.text and OTHER_CREATOR_NAME not in r.text
    assert requests.get(f"{BASE_URL}/api/creator/dashboard/promos.csv").status_code in (401, 403)


def test_09_filter_search():
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"status": "approved"}, headers=H("A")).json()
    assert p["total"] == 1 and p["rows"][0]["campaign_id"] == S["c"][1]
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"q": "fourth"}, headers=H("A")).json()
    assert p["total"] == 1 and p["rows"][0]["n"] == 4
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"q": "TEST_IT68 A"}, headers=H("A")).json()  # artist name search
    assert p["total"] == 4


def test_10_paging():
    for i in range(18):
        camp([S["ids"]["cardA"]], f"TEST_It68 Bulk {i:02d} {TAG}", NOW - timedelta(hours=10 - i * 0.1))
    p1 = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"page": 1}, headers=H("A")).json()
    assert p1["total"] == 22 and len(p1["rows"]) == 20 and p1["rows"][0]["n"] == 22
    p2 = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"page": 2}, headers=H("A")).json()
    assert [x["n"] for x in p2["rows"]] == [2, 1]
    assert requests.get(f"{BASE_URL}/api/creator/dashboard/promos", params={"page": 0}, headers=H("A")).json()["page"] == 1


def test_11_other_creator_isolated():
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("B")).json()
    assert p["total"] == 1 and p["rows"][0]["n"] == 1 and p["rows"][0]["amount"] == 5000  # B only on c1 with own fee
    assert "Old Song" in p["rows"][0]["song"]


def test_12_currency_conversion_us():
    camp([S["ids"]["cardUS"]], f"TEST_It68 US Song {TAG}", NOW - timedelta(days=2))
    p = requests.get(f"{BASE_URL}/api/creator/dashboard/promos", headers=H("US")).json()
    assert p["rows"][0]["currency"] == "USD" and abs(p["rows"][0]["amount"] - round(3000 * 0.0107, 2)) < 0.01


def test_13_concurrent_first_load_serials_unique():
    # page load fires /dashboard and /promos in parallel; serials must not duplicate
    ids = S["ids"]
    camp([ids["cardUS"]], f"TEST_It68 US Race1 {TAG}", NOW - timedelta(hours=3))
    camp([ids["cardUS"]], f"TEST_It68 US Race2 {TAG}", NOW - timedelta(hours=2))
    urls = [f"{BASE_URL}/api/creator/dashboard", f"{BASE_URL}/api/creator/dashboard/promos"] * 3
    with cf.ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda u: requests.get(u, headers=H("US")), urls))
    docs = list(mdb.creator_promo_serials.find({"creator_id": ids["US"]}, {"_id": 0}))
    keys = [x["key"] for x in docs]
    ns = [x["n"] for x in docs]
    assert len(keys) == len(set(keys)) == 3, f"duplicate serial docs: {docs}"
    assert sorted(ns) == [1, 2, 3], f"serial numbers: {ns}"


def test_14_auth_required():
    assert requests.get(f"{BASE_URL}/api/creator/dashboard").status_code in (401, 403)
    admin = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    assert requests.get(f"{BASE_URL}/api/creator/dashboard", headers=admin).status_code == 403
