# Iteration 72: Influencer Marketing catalogue — approval = live, pending hidden, approval checks, pause/resume, decline, pending changes
import io
import json
import os
import time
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
PHOTO = "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=400"
INTERNAL = {"catalogue_status", "approval", "decline", "pause", "pending_changes", "pending_reason", "approved_by", "approved_by_name", "rate_unconfirmed", "avg_views"}


def ts():
    return datetime.now(timezone.utc).isoformat()


def login(email):
    pw = "CrossMedia@2020" if email.startswith("crossmedia") else PW
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def all_influencers():
    out, page = [], 1
    while True:
        r = requests.get(f"{BASE_URL}/api/influencers", params={"page": page, "limit": 100})
        assert r.status_code == 200, r.text
        d = r.json()
        out += d["items"]
        if not d["has_more"]:
            return out, r.text
        page += 1


def visible(cid):
    items, _ = all_influencers()
    return any(x["id"] == cid for x in items)


def wait_notif(user_id, event):
    for _ in range(20):
        n = mdb.notifications.find_one({"user_id": user_id, "event": event}, {"_id": 0})
        if n:
            return n
        time.sleep(0.5)
    return None


def yt(n):
    return [{"id": "yt1", "platform": "Instagram", "bookable": True, "rate_inr": 2000, "handle": f"test_it72_{n}_{TAG}", "followers": 50000}]


def live_card(name, user_id=None):
    return {"id": str(uuid.uuid4()), "name": name, "creator_user_id": user_id, "status": "active", "catalogue_status": "live", "approval": "approved",
            "photo_url": PHOTO, "instagram": f"test_it72_{TAG}", "handle": f"test_it72_{TAG}", "username": f"test_it72_{TAG}", "followers": 50000, "avg_views": 9000,
            "content_types": ["Comedy"], "primary_category": "Comedy", "availability": "available", "cost_inr": 2000, "rate_unconfirmed": False,
            "channels": yt(name.split()[-2].lower()), "created_at": ts()}


def cleanup():
    ids = S.get("ids", {})
    users = [v for k, v in ids.items() if k.startswith("u_")]
    cards = [c["id"] for c in mdb.influencers.find({"$or": [{"creator_user_id": {"$in": users}}, {"name": {"$regex": f"TEST_It72.*{TAG}"}}]}, {"id": 1})]
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": {"$in": users}}, {"_id": 0, "id": 1})]
    mdb.users.delete_many({"id": {"$in": users}})
    for col in ("artist_wallets", "creator_wallets", "carts", "notification_log"):
        mdb[col].delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": cards}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "promo_slot_locks"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.admin_audit_log.delete_many({"$or": [{"campaign_id": {"$in": cids}}, {"creator_id": {"$in": users}}]})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": f"TEST_It72.*{TAG}"}}]})
    mdb.rate_change_requests.delete_many({"creator_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": cards + users}})
    mdb.creator_profile_log.delete_many({"creator_id": {"$in": users}})


