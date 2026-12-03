# Iteration 71: replacement cost confirm (replace-quote / expected_total) + rate-to-review decline counter
import os
import uuid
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
SEED = [{"min": 1, "max": 5, "credits": 5}, {"min": 6, "max": 15, "credits": 15}, {"min": 16, "max": None, "credits": 25}]


def _login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def bal(u):
    w = mdb.artist_wallets.find_one({"user_id": u}) or {}
    return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))


def cleanup():
    ids = S.get("ids", {})
    users = [ids.get("artist")]
    cards = ids.get("cards", [])
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": {"$in": users}}, {"_id": 0, "id": 1})]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.carts.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": cards}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    for cid in cids:
        mdb.promo_slot_locks.delete_many({"_id": {"$regex": f"^{cid}\\|"}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": f"TEST_It71.*{TAG}"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": cards + users}})


def card(name, inr, **kw):
    return {"id": str(uuid.uuid4()), "name": f"TEST_It71 {name} {TAG}", "creator_user_id": None, "status": "active", "cost_inr": inr,
            "username": f"test_it71_{name.lower()}_{TAG}", "handle": f"test_it71_{name.lower()}_{TAG}", "instagram": f"test_it71_{name.lower()}_{TAG}",
            "country": "IN", "created_at": datetime.now(timezone.utc).isoformat(),
            "channels": [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": inr, "handle": f"test_it71_{name.lower()}"}], **kw}


@pytest.fixture(scope="module", autouse=True)
def setup():
    st = mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})
    assert st and st["enabled"] is True and st["bands"] == SEED, st
    S["H"] = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    ts = datetime.now(timezone.utc).isoformat()
    ids = {"artist": str(uuid.uuid4())}
    em = f"test_it71_artist_{TAG}@example.com"
    mdb.users.insert_one({"id": ids["artist"], "email": em, "email_norm": em, "name": f"TEST_It71 artist {TAG}", "role": "artist", "auth_provider": "email",
                          "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "email_verified": True, "verification_status": "verified", "created_at": ts})
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts})
    cards = [card(f"M{i}", 1000) for i in range(16)]
    pricy, cheap = card("Pricy", 3250), card("Cheap", 650)
    r1, r2, r3 = card("RateA", 1000), card("RateB", 1000), card("RateEdit", 1000, rate_review={"flagged_at": ts}, rate_decline_count=3, content_types=["Music"], followers=1000)
    allc = cards + [pricy, cheap, r1, r2, r3]
    mdb.influencers.insert_many([dict(c) for c in allc])
    ids.update({"m": [c["id"] for c in cards], "pricy": pricy["id"], "cheap": cheap["id"], "ra": r1["id"], "rb": r2["id"], "redit": r3["id"],
                "cards": [c["id"] for c in allc]})
    S["ids"] = ids
    S["A"] = _login(em)
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup()
    st2 = mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})
    assert st2["enabled"] is True and st2["bands"] == SEED


def mk(cards, song, draft=False):
    body = {"influencer_ids": cards, "brief": {"song_name": f"TEST_It71 {TAG} {song}", "artist_instagram": "@t"}}
    if draft:
        n = len(cards)
        body.update({"addons": {"draft": True}, "draft_review_credits": 5 if n <= 5 else (15 if n <= 15 else 25)})
    else:
        body["no_draft_ack"] = True
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json=body)
    assert r.status_code == 200, r.text
    return r.json()["campaign_id"]


def decline(cid, inf, reason="not_available"):
    r = requests.post(f"{BASE_URL}/api/admin/promos/decline-for-creator", headers=S["H"], json={"campaign_id": cid, "influencer_id": inf, "reason": reason})
    assert r.status_code == 200, r.text
    return r.json()["credits"]


def slot_of(cid, inf):
    return mdb.campaign_assignments.find_one({"campaign_id": cid, "influencer_id": inf})["id"]


def quote(cid, aid, inf):
    return requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace-quote", headers=S["A"], json={"influencer_id": inf})


