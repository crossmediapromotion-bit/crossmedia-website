# Iteration 69: Draft review paid add-on (bands, checkout, no-draft ack, creator notes, post-direct, buy later, refund)
import os
import time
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
S = {"campaigns": []}
SEED = [{"min": 1, "max": 5, "credits": 5}, {"min": 6, "max": 15, "credits": 15}, {"min": 16, "max": None, "credits": 25}]
YT1 = f"https://www.youtube.com/shorts/dQw4w9WgXcQ"
YT2 = f"https://youtu.be/9bZkp7q19f0"


def now():
    return datetime.now(timezone.utc)


def _login(email):
    pw = "CrossMedia@2020" if email.startswith("crossmedia") else PW
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def bal(uid):
    w = mdb.artist_wallets.find_one({"user_id": uid}) or {}
    return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))


def brief(song):
    return {"song_name": song, "artist_instagram": "@test_it69"}


def cleanup():
    ids = S.get("ids", {})
    users = [ids.get(k) for k in ("artist", "artist2", "poor", "c1", "c2")]
    cards = ids.get("cards", [])
    camps = list(mdb.campaigns.find({"artist_id": {"$in": users}}, {"_id": 0, "id": 1}))
    cids = [c["id"] for c in camps]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": cards}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": f"TEST_It69.*{TAG}"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": cards}})
    mdb.addon_pricing_history.delete_many({"field": {"$in": ["draft_review_enabled", "draft_review_bands"]}, "changed_at": {"$gte": S["t0"]}})
    # restore draft review settings exactly as they were
    if S.get("orig_settings") is None:
        mdb.settings.delete_one({"id": "draft_review"})
    else:
        mdb.settings.replace_one({"id": "draft_review"}, S["orig_settings"], upsert=True)


