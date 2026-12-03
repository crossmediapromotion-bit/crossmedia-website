# Iteration 46: promo lifecycle, withdrawal gate, 50% advances, rate change requests, verification queue, cron sweep
import os, uuid, time
from datetime import datetime, timedelta, timezone
import bcrypt, pytest, requests
from pymongo import MongoClient

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = BASE + "/api"
ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
SECRET = ENV["WEBHOOK_CRON_SECRET"].strip('"')
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
ARTIST = db.users.find_one({"email": "tdtest@example.com"})["id"]
PW = "Test@12345"
CREATED = {"users": [], "campaigns": [], "drafts": []}


def now(**kw):
    return (datetime.now(timezone.utc) + timedelta(**kw)).isoformat()


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return s


@pytest.fixture(scope="module")
def admin():
    return login("crossmediapromotion@gmail.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def artist():
    return login("tdtest@example.com", PW)


def mk_creator(tag, eligible=False, rate=5000.0, created_days_ago=10):
    cid = str(uuid.uuid4())
    email = f"test_{tag}_{cid[:6]}@example.com"
    db.users.insert_one({"id": cid, "email": email, "email_norm": email, "name": f"TEST_{tag}", "role": "creator", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "verification_status": "verified",
                         "advance_eligible": eligible, "created_at": now(days=-created_days_ago), "country": "India"})
    inf = str(uuid.uuid4())
    db.influencers.insert_one({"id": inf, "creator_user_id": cid, "name": f"TEST_{tag}", "cost_inr": rate, "category": "Music"})
    CREATED["users"].append(cid)
    return cid, inf, login(email, PW)


def mk_campaign(inf, cost, song="TEST_Song", assign_cid=None):
    camp = str(uuid.uuid4())
    db.campaigns.insert_one({"id": camp, "artist_id": ARTIST, "brief": {"song_name": song}, "status": "active",
                             "line_items": [{"ref_id": inf, "cost_inr": cost, "credits": 1}], "created_at": now(), "test": True})
    CREATED["campaigns"].append(camp)
    if assign_cid:
        db.campaign_assignments.insert_one({"id": str(uuid.uuid4()), "campaign_id": camp, "creator_user_id": assign_cid, "artist_id": ARTIST, "accepted_at": now()})
    return camp


def mk_draft(cid, inf, camp, status="approved", live=None, fee=3000.0, **extra):
    did = str(uuid.uuid4())
    db.campaign_drafts.insert_one({"id": did, "campaign_id": camp, "artist_id": ARTIST, "influencer_id": inf, "creator_user_id": cid,
                                   "campaign_name": "TEST_Song", "content_type": "Instagram Reel", "current_version": 1, "status": status,
                                   "versions": [{"version": 1, "media_url": "https://example.com/v.mp4", "submitted_at": now()}],
                                   "feedback_thread": [], "submitted_at": now(), "approved_at": now(hours=-1) if status == "approved" else None,
                                   "agreed_fee_inr": fee, "live": live, **extra})
    CREATED["drafts"].append(did)
    return did


def set_wallet(cid, earnings):
    db.creator_wallets.update_one({"user_id": cid}, {"$set": {"currency": "INR", "earnings_local": earnings, "earnings_inr": earnings,
                                  "earnings_processing_local": 0, "earnings_processing_inr": 0, "bonus_local": 0, "bonus_inr": 0,
                                  "bonus_processing_local": 0, "bonus_processing_inr": 0}}, upsert=True)


def payout_details(cid):
    db.payout_details.insert_one({"creator_id": cid, "country": "India", "method": "upi", "holder_name": "TEST", "upi": "test@upi",
                                  "complete": True, "doc_key": "test/doc.pdf", "doc_type": "pan", "pan": "ABCDE1234F"})


def cron():
    r = requests.post(f"{API}/cron/promos", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 200, r.text
    time.sleep(4)


def earnings(cid):
    return (db.creator_wallets.find_one({"user_id": cid}) or {}).get("earnings_inr", 0)


def verified(n, days_ago=1):
    return {"url": f"https://www.instagram.com/p/TEST{uuid.uuid4().hex[:8]}/", "status": "verified", "posted_at": now(days=-days_ago - 1),
            "submitted_at": now(days=-days_ago - 1), "verified_at": now(days=-days_ago, minutes=-n)}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if os.environ.get("KEEP"):
        return
    ids = CREATED["users"]
    for c in ("influencers",):
        db[c].delete_many({"creator_user_id": {"$in": ids}})
    db.campaign_drafts.delete_many({"$or": [{"id": {"$in": CREATED["drafts"]}}, {"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": CREATED["campaigns"]}}]})
    db.campaigns.delete_many({"id": {"$in": CREATED["campaigns"]}})
    db.campaign_assignments.delete_many({"creator_user_id": {"$in": ids}})
    for c, k in (("creator_advances", "creator_id"), ("rate_change_requests", "creator_id"), ("creator_wallets", "user_id"),
                 ("creator_wallet_ledger", "creator_id"), ("payout_requests", "creator_id"), ("payout_details", "creator_id"),
                 ("notifications", "user_id"), ("admin_audit_log", "creator_id")):
        db[c].delete_many({k: {"$in": ids}})
    db.admin_audit_log.delete_many({"draft_id": {"$in": CREATED["drafts"]}})
    db.notifications.delete_many({"user_id": ARTIST, "event": {"$in": ["draft_auto_approved_artist", "draft_review_reminder", "promo_live_verified", "draft_ready", "draft_revised"]}})
    db.users.delete_many({"id": {"$in": ids}})


# T1 withdrawal gate locked at 3/5
def test_t1_gate_locked():
    cid, inf, s = mk_creator("t1")
    camp = mk_campaign(inf, 3000)
    for i in range(3):
        mk_draft(cid, inf, camp, live=verified(i))
    w = s.get(f"{API}/creator/promo-summary").json()["withdraw"]
    assert w == {"count": 3, "needed": 5, "unlocked": False, "idle_unlock": False}, w
    set_wallet(cid, 2000); payout_details(cid)
    r = s.post(f"{API}/creator/withdrawals", json={"wallet": "earnings", "amount": 1000, "accept_terms": True})
    assert r.status_code == 400 and r.json()["detail"] == "Withdrawal unlocks after 5 completed promos — you have 3", r.text
    os.makedirs("/tmp/t46", exist_ok=True); open("/tmp/t46/t1_email", "w").write(db.users.find_one({"id": cid})["email"])


# T2 unlocked at 5, withdrawal resets counter
def test_t2_gate_unlocked_and_reset():
    cid, inf, s = mk_creator("t2")
    camp = mk_campaign(inf, 3000)
    for i in range(5):
        mk_draft(cid, inf, camp, live=verified(i))
    assert s.get(f"{API}/creator/promo-summary").json()["withdraw"]["unlocked"] is True
    set_wallet(cid, 2000); payout_details(cid)
    r = s.post(f"{API}/creator/withdrawals", json={"wallet": "earnings", "amount": 600, "accept_terms": True})
    assert r.status_code == 200, r.text
    assert db.users.find_one({"id": cid}).get("promo_counter_reset_at")
    w = s.get(f"{API}/creator/promo-summary").json()["withdraw"]
    assert w["count"] == 0 and w["unlocked"] is False, w
    # 500 min still enforced (on fresh 5-unlocked creator)
    cid2, inf2, s2 = mk_creator("t2b")
    camp2 = mk_campaign(inf2, 3000)
    for i in range(5):
        mk_draft(cid2, inf2, camp2, live=verified(i))
    set_wallet(cid2, 2000); payout_details(cid2)
    r = s2.post(f"{API}/creator/withdrawals", json={"wallet": "earnings", "amount": 400, "accept_terms": True})
    assert r.status_code == 400 and "minimum" in r.json()["detail"].lower(), r.text


# T3 idle unlock after 90 days
def test_t3_idle_unlock():
    cid, inf, s = mk_creator("t3", created_days_ago=200)
    camp = mk_campaign(inf, 3000)
    for i in range(3):
        mk_draft(cid, inf, camp, live=verified(i, days_ago=95))
    w = s.get(f"{API}/creator/promo-summary").json()["withdraw"]
    assert w["unlocked"] is True and w["idle_unlock"] is True and w["count"] == 3, w
    open("/tmp/t46/t3_email", "w").write(db.users.find_one({"id": cid})["email"])


# T4/T5 advance visibility
def test_t4_t5_advance_hidden():
    cid, inf, s = mk_creator("t4", eligible=False)
    mk_campaign(inf, 15000, assign_cid=cid)
    assert s.get(f"{API}/creator/promo-summary").json()["advance_options"] == []
    open("/tmp/t46/t4_email", "w").write(db.users.find_one({"id": cid})["email"])
    cid5, inf5, s5 = mk_creator("t5", eligible=True)
    c5 = mk_campaign(inf5, 8000, assign_cid=cid5)
    assert s5.get(f"{API}/creator/promo-summary").json()["advance_options"] == []
    assert s5.post(f"{API}/creator/advances", json={"campaign_id": c5}).status_code == 404


# T6 advance full flow
def test_t6_advance_flow(admin):
    cid, inf, s = mk_creator("t6", eligible=True)
    camp = mk_campaign(inf, 15000, assign_cid=cid)
    opts = s.get(f"{API}/creator/promo-summary").json()["advance_options"]
    assert len(opts) == 1 and opts[0]["amount_inr"] == 7500
    r = s.post(f"{API}/creator/advances", json={"campaign_id": camp}); assert r.status_code == 200, r.text
    aid = r.json()["id"]; assert r.json()["amount_inr"] == 7500
    assert s.post(f"{API}/creator/advances", json={"campaign_id": camp}).status_code == 400
    assert admin.post(f"{API}/admin/advances/{aid}/approve", json={"reference": ""}).status_code == 400
    assert admin.post(f"{API}/admin/advances/{aid}/approve", json={"reference": "UTR123"}).status_code == 200
    assert db.creator_advances.find_one({"id": aid})["status"] == "paid"
    did = mk_draft(cid, inf, camp, fee=15000)
    posted = now(hours=-2)
    r = s.post(f"{API}/creator/promos/{did}/live", json={"url": f"https://www.instagram.com/p/TEST6{uuid.uuid4().hex[:6]}/", "posted_at": posted})
    assert r.status_code == 200, r.text
    d = db.campaign_drafts.find_one({"id": did})
    exp = datetime.fromisoformat(posted) + timedelta(days=15)
    assert datetime.fromisoformat(d["final_available_at"]) == exp
    assert admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did]}).json()["verified"] == [did]
    d = db.campaign_drafts.find_one({"id": did}); a = db.creator_advances.find_one({"id": aid})
    assert d["final_status"] == "scheduled" and d["final_inr"] == 7500 and a["final_available_at"] == d["final_available_at"]
    assert earnings(cid) == 0
    open("/tmp/t46/t6_email", "w").write(db.users.find_one({"id": cid})["email"])
    # takedown before final → hold (on a second promo)
    camp2 = mk_campaign(inf, 15000, assign_cid=cid)
    r = s.post(f"{API}/creator/advances", json={"campaign_id": camp2}); aid2 = r.json()["id"]
    admin.post(f"{API}/admin/advances/{aid2}/approve", json={"reference": "UTR124"})
    did2 = mk_draft(cid, inf, camp2, fee=15000)
    assert s.post(f"{API}/creator/promos/{did2}/live", json={"url": f"https://www.instagram.com/p/TEST6b{uuid.uuid4().hex[:6]}/", "posted_at": now(hours=-1)}).status_code == 200
    admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did2]})
    r = admin.post(f"{API}/admin/promos/{did2}/takedown"); assert r.json()["final_hold"] is True, r.text
    summ = s.get(f"{API}/creator/promo-summary").json()
    assert any(x["id"] == aid2 and x["final_hold"] for x in summ["advances"])
    # backdate first and sweep → paid
    past = now(days=-1)
    db.campaign_drafts.update_one({"id": did}, {"$set": {"final_available_at": past}})
    db.campaign_drafts.update_one({"id": did2}, {"$set": {"final_available_at": past}})
    cron()
    assert db.campaign_drafts.find_one({"id": did})["final_status"] == "paid"
    assert earnings(cid) == 7500, earnings(cid)
    assert db.creator_advances.find_one({"id": aid})["status"] == "settled"
    assert db.campaign_drafts.find_one({"id": did2})["final_status"] == "scheduled"  # held


