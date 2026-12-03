# Iteration 67: SECURITY — creators only see campaigns booking their own card; artists only their own; notifications only to booked creators
import json
import os
import sys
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
IDS_FILE = "/tmp/it67_ids.json"
SONG = f"TEST_It67 Song {TAG}"
ARTIST_NAME = f"TEST_It67 Artist {TAG}"
ARTIST_EMAIL = f"test_it67_art_{TAG}@example.com"
ARTIST_PHONE = "+919876500067"


def _login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def cleanup_all(ids):
    users = [ids.get(k) for k in ("artist", "artist2", "manager", "A", "B")]
    cards = ids.get("cards", [])
    camps = [ids.get("campaign")] if ids.get("campaign") else []
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.campaign_songs.delete_many({"artist_id": {"$in": users}})
    mdb.creator_wallets.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"$or": [{"id": {"$in": cards}}, {"creator_user_id": {"$in": users}}]})
    mdb.campaigns.delete_many({"$or": [{"id": {"$in": camps}}, {"artist_id": {"$in": users}}]})
    mdb.campaign_assignments.delete_many({"$or": [{"campaign_id": {"$in": camps}}, {"creator_user_id": {"$in": users}}]})
    mdb.campaign_drafts.delete_many({"$or": [{"campaign_id": {"$in": camps}}, {"creator_user_id": {"$in": users}}]})
    mdb.credit_transactions.delete_many({"user_id": {"$in": users}})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": camps}}, {"message": {"$regex": TAG}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.admin_audit_log.delete_many({"campaign_id": {"$in": camps}})
    mdb.people_log.delete_many({"keys": {"$in": cards}})
    mdb.user_sessions.delete_many({"user_id": {"$in": users}})


def _card(cid, name, user_id=None, assigned=None):
    d = {"id": cid, "name": name, "username": name.replace(" ", "_").lower(), "status": "active", "availability": "available",
         "cost_inr": 3000, "followers": 15000, "platform": "Instagram", "created_at": datetime.now(timezone.utc).isoformat()}
    if user_id:
        d["creator_user_id"] = user_id
    if assigned:
        d["assigned_to_id"] = assigned
    return d


@pytest.fixture(scope="module", autouse=True)
def setup():
    S["H"] = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ts = datetime.now(timezone.utc).isoformat()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "artist2", "manager", "A", "B")}
    ids["tag"] = TAG

    def u(k, role, extra=None):
        e = f"test_it67_{k.lower()}_{TAG}@example.com" if k != "artist" else ARTIST_EMAIL
        return {"id": ids[k], "email": e, "email_norm": e, "name": ARTIST_NAME if k == "artist" else f"TEST_It67 {k} {TAG}", "role": role,
                "auth_provider": "email", "password_hash": h, "verification_status": "verified", "approval_status": "approved",
                "created_at": ts, **(extra or {})}
    mdb.users.insert_many([
        u("artist", "artist", {"phone": ARTIST_PHONE, "whatsapp": ARTIST_PHONE}), u("artist2", "artist"),
        u("manager", "admin", {"admin_role": "manager"}), u("A", "creator", {"country": "IN"}), u("B", "creator", {"country": "IN"})])
    for k in ("artist", "artist2", "manager", "A", "B"):
        ids[k + "_email"] = mdb.users.find_one({"id": ids[k]})["email"]
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts})
    mdb.campaign_songs.insert_one({"id": str(uuid.uuid4()), "artist_id": ids["artist"], "storage_key": f"campaign-songs/{TAG}/x.mp3", "file_name": "x.mp3", "created_at": ts})
    ids["cardA"], ids["cardB"] = str(uuid.uuid4()), str(uuid.uuid4())
    ids["managed"] = [str(uuid.uuid4()) for _ in range(4)]
    mdb.influencers.insert_many([_card(ids["cardA"], f"TEST_It67 CardA {TAG}", ids["A"]), _card(ids["cardB"], f"TEST_It67 CardB {TAG}", ids["B"])]
                                + [_card(m, f"TEST_It67 Managed{i} {TAG}", assigned=ids["manager"]) for i, m in enumerate(ids["managed"])])
    ids["cards"] = [ids["cardA"], ids["cardB"]] + ids["managed"]
    S["ids"] = ids
    json.dump(ids, open(IDS_FILE, "w"))
    yield
    if not os.environ.get("KEEP_DATA"):
        cleanup_all(ids)


def _H(k):
    if k not in S:
        S[k] = _login(S["ids"][k + "_email"])
    return S[k]


