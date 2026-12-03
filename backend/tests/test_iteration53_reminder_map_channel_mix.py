# Iteration 53: reminder map (draft / re-draft / live URL / verification deadlines from admin promo-rules) + campaign channel mix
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
ADMIN = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
SONG = "TEST_Song53"
C = {"users": [], "infs": [], "camps": [], "pkgs": [], "drafts": []}
S = {}
T0 = datetime.now(timezone.utc).isoformat()


def now(**kw):
    return (datetime.now(timezone.utc) + timedelta(**kw)).isoformat()


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


def mk_user(tag, role, **extra):
    u = str(uuid.uuid4())
    email = f"test_i53{tag}_{u[:6]}@example.com"
    db.users.insert_one({"id": u, "email": email, "email_norm": email, "name": f"TEST_{tag}", "role": role, "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified",
                         "email_verified": True, "created_at": now(days=-10), "country": "India", **extra})
    C["users"].append(u)
    s = login(email, PW)
    s.uid = u
    return s


def mk_creator(tag, rate=5000.0, channels=None):
    s = mk_user(tag, "creator", **({"channels": channels} if channels else {}))
    inf = str(uuid.uuid4())
    db.influencers.insert_one({"id": inf, "creator_user_id": s.uid, "name": f"TEST_{tag}", "username": f"test_{tag}", "cost_inr": rate,
                               "category": "Music", "status": "active", **({"channels": channels} if channels else {})})
    C["infs"].append(inf)
    s.inf = inf
    return s


def mk_campaign(artist_id, infs, credits=10, song=SONG):
    camp = str(uuid.uuid4())
    li = [{"ref_id": i, "cost_inr": 5000, "credits": credits} for i in infs]
    db.campaigns.insert_one({"id": camp, "artist_id": artist_id, "brief": {"song_name": song, "genre": "Pop"}, "status": "active",
                             "line_items": li, "deliveries": [], "total_credits": credits * len(infs),
                             "paid_split": {"referral": 0, "purchased": credits * len(infs)}, "created_at": now(), "test": True})
    C["camps"].append(camp)
    return camp


