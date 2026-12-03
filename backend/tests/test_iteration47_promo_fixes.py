# Iteration 47: retest of promo fixes (upheld-claim takedown, no double pay on redo, takedown hold on pending, reminders, settings ints)
import os, uuid
from datetime import datetime, timedelta, timezone
import pytest, requests
from test_iteration46_promo_lifecycle import (API, ARTIST, CREATED, db, login, mk_creator, mk_campaign, mk_draft, cron, earnings, now, verified,
                                              set_wallet, payout_details)


@pytest.fixture(scope="module")
def admin():
    return login("crossmediapromotion@gmail.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def artist():
    return login("tdtest@example.com", "Test@12345")


def ig():
    return f"https://www.instagram.com/p/TEST47{uuid.uuid4().hex[:8]}/"


# T11 full: auto-approved -> claim -> uphold -> takedown authorised -> redo -> no double credit
def test_t11_full_redo_no_double_pay(admin, artist):
    cid, inf, s = mk_creator("t47a")
    camp = mk_campaign(inf, 4000)
    r = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": camp, "media_url": "https://example.com/a.mp4"}); assert r.status_code == 200, r.text
    did = r.json()["id"]; CREATED["drafts"].append(did)
    db.campaign_drafts.update_one({"id": did}, {"$set": {"review_due_at": now(minutes=-1)}})
    cron()
    d = db.campaign_drafts.find_one({"id": did}); assert d["status"] == "approved" and d["auto_approved"] is True
    # request-edit rules after auto approval
    r = artist.post(f"{API}/artist/campaign-drafts/{did}/request-edit", json={"feedback": "x", "kind": "guidelines"})
    assert r.status_code == 400, r.text
    r = artist.post(f"{API}/artist/campaign-drafts/{did}/request-edit", json={"feedback": "x", "kind": "different_take"})
    assert r.status_code == 402, r.text
    # live + claim_open_until from stored setting
    posted = now(hours=-1)
    assert s.post(f"{API}/creator/promos/{did}/live", json={"url": ig(), "posted_at": posted}).status_code == 200
    final_at_1 = db.campaign_drafts.find_one({"id": did})["final_available_at"]
    lst = [x for x in artist.get(f"{API}/artist/campaign-drafts").json() if x["id"] == did][0]
    assert lst["claim_open_until"] == (datetime.fromisoformat(posted) + timedelta(hours=24)).isoformat(), lst.get("claim_open_until")
    # verify first, then claim within window (earnings credited once)
    assert admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did]}).json()["verified"] == [did]
    assert earnings(cid) == 4000
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "TEST_ignored brief"}).status_code == 200
    assert admin.post(f"{API}/admin/promo-claims/{did}", json={"upheld": True}).status_code == 200
    d = db.campaign_drafts.find_one({"id": did})
    assert d["status"] == "edit_requested" and d["takedown_authorised"] is True and d["final_status"] == "paid", d.get("final_status")
    r = admin.post(f"{API}/admin/promos/{did}/takedown")
    assert r.status_code == 200, r.text
    assert r.json()["authorised"] is True and r.json()["final_hold"] is False, r.text
    a = db.admin_audit_log.find_one({"action": "promo_taken_down", "draft_id": did})
    assert a["authorised"] is True and a["final_hold"] is False
    # redo
    assert s.post(f"{API}/creator/campaign-drafts/{did}/revised", json={"media_url": "https://example.com/b.mp4"}).status_code == 200
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/approve").status_code == 200
    r = s.post(f"{API}/creator/promos/{did}/live", json={"url": ig(), "posted_at": now(minutes=-10)}); assert r.status_code == 200, r.text
    assert db.campaign_drafts.find_one({"id": did})["final_available_at"] == final_at_1
    assert admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did]}).json()["verified"] == [did]
    assert earnings(cid) == 4000, earnings(cid)
    assert db.creator_wallet_ledger.count_documents({"creator_id": cid, "amount_inr": {"$gt": 0}}) <= 1


# Same taken-down URL re-submitted on redo (probe)
def test_t11_redo_same_url_probe(admin, artist):
    cid, inf, s = mk_creator("t47b")
    camp = mk_campaign(inf, 4000)
    did = mk_draft(cid, inf, camp, fee=4000, auto_approved=True)
    url = ig()
    assert s.post(f"{API}/creator/promos/{did}/live", json={"url": url, "posted_at": now(hours=-1)}).status_code == 200
    assert artist.post(f"{API}/artist/campaign-drafts/{did}/claim", json={"reason": "TEST_x"}).status_code == 200
    admin.post(f"{API}/admin/promo-claims/{did}", json={"upheld": True})
    s.post(f"{API}/creator/campaign-drafts/{did}/revised", json={"media_url": "https://example.com/c.mp4"})
    artist.post(f"{API}/artist/campaign-drafts/{did}/approve")
    r = s.post(f"{API}/creator/promos/{did}/live", json={"url": url, "posted_at": now(minutes=-5)})
    print("PROBE same taken-down URL resubmit:", r.status_code, r.text)