# --- replace-quote numbers
def test_quote_pricier_and_cheaper():
    m = S["ids"]["m"]
    cid = mk(m[0:5], "main")
    S["main"] = cid
    refunded = decline(cid, m[0])
    aid = slot_of(cid, m[0])
    S["slot"] = aid
    b = bal(S["ids"]["artist"])
    qp = quote(cid, aid, S["ids"]["pricy"])
    assert qp.status_code == 200, qp.text
    q = qp.json()
    assert q["refunded"] == refunded == 16
    assert q["replacement"] == 50 and q["difference"] == 34 and q["draft_review"] is None
    assert q["total_charge"] == 50 and q["balance"] == b and q["balance_after"] == b - 50 and q["short"] == 0
    qc = quote(cid, aid, S["ids"]["cheap"]).json()
    assert qc["replacement"] == 10 and qc["difference"] == -6 and qc["total_charge"] == 10
    assert bal(S["ids"]["artist"]) == b, "quote must not charge"
    S["pq"] = q


def test_replace_requires_expected_total():
    cid, aid, i = S["main"], S["slot"], S["ids"]
    b = bal(i["artist"])
    url = f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace"
    r = requests.post(url, headers=S["A"], json={"influencer_id": i["pricy"]})
    assert r.status_code == 409, r.text
    r = requests.post(url, headers=S["A"], json={"influencer_id": i["pricy"], "expected_total": 10})
    assert r.status_code == 409 and "50" in r.json()["detail"], r.text
    assert bal(i["artist"]) == b
    assert mdb.campaign_assignments.find_one({"id": aid}).get("replaced_by") is None


def test_replace_short_wallet_402():
    cid, aid, i = S["main"], S["slot"], S["ids"]
    mdb.artist_wallets.update_one({"user_id": i["artist"]}, {"$set": {"purchased_credits": 20, "bonus_credits": 0}})
    try:
        q = quote(cid, aid, i["pricy"]).json()
        assert q["short"] == 30 and q["balance"] == 20 and q["balance_after"] == -30, q
        r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace", headers=S["A"], json={"influencer_id": i["pricy"], "expected_total": 50})
        assert r.status_code == 402, r.text
        assert bal(i["artist"]) == 20
        assert mdb.campaign_assignments.find_one({"id": aid}).get("replaced_by") is None
        assert not any(li.get("replacement_for") == aid for li in mdb.campaigns.find_one({"id": cid})["line_items"])
    finally:
        mdb.artist_wallets.update_one({"user_id": i["artist"]}, {"$set": {"purchased_credits": 100000}})


def test_replace_confirm_charges_once():
    cid, aid, i = S["main"], S["slot"], S["ids"]
    b = bal(i["artist"])
    url = f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace"
    r = requests.post(url, headers=S["A"], json={"influencer_id": i["pricy"], "expected_total": 50})
    assert r.status_code == 200, r.text
    assert r.json()["total_charged"] == 50 and b - bal(i["artist"]) == 50
    a = mdb.campaign_assignments.find_one({"id": aid})
    assert a["replaced_by"] == i["pricy"]
    c = mdb.campaigns.find_one({"id": cid})
    assert sum(1 for li in c["line_items"] if li.get("replacement_for") == aid) == 1
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "creator_replacement"}) == 1
    r2 = requests.post(url, headers=S["A"], json={"influencer_id": i["cheap"], "expected_total": 10})
    assert r2.status_code in (400, 404), r2.text
    assert b - bal(i["artist"]) == 50


# --- draft review band
def test_draft_review_no_band_change_5_creators():
    m = S["ids"]["m"]
    cid = mk(m[5:10], "draft5", draft=True)
    decline(cid, m[5])
    q = quote(cid, slot_of(cid, m[5]), S["ids"]["cheap"]).json()
    assert q["draft_review"] is None and q["total_charge"] == q["replacement"], q