# T7 not delivered → outstanding & recovery
def test_t7_not_delivered(admin):
    cid, inf, s = mk_creator("t7", eligible=True)
    camp = mk_campaign(inf, 12000, assign_cid=cid)
    aid = s.post(f"{API}/creator/advances", json={"campaign_id": camp}).json()["id"]
    admin.post(f"{API}/admin/advances/{aid}/approve", json={"reference": "UTR7"})
    r = admin.post(f"{API}/admin/advances/{aid}/not-delivered"); assert r.status_code == 200, r.text
    u = db.users.find_one({"id": cid})
    assert u["advance_outstanding_inr"] == 6000 and u["advance_eligible"] is False
    st = admin.get(f"{API}/admin/creators/{cid}/advance-status").json()
    assert st["advance_outstanding_inr"] == 6000 and st["advance_eligible"] is False
    assert s.get(f"{API}/creator/promo-summary").json()["advance_outstanding_inr"] == 6000
    camp2 = mk_campaign(inf, 4000)
    did = mk_draft(cid, inf, camp2, fee=4000)
    assert s.post(f"{API}/creator/promos/{did}/live", json={"url": f"https://www.instagram.com/p/TEST7{uuid.uuid4().hex[:6]}/", "posted_at": now(hours=-1)}).status_code == 200
    admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did]})
    assert earnings(cid) == 0
    assert db.users.find_one({"id": cid})["advance_outstanding_inr"] == 2000
    assert db.creator_wallet_ledger.find_one({"creator_id": cid, "reason_key": "advance_recovery"})["reason"].startswith("Advance recovered")
    open("/tmp/t46/t7_email", "w").write(db.users.find_one({"id": cid})["email"]); open("/tmp/t46/t7_id", "w").write(cid)


