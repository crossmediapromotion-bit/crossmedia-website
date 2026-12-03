# Iteration 78: K-number followers storage + Creator remove/archive/recycle-bin/restore
import os
import time
import uuid
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
mdb = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]
TAG = uuid.uuid4().hex[:6]
S = {"cards": [], "bins": []}
PHOTO = "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=200"


def login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def card_payload(h, followers=25000, **kw):
    return {"name": f"TEST It78 {h}", "instagram": h, "country": "IN", "city": "Mumbai", "content_types": ["Dance"], "followers": followers,
            "avg_views": 2500, "posts": 40, "rate_amount": 1000, "availability": "available", "photo_url": PHOTO, **kw}


def make_card(h, **kw):
    r = requests.post(f"{BASE_URL}/api/admin/people/creators", headers=S["O"], json=card_payload(h, **kw))
    assert r.status_code == 200, r.text
    S["cards"].append(r.json()["id"])
    return r.json()["id"]


@pytest.fixture(scope="module", autouse=True)
def setup_and_cleanup():
    S["O"] = login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    S["T"] = login("test_team@example.com", "Team@12345")
    yield
    for cid in S["cards"]:
        mdb.influencers.delete_many({"id": cid})
        mdb.creator_payments.delete_many({"card_id": cid})
        mdb.people_log.delete_many({"keys": cid})
    for b in S["bins"]:
        mdb.creator_bin.delete_many({"id": b})
    mdb.creator_bin.delete_many({"handle": {"$regex": f"^test_it78_.*{TAG}$"}})


# ---- K storage
def test_create_stores_full_number():
    cid = make_card(f"test_it78_a{TAG}")
    S["A"] = cid
    rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", headers=S["O"], params={"card": cid}).json()
    assert rec["card"]["followers"] == 25000 and rec["card"]["avg_views"] == 2500


def test_stats_patch_rejects_letters_and_stores_full():
    cid = S["A"]
    r = requests.patch(f"{BASE_URL}/api/admin/influencers/{cid}/stats", headers=S["O"], json={"followers": "10k"})
    assert r.status_code == 400 and "number" in r.json()["detail"].lower(), r.text
    r = requests.patch(f"{BASE_URL}/api/admin/influencers/{cid}/stats", headers=S["O"], json={"followers": "abc"})
    assert r.status_code == 400
    r = requests.patch(f"{BASE_URL}/api/admin/influencers/{cid}/stats", headers=S["O"], json={"followers": "25000"})
    assert r.status_code == 200, r.text
    assert mdb.influencers.find_one({"id": cid})["followers"] == 25000


def test_artist_filter_chip_10k_50k():
    cid = S["A"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/approve", headers=S["O"])
    assert r.status_code == 200, r.text
    r = requests.get(f"{BASE_URL}/api/influencers", params={"followers": "10k-50k", "limit": 1000})
    assert r.status_code == 200
    body = r.json()
    items = body if isinstance(body, list) else body.get("items") or body.get("influencers") or []
    assert cid in [x.get("id") for x in items] or cid in r.text, "live 25000 creator missing from 10k-50k chip"
    r2 = requests.get(f"{BASE_URL}/api/influencers", params={"followers": "50k-100k", "limit": 1000})
    assert cid not in r2.text


# ---- Removal plan
def test_plan_remove_no_history():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/plan?mode=remove", headers=S["O"], json={"keys": [f"card:{S['A']}"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["owner"] is True and d["remove_count"] == 1 and d["archive_count"] == 0
    assert d["confirm_text"] == f"@test_it78_a{TAG}"
    it = d["items"][0]
    assert it["action"] == "remove" and it["why"] == "" and any("Creator card" in x for x in it["deletes"])


def test_plan_history_archives_with_reason():
    cid = make_card(f"test_it78_b{TAG}")
    S["B"] = cid
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/payments", headers=S["O"],
                      json={"paid_on": "2026-01-05", "amount": 5200, "currency": "INR", "method": "UPI", "reference": "TEST_ref", "reason": "TEST"})
    assert r.status_code == 200, r.text
    d = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/plan?mode=remove", headers=S["O"], json={"keys": [f"card:{cid}"]}).json()
    it = d["items"][0]
    assert it["action"] == "archive" and it["has_history"]
    assert "₹5,200 paid" in it["why"] and "Archive instead" in it["why"] and "payment records" in it["why"], it["why"]
    assert d["confirm_text"] == ""