def test_draft_review_band_up_on_replacement():
    i, m = S["ids"], S["ids"]["m"]
    cid = mk(m[10:16], "draft6", draft=True)
    c = mdb.campaigns.find_one({"id": cid})
    assert c["draft_review_purchase"]["credits"] == 15
    # simulate: draft review originally bought at 5 creators / 5 credits
    mdb.campaigns.update_one({"id": cid}, {"$set": {"draft_review_purchase.credits": 5, "draft_review_purchase.creators": 5, "draft_review_purchase.band": "1–5 creators"}})
    decline(cid, m[10])
    aid = slot_of(cid, m[10])
    q = quote(cid, aid, i["cheap"]).json()
    assert q["draft_review"] and q["draft_review"]["from"] == 5 and q["draft_review"]["to"] == 15 and q["draft_review"]["extra"] == 10 and q["draft_review"]["creators"] == 6, q
    assert q["total_charge"] == q["replacement"] + 10
    b = bal(i["artist"])
    tc0 = int(mdb.campaigns.find_one({"id": cid})["total_credits"])
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace", headers=S["A"], json={"influencer_id": i["cheap"], "expected_total": q["replacement"]})
    assert r.status_code == 409
    r = requests.post(f"{BASE_URL}/api/artist/campaigns/{cid}/assignments/{aid}/replace", headers=S["A"], json={"influencer_id": i["cheap"], "expected_total": q["total_charge"]})
    assert r.status_code == 200, r.text
    assert b - bal(i["artist"]) == q["total_charge"]
    c = mdb.campaigns.find_one({"id": cid})
    p = c["draft_review_purchase"]
    assert p["credits"] == 15 and p["creators"] == 6, p
    assert int(c["total_credits"]) == tc0 + q["total_charge"]
    if p.get("split"):
        assert p["split"]["purchased"] + p["split"]["referral"] == 15, p["split"]
    assert mdb.credit_transactions.count_documents({"campaign_id": cid, "type": "draft_review_band_up"}) == 1


# --- rate decline counter
def _rows():
    r = requests.get(f"{BASE_URL}/api/admin/people/creators", headers=S["H"])
    assert r.status_code == 200
    return r.json()


def test_rate_counter_first_decline_no_flag_second_flags():
    i, m = S["ids"], S["ids"]["m"]
    d0 = _rows()
    cost0, cnt0 = d0["rate_cost_30d"], d0["counts"]["rate_to_review"]
    c1 = mk([i["ra"], i["rb"]] + m[0:3], "rate1")
    cr1 = decline(c1, i["ra"], "rate_too_low")
    x = mdb.influencers.find_one({"id": i["ra"]})
    assert x["rate_decline_count"] == 1 and not x.get("rate_review")
    d1 = _rows()
    row = next(r for r in d1["rows"] if r["card_id"] == i["ra"])
    assert row["rate_to_review"] is False and row["rate_decline_count"] == 1
    c2 = mk([i["ra"]] + m[3:7], "rate2")
    cr2 = decline(c2, i["ra"], "rate_too_low")
    x = mdb.influencers.find_one({"id": i["ra"]})
    assert x["rate_decline_count"] == 2 and x["rate_review"]["campaign_id"] == c2
    decline(c1, i["rb"], "not_available")
    assert not mdb.influencers.find_one({"id": i["rb"]}).get("rate_decline_count")
    d2 = _rows()
    row = next(r for r in d2["rows"] if r["card_id"] == i["ra"])
    assert row["rate_to_review"] is True and row["rate_decline_last_at"]
    assert d2["counts"]["rate_to_review"] == cnt0 + 1  # RateEdit was pre-flagged at insert
    assert "rate_unconfirmed" in d2["counts"]
    assert d2["rate_cost_30d"]["declines"] == cost0["declines"] + 2
    assert d2["rate_cost_30d"]["credits"] == cost0["credits"] + cr1 + cr2


def test_rate_checked_clears():
    i = S["ids"]
    url = f"{BASE_URL}/api/admin/people/creators/card/{i['ra']}/rate-review/checked"
    assert requests.post(url, headers=S["A"]).status_code in (401, 403)
    r = requests.post(url, headers=S["H"])
    assert r.status_code == 200, r.text
    x = mdb.influencers.find_one({"id": i["ra"]})
    assert x.get("rate_review") is None and x["rate_decline_count"] == 0
    assert x["rate_confirmed_at"][:10] == datetime.now(timezone.utc).date().isoformat()
    assert requests.post(url, headers=S["H"]).status_code == 404
    old = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{i['ra']}/rate-review/clear", headers=S["H"])
    assert old.status_code in (404, 405)


def test_rate_edit_clears():
    i = S["ids"]
    body = {"name": f"TEST_It71 RateEdit {TAG}", "instagram": f"test_it71_rateedit_{TAG}", "country": "IN", "content_types": ["Music"], "followers": 1000, "rate_amount": 1500}
    r = requests.put(f"{BASE_URL}/api/admin/people/creators/card/{i['redit']}", headers=S["H"], json=body)
    assert r.status_code == 200, r.text
    x = mdb.influencers.find_one({"id": i["redit"]})
    assert x.get("rate_review") is None and x["rate_decline_count"] == 0 and x["cost_inr"] == 1500