# T8/T9 rate change requests
def test_t8_t9_rate_requests(admin):
    cid, inf, s = mk_creator("t8", rate=5000)
    camp = mk_campaign(inf, 5000)
    did = mk_draft(cid, inf, camp, status="pending_review", fee=5000)
    assert s.put(f"{API}/creator/profile/rate", json={"rate_amount": "9000"}).status_code == 403
    assert s.get(f"{API}/creator/rate-request").json()["current_inr"] == 5000
    rid = s.post(f"{API}/creator/rate-request", json={"proposed_inr": 7000, "reason": "More followers"}).json()["id"]
    assert s.get(f"{API}/creator/rate-request").json()["last"]["status"] == "under_review"
    assert s.post(f"{API}/creator/rate-request", json={"proposed_inr": 8000, "reason": "x"}).status_code == 400
    assert admin.post(f"{API}/admin/rate-requests/{rid}/accept").status_code == 200
    assert db.influencers.find_one({"id": inf})["cost_inr"] == 7000
    a = db.admin_audit_log.find_one({"action": "rate_change", "request_id": rid})
    assert a["via"] == "accept" and a["old_inr"] == 5000 and a["new_inr"] == 7000 and a["by"] and a["at"]
    # T9 snapshot unchanged
    assert db.campaigns.find_one({"id": camp})["line_items"][0]["cost_inr"] == 5000
    assert db.campaign_drafts.find_one({"id": did})["agreed_fee_inr"] == 5000
    # cooldown
    assert s.post(f"{API}/creator/rate-request", json={"proposed_inr": 8000, "reason": "again"}).status_code == 400
    # decline with reason
    c2, i2, s2 = mk_creator("t8b", rate=5000)
    r2 = s2.post(f"{API}/creator/rate-request", json={"proposed_inr": 9000, "reason": "r"}).json()["id"]
    assert admin.post(f"{API}/admin/rate-requests/{r2}/decline", json={"reason": ""}).status_code == 400
    assert admin.post(f"{API}/admin/rate-requests/{r2}/decline", json={"reason": "TEST_too high"}).status_code == 200
    assert s2.get(f"{API}/creator/rate-request").json()["last"]["decline_reason"] == "TEST_too high"
    open("/tmp/t46/t8b_email", "w").write(db.users.find_one({"id": c2})["email"])
    # negotiate → accept
    c3, i3, s3 = mk_creator("t8c", rate=5000)
    r3 = s3.post(f"{API}/creator/rate-request", json={"proposed_inr": 9000, "reason": "r"}).json()["id"]
    assert admin.post(f"{API}/admin/rate-requests/{r3}/negotiate", json={"counter_inr": 6500}).status_code == 200
    assert admin.post(f"{API}/admin/rate-requests/{r3}/negotiate", json={"counter_inr": 6000}).status_code == 400
    last = s3.get(f"{API}/creator/rate-request").json()["last"]
    assert last["status"] == "countered" and last["counter_inr"] == 6500
    assert s3.post(f"{API}/creator/rate-request/{r3}/counter", json={"accept": True}).status_code == 200
    assert db.influencers.find_one({"id": i3})["cost_inr"] == 6500
    assert db.admin_audit_log.find_one({"action": "rate_change", "request_id": r3})["via"] == "negotiation"
    # negotiate → decline
    c4, i4, s4 = mk_creator("t8d", rate=5000)
    r4 = s4.post(f"{API}/creator/rate-request", json={"proposed_inr": 9000, "reason": "r"}).json()["id"]
    admin.post(f"{API}/admin/rate-requests/{r4}/negotiate", json={"counter_inr": 6000})
    open("/tmp/t46/t8d_email", "w").write(db.users.find_one({"id": c4})["email"]); open("/tmp/t46/t8d_rid", "w").write(r4)