@pytest.fixture(scope="module", autouse=True)
def setup():
    S["t0"] = now().isoformat()
    S["orig_settings"] = mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})
    S["H"] = _login("crossmediapromotion@gmail.com")
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ts = now().isoformat()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "artist2", "poor", "c1", "c2")}
    users = []
    for k in ("artist", "artist2", "poor"):
        users.append({"id": ids[k], "email": f"test_it69_{k}_{TAG}@example.com", "email_norm": f"test_it69_{k}_{TAG}@example.com", "name": f"TEST_It69 {k} {TAG}",
                      "role": "artist", "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts})
    for k in ("c1", "c2"):
        users.append({"id": ids[k], "email": f"test_it69_{k}_{TAG}@example.com", "email_norm": f"test_it69_{k}_{TAG}@example.com", "name": f"TEST_It69 {k} {TAG}",
                      "role": "creator", "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts})
    mdb.users.insert_many(users)
    mdb.artist_wallets.insert_many([{"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts},
                                    {"id": str(uuid.uuid4()), "user_id": ids["artist2"], "purchased_credits": 1000, "bonus_credits": 0, "created_at": ts},
                                    {"id": str(uuid.uuid4()), "user_id": ids["poor"], "purchased_credits": 1, "bonus_credits": 0, "created_at": ts}])
    cards = []
    yt = lambda n: [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"test_it69_{n}"}]  # noqa: E731
    ids["card_c1"], ids["card_c2"] = str(uuid.uuid4()), str(uuid.uuid4())
    cards.append({"id": ids["card_c1"], "name": f"TEST_It69 C1 {TAG}", "creator_user_id": ids["c1"], "status": "active", "cost_inr": 1000, "channels": yt("c1")})
    cards.append({"id": ids["card_c2"], "name": f"TEST_It69 C2 {TAG}", "creator_user_id": ids["c2"], "status": "active", "cost_inr": 1000, "channels": yt("c2")})
    ids["managed"] = []
    for i in range(4):
        cid = str(uuid.uuid4())
        ids["managed"].append(cid)
        c = {"id": cid, "name": f"TEST_It69 M{i} {TAG}", "creator_user_id": None, "status": "active", "cost_inr": 1000, "username": f"test_it69_m{i}"}
        if i == 0:
            c["channels"] = yt("m0")
        cards.append(c)
    mdb.influencers.insert_many(cards)
    ids["cards"] = [c["id"] for c in cards]
    S["ids"] = ids
    S["A"] = _login(users[0]["email"])
    S["A2"] = _login(users[1]["email"])
    S["P"] = _login(users[2]["email"])
    S["C1"] = _login(users[3]["email"])
    S["C2"] = _login(users[4]["email"])
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup()


def five():
    i = S["ids"]
    return [i["card_c1"], i["card_c2"]] + i["managed"][:3]


def six():
    i = S["ids"]
    return [i["card_c1"], i["card_c2"]] + i["managed"]


def put(enabled, bands):
    return requests.put(f"{BASE_URL}/api/admin/draft-review-settings", headers=S["H"], json={"enabled": enabled, "bands": bands})


# --- admin settings validation + history + public addon-pricing
def test_settings_validation():
    bad = [[{"min": 2, "max": 5, "credits": 5}, {"min": 6, "max": None, "credits": 9}],  # not from 1
           [{"min": 1, "max": 5, "credits": 5}, {"min": 7, "max": None, "credits": 9}],  # gap
           [{"min": 1, "max": 5, "credits": 5}, {"min": 6, "max": 10, "credits": 9}],  # last not open
           [{"min": 1, "max": None, "credits": 5}, {"min": 6, "max": None, "credits": 9}],  # open in middle
           [{"min": 1, "max": 5, "credits": 0}, {"min": 6, "max": None, "credits": 9}],  # zero credits
           []]
    for b in bad:
        r = put(True, b)
        assert r.status_code == 400, (b, r.text)
    r = requests.get(f"{BASE_URL}/api/admin/draft-review-settings", headers=S["H"])
    assert r.status_code == 200 and r.json()["enabled"] is False


def test_addon_pricing_disabled_null_and_enabled_bands():
    assert requests.get(f"{BASE_URL}/api/addon-pricing").json()["draft_review_bands"] is None
    r = put(True, SEED)
    assert r.status_code == 200 and r.json()["enabled"] is True, r.text
    assert requests.get(f"{BASE_URL}/api/addon-pricing").json()["draft_review_bands"] == SEED
    hist = requests.get(f"{BASE_URL}/api/admin/addon-pricing/history", headers=S["H"]).json()
    mine = [h for h in hist if h["field"] == "draft_review_enabled" and h["changed_at"] >= S["t0"]]
    assert mine and mine[0]["old_value"] == "Off" and mine[0]["new_value"] == "On"


def test_split_preview_draft_bands():
    r = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": five(), "draft": True})
    assert r.status_code == 200, r.text
    d5 = r.json()
    assert d5["draft_review"]["credits"] == 5 and d5["draft_review"]["creators"] == 5
    r0 = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": five(), "draft": False}).json()
    assert d5["addons"] == r0["addons"] + 5 and r0["draft_review"] is None
    d6 = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": six(), "draft": True}).json()
    assert d6["draft_review"]["credits"] == 15


# --- POST /api/campaigns
def test_campaign_no_draft_requires_ack():
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": five(), "brief": brief(f"TEST_It69 {TAG} noack")})
    assert r.status_code == 400 and "Tick the box" in r.json()["detail"]


def test_campaign_no_draft_with_ack_and_notes():
    i = S["ids"]
    b0 = bal(i["artist"])
    notes = {i["card_c1"]: "NOTE_FOR_C1_ONLY", i["card_c2"]: "NOTE_FOR_C2_SECRET", "not_in_cart": "x"}
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": six(), "brief": brief(f"TEST_It69 {TAG} nodraft"),
                                                                       "no_draft_ack": True, "creator_notes": notes})
    assert r.status_code == 200, r.text
    cid = r.json()["campaign_id"]
    S["nodraft"] = cid
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review"] is False and c["draft_review_purchase"] is None
    ack = c["no_draft_ack"]
    assert ack["ticked"] is True and ack["at"] and "creators post directly" in ack["text"]
    assert set(c["creator_notes"]) == {i["card_c1"], i["card_c2"]}
    assert b0 - bal(i["artist"]) == r.json()["total_credits"]


def test_campaign_draft_wrong_price_409_no_charge():
    i = S["ids"]
    b0 = bal(i["artist"])
    n0 = mdb.campaigns.count_documents({"artist_id": i["artist"]})
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": six(), "brief": brief(f"TEST_It69 {TAG} wrong"),
                                                                       "addons": {"draft": True}, "draft_review_credits": 5})
    assert r.status_code == 409 and "15 credits" in r.json()["detail"], r.text
    assert bal(i["artist"]) == b0 and mdb.campaigns.count_documents({"artist_id": i["artist"]}) == n0


def test_campaign_draft_correct_price():
    i = S["ids"]
    b0 = bal(i["artist"])
    base = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": five()}).json()
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": five(), "brief": brief(f"TEST_It69 {TAG} withdraft"),
                                                                       "addons": {"draft": True}, "draft_review_credits": 5})
    assert r.status_code == 200, r.text
    cid = r.json()["campaign_id"]
    S["withdraft"] = cid
    assert r.json()["total_credits"] == base["influencers"] + 5
    assert b0 - bal(i["artist"]) == r.json()["total_credits"]
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review"] is True and c["no_draft_ack"] is None
    assert any(a["type"] == "draft_review" and a["credits"] == 5 and a["creators"] == 5 for a in c["addons"])
    assert c["draft_review_purchase"]["stage"] == "checkout" and c["draft_review_purchase"]["refunded_at"] is None
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "campaign_deduction"}) == 1


