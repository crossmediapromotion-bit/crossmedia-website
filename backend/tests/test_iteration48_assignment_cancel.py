# Iteration 48: accepted-promo daily reminder, artist cancel after N days, replacement creator, cancel/draft race
import os, uuid, time, threading
from datetime import datetime, timedelta, timezone
import bcrypt, pytest, requests
from pymongo import MongoClient

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = BASE + "/api"
ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
SECRET = ENV["WEBHOOK_CRON_SECRET"].strip('"')
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
ARTIST = db.users.find_one({"email": "tdtest@example.com"})["id"]
PW = "Test@12345"
IST = timezone(timedelta(hours=5, minutes=30))
SONG = "TEST_Song48"
C = {"users": [], "infs": [], "camps": []}
CANCEL_MSG = "This promo was cancelled before your draft was submitted."
DRAFT_MSG = "The creator just submitted a draft — review it before cancelling."


def now(**kw):
    return (datetime.now(timezone.utc) + timedelta(**kw)).isoformat()


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


def mk_creator(tag, rate=5000.0):
    cid = str(uuid.uuid4())
    email = f"test_i48{tag}_{cid[:6]}@example.com"
    db.users.insert_one({"id": cid, "email": email, "email_norm": email, "name": f"TEST_{tag}", "role": "creator", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified",
                         "created_at": now(days=-10), "country": "India"})
    inf = str(uuid.uuid4())
    db.influencers.insert_one({"id": inf, "creator_user_id": cid, "name": f"TEST_{tag}", "username": f"test_{tag}", "cost_inr": rate,
                               "category": "Music", "status": "active"})
    C["users"].append(cid); C["infs"].append(inf)
    return cid, inf, login(email, PW)


def mk_campaign(infs, credits=10, paid_split=None):
    camp = str(uuid.uuid4())
    li = [{"ref_id": i, "cost_inr": 5000, "credits": credits} for i in infs]
    db.campaigns.insert_one({"id": camp, "artist_id": ARTIST, "brief": {"song_name": SONG, "genre": "Pop", "notes": "TEST_brief notes carry over"},
                             "status": "active", "line_items": li, "deliveries": [], "total_credits": credits * len(infs),
                             "paid_split": paid_split or {"referral": 0, "purchased": credits * len(infs)}, "created_at": now(), "test": True})
    C["camps"].append(camp)
    return camp


def accept(s, camp, days_ago=None):
    r = s.post(f"{API}/creator/campaigns/{camp}/accept"); assert r.status_code == 200, r.text
    a = db.campaign_assignments.find_one({"campaign_id": camp, "creator_user_id": s.cid})
    if days_ago is not None:
        db.campaign_assignments.update_one({"id": a["id"]}, {"$set": {"accepted_at": now(days=-days_ago)}})
    return a["id"]