# T10 lifecycle timers + sweep
def test_t10_lifecycle(artist):
    cid, inf, s = mk_creator("t10")
    camp = mk_campaign(inf, 4000)
    r = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"}); assert r.status_code == 200, r.text
    did = r.json()["id"]; CREATED["drafts"].append(did)
    d = db.campaign_drafts.find_one({"id": did})
    due = datetime.fromisoformat(d["review_due_at"]); assert abs((due - datetime.now(timezone.utc)).total_seconds() - 86400) < 120
    assert d["agreed_fee_inr"] == 4000
    lst = [x for x in artist.get(f"{API}/artist/campaign-drafts").json() if x["id"] == did][0]
    assert lst["review_due_at"] and "agreed_fee_inr" not in lst
    # request re-draft then revised resets clock
    db.campaign_drafts.update_one({"id": did}, {"$set": {"review_due_at": now(hours=10)}})
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/request-edit", json={"feedback": "fix", "kind": "guidelines"}).status_code == 200
    assert s.post(f"{API}/creator/campaign-drafts/{did}/revised", json={"media_url": "https://example.com/b.mp4"}).status_code == 200
    due2 = datetime.fromisoformat(db.campaign_drafts.find_one({"id": did})["review_due_at"])
    assert (due2 - datetime.now(timezone.utc)).total_seconds() > 86000
    # reminders
    db.campaign_drafts.update_one({"id": did}, {"$set": {"review_due_at": now(hours=11), "reminders_sent": []}})
    cron()
    assert db.campaign_drafts.find_one({"id": did})["reminders_sent"] == [12]
    db.campaign_drafts.update_one({"id": did}, {"$set": {"review_due_at": now(hours=1)}})
    cron()
    assert sorted(db.campaign_drafts.find_one({"id": did})["reminders_sent"]) == [2, 12]
    # auto approve
    db.campaign_drafts.update_one({"id": did}, {"$set": {"review_due_at": now(minutes=-1)}})
    cron()
    d = db.campaign_drafts.find_one({"id": did})
    assert d["status"] == "approved" and d["auto_approved"] is True
    assert db.notifications.find_one({"user_id": cid, "event": "draft_auto_cleared_creator"})
    assert db.notifications.find_one({"user_id": ARTIST, "event": "draft_auto_approved_artist"})
    assert db.admin_audit_log.find_one({"action": "draft_auto_approved", "draft_id": did})
    open("/tmp/t46/t10_did", "w").write(did); open("/tmp/t46/t10_email", "w").write(db.users.find_one({"id": cid})["email"])
    # T11 after auto approval
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/request-edit", json={"feedback": "x", "kind": "guidelines"}).status_code == 400
    r = artist.post(f"{API}/artist/campaign-drafts/{did}/request-edit", json={"feedback": "x", "kind": "different_take"})
    assert r.status_code in (200, 402), r.text