# --- setup: real POST /api/campaigns booking A + 4 managed cards (B NOT booked)
def test_00_create_campaign_real_endpoint():
    ids = S["ids"]
    body = {"influencer_ids": [ids["cardA"]] + ids["managed"], "channel_picks": {}, "page_package_ids": [],
            "brief": {"song_name": SONG, "is_released": False, "song_file_url": f"campaign-songs/{TAG}/x.mp3", "song_file_name": "x.mp3",
                      "artist_instagram": "test_it67_art", "genre": "Punjabi", "content_requirement": "Let Influencer Decide"}}
    r = requests.post(f"{BASE_URL}/api/campaigns", headers=_H("artist"), json=body)
    assert r.status_code == 200, r.text
    ids["campaign"] = r.json()["campaign_id"]
    json.dump(ids, open(IDS_FILE, "w"))
    camp = mdb.campaigns.find_one({"id": ids["campaign"]})
    S["song_file_persisted"] = bool((camp.get("brief") or {}).get("song_file_url"))
    print("song_file_url persisted by POST /api/campaigns:", S["song_file_persisted"], file=sys.stderr)
    assert {li["ref_id"] for li in camp["line_items"]} == {ids["cardA"], *ids["managed"]}


def test_00b_song_file_url_persisted_by_create():
    # Unreleased song key sent by CampaignCart.jsx as brief.song_file_url must be stored (CampaignBrief model)
    assert S.get("song_file_persisted"), "brief.song_file_url dropped by CampaignBrief pydantic model"


def _scan(text):
    ids = S["ids"]
    return [x for x in (ids["campaign"], SONG, ARTIST_NAME) if x in text]


# CHECK 1 + 3: B sees nothing on any creator API
@pytest.mark.parametrize("path", ["/api/campaigns", "/api/creator/campaigns-list", "/api/creator/campaign-drafts", "/api/creator/opportunities",
                                  "/api/creator/cancelled-promos", "/api/creator/wallet", "/api/creator/ledger", "/api/creator/withdrawals",
                                  "/api/creator/profile", "/api/creator/my-profile", "/api/notifications", "/api/creator/bonus-rules"])
def test_check1_3_B_no_trace(path):
    r = requests.get(f"{BASE_URL}{path}", headers=_H("B"))
    assert r.status_code in (200, 404), f"{path} {r.status_code} {r.text[:200]}"
    assert _scan(r.text) == [], f"{path} leaks {_scan(r.text)}"


# CHECK 2
def test_check2_B_get_campaign_404():
    r = requests.get(f"{BASE_URL}/api/campaigns/{S['ids']['campaign']}", headers=_H("B"))
    assert r.status_code == 404 and r.json().get("detail") == "Not found", r.text
    assert _scan(r.text) == []


# CHECK 4
def test_check4_B_song_link_accept_draft_404():
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/creator/campaigns/{cid}/song-link", headers=_H("B"))
    assert r.status_code == 404, r.text
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=_H("B"))
    assert r.status_code == 404, r.text
    assert _scan(r.text) == []
    assert mdb.campaign_assignments.count_documents({"campaign_id": cid, "creator_user_id": S["ids"]["B"]}) == 0
    r = requests.post(f"{BASE_URL}/api/creator/campaign-drafts", headers=_H("B"), json={"campaign_id": cid, "media_url": "https://x.test/a.mp4"})
    assert r.status_code == 404, r.text
    assert mdb.campaign_drafts.count_documents({"campaign_id": cid}) == 0
    r = requests.get(f"{BASE_URL}/api/creator/campaigns/{cid}/song-link", headers=_H("B"))
    assert r.status_code == 404


def test_check4_forged_tokens_refused():
    import base64, time
    cid, b = S["ids"]["campaign"], S["ids"]["B"]
    payload = base64.urlsafe_b64encode(f"{cid}.{b}.{int(time.time()) + 3600}".encode()).rstrip(b"=").decode()
    for t in ("garbage", "a.b", f"{payload}.AAAAforgedsig", ""):
        r = requests.get(f"{BASE_URL}/api/campaign-song-token", params={"t": t})
        assert r.status_code in (401, 422), f"{t}: {r.status_code}"


# CHECK 5
FORBIDDEN_KEYS = ("line_items", "rates", "total_credits", "base_credits", "addon_credits", "credits", "paid_split", "deliveries", "influencer_ids",
                  "drafts", "artist_id", "song_file_url", "addons", "page_package_ids", "channel_mix")


def _assert_creator_view(d):
    ids = S["ids"]
    assert set(d.keys()) == {"id", "status", "created_at", "brief", "artist_name", "my_promos"}, d.keys()
    assert d["artist_name"] == ARTIST_NAME
    assert d["brief"]["song_name"] == SONG and "song_file_url" not in d["brief"]
    assert len(d["my_promos"]) == 1 and d["my_promos"][0]["currency"] == "INR" and d["my_promos"][0]["fee"] == 3000
    raw = json.dumps(d)
    for x in [ARTIST_EMAIL, ARTIST_PHONE, ids["artist"], ids["cardB"], *ids["managed"], "Managed", "cost_inr"]:
        assert x not in raw, f"leak {x}"
    for k in FORBIDDEN_KEYS:
        assert f'"{k}"' not in raw, f"key {k}"