@pytest.fixture(scope="module", autouse=True)
def setup():
    S["H"] = login("crossmediapromotion@gmail.com")
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ids = {k: str(uuid.uuid4()) for k in ("u_artist", "u_s1", "u_s2", "u_p")}
    users = []
    for k in ("u_artist", "u_s1", "u_s2", "u_p"):
        e = f"test_it72_{k}_{TAG}@example.com"
        u = {"id": ids[k], "email": e, "email_norm": e, "name": f"TEST_It72 {k} {TAG}", "role": "artist" if k == "u_artist" else "creator",
             "auth_provider": "email", "password_hash": h, "email_verified": True, "created_at": ts(), "missed_deliveries": 0, "cancellations": 0}
        if k in ("u_s1", "u_s2"):
            u.update({"approval": "pending", "verification_status": "pending", "instagram": f"test_it72_{k}_{TAG}", "followers": 40000, "rate_currency": "INR", "rate_amount": "1500",
                      "availability": {"status": "available"}})
            if k == "u_s1":
                u.update({"profile_photo": PHOTO, "photo_status": "ok", "avg_views": 7000, "content_types": ["Dance"]})
            else:
                u.update({"content_types": ["Dance"]})
        if k == "u_p":
            u["verification_status"] = "verified"
        users.append(u)
    mdb.users.insert_many(users)
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["u_artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts()})
    for k in ("u_s1", "u_s2"):
        ids[f"rr_{k}"] = str(uuid.uuid4())
        mdb.rate_change_requests.insert_one({"id": ids[f"rr_{k}"], "kind": "signup", "creator_id": ids[k], "creator_name": f"TEST_It72 {k} {TAG}", "current_inr": None,
                                             "currency": "INR", "requested_local": 1500, "fx_inr_per_unit": 1.0, "requested_inr": 1500.0,
                                             "reason": "Asking rate at signup", "status": "under_review", "created_at": ts()})
    pc = live_card(f"TEST_It72 Pause {TAG}", ids["u_p"])
    ids["card_p"] = pc["id"]
    lc = live_card(f"TEST_It72 Live {TAG}")
    ids["card_live"] = lc["id"]
    inc = {**live_card(f"TEST_It72 Incomplete {TAG}"), "catalogue_status": "pending", "approval": "pending", "rate_unconfirmed": True, "photo_url": None, "avg_views": None}
    ids["card_inc"] = inc["id"]
    ms = [live_card(f"TEST_It72 M{k} {TAG}") for k in range(5)]
    ids["managed"] = [m["id"] for m in ms]
    mdb.influencers.insert_many([pc, lc, inc] + ms)
    S["ids"] = ids
    S["A"] = login(f"test_it72_u_artist_{TAG}@example.com")
    S["S1"] = login(f"test_it72_u_s1_{TAG}@example.com")
    S["S2"] = login(f"test_it72_u_s2_{TAG}@example.com")
    S["P"] = login(f"test_it72_u_p_{TAG}@example.com")
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup()


# ---- CONFIRM 1: signup accept with complete profile -> live with no other action
def test_c1_signup_accept_complete_goes_live():
    i = S["ids"]
    t0 = time.time()
    r = requests.post(f"{BASE_URL}/api/admin/rate-requests/{i['rr_u_s1']}/accept", headers=S["H"])
    assert r.status_code == 200, r.text
    assert r.json()["catalogue"] == "live", r.text
    card = mdb.influencers.find_one({"creator_user_id": i["u_s1"]}, {"_id": 0})
    assert card and card["catalogue_status"] == "live" and card["rate_unconfirmed"] is False and card["cost_inr"] == 1500
    S["card_s1"] = card["id"]
    assert visible(card["id"]) and time.time() - t0 < 15
    g = requests.get(f"{BASE_URL}/api/influencers/{card['id']}")
    assert g.status_code == 200 and g.json()["id"] == card["id"]
    u = mdb.users.find_one({"id": i["u_s1"]})
    assert u["approval"] == "approved" and u["verification_status"] == "verified"
    n = wait_notif(i["u_s1"], "creator_live")
    assert n and "you are live. artists can now book you" in (n.get("message") or "").lower(), n
    assert mdb.notification_log.find_one({"user_id": i["u_s1"], "event": "creator_live"}), "no email log"


def test_c1_signup_accept_incomplete_stays_hidden():
    i = S["ids"]
    r = requests.post(f"{BASE_URL}/api/admin/rate-requests/{i['rr_u_s2']}/accept", headers=S["H"])
    assert r.status_code == 200, r.text
    msg = r.json()["catalogue"]
    assert msg.startswith("Cannot approve:") and "no photo" in msg and "no average views" in msg, msg
    card = mdb.influencers.find_one({"creator_user_id": i["u_s2"]}, {"_id": 0})
    assert card["catalogue_status"] == "pending" and card["rate_unconfirmed"] is False and card["cost_inr"] == 1500
    S["card_s2"] = card["id"]
    assert not visible(card["id"])
    assert requests.get(f"{BASE_URL}/api/influencers/{card['id']}").status_code == 404


# ---- CONFIRM 2: team-added creator starts pending, approve makes visible
def test_c2_team_added_pending_then_approve():
    body = {"name": f"TEST_It72 Team {TAG}", "instagram": f"test_it72_team_{TAG}", "phone": "", "email": f"test_it72_team_{TAG}@example.com", "country": "IN", "city": "Mumbai",
            "content_types": ["Comedy"], "followers": 30000, "avg_views": 5000, "rate_amount": 2500, "availability": "available", "photo_url": PHOTO}
    r = requests.post(f"{BASE_URL}/api/admin/people/creators", headers=S["H"], json=body)
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    S["card_team"] = cid
    c = mdb.influencers.find_one({"id": cid})
    assert c["catalogue_status"] == "pending"
    assert not visible(cid)
    rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", headers=S["H"], params={"card": cid}).json()
    assert rec["approval_check"] == [], rec["approval_check"]


# ---- CONFIRM 3: pending creator hidden everywhere (uses team card before approval)
def test_c3_pending_hidden_everywhere():
    cid, live = S["card_team"], S["ids"]["card_live"]
    items, raw = all_influencers()
    assert cid not in raw and f"TEST_It72 Team {TAG}" not in raw
    assert requests.get(f"{BASE_URL}/api/influencers/{cid}").status_code == 404
    a = requests.post(f"{BASE_URL}/api/influencers/availability", headers=S["A"], json=[cid, live]).json()
    assert [x["id"] for x in a["unavailable"]] == [cid], a
    p1 = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": [live]})
    p2 = requests.post(f"{BASE_URL}/api/wallet/split-preview", headers=S["A"], json={"influencer_ids": [live, cid]})
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json() == p2.json() and cid not in p2.text
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": S["ids"]["managed"][:4] + [live, cid], "no_draft_ack": True,
                                                                         "brief": {"song_name": f"TEST_It72 {TAG} pend", "artist_instagram": "@t"}})
    assert r.status_code == 400, r.text
    S["pending_campaign_msg"] = r.json().get("detail")
    print("PENDING CAMPAIGN 400:", r.json().get("detail"))
    assert "5 different" not in r.json().get("detail", "")