def test_campaign_insufficient_402():
    i = S["ids"]
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["P"], json={"influencer_ids": five(), "brief": brief(f"TEST_It69 {TAG} poor"), "no_draft_ack": True})
    assert r.status_code == 402 and r.json()["detail"].startswith("You need ") and "more credits" in r.json()["detail"], r.text
    assert mdb.campaigns.count_documents({"artist_id": i["poor"]}) == 0 and bal(i["poor"]) == 1


def test_creator_notified_with_mode():
    i = S["ids"]
    n = None
    for _ in range(20):
        n = list(mdb.notifications.find({"user_id": i["c1"], "event": "promo_request_creator"}, {"_id": 0}))
        if len(n) >= 2:
            break
        time.sleep(0.5)
    msgs = " | ".join((x.get("message") or "") + (x.get("title") or "") for x in n)
    assert len(n) >= 2, n
    assert "Post directly" in msgs and "Draft required" in msgs, msgs


# --- creator view: own note only
def test_creator_sees_own_note_only():
    cid = S["nodraft"]
    r = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=S["C1"])
    assert r.status_code == 200, r.text
    assert r.json()["my_note"] == "NOTE_FOR_C1_ONLY" and r.json()["draft_required"] is False
    assert "NOTE_FOR_C2_SECRET" not in r.text and "creator_notes" not in r.json()
    lst = requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=S["C1"])
    row = next(x for x in lst.json() if x["id"] == cid)
    assert row["my_note"] == "NOTE_FOR_C1_ONLY" and row["draft_required"] is False
    assert "NOTE_FOR_C2_SECRET" not in lst.text
    wd = next(x for x in lst.json() if x["id"] == S["withdraft"])
    assert wd["draft_required"] is True and wd["my_note"] == ""
    r2 = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=S["C2"]).json()
    assert r2["my_note"] == "NOTE_FOR_C2_SECRET"


# --- no-draft delivery
def test_no_draft_creator_draft_upload_rejected():
    r = requests.post(f"{BASE_URL}/api/creator/campaign-drafts", headers=S["C1"], json={"campaign_id": S["nodraft"], "media_url": "x"})
    assert r.status_code == 400 and "no draft step" in r.json()["detail"], r.text


def test_post_direct_requires_accept_then_works_once():
    cid = S["nodraft"]
    body = {"url": YT1, "posted_at": (now() - timedelta(minutes=10)).isoformat(), "channel_id": "yt1"}
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/post-direct", headers=S["C1"], json=body)
    assert r.status_code == 400 and "Accept" in r.json()["detail"], r.text
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["C1"]).status_code == 200
    bad = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/post-direct", headers=S["C1"], json={**body, "url": "https://www.youtube.com/shorts/zz_fake_it69_zz"})
    print("fake link ->", bad.status_code, bad.text)
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/post-direct", headers=S["C1"], json=body)
    assert r.status_code == 200, r.text
    d = mdb.campaign_drafts.find_one({"campaign_id": cid, "influencer_id": S["ids"]["card_c1"]})
    assert d["no_draft"] is True and d["live"]["status"] == "pending" and d["creator_user_id"] == S["ids"]["c1"]
    r2 = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/post-direct", headers=S["C1"], json=body)
    assert r2.status_code == 400 and "already submitted" in r2.json()["detail"]
    lst = requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=S["C1"]).json()
    row = next(x for x in lst if x["id"] == cid)
    assert row["accepted"] is True and row["has_submission"] is True


def test_post_direct_on_draft_campaign_rejected():
    cid = S["withdraft"]
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["C1"]).status_code == 200
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/post-direct", headers=S["C1"],
                      json={"url": YT2, "posted_at": now().isoformat(), "channel_id": "yt1"})
    assert r.status_code == 400 and "draft first" in r.json()["detail"], r.text


def test_admin_post_direct_managed():
    cid, m0 = S["nodraft"], S["ids"]["managed"][0]
    body = {"url": YT2, "posted_at": (now() - timedelta(minutes=5)).isoformat(), "channel_id": "yt1", "influencer_id": m0}
    r = requests.post(f"{BASE_URL}/api/admin/campaigns/{cid}/post-direct", headers=S["H"], json=body)
    assert r.status_code == 400 and "Accept" in r.json()["detail"], r.text
    r = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m0})
    assert r.status_code == 200 and r.json()["created"] == 1
    r = requests.post(f"{BASE_URL}/api/admin/campaigns/{cid}/post-direct", headers=S["H"], json=body)
    assert r.status_code == 200, r.text
    d = mdb.campaign_drafts.find_one({"campaign_id": cid, "influencer_id": m0})
    assert d["no_draft"] is True and d["source"] == "team" and d["live"]["on_behalf"] is True and "creator_user_id" not in d
    r = requests.post(f"{BASE_URL}/api/admin/campaigns/{cid}/post-direct", headers=S["H"], json={**body, "influencer_id": S["ids"]["card_c2"]})
    assert r.status_code == 400 and "login" in r.json()["detail"]