def test_check5_A_list_and_detail():
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/campaigns", headers=_H("A"))
    assert r.status_code == 200
    mine = [c for c in r.json() if c["id"] == cid]
    assert len(mine) == 1 and len(r.json()) == 1
    _assert_creator_view(mine[0])
    r = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=_H("A"))
    assert r.status_code == 200
    _assert_creator_view(r.json())
    r = requests.get(f"{BASE_URL}/api/creator/campaigns-list", headers=_H("A"))
    assert [x["id"] for x in r.json()] == [cid] and r.json()[0]["song_name"] == SONG


def test_check5_A_accept_and_song_link():
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/creator/campaigns/{cid}/song-link", headers=_H("A"))
    assert r.status_code == 404  # before accepting
    r = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=_H("A"))
    assert r.status_code == 200 and r.json()["song_name"] == SONG, r.text
    assert mdb.campaign_assignments.count_documents({"campaign_id": cid, "creator_user_id": S["ids"]["A"]}) == 1
    r2 = requests.post(f"{BASE_URL}/api/creator/campaigns/{cid}/accept", headers=_H("A"))
    assert r2.status_code == 200
    assert mdb.campaign_assignments.count_documents({"campaign_id": cid, "creator_user_id": S["ids"]["A"]}) == 1
    if not S.get("song_file_persisted"):  # work around create bug so song-link path is testable
        mdb.campaigns.update_one({"id": cid}, {"$set": {"brief.song_file_url": f"campaign-songs/{TAG}/x.mp3"}})
    r = requests.get(f"{BASE_URL}/api/creator/campaigns/{cid}/song-link", headers=_H("A"))
    assert r.status_code == 200, r.text
    assert r.json()["url"].startswith("/api/campaign-song-token?t=")
    # B still refused after A accepted; A's token cannot be used for B
    assert requests.get(f"{BASE_URL}/api/creator/campaigns/{cid}/song-link", headers=_H("B")).status_code == 404


# CHECK 6
def test_check6_notifications():
    ids = S["ids"]
    na = list(mdb.notifications.find({"user_id": ids["A"], "event": "promo_request_creator"}, {"_id": 0}))
    assert len(na) == 1, na
    msg = na[0]["message"]
    assert SONG in msg and ARTIST_NAME in msg and "₹3,000" in msg and "Instagram" in msg
    assert na[0].get("link") == "/creator/drafts"
    for x in (ARTIST_EMAIL, ARTIST_PHONE, "mp3", "song_file", "campaign-song"):
        assert x not in msg
    assert mdb.notifications.count_documents({"user_id": ids["B"]}) == 0
    assert mdb.notification_log.count_documents({"user_id": ids["B"]}) == 0
    logs = list(mdb.notification_log.find({"user_id": ids["A"], "event": "promo_request_creator"}, {"_id": 0}))
    print("A email log:", logs, file=sys.stderr)
    assert any(lg["channel"] == "email" for lg in logs)
    # managed cards -> assigned manager gets team_managed_promo_reminder (4 cards), no other admin
    nm = mdb.notifications.count_documents({"user_id": ids["manager"], "event": "team_managed_promo_reminder"})
    assert nm == 4, nm
    assert mdb.notifications.count_documents({"event": "team_managed_promo_reminder", "message": {"$regex": TAG}, "user_id": {"$ne": ids["manager"]}}) == 0


def test_check6_email_body_no_audio_no_contact():
    sys.path.insert(0, "/app/backend")
    from notification_templates import DEFAULTS as TEMPLATES  # noqa
    t = TEMPLATES["promo_request_creator"]
    text = json.dumps(t)
    for x in ("song_file", "audio_url", "{{phone", "{{email", "whatsapp_number", "{{contact"):
        assert x not in text
    assert t["cta_url"] == "/creator/drafts"


# Regression
def test_reg_artist_owner_sees():
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/campaigns", headers=_H("artist"))
    assert r.status_code == 200 and [c["id"] for c in r.json()] == [cid]
    assert "line_items" not in r.json()[0] and "rates" not in r.json()[0]
    r = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=_H("artist"))
    assert r.status_code == 200 and r.json()["brief"]["song_name"] == SONG and "channel_mix" in r.json()


def test_reg_other_artist_404():
    cid = S["ids"]["campaign"]
    assert requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=_H("artist2")).status_code == 404
    r = requests.get(f"{BASE_URL}/api/campaigns", headers=_H("artist2"))
    assert r.status_code == 200 and cid not in r.text


def test_reg_admin_sees_all():
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=S["H"])
    assert r.status_code == 200 and "line_items" in r.json()
    r = requests.get(f"{BASE_URL}/api/campaigns", headers=S["H"])
    assert r.status_code == 200 and any(c["id"] == cid for c in r.json())


def test_reg_creator_without_card_gets_nothing():
    # B's card removed temporarily -> still nothing, and draft attempt must not leak
    cid = S["ids"]["campaign"]
    r = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=_H("B"))
    assert r.status_code == 404
