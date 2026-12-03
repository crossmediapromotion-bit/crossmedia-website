# Iteration 66: managed creator delivery (accept brief / draft / live on behalf), team reminders, assigned member, payment log
import json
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
S = {}  # shared state
IDS_FILE = "/tmp/it66_ids.json"
HIDDEN = ("creator_user_id", "source", "uploaded_by_id", "uploaded_by_name", "on_behalf")


def now():
    return datetime.now(timezone.utc)


def _login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def cleanup_all(ids):
    keys = [ids.get("card"), ids.get("linked_card")]
    users = [ids.get("artist"), ids.get("manager")]
    mdb.influencers.delete_many({"id": {"$in": keys}})
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.campaigns.delete_many({"id": ids.get("campaign")})
    mdb.campaign_assignments.delete_many({"campaign_id": ids.get("campaign")})
    mdb.campaign_drafts.delete_many({"campaign_id": ids.get("campaign")})
    mdb.creator_payments.delete_many({"card_id": {"$in": keys}})
    mdb.people_log.delete_many({"keys": {"$in": keys}})
    mdb.admin_audit_log.delete_many({"$or": [{"creator_id": {"$in": keys}}, {"campaign_id": ids.get("campaign")}, {"draft_id": {"$in": ids.get("drafts", [])}}]})
    mdb.notifications.delete_many({"user_id": {"$in": users}})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.notifications.delete_many({"message": {"$regex": f"TEST_It66 {TAG}"}})


@pytest.fixture(scope="module", autouse=True)
def setup():
    H = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    S["H"] = H
    ids = {"drafts": []}
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ts = now().isoformat()
    # TEST manager admin + TEST artist (direct DB)
    ids["manager"], ids["artist"] = str(uuid.uuid4()), str(uuid.uuid4())
    mdb.users.insert_many([
        {"id": ids["manager"], "email": f"test_it66_mgr_{TAG}@example.com", "email_norm": f"test_it66_mgr_{TAG}@example.com", "name": f"TEST_It66 Manager {TAG}",
         "role": "admin", "admin_role": "manager", "auth_provider": "email", "password_hash": h, "verification_status": "verified", "created_at": ts},
        {"id": ids["artist"], "email": f"test_it66_art_{TAG}@example.com", "email_norm": f"test_it66_art_{TAG}@example.com", "name": f"TEST_It66 Artist {TAG}",
         "role": "artist", "auth_provider": "email", "password_hash": h, "verification_status": "verified", "created_at": ts}])
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 77, "bonus_credits": 3, "created_at": ts})
    # TEST managed card via API
    r = requests.post(f"{BASE_URL}/api/admin/people/creators", headers=H, json={
        "name": f"TEST_It66 {TAG}", "instagram": f"test_it66_{TAG}", "phone": "", "email": "", "country": "IN", "city": "Mohali",
        "content_languages": ["Punjabi"], "content_types": ["Music"], "followers": 12000, "rate_amount": 1500, "availability": "available",
        "photo_url": "/api/files/profile-photos/test.jpg"})
    assert r.status_code == 200, r.text
    ids["card"] = r.json()["id"]
    ids["linked_card"] = str(uuid.uuid4())
    mdb.influencers.insert_one({"id": ids["linked_card"], "name": f"TEST_It66 Linked {TAG}", "creator_user_id": f"TEST_acct_{TAG}", "status": "active"})
    ids["campaign"] = str(uuid.uuid4())
    mdb.campaigns.insert_one({"id": ids["campaign"], "artist_id": ids["artist"], "artist_name": f"TEST_It66 Artist {TAG}", "status": "Active",
                              "brief": {"song_name": f"TEST_It66 Song {TAG}"}, "created_at": ts, "total_credits": 10,
                              "line_items": [{"ref_id": ids["card"], "channel_id": "ch_ig", "platform": "Instagram", "credits": 10, "cost_inr": 1500},
                                             {"ref_id": ids["linked_card"], "channel_id": "ch_ig", "platform": "Instagram", "credits": 10}]})
    S["ids"] = ids
    json.dump(ids, open(IDS_FILE, "w"))
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup_all(ids)


# --- (1) accept brief on creator's behalf
def test_accept_for_creator_idempotent():
    ids, H = S["ids"], S["H"]
    r = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=H, json={"campaign_id": ids["campaign"], "influencer_id": ids["card"]})
    assert r.status_code == 200 and r.json()["created"] == 1, r.text
    r2 = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=H, json={"campaign_id": ids["campaign"], "influencer_id": ids["card"]})
    assert r2.status_code == 200 and r2.json()["created"] == 0
    rows = list(mdb.campaign_assignments.find({"campaign_id": ids["campaign"], "influencer_id": ids["card"]}, {"_id": 0}))
    assert len(rows) == 1
    a = rows[0]
    assert a["managed"] is True and a["creator_user_id"] is None and a["accepted_by_id"] and a["accepted_by_name"]
    assert a["draft_submitted_at"] is None and a["artist_id"] == ids["artist"]
    assert mdb.people_log.find_one({"keys": ids["card"], "field": "brief_accepted_on_behalf"})


