# Iteration 70b: Creator Decline edge cases (races, replacement decline, multi-channel, admin after accept)
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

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
S = {}


def now():
    return datetime.now(timezone.utc).isoformat()


def _login(email):
    pw = "CrossMedia@2020" if email.startswith("crossmedia") else PW
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def bal(uid):
    w = mdb.artist_wallets.find_one({"user_id": uid}) or {}
    return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))


@pytest.fixture(scope="module", autouse=True)
def setup():
    S["H"] = _login("crossmediapromotion@gmail.com")
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    keys = ["artist"] + [f"c{i}" for i in range(1, 8)]
    ids = {k: str(uuid.uuid4()) for k in keys}
    users = [{"id": ids[k], "email": f"test_it70b_{k}_{TAG}@example.com", "email_norm": f"test_it70b_{k}_{TAG}@example.com", "name": f"TEST_It70b {k} {TAG}",
              "role": "artist" if k == "artist" else "creator", "auth_provider": "email", "password_hash": h, "email_verified": True,
              "verification_status": "verified", "created_at": now()} for k in keys]
    mdb.users.insert_many(users)
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": now()})
    cards = []
    for k in keys[1:]:
        ids[f"card_{k}"] = str(uuid.uuid4())
        ch = [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"t70b_{k}"}]
        if k == "c7":
            ch.append({"id": "ig1", "platform": "Instagram", "bookable": True, "rate_inr": 1500, "handle": f"t70b_{k}_ig"})
        cards.append({"id": ids[f"card_{k}"], "name": f"TEST_It70b {k} {TAG}", "creator_user_id": ids[k], "status": "active", "cost_inr": 1000, "channels": ch})
    ids["managed"] = []
    for i in range(6):
        mid = str(uuid.uuid4())
        ids["managed"].append(mid)
        cards.append({"id": mid, "name": f"TEST_It70b M{i} {TAG}", "creator_user_id": None, "status": "active", "cost_inr": 1000,
                      "channels": [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"t70b_m{i}"}]})
    mdb.influencers.insert_many(cards)
    ids["cards"] = [c["id"] for c in cards]
    S["ids"] = ids
    S["A"] = _login(users[0]["email"])
    for k, u in zip(keys[1:], users[1:]):
        S[k] = _login(u["email"])
    yield
    us = [ids[k] for k in keys]
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": ids["artist"]}, {"id": 1})]
    mdb.users.delete_many({"id": {"$in": us}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": us}})
    mdb.carts.delete_many({"user_id": {"$in": us}})
    mdb.influencers.delete_many({"id": {"$in": ids["cards"]}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": us}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"user_id": {"$in": us}})
    mdb.notifications.delete_many({"message": {"$regex": f"TEST_It70b.*{TAG}"}})
    mdb.notification_log.delete_many({"user_id": {"$in": us}})
    mdb.people_log.delete_many({"keys": {"$in": ids["cards"] + us}})


def pad(cards):
    extra = [m for m in S["ids"]["managed"] if m not in cards]
    return cards + extra[:max(0, 5 - len(cards))]


def mk(cards, song, draft=False):
    cards = pad(cards)
    body = {"influencer_ids": cards, "brief": {"song_name": f"TEST_It70b {TAG} {song}", "artist_instagram": "@t"}}
    if draft:
        body.update({"addons": {"draft": True}, "draft_review_credits": 5})
    else:
        body["no_draft_ack"] = True
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json=body)
    assert r.status_code == 200, r.text
    return r.json()["campaign_id"]


# Race: 10 parallel declines from the same creator -> exactly one refund
def test_race_10_parallel_declines():
    i = S["ids"]
    cid = mk([i["card_c1"], i["card_c2"]], "race10")
    b0 = bal(i["artist"])
    with ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda _: requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["c1"], json={"reason": "not_available"}).status_code, range(10)))
    line = sum(int(li["credits"]) for li in mdb.campaigns.find_one({"id": cid})["line_items"] if li["ref_id"] == i["card_c1"])
    n_tx = mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "creator_unavailable_refund"})
    n_a = mdb.campaign_assignments.count_documents({"campaign_id": cid, "creator_user_id": i["c1"]})
    assert res.count(200) == 1 and n_tx == 1 and n_a == 1 and bal(i["artist"]) - b0 == line, f"statuses={res} tx={n_tx} asg={n_a} gained={bal(i['artist']) - b0} line={line}"