def test_watch_urls_with_different_ids_not_treated_as_duplicate():
    """norm_url strips the query, so every youtube.com/watch?v=... link collides."""
    from importlib import import_module
    import sys
    sys.path.insert(0, "/app/backend")
    pr = import_module("promo_routes")
    assert pr.norm_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") != pr.norm_url("https://www.youtube.com/watch?v=9bZkp7q19f0")


# --- buy later
def test_buy_later_status_and_purchase():
    cid, i = S["nodraft"], S["ids"]
    r = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"])
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["active"] is False and s["awaiting"] == 4 and s["quote"]["credits"] == 5 and s["can_buy"] is True
    assert s["no_draft_ack"]["ticked"] is True
    assert requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A2"]).status_code == 404
    assert requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A2"], json={"expected_credits": 5}).status_code == 404
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"], json={"expected_credits": 15})
    assert r.status_code == 409 and bal(i["artist"]) == b0
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"], json={"expected_credits": 5})
    assert r.status_code == 200 and r.json()["credits"] == 5, r.text
    assert b0 - bal(i["artist"]) == 5
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review"] is True and c["draft_review_purchase"]["stage"] == "after_submit" and c["draft_review_purchase"]["creators"] == 4
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "draft_review_addon"}) == 1
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"], json={"expected_credits": 5})
    assert r.status_code == 400 and bal(i["artist"]) == b0 - 5
    # creator now sees draft required; c2 gets a notification
    row = next(x for x in requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=S["C2"]).json() if x["id"] == cid)
    assert row["draft_required"] is True


def test_buy_later_disabled_hidden():
    # a no-draft campaign while the add-on is switched off -> cannot buy
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": five(), "brief": brief(f"TEST_It69 {TAG} off"), "no_draft_ack": True})
    assert r.status_code == 200
    cid = r.json()["campaign_id"]
    assert put(False, SEED).status_code == 200
    s = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"]).json()
    assert s["can_buy"] is False and s["quote"] is None
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"], json={"expected_credits": 5})
    assert r.status_code == 400
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": five(), "brief": brief(f"TEST_It69 {TAG} off2"), "addons": {"draft": True}, "draft_review_credits": 5})
    assert r.status_code == 400 and "isn't available" in r.json()["detail"]
    assert put(True, SEED).status_code == 200


def test_legacy_campaign_draft_free():
    i = S["ids"]
    cid = str(uuid.uuid4())
    mdb.campaigns.insert_one({"id": cid, "artist_id": i["artist"], "status": "Active", "brief": {"song_name": f"TEST_It69 {TAG} legacy"}, "created_at": now().isoformat(),
                              "line_items": [{"ref_id": i["card_c1"], "channel_id": "yt1", "platform": "YouTube", "credits": 10, "cost_inr": 1000}]})
    s = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"]).json()
    assert s["active"] is True and s["included_free"] is True and s["can_buy"] is False


# --- refund when every creator is cancelled
def test_refund_when_all_cancelled():
    cid, i = S["withdraft"], S["ids"]
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["C2"]).status_code == 200
    for m in i["managed"][:3]:
        assert requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m}).status_code == 200
    mdb.campaign_assignments.update_many({"campaign_id": cid}, {"$set": {"accepted_at": (now() - timedelta(days=6)).isoformat()}})
    rows = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/creators", headers=S["A"]).json()
    assert len(rows) == 5 and all(r["can_cancel"] for r in rows), rows
    for k, row in enumerate(rows):
        b0 = bal(i["artist"])
        r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{row['id']}/cancel", headers=S["A"])
        assert r.status_code == 200, r.text
        c = mdb.campaigns.find_one({"id": cid})
        gained = bal(i["artist"]) - b0
        if k < 4:
            assert c["draft_review_purchase"]["refunded_at"] is None
        else:
            assert c["draft_review_purchase"]["refunded_at"]
            fee = int(r.json()["refunded"]["purchased"]) + int(r.json()["refunded"]["referral"])
            assert gained == fee + 5, (gained, fee)
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "draft_review_refund"}) == 1
    s = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/draft-review", headers=S["A"]).json()
    assert s["purchase"]["refunded_at"]
