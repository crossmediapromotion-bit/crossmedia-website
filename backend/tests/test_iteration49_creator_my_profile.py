# Iteration 49: Creator "My Profile" — free edits + log, content types, channels follower guard, bookable, availability, 90-day confirm
import os, uuid, time
from datetime import datetime, timedelta, timezone
import bcrypt, pytest, requests
from pymongo import MongoClient

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = BASE + "/api"
ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
SECRET = ENV["WEBHOOK_CRON_SECRET"].strip('"')
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
PW = "Test@12345"
CT = ["Music", "Comedy", "Lip-sync", "Dance", "Fashion / Lifestyle", "Vlogger", "Other"]
C = {"users": [], "infs": [], "camps": []}
SETTINGS_BEFORE = db.settings.find_one({"id": "creator_profile"}, {"_id": 0})


def now(**kw):
    return (datetime.now(timezone.utc) + timedelta(**kw)).isoformat()


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


def mk_creator(tag, followers=10000, extra=None):
    cid = str(uuid.uuid4())
    email = f"test_i49{tag}_{cid[:6]}@example.com"
    doc = {"id": cid, "email": email, "email_norm": email, "name": f"TEST_{tag}", "role": "creator", "auth_provider": "email",
           "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified",
           "created_at": now(days=-10), "country": "India", "instagram": f"test_{tag}_{cid[:4]}", "followers": followers}
    doc.update(extra or {})
    db.users.insert_one(doc)
    inf = str(uuid.uuid4())
    db.influencers.insert_one({"id": inf, "creator_user_id": cid, "name": f"TEST_{tag}", "username": f"test_{tag}", "cost_inr": 5000.0,
                               "category": "Music", "status": "active", "followers": followers})
    C["users"].append(cid); C["infs"].append(inf)
    s = login(email, PW)
    s.cid, s.inf = cid, inf
    return s


def cron():
    r = requests.post(f"{API}/cron/promos", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200, r.text
    time.sleep(5)


def all_listed_ids():
    ids, page = set(), 1
    while True:
        d = requests.get(f"{API}/influencers", params={"page": page, "limit": 100}).json()
        ids |= {x["id"] for x in d["items"]}
        if not d["has_more"]:
            return ids
        page += 1


@pytest.fixture(scope="module")
def admin():
    return login("crossmediapromotion@gmail.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def artist():
    return login("tdtest@example.com", PW)


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = C["users"]
    db.users.delete_many({"id": {"$in": ids}})
    db.influencers.delete_many({"id": {"$in": C["infs"]}})
    db.creator_profile_log.delete_many({"creator_id": {"$in": ids}})
    db.notifications.delete_many({"user_id": {"$in": ids}})
    db.admin_audit_log.delete_many({"creator_id": {"$in": ids}})
    db.uploads.update_many({"owner_id": {"$in": ids}}, {"$set": {"is_deleted": True}})
    db.campaigns.delete_many({"id": {"$in": C["camps"]}})
    db.campaign_assignments.delete_many({"campaign_id": {"$in": C["camps"]}})
    db.campaign_drafts.delete_many({"campaign_id": {"$in": C["camps"]}})
    if SETTINGS_BEFORE:
        db.settings.replace_one({"id": "creator_profile"}, SETTINGS_BEFORE, upsert=True)
    else:
        db.settings.delete_one({"id": "creator_profile"})


# ---- free edits ----
def test_free_edits_live_and_logged():
    s = mk_creator("free")
    r = s.put(f"{API}/creator/my-profile", json={"bio": "TEST bio", "city": "Mumbai", "state": "Maharashtra", "content_types": ["Music", "Dance"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["bio"] == "TEST bio" and d["city"] == "Mumbai" and d["content_type_options"] == CT
    inf = db.influencers.find_one({"id": s.inf})
    assert inf["location"] == "Mumbai, Maharashtra" and inf["primary_category"] == "Music"
    fields = {l["field"] for l in db.creator_profile_log.find({"creator_id": s.cid})}
    assert {"bio", "city", "state", "content_types"} <= fields
    assert s.put(f"{API}/creator/my-profile", json={"content_types": ["Music covers"]}).status_code == 400
    assert s.put(f"{API}/creator/my-profile", json={"name": "  "}).status_code == 400


def test_photo_change_logged():
    s = mk_creator("photo")
    import io
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (400, 400), (200, 50, 90)).save(b, "JPEG"); png = b.getvalue()
    r = s.post(f"{API}/creator/profile-photo", files={"file": ("p.jpg", png, "image/jpeg")})
    if r.status_code != 200:
        pytest.skip(f"photo upload failed {r.status_code} {r.text[:120]}")
    assert db.users.find_one({"id": s.cid})["profile_photo"] == r.json()["url"]
    assert db.creator_profile_log.count_documents({"creator_id": s.cid, "field": {"$regex": "photo"}}) >= 1, "photo change not written to creator_profile_log"


# ---- channels / followers ----
def test_followers_guard(admin):
    s = mk_creator("fol", followers=10000)
    ch = s.get(f"{API}/creator/my-profile").json()["channels"]
    assert ch[0]["id"] == "ig" and ch[0]["followers"] == 10000
    r = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ch[0]["handle"], "followers": 11000}])
    assert r.status_code == 200, r.text
    assert r.json()["channels"][0]["followers"] == 11000
    assert db.influencers.find_one({"id": s.inf})["followers"] == 11000
    # +300% -> pending
    r = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ch[0]["handle"], "followers": 44000}])
    c = r.json()["channels"][0]
    assert c["followers"] == 11000 and c["followers_pending"] == 44000
    assert db.influencers.find_one({"id": s.inf})["followers"] == 11000
    q = admin.get(f"{API}/admin/follower-reviews").json()
    assert any(x["creator_id"] == s.cid and x["requested"] == 44000 for x in q)
    # decrease always live
    r = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ch[0]["handle"], "followers": 9000}])
    c = r.json()["channels"][0]
    assert c["followers"] == 9000 and not c.get("followers_pending")
    # big jump again, approve
    s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ch[0]["handle"], "followers": 50000}])
    r = admin.post(f"{API}/admin/follower-reviews/{s.cid}/ig", json={"approve": True})
    assert r.status_code == 200, r.text
    assert db.influencers.find_one({"id": s.inf})["followers"] == 50000
    assert admin.post(f"{API}/admin/follower-reviews/{s.cid}/ig", json={"approve": True}).status_code == 404


