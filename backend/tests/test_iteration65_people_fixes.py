# Iteration 65: retest of iteration 64 fixes — not-duplicate validation, account->creator auto-link, rate edit history, photo upload
import io
import os
import random
import uuid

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
CREATED = {"cards": [], "users": []}


@pytest.fixture(scope="module")
def H():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"})
    if r.status_code != 200:
        pytest.skip("admin login failed")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = CREATED["cards"] + CREATED["users"]
    mdb.influencers.delete_many({"id": {"$in": CREATED["cards"]}})
    mdb.users.delete_many({"id": {"$in": CREATED["users"]}})
    mdb.rate_change_requests.delete_many({"creator_id": {"$in": CREATED["users"]}})
    mdb.people_log.delete_many({"keys": {"$in": ids}})


def payload(**kw):
    p = {"name": f"TEST_It65 {TAG}", "instagram": f"test_it65_{TAG}_{random.randint(1000, 9999)}", "phone": "", "email": "",
         "country": "IN", "city": "Mohali", "content_languages": ["Punjabi"], "content_types": ["Music"], "followers": 12000,
         "rate_amount": 1500, "availability": "available", "photo_url": "/api/files/profile-photos/test.jpg"}
    p.update(kw)
    return p


# --- Photo upload endpoint
def test_photo_upload(H):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (200, 200), (200, 30, 90)).save(b, "JPEG")
    r = requests.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("p.jpg", b.getvalue(), "image/jpeg")}, headers=H)
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith("/api/files/")
    g = requests.get(f"{BASE_URL}{url}")
    assert g.status_code == 200 and g.headers["content-type"].startswith("image/")


# --- not-duplicate validation
@pytest.mark.parametrize("a,b", [("bad", "worse"), ("card:", "acct:"), ("card:x", "card:x"), ("foo:1", "card:2")])
def test_not_duplicate_bad_keys(H, a, b):
    d0, l0 = mdb.creator_dup_dismissals.count_documents({}), mdb.people_log.count_documents({})
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/not-duplicate", json={"a": a, "b": b}, headers=H)
    assert r.status_code == 400, r.text
    assert mdb.creator_dup_dismissals.count_documents({}) == d0
    assert mdb.people_log.count_documents({}) == l0


# --- account type -> creator auto-links to card by Instagram
def test_type_creator_links_card(H):
    p = payload()
    r = requests.post(f"{BASE_URL}/api/admin/people/creators", json=p, headers=H)
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    CREATED["cards"].append(cid)
    aid = "TEST_" + uuid.uuid4().hex
    mdb.users.insert_one({"id": aid, "email": f"test_it65_{TAG}@example.com", "name": "TEST_It65 Acct", "role": "artist", "pending_completion": True, "password_hash": "$2b$12$x",
                          "instagram": "@" + p["instagram"].upper(), "rate_amount": "2000", "rate_currency": "INR", "created_at": "2026-01-01T00:00:00+00:00"})
    CREATED["users"].append(aid)
    r = requests.post(f"{BASE_URL}/api/admin/people/accounts/{aid}/type", json={"type": "creator"}, headers=H)
    assert r.status_code == 200, r.text
    card = mdb.influencers.find_one({"id": cid})
    assert card["creator_user_id"] == aid
    u = mdb.users.find_one({"id": aid})
    assert u["role"] == "creator" and u["linked_card_id"] == cid and u["approval"] == "pending"
    rcr = mdb.rate_change_requests.find_one({"creator_id": aid, "kind": "signup"})
    assert rcr and rcr["status"] == "under_review" and rcr.get("is_update") is True and rcr["linked_card_id"] == cid
    rows = requests.get(f"{BASE_URL}/api/admin/people/creators", headers=H).json()["rows"]
    mine = [x for x in rows if x["card_id"] == cid or x["account_id"] == aid]
    assert len(mine) == 1 and mine[0]["state"] == "pending"
    # second call must not create a second rate request
    requests.post(f"{BASE_URL}/api/admin/people/accounts/{aid}/type", json={"type": "creator"}, headers=H)
    assert mdb.rate_change_requests.count_documents({"creator_id": aid, "kind": "signup"}) == 1


# --- one history row per rate edit
def test_rate_edit_single_history_row(H):
    p = payload()
    cid = requests.post(f"{BASE_URL}/api/admin/people/creators", json=p, headers=H).json()["id"]
    CREATED["cards"].append(cid)
    e = requests.put(f"{BASE_URL}/api/admin/people/creators/card/{cid}", json={**p, "rate_amount": 2500}, headers=H)
    assert e.status_code == 200 and "cost_inr" in e.json()["changed"]
    hist = requests.get(f"{BASE_URL}/api/admin/people/creators/record", params={"card": cid}, headers=H).json()["history"]
    rate_rows = [h for h in hist if h["field"] in ("rate_local", "cost_inr")]
    assert len(rate_rows) == 1 and rate_rows[0]["field"] == "rate_local" and rate_rows[0]["old"] == 1500 and rate_rows[0]["new"] == 2500