def cron():
    r = requests.post(f"{API}/cron/promos", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200, r.text
    time.sleep(4)


def wallet():
    w = db.artist_wallets.find_one({"user_id": ARTIST}) or {}
    return int(w.get("purchased_credits", 0)), int(w.get("bonus_credits", 0))


def set_wallet(p, b):
    db.artist_wallets.update_one({"user_id": ARTIST}, {"$set": {"purchased_credits": p, "bonus_credits": b}})


@pytest.fixture(scope="module")
def artist():
    return login("tdtest@example.com", PW)


@pytest.fixture(scope="module")
def admin():
    return login("crossmediapromotion@gmail.com", "CrossMedia@2020")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    orig_rules = db.settings.find_one({"id": "promo_rules"}, {"_id": 0})
    yield
    if os.environ.get("KEEP"):
        return
    ids, camps = C["users"], C["camps"]
    db.influencers.delete_many({"$or": [{"creator_user_id": {"$in": ids}}, {"id": {"$in": C["infs"]}}]})
    db.campaign_drafts.delete_many({"$or": [{"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}]})
    db.campaign_assignments.delete_many({"$or": [{"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}]})
    db.campaigns.delete_many({"id": {"$in": camps}})
    db.creator_reliability.delete_many({"creator_id": {"$in": ids}})
    db.credit_transactions.delete_many({"user_id": ARTIST, "campaign_id": {"$in": camps}})
    db.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}},
                                          {"user_id": ARTIST, "event": {"$in": ["promo_cancel_available", "draft_ready"]}, "created_at": {"$gt": now(hours=-3)}}]})
    db.admin_audit_log.delete_many({"$or": [{"campaign_id": {"$in": camps}}, {"creator_id": {"$in": ids}}]})
    for c, k in (("creator_wallets", "user_id"), ("creator_wallet_ledger", "creator_id"), ("terms_acceptances", "user_id")):
        db[c].delete_many({k: {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    if orig_rules:
        db.settings.replace_one({"id": "promo_rules"}, orig_rules)
    set_wallet(0, 0)


def _sess(tag, **kw):
    cid, inf, s = mk_creator(tag, **kw)
    s.cid, s.inf = cid, inf
    return s


def ensure_reminder_hour():
    if datetime.now(IST).hour < 12:
        db.settings.update_one({"id": "promo_rules"}, {"$set": {"draft_reminder_hour_ist": 0}}, upsert=True)
        return True
    return False


# 1. Daily draft reminder once per IST day
def test_daily_reminder_once_per_ist_day():
    tmp = ensure_reminder_hour()
    s = _sess("rem")
    camp = mk_campaign([s.inf])
    aid = accept(s, camp)
    s2 = _sess("remdone")  # creator who submitted a draft gets no reminder
    camp2 = mk_campaign([s2.inf])
    accept(s2, camp2)
    assert s2.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp2, "media_url": "https://example.com/a.mp4"}).status_code == 200
    cron()
    notes = list(db.notifications.find({"user_id": s.cid, "event": "draft_daily_reminder"}))
    assert len(notes) == 1, len(notes)
    assert notes[0]["message"] == f"You have not submitted your draft for {SONG} yet. Please upload it soon so the promo does not get cancelled.", notes[0]["message"]
    assert db.campaign_assignments.find_one({"id": aid})["last_draft_reminder_ist"] == datetime.now(IST).date().isoformat()
    assert db.notifications.count_documents({"user_id": s2.cid, "event": "draft_daily_reminder"}) == 0
    cron()
    assert db.notifications.count_documents({"user_id": s.cid, "event": "draft_daily_reminder"}) == 1
    db.campaign_assignments.update_one({"id": aid}, {"$set": {"last_draft_reminder_ist": (datetime.now(IST).date() - timedelta(days=1)).isoformat()}})
    cron()
    assert db.notifications.count_documents({"user_id": s.cid, "event": "draft_daily_reminder"}) == 2
    print("reminder channels:", {k: notes[0].get(k) for k in ("channels", "email_sent", "emailed", "type")})
    if tmp:
        db.settings.update_one({"id": "promo_rules"}, {"$set": {"draft_reminder_hour_ist": 12}})


# 1b. Reminder hour in the future -> nothing sent
def test_reminder_respects_hour():
    db.settings.update_one({"id": "promo_rules"}, {"$set": {"draft_reminder_hour_ist": 23 if datetime.now(IST).hour < 23 else 24}}, upsert=True)
    s = _sess("remhour")
    camp = mk_campaign([s.inf]); accept(s, camp)
    cron()
    assert db.notifications.count_documents({"user_id": s.cid, "event": "draft_daily_reminder"}) == 0
    db.settings.update_one({"id": "promo_rules"}, {"$unset": {"draft_reminder_hour_ist": ""}})


# 2. Accepted 3 days ago -> cannot cancel
def test_three_days_cannot_cancel(artist):
    s = _sess("d3")
    camp = mk_campaign([s.inf])
    aid = accept(s, camp, days_ago=3)
    rows = artist.get(f"{API}/artist/campaigns/{camp}/creators").json()
    row = [x for x in rows if x["id"] == aid][0]
    assert row["can_cancel"] is False and row["status"] == "accepted", row
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel")
    assert r.status_code == 400 and "4 days" in r.json()["detail"], r.text
    cron()
    assert db.notifications.count_documents({"user_id": ARTIST, "event": "promo_cancel_available", "campaign_id": camp}) == 0


# 3. Accepted 4+ days -> can cancel, artist notified once
def test_four_days_can_cancel_and_notified_once(artist):
    s = _sess("d4")
    camp = mk_campaign([s.inf])
    aid = accept(s, camp, days_ago=4.05)
    row = [x for x in artist.get(f"{API}/artist/campaigns/{camp}/creators").json() if x["id"] == aid][0]
    assert row["can_cancel"] is True and row["creator"] == "TEST_d4", row
    cron(); cron()
    notes = list(db.notifications.find({"user_id": ARTIST, "event": "promo_cancel_available", "campaign_id": camp}))
    assert len(notes) == 1, len(notes)
    assert notes[0]["message"] == "TEST_d4 has not delivered. You can cancel and choose someone else.", notes[0]["message"]


# 4. Cancel: credits back to purchased (referral untouched), creator CANCELLED, uploads blocked, reliability counters
def test_cancel_full_effects(artist, admin):
    set_wallet(20, 7)
    s = _sess("cx")
    camp = mk_campaign([s.inf], credits=10, paid_split={"referral": 3, "purchased": 7})
    aid = accept(s, camp, days_ago=5)
    before_gate = s.get(f"{API}/creator/promo-summary").json()["withdraw"]["count"]
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel")
    assert r.status_code == 200, r.text
    assert r.json()["refunded"] == {"referral": 0, "purchased": 10}, r.json()
    assert wallet() == (30, 7), wallet()
    a = db.campaign_assignments.find_one({"id": aid})
    assert a["status"] == "cancelled" and a["cancel_reason"] == "Not delivered within the agreed time"
    assert artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel").status_code == 400
    lst = s.get(f"{API}/creator/cancelled-promos").json()
    assert any(x["id"] == aid and x["song"] == SONG and x["reason"] == "Not delivered within the agreed time" for x in lst), lst
    r = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"})
    assert r.status_code == 409 and r.json()["detail"] == CANCEL_MSG, r.text
    r = s.get(f"{API}/creator/campaigns/{camp}/song-link"); assert r.status_code == 409, r.text
    r = s.post(f"{API}/creator/campaigns/{camp}/accept"); assert r.status_code == 409, r.text
    rel = admin.get(f"{API}/admin/creators/{s.cid}/reliability").json()
    assert rel == {"missed_deliveries": 1, "cancellations": 1}, rel
    assert s.get(f"{API}/creator/promo-summary").json()["withdraw"]["count"] == before_gate
    assert db.creator_reliability.count_documents({"creator_id": s.cid}) == 1
    assert db.notifications.count_documents({"user_id": s.cid, "event": "promo_cancelled_creator"}) == 1
    tx = db.credit_transactions.find_one({"user_id": ARTIST, "campaign_id": camp, "type": "creator_cancel_refund"})
    assert tx and tx["purchased_credits_added"] == 10 and tx["bonus_credits_added"] == 0
    rows = artist.get(f"{API}/artist/campaigns/{camp}/creators").json()
    assert rows[0]["status"] == "cancelled" and rows[0]["can_cancel"] is False
    # no reminders after cancel
    db.campaign_assignments.update_one({"id": aid}, {"$set": {"last_draft_reminder_ist": "2000-01-01"}})
    tmp = ensure_reminder_hour(); cron()
    assert db.notifications.count_documents({"user_id": s.cid, "event": "draft_daily_reminder"}) == 0
    if tmp:
        db.settings.update_one({"id": "promo_rules"}, {"$set": {"draft_reminder_hour_ist": 12}})


# 5. Cancel after draft submitted -> 409
def test_cancel_after_draft_409(artist):
    s = _sess("dr")
    camp = mk_campaign([s.inf])
    aid = accept(s, camp, days_ago=5)
    assert s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"}).status_code == 200
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel")
    assert r.status_code == 409 and r.json()["detail"] == DRAFT_MSG, r.text
    row = artist.get(f"{API}/artist/campaigns/{camp}/creators").json()[0]
    assert row["can_cancel"] is False and row["status"] == "accepted", row  # status label stays 'accepted' (status set at insert)


# 6. Replacement: 5-creator campaign, one cancelled, replacement charged, status unchanged
def test_replace_flow(artist):
    set_wallet(100, 5)
    ss = [_sess(f"r{i}") for i in range(5)]
    camp = mk_campaign([x.inf for x in ss], credits=10)
    aid = accept(ss[0], camp, days_ago=6)
    for x in ss[1:]:
        accept(x, camp)
    other = [x for x in artist.get(f"{API}/artist/campaigns/{camp}/creators").json() if x["id"] != aid][0]
    assert artist.post(f"{API}/artist/campaigns/{camp}/assignments/{other['id']}/replace", json={"influencer_id": C["infs"][0]}).status_code == 404
    assert artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel").status_code == 200
    assert wallet() == (110, 5)
    assert db.campaigns.find_one({"id": camp})["status"] == "active"
    # already-on-campaign creator rejected
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/replace", json={"influencer_id": ss[1].inf})
    assert r.status_code == 400 and "already on the campaign" in r.json()["detail"], r.text
    new = _sess("rnew", rate=5000.0)
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/replace", json={"influencer_id": new.inf})
    assert r.status_code == 200, r.text
    cr = r.json()["credits"]; assert isinstance(cr, int) and cr > 0
    assert wallet() == (110 - cr, 5), wallet()
    c = db.campaigns.find_one({"id": camp})
    assert c["status"] == "active" and len(c["line_items"]) == 6 and c["line_items"][-1]["replacement_for"] == aid
    assert c["deliveries"][-1]["ref_id"] == new.inf and c["total_credits"] == 50 + cr and c["paid_split"]["purchased"] == 50 + cr
    assert db.campaign_assignments.find_one({"id": aid})["replaced_by"] == new.inf
    row = [x for x in artist.get(f"{API}/artist/campaigns/{camp}/creators").json() if x["id"] == aid][0]
    assert row["replaced"] is True
    new2 = _sess("rnew2")
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/replace", json={"influencer_id": new2.inf})
    assert r.status_code == 400 and r.json()["detail"] == "Already replaced", r.text
    # replacement creator can accept and submit
    accept(new, camp)
    assert new.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/n.mp4"}).status_code == 200


# 6b. Replacement with insufficient credits -> 402 and slot freed
def test_replace_insufficient_credits(artist):
    set_wallet(0, 50)
    s = _sess("rpoor")
    camp = mk_campaign([s.inf], credits=0)
    aid = accept(s, camp, days_ago=6)
    assert artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel").status_code == 200
    new = _sess("rpoornew")
    r = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/replace", json={"influencer_id": new.inf})
    assert r.status_code == 402, r.text
    assert wallet() == (0, 50)
    assert db.campaign_assignments.find_one({"id": aid}).get("replaced_by") is None


# 7. Race: cancel vs draft create concurrently -> exactly one wins
def test_race_cancel_vs_draft(artist):
    s = _sess("race")
    set_wallet(0, 0)
    stats = {"cancel": 0, "draft": 0}
    N = 15
    for i in range(N):
        camp = mk_campaign([s.inf], credits=1)
        aid = accept(s, camp, days_ago=5)
        res = {}
        barrier = threading.Barrier(2)

        def do_cancel():
            barrier.wait(); res["c"] = artist.post(f"{API}/artist/campaigns/{camp}/assignments/{aid}/cancel")

        def do_draft():
            barrier.wait(); res["d"] = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/r.mp4"})

        ts = [threading.Thread(target=do_cancel), threading.Thread(target=do_draft)]
        [t.start() for t in ts]; [t.join() for t in ts]
        c, d = res["c"], res["d"]
        ok = (c.status_code == 200) + (d.status_code == 200)
        assert ok == 1, (i, c.status_code, c.text, d.status_code, d.text)
        if c.status_code == 200:
            stats["cancel"] += 1
            assert d.status_code == 409 and d.json()["detail"] == CANCEL_MSG, d.text
            assert db.campaign_drafts.count_documents({"campaign_id": camp}) == 0
        else:
            stats["draft"] += 1
            assert c.status_code == 409 and c.json()["detail"] == DRAFT_MSG, c.text
            assert db.campaign_assignments.find_one({"id": aid})["status"] != "cancelled"
    print("race stats:", stats)
    assert wallet()[0] == stats["cancel"]


# 8. Cron auth + settings validation for new keys
def test_cron_auth_and_settings(admin):
    assert requests.post(f"{API}/cron/promos").status_code == 401
    assert requests.post(f"{API}/cron/promos", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = admin.put(f"{API}/admin/promo-rules", json={"cancel_after_days": 2.5}); assert r.status_code == 400, r.text
    r = admin.put(f"{API}/admin/promo-rules", json={"cancel_after_days": 6}); assert r.status_code == 200 and r.json()["cancel_after_days"] == 6
    assert admin.get(f"{API}/admin/promo-rules").json()["draft_reminder_hour_ist"] == 12
    r = admin.put(f"{API}/admin/promo-rules", json={"draft_reminder_hour_ist": 0}); print("reminder hour 0 ->", r.status_code, r.text[:120])
    r = admin.put(f"{API}/admin/promo-rules", json={"draft_reminder_hour_ist": 25}); print("reminder hour 25 ->", r.status_code, r.text[:120])
    admin.put(f"{API}/admin/promo-rules", json={"cancel_after_days": 4, "draft_reminder_hour_ist": 12})
    assert admin.get(f"{API}/admin/promo-rules").json()["cancel_after_days"] == 4


# 9. Ownership: other artist / no auth
def test_ownership():
    assert requests.get(f"{API}/artist/campaigns/{uuid.uuid4()}/creators").status_code in (401, 403)


# 10. Small fixes: duplicate live URL also checks previous_live; redo_pending blocks final release in cron
def test_previous_live_dup_and_redo_pending_blocks_release():
    s = _sess("dup")
    camp = mk_campaign([s.inf])
    url = f"https://www.instagram.com/p/TEST48{uuid.uuid4().hex[:8]}/"
    from urllib.parse import urlparse
    d1, d2 = str(uuid.uuid4()), str(uuid.uuid4())
    base = {"campaign_id": camp, "artist_id": ARTIST, "influencer_id": s.inf, "creator_user_id": s.cid, "campaign_name": SONG,
            "content_type": "Instagram Reel", "current_version": 1, "versions": [], "feedback_thread": [], "submitted_at": now()}
    import sys; sys.path.insert(0, "/app/backend")
    from promo_routes import norm_url
    db.campaign_drafts.insert_one({**base, "id": d1, "status": "edit_requested", "live": None,
                                   "previous_live": {"url": url, "url_norm": norm_url(url), "status": "verified"}, "redo_pending": True,
                                   "final_status": "scheduled", "final_inr": 100, "final_available_at": now(days=-1)})
    db.campaign_drafts.insert_one({**base, "id": d2, "status": "approved", "approved_at": now(hours=-1), "live": None, "agreed_fee_inr": 100})
    r = s.post(f"{API}/creator/promos/{d2}/live", json={"url": url, "posted_at": now(minutes=-5)})
    assert r.status_code == 400 and "already been submitted" in r.json()["detail"], r.text
    cron()
    assert db.campaign_drafts.find_one({"id": d1})["final_status"] == "scheduled"