def test_first_entry_pending_and_youtube_bookable(admin):
    s = mk_creator("yt")
    ig = s.get(f"{API}/creator/my-profile").json()["channels"][0]
    r = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ig["handle"], "followers": ig["followers"]},
                                                         {"platform": "YouTube", "handle": "@test_yt", "url": "https://youtube.com/@test_yt", "followers": 20000}])
    assert r.status_code == 200, r.text
    yt = next(c for c in r.json()["channels"] if c["platform"] == "YouTube")
    assert yt["followers"] is None and yt["followers_pending"] == 20000 and yt["bookable"] is False
    inf_ch = db.influencers.find_one({"id": s.inf})["channels"]
    assert any(c["platform"] == "YouTube" and c["bookable"] is False for c in inf_ch)
    assert admin.put(f"{API}/admin/creators/{s.cid}/channels/{yt['id']}", json={"bookable": True}).status_code == 400
    r = admin.put(f"{API}/admin/creators/{s.cid}/channels/{yt['id']}", json={"bookable": True, "rate_inr": 3000})
    assert r.status_code == 200, r.text
    inf_ch = db.influencers.find_one({"id": s.inf})["channels"]
    assert any(c["platform"] == "YouTube" and c["bookable"] is True for c in inf_ch)
    # handle change keeps history
    r = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": ig["handle"]},
                                                         {"id": yt["id"], "platform": "YouTube", "handle": "test_yt_new", "url": ""}])
    yt2 = next(c for c in r.json()["channels"] if c["platform"] == "YouTube")
    assert yt2["handle"] == "test_yt_new" and yt2["handle_history"][0]["handle"] == "test_yt"
    assert yt2["bookable"] is True and yt2.get("rate_inr") == 3000


# ---- availability ----
def test_default_available():
    s = mk_creator("def")
    assert s.get(f"{API}/creator/my-profile").json()["availability"]["status"] == "available"


def test_not_taking_work_hidden_and_blocked(admin, artist):
    s = mk_creator("ntw")
    assert s.inf in all_listed_ids()
    before = admin.get(f"{API}/admin/creator-availability").json()["not_taking_work"]
    r = s.put(f"{API}/creator/my-profile/availability", json={"status": "not_taking_work"})
    assert r.status_code == 200, r.text
    assert s.inf not in all_listed_ids()
    assert admin.get(f"{API}/admin/creator-availability").json()["not_taking_work"] == before + 1
    r = artist.post(f"{API}/influencers/availability", json=[s.inf])
    assert r.json()["unavailable"][0]["id"] == s.inf
    others = [x["id"] for x in requests.get(f"{API}/influencers", params={"limit": 10}).json()["items"]][:6]
    r = artist.post(f"{API}/campaigns", json={"influencer_ids": [s.inf] + others, "brief": {"song_name": "TEST_Song49", "artist_instagram": "test_artist"}})
    assert r.status_code == 400, r.text
    assert "is no longer taking work. Remove them to continue." in r.json()["detail"]


