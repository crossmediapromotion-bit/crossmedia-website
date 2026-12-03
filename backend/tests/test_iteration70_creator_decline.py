# Iteration 70: Creator Decline (before accept) + draft review ON confirmations
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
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
S = {}
SEED = [{"min": 1, "max": 5, "credits": 5}, {"min": 6, "max": 15, "credits": 15}, {"min": 16, "max": None, "credits": 25}]
REASON_STRINGS = ["rate_too_low", "Rate too low", "not_this_song", "I do not want to promote", "decline_reason", "not_available", "Not available right now"]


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


def cleanup():
    ids = S.get("ids", {})
    users = [ids.get(k) for k in ("artist", "c1", "c2", "c3")]
    cards = ids.get("cards", [])
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": {"$in": users}}, {"_id": 0, "id": 1})]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.creator_wallets.delete_many({"user_id": {"$in": users}})
    mdb.carts.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": cards}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": f"TEST_It70.*{TAG}"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": cards + users}})


@pytest.fixture(scope="module", autouse=True)
def setup():
    st = mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})
    assert st and st["enabled"] is True and st["bands"] == SEED, st
    S["H"] = _login("crossmediapromotion@gmail.com")
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ts = now().isoformat()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "c1", "c2", "c3")}
    users = []
    for k in ("artist", "c1", "c2", "c3"):
        users.append({"id": ids[k], "email": f"test_it70_{k}_{TAG}@example.com", "email_norm": f"test_it70_{k}_{TAG}@example.com", "name": f"TEST_It70 {k} {TAG}",
                      "role": "artist" if k == "artist" else "creator", "auth_provider": "email", "password_hash": h, "email_verified": True,
                      "verification_status": "verified", "created_at": ts, "missed_deliveries": 0, "cancellations": 0})
    mdb.users.insert_many(users)
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts})
    yt = lambda n: [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"test_it70_{n}"}]  # noqa: E731
    cards = []
    for k in ("c1", "c2", "c3"):
        ids[f"card_{k}"] = str(uuid.uuid4())
        cards.append({"id": ids[f"card_{k}"], "name": f"TEST_It70 {k.upper()} {TAG}", "creator_user_id": ids[k], "status": "active", "cost_inr": 1000, "channels": yt(k)})
    ids["managed"] = []
    for i in range(13):
        mid = str(uuid.uuid4())
        ids["managed"].append(mid)
        cards.append({"id": mid, "name": f"TEST_It70 M{i} {TAG}", "creator_user_id": None, "status": "active", "cost_inr": 1000, "username": f"test_it70_m{i}", "channels": yt(f"m{i}")})
    mdb.influencers.insert_many(cards)
    ids["cards"] = [c["id"] for c in cards]
    S["ids"] = ids
    S["A"] = _login(users[0]["email"])
    S["C1"], S["C2"], S["C3"] = (_login(u["email"]) for u in users[1:])
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup()
    st2 = mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})
    assert st2["enabled"] is True and st2["bands"] == SEED


def mk(cards, song, draft=False):
    body = {"influencer_ids": cards, "brief": {"song_name": f"TEST_It70 {TAG} {song}", "artist_instagram": "@t"}}
    if draft:
        n = len(cards)
        body.update({"addons": {"draft": True}, "draft_review_credits": 5 if n <= 5 else (15 if n <= 15 else 25)})
    else:
        body["no_draft_ack"] = True
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json=body)
    assert r.status_code == 200, r.text
    return r.json()["campaign_id"]


# --- draft review ON confirmations (API)
def test_addon_pricing_bands_on():
    r = requests.get(f"{BASE_URL}/api/addon-pricing")
    assert r.status_code == 200 and r.json()["draft_review_bands"] == SEED


def test_campaign_requires_ack_and_records_timestamp():
    i = S["ids"]
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": [i["card_c1"]] + i["managed"][:4], "brief": {"song_name": f"TEST_It70 {TAG} x", "artist_instagram": "@t"}})
    assert r.status_code == 400 and "Tick the box" in r.json()["detail"], r.text
    cid = mk([i["card_c1"], i["card_c2"], i["managed"][0], i["managed"][1], i["managed"][2]], "main")
    S["main"] = cid
    c = mdb.campaigns.find_one({"id": cid})
    assert c["no_draft_ack"]["ticked"] is True and c["no_draft_ack"]["at"]


# --- creator decline core
def test_creator_decline_invalid_reason():
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{S['main']}/decline", headers=S["C1"], json={"reason": "bogus"})
    assert r.status_code == 400