def cron():
    r = requests.post(f"{API}/cron/promos", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200, r.text
    time.sleep(4)


def notes(user_id, event):
    return list(db.notifications.find({"user_id": user_id, "event": event, "created_at": {"$gt": T0}}, {"_id": 0}))


def draft_doc(artist, cr, camp, **kw):
    d = str(uuid.uuid4())
    db.campaign_drafts.insert_one({"id": d, "campaign_id": camp, "artist_id": artist.uid, "influencer_id": cr.inf, "creator_user_id": cr.uid,
                                   "campaign_name": SONG, "content_type": "Instagram Reel", "current_version": 1,
                                   "versions": [{"version": 1, "media_url": "https://example.com/a.mp4"}], "feedback_thread": [],
                                   "submitted_at": now(), "live": None, "no_post_flagged_at": None, "redraft_missed_at": None,
                                   "verify_overdue_flagged_at": None, **kw})
    C["drafts"].append(d)
    return d


@pytest.fixture(scope="module")
def admin():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def artist():
    a = mk_user("artist", "artist")
    db.artist_wallets.update_one({"user_id": a.uid}, {"$set": {"purchased_credits": 1000, "bonus_credits": 0}}, upsert=True)
    return a


@pytest.fixture(scope="module")
def manager():
    return mk_user("manager", "admin", admin_role="manager")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    orig = db.settings.find_one({"id": "promo_rules"}, {"_id": 0})
    yield
    ids, camps = C["users"], C["camps"]
    db.campaign_drafts.delete_many({"$or": [{"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}, {"id": {"$in": C["drafts"]}}]})
    db.campaign_assignments.delete_many({"$or": [{"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}]})
    db.campaigns.delete_many({"$or": [{"id": {"$in": camps}}, {"artist_id": {"$in": ids}}]})
    db.redrafts.delete_many({"artist_id": {"$in": ids}})
    db.pages_packages.delete_many({"id": {"$in": C["pkgs"]}})
    db.influencers.delete_many({"id": {"$in": C["infs"]}})
    db.creator_reliability.delete_many({"creator_id": {"$in": ids}})
    db.credit_transactions.delete_many({"user_id": {"$in": ids}})
    db.artist_wallets.delete_many({"user_id": {"$in": ids}})
    db.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}},
                                          {"created_at": {"$gt": T0}, "$or": [{"title": {"$regex": "TEST_"}}, {"message": {"$regex": "TEST_"}}]}]})
    db.admin_audit_log.delete_many({"$or": [{"campaign_id": {"$in": camps}}, {"creator_id": {"$in": ids}}, {"draft_id": {"$in": C["drafts"]}}]})
    for c, k in (("creator_wallets", "user_id"), ("creator_wallet_ledger", "creator_id"), ("terms_acceptances", "user_id")):
        db[c].delete_many({k: {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    if orig:
        db.settings.replace_one({"id": "promo_rules"}, orig)


# 1. promo-rules new keys
def test_promo_rules_new_keys(admin):
    d = admin.get(f"{API}/admin/promo-rules").json()
    for k, v in {"draft_deadline_hours": 72, "draft_deadline_reminders": [24, 6], "redraft_hours": 15, "redraft_reminders": [6, 2],
                 "live_url_reminders": [12], "live_url_hours": 24, "review_hours": 24, "verify_working_days": 2}.items():
        assert d[k] == v, (k, d[k])
    r = admin.put(f"{API}/admin/promo-rules", json={"draft_deadline_hours": 48, "draft_deadline_reminders": [3, 12], "redraft_hours": 10, "live_url_reminders": [8, 4]})
    assert r.status_code == 200, r.text
    g = admin.get(f"{API}/admin/promo-rules").json()
    assert g["draft_deadline_hours"] == 48 and g["draft_deadline_reminders"] == [12, 3] and g["redraft_hours"] == 10 and g["live_url_reminders"] == [8, 4], g
    assert admin.put(f"{API}/admin/promo-rules", json={"redraft_hours": 0}).status_code == 400
    assert admin.put(f"{API}/admin/promo-rules", json={"draft_deadline_reminders": []}).status_code == 400
    assert admin.put(f"{API}/admin/promo-rules", json={"live_url_reminders": [-1]}).status_code == 400
    r = admin.put(f"{API}/admin/promo-rules", json={"draft_deadline_hours": 72, "draft_deadline_reminders": [24, 6], "redraft_hours": 15, "live_url_reminders": [12]})
    assert r.status_code == 200


# 2. Draft deadline reminders 24h / 6h then missed
def test_draft_deadline_flow(artist, manager):
    cr = mk_creator("draft")
    camp = mk_campaign(artist.uid, [cr.inf])
    assert cr.post(f"{API}/creator/campaigns/{camp}/accept").status_code == 200
    a = db.campaign_assignments.find_one({"campaign_id": camp, "creator_user_id": cr.uid})
    db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"accepted_at": now(hours=-50)}})
    cron()
    n = notes(cr.uid, "draft_due_reminder")
    assert len(n) == 1 and n[0]["title"] == f"24 hours left to submit your draft for {SONG}.", n
    cron()
    assert len(notes(cr.uid, "draft_due_reminder")) == 1
    db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"accepted_at": now(hours=-67)}})
    cron()
    n = notes(cr.uid, "draft_due_reminder")
    assert len(n) == 2 and any(x["title"] == f"6 hours left to submit your draft for {SONG}." for x in n), [x["title"] for x in n]
    db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"accepted_at": now(hours=-73)}})
    cron(); cron()
    assert db.campaign_assignments.find_one({"id": a["id"]}).get("draft_missed_at")
    adm = notes(manager.uid, "admin_draft_missed")
    assert len(adm) == 1 and "TEST_draft" in adm[0]["title"] and SONG in adm[0]["title"], adm
    art = notes(artist.uid, "draft_missed_artist")
    assert len(art) == 1 and art[0]["title"] == f"TEST_draft missed the draft deadline for {SONG}." and art[0].get("campaign_id") == camp, art
    assert len(notes(cr.uid, "draft_due_reminder")) == 2


# 2b. Jump straight inside 6h window -> only one reminder ('6 hours'), not two
def test_draft_deadline_jump_single(artist):
    cr = mk_creator("jump")
    camp = mk_campaign(artist.uid, [cr.inf])
    cr.post(f"{API}/creator/campaigns/{camp}/accept")
    db.campaign_assignments.update_one({"campaign_id": camp}, {"$set": {"accepted_at": now(hours=-67)}})
    cron()
    n = notes(cr.uid, "draft_due_reminder")
    assert len(n) == 1 and n[0]["title"].startswith("6 hours left"), [x["title"] for x in n]