# T10b normal approve before timer
def test_t10b_manual_approve(artist):
    cid, inf, s = mk_creator("t10b")
    camp = mk_campaign(inf, 4000)
    did = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"}).json()["id"]
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/approve").status_code == 200
    d = db.campaign_drafts.find_one({"id": did}); assert d["status"] == "approved" and not d.get("auto_approved")
    assert earnings(cid) == 0  # no earnings until verified


# T11 claim + uphold + takedown authorised
def test_t11_claim(admin, artist):
    cid, inf, s = mk_creator("t11")
    camp = mk_campaign(inf, 4000)
    did = mk_draft(cid, inf, camp, fee=4000, auto_approved=True)
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "x"}).status_code == 400  # not live
    assert s.post(f"{API}/creator/promos/{did}/live", json={"url": f"https://www.instagram.com/p/TEST11{uuid.uuid4().hex[:6]}/", "posted_at": now(hours=-1)}).status_code == 200
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "TEST_ignored brief"}).status_code == 200
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "again"}).status_code == 400
    assert admin.post(f"{API}/admin/promo-claims/{did}", json={"upheld": True}).status_code == 200
    d = db.campaign_drafts.find_one({"id": did})
    assert d["status"] == "edit_requested" and d["takedown_authorised"] is True
    r = admin.post(f"{API}/admin/promos/{did}/takedown")
    print("takedown after uphold:", r.status_code, r.text)
    assert r.status_code == 200 and r.json()["final_hold"] is False and r.json()["authorised"] is True, r.text