def test_creator_decline_rate_too_low_full_effects():
    cid, i = S["main"], S["ids"]
    c0 = mdb.campaigns.find_one({"id": cid})
    line = sum(int(li["credits"]) for li in c0["line_items"] if li["ref_id"] == i["card_c1"])
    assert line > 0
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["C1"], json={"reason": "rate_too_low"})
    assert r.status_code == 200, r.text
    asg = list(mdb.campaign_assignments.find({"campaign_id": cid, "creator_user_id": i["c1"]}))
    assert len(asg) == 1 and asg[0]["status"] == "declined" and asg[0]["decline_reason"] == "rate_too_low"
    assert bal(i["artist"]) - b0 == line
    tx = list(mdb.credit_transactions.find({"campaign_id": cid, "type": "creator_unavailable_refund"}))
    assert len(tx) == 1
    c = mdb.campaigns.find_one({"id": cid})
    d = next(x for x in c["deliveries"] if x.get("ref_id") == i["card_c1"])
    assert d["status"] == "Creator unavailable"
    assert int(c["total_credits"]) == int(c0["total_credits"]) - line
    others = [x for x in c["deliveries"] if x.get("ref_id") != i["card_c1"] and x.get("type") == "influencer"]
    assert others and all(x["status"] != "Creator unavailable" for x in others)
    n = None
    for _ in range(20):
        n = mdb.notifications.find_one({"user_id": i["artist"], "event": "creator_unavailable_artist"}, {"_id": 0})
        if n:
            break
        time.sleep(0.5)
    assert n, "no artist notification"
    S["notif"] = n
    assert f"/artist/campaigns/{cid}" in str(n)
    u = mdb.users.find_one({"id": i["c1"]})
    assert u.get("missed_deliveries", 0) == 0 and u.get("cancellations", 0) == 0
    assert mdb.creator_reliability.count_documents({"creator_id": {"$in": [i["c1"], i["card_c1"]]}}) == 0
    assert mdb.influencers.find_one({"id": i["card_c1"]})["rate_review"]["campaign_id"] == cid


def test_decline_twice_and_accept_after_decline():
    cid = S["main"]
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["C1"], json={"reason": "not_available"})
    assert r.status_code == 400, r.text
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["C1"])
    assert r.status_code == 409, r.text
    lst = requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=S["C1"]).json()
    assert not any(x["id"] == cid for x in lst)


def test_decline_after_accept_400():
    cid = S["main"]
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=S["C2"]).status_code == 200
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["C2"], json={"reason": "not_available"})
    assert r.status_code == 400 and "accepted" in r.json()["detail"], r.text


def test_unbooked_creator_decline_404():
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{S['main']}/decline", headers=S["C3"], json={"reason": "not_available"})
    assert r.status_code == 404


def test_artist_views_hide_reason():
    cid = S["main"]
    rows = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/creators", headers=S["A"])
    assert rows.status_code == 200
    un = [x for x in rows.json() if x["status"] == "unavailable"]
    assert len(un) == 1 and un[0]["replaced"] is False
    S["slot"] = un[0]["id"]
    camp = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=S["A"])
    notes = requests.get(f"{BASE_URL}/api/notifications", headers=S["A"])
    for txt in (rows.text, camp.text, notes.text, str(S["notif"])):
        for bad in REASON_STRINGS:
            assert bad not in txt, (bad, txt[:300])


def test_admin_decline_for_managed_and_login_creator():
    cid, i = S["main"], S["ids"]
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": i["card_c2"], "reason": "not_available"})
    assert r.status_code == 400 and "login" in r.json()["detail"]
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": i["managed"][0], "reason": "not_my_content"})
    assert r.status_code == 200 and r.json()["credits"] > 0, r.text
    assert bal(i["artist"]) - b0 == r.json()["credits"]
    a = mdb.campaign_assignments.find_one({"campaign_id": cid, "influencer_id": i["managed"][0]})
    assert a["status"] == "declined" and a["managed"] is True
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": i["managed"][0], "reason": "not_my_content"})
    assert r.status_code == 400