def test_accept_rejected_for_linked_and_unbooked():
    ids, H = S["ids"], S["H"]
    r = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=H, json={"campaign_id": ids["campaign"], "influencer_id": ids["linked_card"]})
    assert r.status_code == 400 and "login" in r.json()["detail"]
    r = requests.post(f"{BASE_URL}/api/admin/promos/accept-for-creator", headers=H, json={"campaign_id": "nope", "influencer_id": ids["card"]})
    assert r.status_code == 404


# --- (6) assigned team member
def test_card_assign():
    ids, H = S["ids"], S["H"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{ids['card']}/assign", headers=H, json={"admin_id": ids["manager"]})
    assert r.status_code == 200
    c = mdb.influencers.find_one({"id": ids["card"]})
    assert c["assigned_to_id"] == ids["manager"] and c["assigned_to_name"].startswith("TEST_It66 Manager")
    assert mdb.people_log.find_one({"keys": ids["card"], "field": "assigned_to"})


# --- (5) reminders for managed assignment go to the assigned admin
def test_reminder_to_assigned_admin():
    ids = S["ids"]
    mdb.campaign_assignments.update_one({"campaign_id": ids["campaign"]}, {"$set": {"accepted_at": (now() - timedelta(hours=71)).isoformat()}})
    t0 = now().isoformat()
    r = requests.post(f"{BASE_URL}/api/cron/promos", headers={"Authorization": f"Bearer {_env('WEBHOOK_CRON_SECRET')}"})
    assert r.status_code == 200
    n = None
    for _ in range(20):
        n = mdb.notifications.find_one({"user_id": ids["manager"], "event": "team_managed_promo_reminder"})
        if n:
            break
        time.sleep(1)
    assert n, "no team_managed_promo_reminder for assigned admin"
    assert f"TEST_It66 {TAG}" in n["title"] or f"TEST_It66 {TAG}" in n["message"]
    S["reminder_msgs"] = [x["message"] for x in mdb.notifications.find({"user_id": ids["manager"], "event": "team_managed_promo_reminder"})]
    a = mdb.campaign_assignments.find_one({"campaign_id": ids["campaign"]})
    assert 6.0 in (a.get("deadline_reminders") or []) or 24.0 in (a.get("deadline_reminders") or [])
    # nothing attempted for a None creator id
    assert mdb.notification_log.count_documents({"at": {"$gte": t0}, "event": {"$in": ["draft_due_reminder", "draft_daily_reminder"]}, "user_id": ""}) == 0
    assert mdb.notifications.count_documents({"created_at": {"$gte": t0}, "user_id": None}) == 0
    # no creator-side event sent to admins/manager
    assert mdb.notifications.count_documents({"user_id": ids["manager"], "event": {"$in": ["draft_due_reminder", "draft_daily_reminder"]}}) == 0


# --- (2) admin draft upload on behalf
def test_admin_draft_upload():
    ids, H = S["ids"], S["H"]
    r = requests.post(f"{BASE_URL}/api/admin/campaign-drafts", headers=H, json={"campaign_id": ids["campaign"], "influencer_id": ids["card"],
                                                                              "media_url": "/api/files/test.mp4", "content_type": "Instagram Reel"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    S["did"] = did
    ids["drafts"].append(did)
    json.dump(ids, open(IDS_FILE, "w"))
    d = mdb.campaign_drafts.find_one({"id": did})
    assert d["uploaded_by_id"] and d["uploaded_by_name"] and d["on_behalf"] is True
    assert "creator_user_id" not in d
    a = mdb.campaign_assignments.find_one({"campaign_id": ids["campaign"]})
    assert a["draft_submitted_at"]
    assert mdb.people_log.find_one({"keys": ids["card"], "field": "draft_on_behalf"})


def test_version1_stamped():
    d = mdb.campaign_drafts.find_one({"id": S["did"]})
    v = d["versions"][0]
    # spec: stamps on the draft AND on version 1
    assert v.get("uploaded_by_name") and v.get("on_behalf") is True, f"version 1 not stamped: {list(v.keys())}"


def test_creator_record_shows_delivery():
    ids, H = S["ids"], S["H"]
    r = requests.get(f"{BASE_URL}/api/admin/people/creators/record", headers=H, params={"card": ids["card"]})
    assert r.status_code == 200
    j = r.json()
    assert len(j["assignments"]) == 1 and j["assignments"][0]["managed"] is True
    assert j["drafts"][0]["uploaded_by_name"]
    fields = {h.get("field") for h in j["history"]}
    assert {"draft_on_behalf", "brief_accepted_on_behalf", "assigned_to"} <= fields


# --- (4) artist side hides team fields; approve works
def test_artist_hidden_fields_and_approve():
    ids = S["ids"]
    AH = _login(f"test_it66_art_{TAG}@example.com", PW)
    S["AH"] = AH
    r = requests.get(f"{BASE_URL}/api/artist/campaign-drafts", headers=AH)
    assert r.status_code == 200
    d = next(x for x in r.json() if x["id"] == S["did"])
    for k in HIDDEN:
        assert k not in d, k
        for v in d.get("versions") or []:
            assert k not in v, f"versions.{k}"
    # admin revised upload (re-draft) path: stamps on version 2, hidden from artist
    mdb.campaign_drafts.update_one({"id": S["did"]}, {"$set": {"status": "edit_requested"}})
    r = requests.post(f"{BASE_URL}/api/admin/campaign-drafts/{S['did']}/revised", headers=S["H"], json={"media_url": "/api/files/test2.mp4"})
    assert r.status_code == 200 and r.json()["version"] == 2, r.text
    v2 = mdb.campaign_drafts.find_one({"id": S["did"]})["versions"][1]
    assert v2["uploaded_by_name"] and v2["on_behalf"] is True
    assert mdb.people_log.count_documents({"keys": ids["card"], "field": "draft_on_behalf"}) == 2
    d = next(x for x in requests.get(f"{BASE_URL}/api/artist/campaign-drafts", headers=AH).json() if x["id"] == S["did"])
    assert len(d["versions"]) == 2
    for v in d["versions"]:
        for k in HIDDEN:
            assert k not in v, f"versions.{k}"
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{S['did']}/approve", headers=AH)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert mdb.campaign_drafts.find_one({"id": S["did"]})["status"] == "approved"


def test_artist_campaign_creators_name():
    # artist creators list for the campaign should show the card name, like a self-serve creator would
    ids, AH = S["ids"], S["AH"]
    r = requests.get(f"{BASE_URL}/api/artist/campaigns/{ids['campaign']}/creators", headers=AH)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert rows and rows[0]["creator"] == f"TEST_It66 {TAG}", f"artist sees creator name {rows[0]['creator']!r}"


# --- (3) team live link validation
def _live(url, posted):
    return requests.post(f"{BASE_URL}/api/admin/promos/{S['did']}/live", headers=S["H"], json={"url": url, "posted_at": posted})


def test_live_validation():
    p = (now() - timedelta(hours=1)).isoformat()
    r = _live("ftp://instagram.com/p/x", p)
    assert r.status_code == 400 and "https" in r.json()["detail"]
    r = _live("https://www.instagram.com/p/x", (now() - timedelta(hours=30)).isoformat())
    assert r.status_code == 400 and "within" in r.json()["detail"]
    r = _live("https://www.youtube.com/watch?v=abc", p)
    assert r.status_code == 400 and "Instagram" in r.json()["detail"]
    r = _live("https://www.instagram.com/p/x", (now() + timedelta(hours=2)).isoformat())
    assert r.status_code == 400
    r = requests.post(f"{BASE_URL}/api/admin/promos/nope/live", headers=S["H"], json={"url": "https://instagram.com/p/x", "posted_at": p})
    assert r.status_code == 404


def test_live_http_rejected_as_non_https():
    r = _live("http://www.instagram.com/p/x", (now() - timedelta(hours=1)).isoformat())
    if r.status_code == 200:
        mdb.campaign_drafts.update_one({"id": S["did"]}, {"$set": {"live": None}})
        mdb.people_log.delete_many({"keys": S["ids"]["card"], "field": "live_link_on_behalf"})
    assert r.status_code == 400, "http:// (non-https) live link was ACCEPTED"
    assert "https" in r.json()["detail"], f"http URL passed the https check; failed later with: {r.json()['detail']}"


def test_live_success_and_stamps():
    r = _live(f"https://www.instagram.com/p/TESTit66{TAG}/", (now() - timedelta(hours=1)).isoformat())
    if r.status_code == 400 and "couldn't open" in r.json()["detail"]:
        S["live_unreachable"] = True
        pytest.skip("reachability check failed in sandbox: " + r.json()["detail"])
    assert r.status_code == 200, r.text
    d = mdb.campaign_drafts.find_one({"id": S["did"]})
    lv = d["live"]
    assert lv["submitted_by"] == "team" and lv["submitted_by_name"] and lv["on_behalf"] is True and lv["status"] == "pending"
    assert mdb.people_log.find_one({"keys": S["ids"]["card"], "field": "live_link_on_behalf"})
    # artist sees only posted_at while pending
    ad = next(x for x in requests.get(f"{BASE_URL}/api/artist/campaign-drafts", headers=S["AH"]).json() if x["id"] == S["did"])
    assert set((ad.get("live") or {}).keys()) == {"posted_at"}
    # duplicate submit blocked
    r = _live(f"https://www.instagram.com/p/TESTit66{TAG}/", (now() - timedelta(hours=1)).isoformat())
    assert r.status_code == 400


# --- (7) payments
def _pay(**kw):
    p = {"paid_on": now().date().isoformat(), "amount": 1000, "currency": "INR", "method": "Bank transfer", "reference": "TEST_ref", "note": "TEST"}
    p.update(kw)
    return {k: v for k, v in p.items() if v is not None}


def test_payment_validation():
    ids, H = S["ids"], S["H"]
    u = f"{BASE_URL}/api/admin/people/creators/card/{ids['card']}/payments"
    assert requests.post(u, headers=H, json=_pay(paid_on=(now() + timedelta(days=3)).date().isoformat())).status_code == 400
    assert requests.post(u, headers=H, json=_pay(amount=0)).status_code == 400
    assert requests.post(u, headers=H, json=_pay(method="")).status_code == 400


def test_payment_missing_method_key():
    ids, H = S["ids"], S["H"]
    p = _pay()
    p.pop("method")
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{ids['card']}/payments", headers=H, json=p)
    assert r.status_code == 400, f"missing method gives {r.status_code}"


def test_payment_fy_total_and_correction():
    ids, H = S["ids"], S["H"]
    wallet_before = mdb.artist_wallets.find_one({"user_id": ids["artist"]}, {"_id": 0})
    cw_before = mdb.creator_wallets.count_documents({})
    u = f"{BASE_URL}/api/admin/people/creators/card/{ids['card']}/payments"
    r1 = requests.post(u, headers=H, json=_pay(amount=1000))
    assert r1.status_code == 200, r1.text
    pid = r1.json()["id"]
    assert r1.json()["corrections"] == []
    r2 = requests.post(u, headers=H, json=_pay(amount=500, paid_on="2026-03-31"))  # last FY
    assert r2.status_code == 200
    r3 = requests.post(u, headers=H, json=_pay(amount=20, currency="USD", paid_on="2026-04-01"))
    assert r3.status_code == 200
    g = requests.get(u, headers=H).json()
    assert g["fy_start"] == "2026-04-01"
    assert g["fy_totals"] == {"INR": 1000, "USD": 20}
    assert len(g["rows"]) == 3
    # correction
    fu = f"{BASE_URL}/api/admin/people/creators/payments/{pid}"
    assert requests.put(fu, headers=H, json=_pay(amount=1200)).status_code == 400
    r = requests.put(fu, headers=H, json=_pay(amount=1200, reason="TEST typo"))
    assert r.status_code == 200
    p = mdb.creator_payments.find_one({"id": pid})
    assert p["amount"] == 1200 and len(p["corrections"]) == 1 and p["corrections"][0]["before"]["amount"] == 1000
    assert requests.get(u, headers=H).json()["fy_totals"]["INR"] == 1200
    # audit
    assert mdb.admin_audit_log.count_documents({"creator_id": ids["card"], "action": "creator_payment_recorded"}) == 3
    assert mdb.admin_audit_log.count_documents({"creator_id": ids["card"], "action": "creator_payment_corrected"}) == 1
    # no delete
    assert requests.delete(fu, headers=H).status_code in (404, 405)
    assert mdb.creator_payments.find_one({"id": pid})
    # wallets untouched
    assert mdb.artist_wallets.find_one({"user_id": ids["artist"]}, {"_id": 0}) == wallet_before
    assert mdb.creator_wallets.count_documents({}) == cw_before
    # payments not in artist API
    ad = requests.get(f"{BASE_URL}/api/artist/campaign-drafts", headers=S["AH"]).text
    assert "TEST_ref" not in ad and "creator_payment" not in ad


def test_payment_rbac_manager_403():
    ids = S["ids"]
    MH = _login(f"test_it66_mgr_{TAG}@example.com", PW)
    u = f"{BASE_URL}/api/admin/people/creators/card/{ids['card']}/payments"
    assert requests.get(u, headers=MH).status_code == 403
    assert requests.post(u, headers=MH, json=_pay()).status_code == 403
    pid = mdb.creator_payments.find_one({"card_id": ids["card"]})["id"]
    assert requests.put(f"{BASE_URL}/api/admin/people/creators/payments/{pid}", headers=MH, json=_pay(reason="x")).status_code == 403
    # artist cannot either
    assert requests.get(u, headers=S["AH"]).status_code in (401, 403)