def test_c2_team_approve_visible():
    cid = S["card_team"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/approve", headers=S["H"])
    assert r.status_code == 200 and r.json()["catalogue_status"] == "live", r.text
    assert visible(cid)
    assert requests.get(f"{BASE_URL}/api/influencers/{cid}").status_code == 200


# ---- CONFIRM 4: approve blocked with full missing list
def test_c4_approve_blocked_lists_missing():
    cid = S["ids"]["card_inc"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/approve", headers=S["H"])
    assert r.status_code == 400, r.text
    d = r.json()["detail"]
    assert d.startswith("Cannot approve:") and all(x in d for x in ("no photo", "no average views", "rate not confirmed")), d
    rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", headers=S["H"], params={"card": cid}).json()
    assert set(rec["approval_check"]) == {"no photo", "no average views", "rate not confirmed"}, rec["approval_check"]
    assert mdb.influencers.find_one({"id": cid})["catalogue_status"] == "pending"


# ---- CONFIRM 5: pause hides, running campaign continues, resume restores
def test_c5_pause_resume_running_campaign():
    cp = S["ids"]["card_p"]
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=S["A"], json={"influencer_ids": [cp] + S["ids"]["managed"][:4], "no_draft_ack": True,
                                                                         "brief": {"song_name": f"TEST_It72 {TAG} run", "artist_instagram": "@t"}})
    assert r.status_code == 200, r.text
    camp = r.json()["campaign_id"]
    S["camp"] = camp
    assert requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cp}/pause", headers=S["H"], json={"reason": " "}).status_code == 400
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cp}/pause", headers=S["H"], json={"reason": "TEST quality check"})
    assert r.status_code == 200 and r.json()["catalogue_status"] == "paused", r.text
    assert not visible(cp) and requests.get(f"{BASE_URL}/api/influencers/{cp}").status_code == 404
    a = requests.post(f"{BASE_URL}/api/creator/campaigns/{camp}/accept", headers=S["P"])
    assert a.status_code == 200, a.text
    assert requests.get(f"{BASE_URL}/api/campaigns/{camp}", headers=S["A"]).status_code == 200
    assert requests.get(f"{BASE_URL}/api/artist/campaigns/{camp}/creators", headers=S["A"]).status_code == 200
    lst = requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=S["P"])
    assert lst.status_code == 200 and any(x["id"] == camp for x in lst.json()), lst.text
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cp}/resume", headers=S["H"])
    assert r.status_code == 200 and r.json()["catalogue_status"] == "live", r.text
    assert visible(cp)


def test_not_taking_work_hides_and_returns():
    cid = S["ids"]["card_live"]
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/availability", headers=S["H"], json={"status": "not_taking_work", "reason": "TEST"})
    assert r.status_code == 200
    assert not visible(cid)
    requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/availability", headers=S["H"], json={"status": "available", "reason": "TEST"})
    assert visible(cid) and mdb.influencers.find_one({"id": cid})["catalogue_status"] == "live"