# Takedown on advance promo while live pending -> hold, stays held after verify + cron
def test_takedown_pending_advance_hold(admin):
    cid, inf, s = mk_creator("t47c", eligible=True)
    camp = mk_campaign(inf, 15000, assign_cid=cid)
    aid = s.post(f"{API}/creator/advances", json={"campaign_id": camp}).json()["id"]
    assert admin.post(f"{API}/admin/advances/{aid}/approve", json={"reference": "UTR47"}).status_code == 200
    did = mk_draft(cid, inf, camp, fee=15000)
    assert s.post(f"{API}/creator/promos/{did}/live", json={"url": ig(), "posted_at": now(hours=-1)}).status_code == 200
    r = admin.post(f"{API}/admin/promos/{did}/takedown"); assert r.status_code == 200, r.text
    assert r.json()["final_hold"] is True and r.json()["authorised"] is False, r.text
    assert db.campaign_drafts.find_one({"id": did})["final_hold"] is True
    assert admin.post(f"{API}/admin/promo-verification/verify", json={"ids": [did]}).json()["verified"] == [did]
    d = db.campaign_drafts.find_one({"id": did}); assert d["final_status"] == "scheduled" and d["final_hold"] is True
    db.campaign_drafts.update_one({"id": did}, {"$set": {"final_available_at": now(days=-1)}})
    cron()
    d = db.campaign_drafts.find_one({"id": did})
    assert d["final_status"] == "scheduled" and earnings(cid) == 0, (d["final_status"], earnings(cid))
    assert any(x["id"] == aid and x["final_hold"] for x in s.get(f"{API}/creator/promo-summary").json()["advances"])


# Reminders: due in 1h, none sent -> exactly one '2' reminder; marks 12 and 2; second run sends nothing
def test_reminders_smallest_once():
    cid, inf, s = mk_creator("t47d")
    camp = mk_campaign(inf, 3000)
    did = mk_draft(cid, inf, camp, status="pending_review", review_due_at=now(hours=1), reminders_sent=[])
    cron()
    d = db.campaign_drafts.find_one({"id": did})
    assert sorted(d["reminders_sent"]) == [2, 12], d["reminders_sent"]
    notes = list(db.notifications.find({"user_id": ARTIST, "event": "draft_review_reminder", "campaign_id": camp}))
    assert len(notes) == 1, len(notes)
    print("reminder text:", notes[0]["title"], "|", notes[0]["message"])
    assert "2" in notes[0]["message"] + notes[0]["title"] and "12" not in notes[0]["message"] + notes[0]["title"]
    cron()
    assert db.notifications.count_documents({"user_id": ARTIST, "event": "draft_review_reminder", "campaign_id": camp}) == 1


# Settings: integer fields reject decimals; reminder_hours saved
def test_settings_int_validation(admin):
    orig = admin.get(f"{API}/admin/promo-rules").json()
    r = admin.put(f"{API}/admin/promo-rules", json={"withdraw_promos": 5.5}); assert r.status_code == 400, r.text
    r = admin.put(f"{API}/admin/promo-rules", json={"rate_cooldown_days": 30.2}); assert r.status_code == 400, r.text
    assert admin.get(f"{API}/admin/promo-rules").json()["withdraw_promos"] == orig["withdraw_promos"]
    r = admin.put(f"{API}/admin/promo-rules", json={"reminder_hours": [6, 1]}); assert r.status_code == 200, r.text
    assert admin.get(f"{API}/admin/promo-rules").json()["reminder_hours"] == [6, 1]
    admin.put(f"{API}/admin/promo-rules", json={"reminder_hours": orig["reminder_hours"]})
    assert admin.get(f"{API}/admin/promo-rules").json()["reminder_hours"] == orig["reminder_hours"]


# Regression T1 + T6 request
def test_regression_gate_and_advance(admin):
    cid, inf, s = mk_creator("t47e")
    camp = mk_campaign(inf, 3000)
    for i in range(3):
        mk_draft(cid, inf, camp, live=verified(i))
    set_wallet(cid, 2000); payout_details(cid)
    r = s.post(f"{API}/creator/withdrawals", json={"wallet": "earnings", "amount": 1000, "accept_terms": True})
    assert r.status_code == 400 and r.json()["detail"] == "Withdrawal unlocks after 5 completed promos — you have 3", r.text
    c2, i2, s2 = mk_creator("t47f", eligible=True)
    camp2 = mk_campaign(i2, 15000, assign_cid=c2)
    r = s2.post(f"{API}/creator/advances", json={"campaign_id": camp2}); assert r.status_code == 200 and r.json()["amount_inr"] == 7500, r.text
    assert s2.post(f"{API}/creator/advances", json={"campaign_id": camp2}).status_code == 400