# 3. Free re-draft: due set on request, 6h reminder, missed -> admin + artist; revised clears due
def test_redraft_free(artist, manager):
    cr = mk_creator("redraft")
    camp = mk_campaign(artist.uid, [cr.inf])
    cr.post(f"{API}/creator/campaigns/{camp}/accept")
    r = cr.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"})
    assert r.status_code == 200, r.text
    d = db.campaign_drafts.find_one({"campaign_id": camp})
    r = artist.post(f"{API}/artist/campaign-drafts/{d['id']}/request-edit", json={"feedback": "TEST_ change chorus", "kind": "guidelines"})
    assert r.status_code == 200, r.text
    d = db.campaign_drafts.find_one({"id": d["id"]})
    due = datetime.fromisoformat(d["redraft_due_at"])
    assert abs((due - datetime.now(timezone.utc)).total_seconds() / 3600 - 15) < 0.1, d["redraft_due_at"]
    db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"redraft_due_at": now(hours=5)}})
    cron()
    n = notes(cr.uid, "redraft_due_reminder")
    assert len(n) == 1 and n[0]["title"] == f"6 hours left to submit your re-draft for {SONG}.", n
    db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"redraft_due_at": now(hours=1.5)}})
    cron()
    n = notes(cr.uid, "redraft_due_reminder")
    assert len(n) == 2 and any(x["title"].startswith("2 hours left") for x in n), [x["title"] for x in n]
    db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"redraft_due_at": now(minutes=-5)}})
    cron(); cron()
    assert db.campaign_drafts.find_one({"id": d["id"]}).get("redraft_missed_at")
    adm = notes(manager.uid, "admin_redraft_missed")
    assert len(adm) == 1 and SONG in adm[0]["title"] and "TEST_redraft" in adm[0]["title"], adm
    art = notes(artist.uid, "redraft_missed_artist")
    assert len(art) == 1 and SONG in art[0]["title"], art
    assert artist.get(f"{API}/artist/campaign-drafts").status_code in (200, 404)
    r = cr.post(f"{API}/creator/campaign-drafts/{d['id']}/revised", json={"media_url": "https://example.com/b.mp4"})
    assert r.status_code == 200, r.text
    assert db.campaign_drafts.find_one({"id": d["id"]}).get("redraft_due_at") is None


# 4. Paid re-draft: missed -> paid artist notice, cancel 400 before deadline, refund after
def test_redraft_paid_cancel(artist):
    cr = mk_creator("paid")
    camp = mk_campaign(artist.uid, [cr.inf])
    cr.post(f"{API}/creator/campaigns/{camp}/accept")
    cr.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"})
    d = db.campaign_drafts.find_one({"campaign_id": camp})
    bal0 = db.artist_wallets.find_one({"user_id": artist.uid})["purchased_credits"]
    r = artist.post(f"{API}/artist/campaign-drafts/{d['id']}/request-edit", json={"feedback": "TEST_ different take", "kind": "different_take", "confirm": True})
    assert r.status_code == 200, r.text
    charged = r.json()["charged"]
    assert charged > 0
    assert db.artist_wallets.find_one({"user_id": artist.uid})["purchased_credits"] == bal0 - charged
    r = artist.post(f"{API}/artist/campaign-drafts/{d['id']}/cancel-redraft")
    assert r.status_code == 400, r.text
    db.campaign_drafts.update_one({"id": d["id"]}, {"$set": {"redraft_due_at": now(minutes=-5)}})
    cron()
    art = notes(artist.uid, "redraft_missed_artist_paid")
    assert len(art) == 1 and SONG in art[0]["title"] and str(charged) in art[0]["message"], art
    r = artist.post(f"{API}/artist/campaign-drafts/{d['id']}/cancel-redraft")
    assert r.status_code == 200 and r.json()["credits"] == charged, r.text
    assert db.artist_wallets.find_one({"user_id": artist.uid})["purchased_credits"] == bal0
    dd = db.campaign_drafts.find_one({"id": d["id"]})
    assert dd["status"] == "approved" and dd.get("redraft_due_at") is None, (dd["status"], dd.get("redraft_due_at"))
    assert db.redrafts.find_one({"draft_id": d["id"]})["status"] == "cancelled_by_artist"
    assert artist.post(f"{API}/artist/campaign-drafts/{d['id']}/cancel-redraft").status_code == 404
    S["paid_draft"] = d["id"]


# 5. Live URL reminder 12h + no-post flag after 24h
def test_live_url(artist, manager):
    cr = mk_creator("live")
    camp = mk_campaign(artist.uid, [cr.inf])
    d = draft_doc(artist, cr, camp, status="approved", approved_at=now(hours=-13))
    cron()
    n = notes(cr.uid, "live_url_reminder")
    assert len(n) == 1 and n[0]["title"] == f"12 hours left to submit the live post link for {SONG}.", n
    cron()
    assert len(notes(cr.uid, "live_url_reminder")) == 1
    db.campaign_drafts.update_one({"id": d}, {"$set": {"approved_at": now(hours=-25)}})
    cron(); cron()
    assert db.campaign_drafts.find_one({"id": d}).get("no_post_flagged_at")
    assert len(notes(cr.uid, "promo_no_post")) == 1
    adm = notes(manager.uid, "admin_promo_no_post")
    assert len(adm) == 1 and SONG in adm[0]["title"], adm