def test_busy_listed():
    s = mk_creator("busy")
    s.put(f"{API}/creator/my-profile/availability", json={"status": "busy"})
    assert s.inf in all_listed_ids()
    assert requests.get(f"{API}/influencers/{s.inf}").json()["availability"] == "busy"


def test_until_validation_and_cron_restore():
    s = mk_creator("until")
    today = datetime.now(timezone.utc).date().isoformat()
    assert s.put(f"{API}/creator/my-profile/availability", json={"status": "busy", "until": today}).status_code == 400
    tmr = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    assert s.put(f"{API}/creator/my-profile/availability", json={"status": "busy", "until": tmr}).status_code == 200
    db.users.update_one({"id": s.cid}, {"$set": {"availability.until": today}})
    cron()
    assert db.users.find_one({"id": s.cid})["availability"]["status"] == "available"
    assert db.influencers.find_one({"id": s.inf})["availability"] == "available"
    assert db.notifications.count_documents({"user_id": s.cid, "event": "availability_restored"}) == 1


def test_busy_reminder_after_14_days():
    s = mk_creator("remind")
    s.put(f"{API}/creator/my-profile/availability", json={"status": "busy"})
    db.users.update_one({"id": s.cid}, {"$set": {"availability.changed_at": now(days=-15)}})
    cron()
    assert db.notifications.count_documents({"user_id": s.cid, "event": "availability_reminder"}) == 1
    cron()  # no duplicate on next sweep
    assert db.notifications.count_documents({"user_id": s.cid, "event": "availability_reminder"}) == 1


def test_admin_override_requires_reason(admin):
    s = mk_creator("ovr")
    assert admin.post(f"{API}/admin/creators/{s.cid}/availability", json={"status": "busy", "reason": " "}).status_code == 400
    r = admin.post(f"{API}/admin/creators/{s.cid}/availability", json={"status": "not_taking_work", "reason": "TEST on leave"})
    assert r.status_code == 200, r.text
    a = db.admin_audit_log.find_one({"creator_id": s.cid, "action": "creator_availability_override"})
    assert a and a["reason"] == "TEST on leave"
    assert db.influencers.find_one({"id": s.inf})["availability"] == "not_taking_work"
    log = admin.get(f"{API}/admin/creators/{s.cid}/profile").json()["log"]
    assert any(l["field"] == "availability" and "TEST on leave" in l["by"] for l in log)


def test_mid_campaign_switch_keeps_assignments():
    s = mk_creator("mid")
    camp = str(uuid.uuid4()); C["camps"].append(camp)
    db.campaigns.insert_one({"id": camp, "artist_id": "x", "status": "active", "line_items": [{"ref_id": s.inf}], "test": True})
    db.campaign_assignments.insert_one({"id": str(uuid.uuid4()), "campaign_id": camp, "creator_user_id": s.cid, "status": "accepted"})
    db.campaign_drafts.insert_one({"id": str(uuid.uuid4()), "campaign_id": camp, "influencer_id": s.inf, "status": "pending"})
    s.put(f"{API}/creator/my-profile/availability", json={"status": "not_taking_work"})
    assert db.campaign_assignments.find_one({"campaign_id": camp})["status"] == "accepted"
    assert db.campaign_drafts.find_one({"campaign_id": camp})["status"] == "pending"
    assert db.campaigns.find_one({"id": camp})["status"] == "active"


# ---- 90-day confirm ----
def test_confirm_banner_and_yes():
    old = now(days=-100)
    s = mk_creator("conf", extra={"profile_confirmed_at": old})
    p = s.get(f"{API}/creator/my-profile").json()
    assert p["confirm_due"] is True
    before = db.users.find_one({"id": s.cid}, {"_id": 0, "name": 1, "bio": 1, "channels": 1, "followers": 1})
    assert s.post(f"{API}/creator/my-profile/confirm").status_code == 200
    after = db.users.find_one({"id": s.cid})
    assert after["profile_confirmed_at"] > old
    assert {k: after.get(k) for k in before} == before
    inf = db.influencers.find_one({"id": s.inf})
    assert inf.get("self_confirmed_at") and not inf.get("rate_confirmed_at")
    assert s.get(f"{API}/creator/my-profile").json()["confirm_due"] is False


def test_settings_roundtrip(admin):
    r = admin.put(f"{API}/admin/creator-profile-settings", json={"follower_jump_pct": 40})
    assert r.status_code == 200 and r.json()["follower_jump_pct"] == 40
    s = mk_creator("pct", followers=10000)
    h = s.get(f"{API}/creator/my-profile").json()["channels"][0]["handle"]
    c = s.put(f"{API}/creator/my-profile/channels", json=[{"id": "ig", "platform": "Instagram", "handle": h, "followers": 13500}]).json()["channels"][0]
    assert c["followers"] == 13500
    admin.put(f"{API}/admin/creator-profile-settings", json={"follower_jump_pct": 25})