# ---- Decline with template + note + internal reason
def test_decline_template_and_privacy():
    cid, u2 = S["card_s2"], S["ids"]["u_s2"]
    rs = requests.get(f"{BASE_URL}/api/admin/catalogue/decline-reasons", headers=S["H"]).json()
    assert [x["key"] for x in rs] == ["photo", "instagram", "figures", "rate", "content", "duplicate"]
    tpl = next(x["message"] for x in rs if x["key"] == "photo")
    assert requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/decline", headers=S["H"], json={"reason_key": "bogus"}).status_code == 400
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/decline", headers=S["H"],
                      json={"reason_key": "photo", "note": "Use a solo shot.", "internal_reason": "SECRET_INTERNAL_x"})
    assert r.status_code == 200, r.text
    assert r.json()["message_sent"] == tpl + "\n\nUse a solo shot."
    c = mdb.influencers.find_one({"id": cid})
    assert c["catalogue_status"] == "declined" and c["decline"]["internal_reason"] == "SECRET_INTERNAL_x"
    n = wait_notif(u2, "creator_profile_declined")
    assert n and tpl in json.dumps(n) and "SECRET_INTERNAL_x" not in json.dumps(n), n
    me = requests.get(f"{BASE_URL}/api/auth/me", headers=S["S2"])
    assert "SECRET_INTERNAL_x" not in me.text


def test_artist_apis_hide_internal_fields():
    items, _ = all_influencers()
    mine = [x for x in items if x["id"] in (S["card_s1"], S["card_team"], S["ids"]["card_p"])]
    assert len(mine) == 3
    for x in items:
        assert not (INTERNAL & set(x)), (x["id"], INTERNAL & set(x))
    d = requests.get(f"{BASE_URL}/api/influencers/{S['ids']['card_p']}").json()
    assert not (INTERNAL & set(d)), INTERNAL & set(d)


# ---- Live creator edits go to pending_changes
def test_live_photo_edit_queued_then_approved():
    cid = S["card_s1"]
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), (200, 30, 30)).save(buf, "JPEG")
    r = requests.post(f"{BASE_URL}/api/creator/profile-photo", headers=S["S1"], files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 200, r.text
    c = mdb.influencers.find_one({"id": cid})
    assert c["photo_url"] == PHOTO and c["pending_changes"]["photo"]["new"] and c["pending_changes"]["photo"]["new"] != PHOTO
    new = c["pending_changes"]["photo"]["new"]
    assert requests.get(f"{BASE_URL}/api/influencers/{cid}").json().get("photo_url") == PHOTO
    r = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/changes/photo", headers=S["H"], params={"approve_it": "true"})
    assert r.status_code == 200, r.text
    c = mdb.influencers.find_one({"id": cid})
    assert c["photo_url"] == new and not (c.get("pending_changes") or {}).get("photo")


def test_live_avg_views_always_queued():
    r = requests.put(f"{BASE_URL}/api/creator/my-profile/avg-views", headers=S["S1"], json={"avg_views": 100})
    assert r.status_code == 200 and r.json()["status"] == "pending", r.text
    c = mdb.influencers.find_one({"id": S["card_s1"]})
    assert c["avg_views"] == 7000 and c["avg_views_pending"] == 100


# ---- Creators list chips + dashboard live count
def test_counts_match():
    d = requests.get(f"{BASE_URL}/api/admin/people/creators", headers=S["H"]).json()
    rows, cnt = d["rows"], d["counts"]
    for st in ("live", "pending", "paused", "declined", "not_taking_work"):
        assert cnt[st] == sum(1 for x in rows if x["state"] == st)
    assert cnt["managed"] == sum(1 for x in rows if x["managed"])
    stats = requests.get(f"{BASE_URL}/api/admin/stats", headers=S["H"]).json()
    S["counts"] = (cnt, stats["active_influencers"])
    print("COUNTS", cnt, "active_influencers", stats["active_influencers"])
    assert stats["active_influencers"] == cnt["live"], (stats["active_influencers"], cnt["live"])
    st = {x["card_id"]: x["state"] for x in rows if x["card_id"]}
    assert st[S["card_s1"]] == "live" and st[S["card_s2"]] == "declined" and st[S["ids"]["card_inc"]] == "pending" and st[S["card_team"]] == "live"