def test_clear_rate_review():
    i = S["ids"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{i['card_c1']}/rate-review/clear", headers=S["H"])
    assert r.status_code == 200
    assert mdb.influencers.find_one({"id": i["card_c1"]}).get("rate_review") is None
    assert requests.post(f"{BASE_URL}/api/admin/people/creators/card/{i['card_c1']}/rate-review/clear", headers=S["A"]).status_code in (401, 403)


def test_artist_replace_declined_slot():
    cid, i = S["main"], S["ids"]
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{S['slot']}/replace", headers=S["A"], json={"influencer_id": i["managed"][12]})
    assert r.status_code == 200, r.text
    assert b0 - bal(i["artist"]) == r.json()["credits"]
    c = mdb.campaigns.find_one({"id": cid})
    assert any(li["ref_id"] == i["managed"][12] and li.get("replacement_for") == S["slot"] for li in c["line_items"])
    rows = requests.get(f"{BASE_URL}/api/artist/campaigns/{cid}/creators", headers=S["A"]).json()
    assert next(x for x in rows if x["id"] == S["slot"])["replaced"] is True
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{S['slot']}/replace", headers=S["A"], json={"influencer_id": i["managed"][12]})
    assert r.status_code == 400


# --- draft review campaign: blocked draft upload after decline + full refund when all out
def test_draft_upload_blocked_after_decline_and_refund_all_declined():
    i = S["ids"]
    cid = mk([i["card_c1"]] + i["managed"][3:7], "drafty", draft=True)
    S["drafty"] = cid
    assert requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["C1"], json={"reason": "not_this_song"}).status_code == 200
    r = requests.post(f"{BASE_URL}/api/creator/campaign-drafts", headers=S["C1"], json={"campaign_id": cid, "media_url": "https://x/y.mp4"})
    assert r.status_code in (400, 409), r.text
    assert mdb.campaign_drafts.count_documents({"campaign_id": cid}) == 0
    assert mdb.campaigns.find_one({"id": cid})["draft_review_purchase"]["refunded_at"] is None
    for m in i["managed"][3:6]:
        assert requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": m, "reason": "not_available"}).status_code == 200
    assert mdb.campaigns.find_one({"id": cid})["draft_review_purchase"]["refunded_at"] is None
    b0 = bal(i["artist"])
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": i["managed"][6], "reason": "not_available"})
    assert r.status_code == 200
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review_purchase"]["refunded_at"]
    assert bal(i["artist"]) - b0 == r.json()["credits"] + 5
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "draft_review_refund"}) == 1


def test_parallel_double_decline_single_refund():
    i = S["ids"]
    cid = mk([i["card_c3"]] + i["managed"][7:11], "race")
    b0 = bal(i["artist"])
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda _: requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/decline", headers=S["C3"], json={"reason": "not_available"}).status_code, range(4)))
    print("parallel statuses", res)
    n_tx = mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "creator_unavailable_refund"})
    line = sum(int(li["credits"]) for li in mdb.campaigns.find_one({"id": cid})["line_items"] if li["ref_id"] == i["card_c3"])
    assert n_tx == 1 and bal(i["artist"]) - b0 == line, f"race: {res} tx={n_tx} gained={bal(i['artist']) - b0} line={line}"


# --- cron sweep ignores declined assignments
def test_cron_sweep_skips_declined():
    cid, i = S["main"], S["ids"]
    old = (now() - timedelta(days=30)).isoformat()
    mdb.campaign_assignments.update_many({"campaign_id": cid, "status": "declined"}, {"$set": {"accepted_at": old, "draft_missed_at": None, "cancel_notified_at": None}})
    n0 = mdb.notifications.count_documents({"user_id": {"$in": [i["c1"], i["artist"]]}, "event": {"$in": ["draft_due_reminder", "post_due_reminder", "draft_daily_reminder", "promo_cancel_available", "post_missed_artist", "draft_missed_artist"]}})
    r = requests.post(f"{BASE_URL}/api/cron/promos", headers={"Authorization": f"Bearer {_env('WEBHOOK_CRON_SECRET')}"})
    assert r.status_code == 200
    time.sleep(6)
    for a in mdb.campaign_assignments.find({"campaign_id": cid, "status": "declined"}):
        assert a.get("cancel_notified_at") is None and a.get("draft_missed_at") is None and not a.get("last_draft_reminder_ist"), a
    n1 = mdb.notifications.count_documents({"user_id": {"$in": [i["c1"]]}, "event": {"$in": ["draft_due_reminder", "post_due_reminder", "draft_daily_reminder"]}})
    print("notif before/after", n0, n1)
    mdb.campaign_assignments.update_many({"campaign_id": cid, "status": "declined"}, {"$set": {"accepted_at": None}})