def test_plan_bulk_mixed():
    c = make_card(f"test_it78_c{TAG}")
    S["C"] = c
    d = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/plan?mode=remove", headers=S["O"],
                      json={"keys": [f"card:{S['A']}", f"card:{c}", f"card:{S['B']}"]}).json()
    assert d["remove_count"] == 2 and d["archive_count"] == 1 and d["confirm_text"] == "REMOVE 2", d


# ---- Apply / permissions
def test_team_cannot_remove():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["T"],
                      json={"keys": [f"card:{S['C']}"], "mode": "remove", "confirm": f"@test_it78_c{TAG}"})
    assert r.status_code == 403 and "Only the Owner" in r.json()["detail"], r.text


def test_wrong_confirm_400():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["O"],
                      json={"keys": [f"card:{S['A']}"], "mode": "remove", "confirm": "@wrong"})
    assert r.status_code == 400 and f"@test_it78_a{TAG}" in r.json()["detail"]


def test_owner_remove_goes_to_bin():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["O"],
                      json={"keys": [f"card:{S['A']}"], "mode": "remove", "confirm": f"@TEST_IT78_A{TAG}"})
    assert r.status_code == 200 and len(r.json()["removed"]) == 1, r.text
    assert mdb.influencers.find_one({"id": S["A"]}) is None
    lst = requests.get(f"{BASE_URL}/api/admin/influencers", headers=S["O"]).text
    assert S["A"] not in lst
    rows = requests.get(f"{BASE_URL}/api/admin/people/creators", headers=S["O"]).text
    assert S["A"] not in rows
    b = requests.get(f"{BASE_URL}/api/admin/people/creators/removal/bin", headers=S["O"]).json()
    mine = [x for x in b if x["handle"] == f"test_it78_a{TAG}"]
    assert len(mine) == 1 and mine[0]["days_left"] == 7 and "docs" not in mine[0]
    S["binA"] = mine[0]["id"]
    S["bins"].append(mine[0]["id"])
    a = mdb.admin_actions.find_one({"bin_id": mine[0]["id"]})
    assert a and a["action"] == "Creator removed permanently" and a["snapshot"].get("id") == S["A"]


def test_restore_rules():
    bid = S["binA"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/bin/{bid}/restore", headers=S["T"])
    assert r.status_code == 403
    # same handle can sign up again
    new = make_card(f"test_it78_a{TAG}")
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/bin/{bid}/restore", headers=S["O"])
    assert r.status_code == 409 and "Instagram" in r.json()["detail"], r.text
    mdb.influencers.delete_one({"id": new})
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/bin/{bid}/restore", headers=S["O"])
    assert r.status_code == 200 and r.json()["card_id"] == S["A"], r.text
    assert mdb.influencers.find_one({"id": S["A"]})["followers"] == 25000
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/bin/{bid}/restore", headers=S["O"])
    assert r.status_code == 404


def test_team_archive_history_creator_frees_handle():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["T"],
                      json={"keys": [f"card:{S['B']}"], "mode": "archive"})
    assert r.status_code == 200 and len(r.json()["archived"]) == 1, r.text
    doc = mdb.influencers.find_one({"id": S["B"]})
    assert doc["archived"] and doc["handle"] is None and doc["catalogue_status"] == "archived"
    assert mdb.creator_payments.count_documents({"card_id": S["B"]}) == 1
    assert S["B"] not in requests.get(f"{BASE_URL}/api/admin/influencers", headers=S["O"]).text
    assert S["B"] not in requests.get(f"{BASE_URL}/api/admin/people/creators", headers=S["O"]).text
    make_card(f"test_it78_b{TAG}")  # no 409
    assert mdb.admin_actions.find_one({"action": "Creator archived", "record_ids": S["B"]})
    # archived one cannot be planned again
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/plan", headers=S["O"], json={"keys": [f"card:{S['B']}"]})
    assert r.status_code == 404


def test_team_archive_removable_and_bad_mode():
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["T"], json={"keys": [f"card:{S['C']}"], "mode": "archive"})
    assert r.status_code == 200 and r.json()["archived"], r.text
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/removal/apply", headers=S["O"], json={"keys": [f"card:{S['A']}"], "mode": "delete"})
    assert r.status_code == 400


def test_artist_forbidden():
    h = login("tdtest@example.com", "Test@12345")
    r = requests.get(f"{BASE_URL}/api/admin/people/creators/removal/bin", headers=h)
    assert r.status_code in (401, 403)