# T11b claim window expired
def test_t11b_claim_expired(artist):
    cid, inf, s = mk_creator("t11b")
    camp = mk_campaign(inf, 4000)
    did = mk_draft(cid, inf, camp, live={"url": "https://www.instagram.com/p/x/", "status": "pending", "posted_at": now(hours=-30), "submitted_at": now(hours=-29)})
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "x"}).status_code == 400


# T12 live-url checks
def test_t12_live_checks():
    cid, inf, s = mk_creator("t12")
    camp = mk_campaign(inf, 3000)
    d1, d2 = mk_draft(cid, inf, camp), mk_draft(cid, inf, camp)
    url = f"https://www.instagram.com/p/TEST12{uuid.uuid4().hex[:6]}/"
    assert s.post(f"{API}/creator/promos/{d1}/live", json={"url": url, "posted_at": now(hours=-1)}).status_code == 200
    r = s.post(f"{API}/creator/promos/{d2}/live", json={"url": url + "?utm=1", "posted_at": now(hours=-1)})
    assert r.status_code == 400 and "already been submitted" in r.json()["detail"], r.text
    r = s.post(f"{API}/creator/promos/{d2}/live", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "posted_at": now(hours=-1)})
    assert r.status_code == 400 and "not on Instagram" in r.json()["detail"], r.text
    r = s.post(f"{API}/creator/promos/{d2}/live", json={"url": "https://nope.instagram.com/p/x/", "posted_at": now(hours=-1)})
    assert r.status_code == 400 and "couldn't open" in r.json()["detail"], r.text
    r = s.post(f"{API}/creator/promos/{d2}/live", json={"url": f"https://www.instagram.com/p/TEST12b{uuid.uuid4().hex[:6]}/", "posted_at": now(hours=-30)})
    assert r.status_code == 400 and "24 hours" in r.json()["detail"], r.text
    assert not db.campaign_drafts.find_one({"id": d2}).get("live")