# 6. Verification overdue -> manager notified with song; owner not (manager exists)
def test_verify_overdue(artist, manager, admin):
    cr = mk_creator("verify")
    camp = mk_campaign(artist.uid, [cr.inf])
    d = draft_doc(artist, cr, camp, status="approved", approved_at=now(days=-6),
                  live={"url": "https://www.instagram.com/p/TEST53x/", "url_norm": "instagram.com/p/test53x", "posted_at": now(days=-5),
                        "submitted_at": now(days=-5), "status": "pending"})
    cron(); cron()
    assert db.campaign_drafts.find_one({"id": d}).get("verify_overdue_flagged_at")
    m = notes(manager.uid, "admin_promo_verify_overdue")
    assert len(m) == 1 and SONG in m[0]["message"], m
    owner = db.users.find_one({"email": ADMIN[0]})["id"]
    assert len(notes(owner, "admin_promo_verify_overdue")) == 0


# 7. Every reminder title names the song, none generic
def test_titles_name_song():
    evs = ["draft_due_reminder", "redraft_due_reminder", "live_url_reminder", "draft_missed_artist", "redraft_missed_artist",
           "redraft_missed_artist_paid", "admin_draft_missed", "admin_redraft_missed", "admin_promo_no_post", "promo_no_post"]
    docs = list(db.notifications.find({"user_id": {"$in": C["users"]}, "event": {"$in": evs}}, {"_id": 0, "event": 1, "title": 1}))
    assert len(docs) >= 10
    bad = [x for x in docs if SONG not in x["title"] or "action required" in x["title"].lower()]
    assert not bad, bad


# 8. Channel mix on placed campaign: 5 creators (1 on IG+YT) + 1 page bundle
def test_channel_mix(admin):
    a = mk_user("mixartist", "artist")
    db.artist_wallets.update_one({"user_id": a.uid}, {"$set": {"purchased_credits": 100000, "bonus_credits": 0}}, upsert=True)
    yt = "yt_" + uuid.uuid4().hex[:6]
    chs = [{"id": "ig", "platform": "Instagram", "handle": "test_mix", "url": "", "followers": 50000, "bookable": True, "handle_history": []},
           {"id": yt, "platform": "YouTube", "handle": "test_mix_yt", "url": "", "followers": 90000, "bookable": False, "handle_history": []}]
    multi = mk_creator("mixmulti", 6500.0, channels=chs)
    r = admin.put(f"{API}/admin/creators/{multi.uid}/channels/{yt}", json={"bookable": True, "rate_inr": 13000})
    assert r.status_code == 200, r.text
    others = [mk_creator(f"mix{i}") for i in range(4)]
    pkg = str(uuid.uuid4())
    db.pages_packages.insert_one({"id": pkg, "title": "TEST_Bundle53", "cost_inr": 20000, "num_pages": 12, "status": "active", "published": True})
    C["pkgs"].append(pkg)
    ids = [multi.inf] + [o.inf for o in others]
    r = a.post(f"{API}/campaigns", json={"influencer_ids": ids, "channel_picks": {multi.inf: ["ig", yt]}, "page_package_ids": [pkg],
                                         "brief": {"song_name": SONG, "artist_instagram": "@test53", "genre": "Pop", "is_released": True}})
    assert r.status_code == 200, r.text
    cid = r.json()["campaign_id"]
    C["camps"].append(cid)
    camp = db.campaigns.find_one({"id": cid})
    mix = a.get(f"{API}/campaigns/{cid}").json()["channel_mix"]
    assert mix["creators"] == 5 and mix["promos"] == 6, mix
    rows = {x["platform"]: x for x in mix["rows"]}
    assert rows["Instagram"]["creators"] == 5 and rows["Instagram"]["count"] == 5 and rows["YouTube"]["count"] == 1, rows
    assert mix["pages"]["bundles"] == 1 and mix["pages"]["pages"] == 12, mix["pages"]
    assert mix["total"] == camp["total_credits"], (mix["total"], camp["total_credits"])
    assert all(r["posted"] == 0 for r in mix["rows"])
    # mark one IG promo live -> posted 1 of 5
    multi.post(f"{API}/creator/campaigns/{cid}/accept")
    db.campaign_drafts.insert_one({"id": str(uuid.uuid4()), "campaign_id": cid, "artist_id": a.uid, "influencer_id": others[0].inf,
                                   "creator_user_id": others[0].uid, "channel_id": "ig", "status": "approved", "live": {"status": "pending"}})
    mix = a.get(f"{API}/campaigns/{cid}").json()["channel_mix"]
    rows = {x["platform"]: x for x in mix["rows"]}
    assert rows["Instagram"]["posted"] == 1 and rows["YouTube"]["posted"] == 0, rows
    S["mix"] = {"artist": a, "cid": cid, "ids": ids, "yt": yt, "multi": multi.inf, "pkg": pkg}
    print("mix:", mix)