# Race: accept and decline at the same time -> not both
def test_race_accept_vs_decline():
    i = S["ids"]
    bad = []
    for k in range(3):
        cid = mk([i["card_c3"]], f"avd{k}")
        b0 = bal(i["artist"])

        def go(n):
            if n % 2:
                return "acc", requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["c3"]).status_code
            return "dec", requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["c3"], json={"reason": "not_available"}).status_code
        with ThreadPoolExecutor(6) as ex:
            res = list(ex.map(go, range(6)))
        sts = [a["status"] for a in mdb.campaign_assignments.find({"campaign_id": cid})]
        refunded = bal(i["artist"]) - b0
        if len(sts) != 1 or ("accepted" in sts and refunded):
            bad.append({"res": res, "assignments": sts, "refunded": refunded})
    assert not bad, bad


# Multi-channel creator declines -> both channel lines refunded, both deliveries unavailable
def test_multi_channel_decline():
    i = S["ids"]
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": pad([i["card_c7"]]), "channel_picks": {i["card_c7"]: ["yt1", "ig1"]},
                                                                       "brief": {"song_name": f"TEST_It70b {TAG} multi", "artist_instagram": "@t"}, "no_draft_ack": True})
    assert r.status_code == 200, r.text
    cid = r.json()["campaign_id"]
    c0 = mdb.campaigns.find_one({"id": cid})
    lis = [li for li in c0["line_items"] if li["ref_id"] == i["card_c7"]]
    print("lines", [(li.get("channel_id"), li.get("credits")) for li in lis])
    b0 = bal(i["artist"])
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["c7"], json={"reason": "not_my_content"}).status_code == 200
    c = mdb.campaigns.find_one({"id": cid})
    assert bal(i["artist"]) - b0 == sum(int(li["credits"]) for li in lis)
    assert all(d["status"] == "Creator unavailable" for d in c["deliveries"] if d.get("ref_id") == i["card_c7"])
    assert mdb.campaign_assignments.count_documents({"campaign_id": cid, "status": "declined"}) == len(lis)
    assert int(c["total_credits"]) == int(c0["total_credits"]) - sum(int(li["credits"]) for li in lis)


# Admin decline-for-creator after admin accepted for managed creator -> 400; not_this_song accepted
def test_admin_decline_after_accept_managed():
    i = S["ids"]
    cid = mk(i["managed"][:2], "mgd")
    m0, m1 = i["managed"][:2]
    assert requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m0}).status_code == 200
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m0, "reason": "not_available"})
    assert r.status_code == 400, r.text
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m1, "reason": "not_this_song"})
    assert r.status_code == 200, r.text
    r = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m1})
    print("admin accept after decline ->", r.status_code, r.text[:200])
    assert r.status_code in (400, 409), r.text
    # artist cannot call admin endpoint
    assert requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["A"], json={"campaign_id": cid, "influencer_id": m1, "reason": "not_available"}).status_code in (401, 403)


# Replacement creator also declines; all out on draft campaign -> draft refund once
def test_replacement_declines_then_all_out_refund():
    i = S["ids"]
    cid = mk([i["card_c4"]], "repl", draft=True)
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["c4"], json={"reason": "not_available"}).status_code == 200
    rows = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/creators", headers=S["A"]).json()
    slot = next(x for x in rows if x["status"] == "unavailable")
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{slot['id']}/replace", headers=S["A"], json={"influencer_id": i["card_c5"]})
    assert r.status_code == 200, r.text
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["c5"], json={"reason": "rate_too_low"})
    assert r.status_code == 200, r.text
    assert bal(i["artist"]) - b0 >= 1
    assert mdb.campaigns.find_one({"id": cid})["draft_review_purchase"]["refunded_at"] is None
    for m in i["managed"][:4]:
        assert requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m, "reason": "not_available"}).status_code == 200
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "draft_review_refund"}) == 1
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review_purchase"]["refunded_at"]
    assert mdb.influencers.find_one({"id": i["card_c5"]})["rate_review"]


# Artist-facing payloads never leak reason (deliveries / campaign list)
def test_artist_list_no_reason():
    r = requests.get(f"{BASE_URL}/api/campaigns", headers=S["A"])
    assert r.status_code == 200
    for bad in ("decline_reason", "rate_too_low", "Rate too low", "not_this_song", "not_my_content"):
        assert bad not in r.text, bad