# T13 verification queue API + reject + earnings
def test_t13_queue(admin):
    cid, inf, s = mk_creator("t13")
    camp = mk_campaign(inf, 3000)
    old = mk_draft(cid, inf, camp, live={"url": "https://www.instagram.com/p/TEST13old/", "url_norm": "instagram.com/p/test13old", "status": "pending", "posted_at": now(days=-5), "submitted_at": now(days=-5)})
    new = mk_draft(cid, inf, camp, fee=3500, live={"url": "https://www.instagram.com/p/TEST13new/", "url_norm": "instagram.com/p/test13new", "status": "pending", "posted_at": now(hours=-2), "submitted_at": now(hours=-2)})
    q = admin.get(f"{API}/admin/promo-verification").json()
    ids = [x["id"] for x in q["items"]]
    assert ids.index(old) < ids.index(new) and len(q["reasons"]) == 5
    row = [x for x in q["items"] if x["id"] == old][0]
    assert row["verify_overdue"] is True and row["creator"] == "TEST_t13" and row["draft_media_url"]
    assert admin.post(f"{API}/admin/promo-verification/{old}/reject", json={"reason": "Other"}).status_code == 400
    assert admin.post(f"{API}/admin/promo-verification/{old}/reject", json={"reason": "Link does not work"}).status_code == 200
    cd = [x for x in s.get(f"{API}/creator/campaign-drafts").json() if x["id"] == old][0]
    assert "not accepted" in cd["next_step"]
    assert admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [new]}).json()["verified"] == [new]
    assert earnings(cid) == 3500
    assert db.admin_audit_log.find_one({"action": "promo_verified", "draft_id": new})
    assert s.get(f"{API}/creator/promo-summary").json()["withdraw"]["count"] == 1


# T14 no-post flag
def test_t14_no_post_flag():
    cid, inf, s = mk_creator("t14")
    camp = mk_campaign(inf, 3000)
    did = mk_draft(cid, inf, camp, no_post_flagged_at=None)
    db.campaign_drafts.update_one({"id": did}, {"$set": {"approved_at": now(days=-4)}})
    cron()
    assert db.campaign_drafts.find_one({"id": did}).get("no_post_flagged_at")
    assert db.notifications.find_one({"user_id": cid, "event": "promo_no_post"})


# T16 settings
def test_t16_settings(admin):
    orig = admin.get(f"{API}/admin/promo-rules").json()
    assert orig["withdraw_promos"] == 5
    assert admin.put(f"{API}/admin/promo-rules", json={"advance_pct": 150}).status_code == 400
    assert admin.put(f"{API}/admin/promo-rules", json={"review_hours": -1}).status_code == 400
    r = admin.put(f"{API}/admin/promo-rules", json={"review_hours": 36, "reminder_hours": [2, 12]})
    assert r.status_code == 200 and r.json()["review_hours"] == 36 and r.json()["reminder_hours"] == [12, 2]
    admin.put(f"{API}/admin/promo-rules", json={"review_hours": orig["review_hours"]})
    assert admin.get(f"{API}/admin/promo-rules").json()["review_hours"] == orig["review_hours"]


def test_cron_auth():
    assert requests.post(f"{API}/cron/promos").status_code == 401
    assert requests.post(f"{API}/cron/promos", headers={"Authorization": "Bearer nope"}).status_code == 401
