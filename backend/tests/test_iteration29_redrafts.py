"""Paid re-drafts (iteration 29) — comprehensive backend tests.

Covers: quote math, 402 preview, charge flow, creator accept/decline/more-time,
admin extend, cron sweep (expiry + reminders), max paid cap, admin settings,
credit-value settings, and wallet/ledger side-effects.

Cleans up all TEST_ data and restores initial wallet balances at end.
"""
import asyncio
import os
import random
import string
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://create-promote-grow.preview.emergentagent.com").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "crossmedia_db")
CRON_SECRET = "-_BRYEqJYNLUWNFj0ZDrBfy2EuPzohp7HMkb9Ayp80qiZP6GrmhCJkfbbll5vf06"

ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
CREATOR = {"email": "creator@demo.com", "password": "Creator@123"}
OWNER = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}


def _rand():
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=6))


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _login(creds):
    r = requests.post(f"{BASE_URL}/api/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"Login failed for {creds['email']}: {r.status_code} {r.text}"
    return r.json()


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def mongo():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    yield db
    client.close()


@pytest.fixture(scope="session")
def ctx(event_loop, mongo):
    """Shared fixture: login tokens, user ids, initial balances, created doc ids."""
    artist = _login(ARTIST)
    creator = _login(CREATOR)
    owner = _login(OWNER)

    # Record initial balances (for restoration)
    async def _init():
        aw = await mongo.artist_wallets.find_one({"user_id": artist["user"]["id"]}) or {}
        cw = await mongo.creator_wallets.find_one({"user_id": creator["user"]["id"]}) or {}
        return aw, cw

    aw0, cw0 = event_loop.run_until_complete(_init())

    # Top up artist wallet to have plenty of credits for tests
    async def _topup():
        await mongo.artist_wallets.update_one(
            {"user_id": artist["user"]["id"]},
            {"$inc": {"purchased_credits": 5000}},
        )
    event_loop.run_until_complete(_topup())

    data = {
        "artist_token": artist["access_token"],
        "artist_id": artist["user"]["id"],
        "creator_token": creator["access_token"],
        "creator_id": creator["user"]["id"],
        "owner_token": owner["access_token"],
        "owner_id": owner["user"]["id"],
        "initial_artist_wallet": {
            "purchased_credits": int(aw0.get("purchased_credits", 0)),
            "bonus_credits": int(aw0.get("bonus_credits", 0)),
        },
        "initial_creator_wallet": {
            "available": float(cw0.get("available", 0)),
            "pending": float(cw0.get("pending", 0)),
            "total_earned": float(cw0.get("total_earned", 0)),
        },
        "created": {"drafts": [], "redrafts": [], "influencers": [], "campaigns": []},
    }
    yield data

    # ---- Cleanup ----
    async def _cleanup():
        d = data["created"]
        # redrafts and related
        redraft_ids = list(d["redrafts"])
        # Also pull any redrafts created on these drafts (ones we didn't track)
        async for rr in mongo.redrafts.find({"draft_id": {"$in": d["drafts"]}}, {"id": 1}):
            if rr["id"] not in redraft_ids:
                redraft_ids.append(rr["id"])
        if redraft_ids:
            await mongo.credit_transactions.delete_many({"redraft_id": {"$in": redraft_ids}})
            await mongo.creator_wallet_ledger.delete_many({"request_id": {"$in": redraft_ids}})
            await mongo.creator_reliability.delete_many({"redraft_id": {"$in": redraft_ids}})
            await mongo.admin_alerts.delete_many({"redraft_id": {"$in": redraft_ids}})
            await mongo.admin_audit_log.delete_many({"redraft_id": {"$in": redraft_ids}})
            await mongo.redrafts.delete_many({"id": {"$in": redraft_ids}})
        if d["drafts"]:
            await mongo.campaign_drafts.delete_many({"id": {"$in": d["drafts"]}})
        if d["campaigns"]:
            await mongo.campaigns.delete_many({"id": {"$in": d["campaigns"]}})
        if d["influencers"]:
            await mongo.influencers.delete_many({"id": {"$in": d["influencers"]}})
        # notifications generated for these users around redrafts
        await mongo.notifications.delete_many({"type": "redraft", "user_id": {"$in": [data["artist_id"], data["creator_id"]]}, "title": {"$regex": "TEST"}})
        # Restore artist wallet (remove topup + any charges/refunds net change)
        await mongo.artist_wallets.update_one(
            {"user_id": data["artist_id"]},
            {"$set": {
                "purchased_credits": data["initial_artist_wallet"]["purchased_credits"],
                "bonus_credits": data["initial_artist_wallet"]["bonus_credits"],
            }},
        )
        # Restore creator wallet earnings
        await mongo.creator_wallets.update_one(
            {"user_id": data["creator_id"]},
            {"$set": {
                "available": data["initial_creator_wallet"]["available"],
                "pending": data["initial_creator_wallet"]["pending"],
                "total_earned": data["initial_creator_wallet"]["total_earned"],
            }},
        )
        # Restore default settings (admin ops below may have changed them; the tests also restore but belt-and-suspenders)
        await mongo.settings.update_one({"id": "redraft_settings"},
            {"$set": {"percent": 30.0, "creator_share": 100.0, "company_share": 0.0, "max_paid": 3, "window_days": 3}}, upsert=True)
        await mongo.settings.update_one({"id": "credit_value"},
            {"$set": {"inr_per_credit": 10.0, "provisional": True}}, upsert=True)
    event_loop.run_until_complete(_cleanup())


def _hauth(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


async def _mk_draft(mongo, ctx, campaign_name="TEST Campaign", credit_price=337):
    inf_id = f"TEST_inf_{_rand()}"
    camp_id = f"TEST_camp_{_rand()}"
    draft_id = f"TEST_draft_{_rand()}"
    await mongo.influencers.insert_one({
        "id": inf_id, "name": "TEST Influencer", "handle": "test_inf", "credit_price": credit_price,
        "platform": "Instagram", "followers": 10000, "status": "active", "creator_user_id": ctx["creator_id"],
        "created_at": _now_iso(),
    })
    await mongo.campaigns.insert_one({
        "id": camp_id, "artist_id": ctx["artist_id"], "status": "live",
        "brief": {"song_name": campaign_name}, "created_at": _now_iso(),
    })
    await mongo.campaign_drafts.insert_one({
        "id": draft_id, "campaign_id": camp_id, "campaign_name": campaign_name,
        "artist_id": ctx["artist_id"], "influencer_id": inf_id, "creator_user_id": ctx["creator_id"],
        "status": "submitted", "current_version": 1,
        "versions": [{"version": 1, "media_url": "https://example.com/v.mp4"}],
        "feedback_thread": [], "created_at": _now_iso(), "updated_at": _now_iso(),
    })
    ctx["created"]["influencers"].append(inf_id)
    ctx["created"]["campaigns"].append(camp_id)
    ctx["created"]["drafts"].append(draft_id)
    return draft_id


# ============================================================
# 1. Quote preview & 402 response
# ============================================================
def test_01_different_take_preview_returns_402_with_cost(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx))
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "please redo", "kind": "different_take", "confirm": False},
                      timeout=15)
    assert r.status_code == 402, r.text
    detail = r.json().get("detail", "")
    # 337 * 30% = 101.1 → round-half-up → 101
    assert "101 credits" in detail, detail
    assert "Your balance" in detail
    ctx["_preview_draft"] = draft_id


# ============================================================
# 2. Charge on confirm; wallet, credit_transactions, redrafts doc
# ============================================================
def test_02_different_take_confirm_charges_and_creates_redraft(event_loop, mongo, ctx):
    draft_id = ctx["_preview_draft"]

    async def _balbefore():
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))
    bal_before = event_loop.run_until_complete(_balbefore())

    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "please redo better", "kind": "different_take", "confirm": True},
                      timeout=15)
    assert r.status_code == 200, r.text
    assert r.json().get("charged") == 101

    async def _check():
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        bal_after = int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))
        rd = await mongo.redrafts.find_one({"draft_id": draft_id, "status": "awaiting_creator"}, {"_id": 0})
        tx = await mongo.credit_transactions.find_one({"redraft_id": rd["id"], "type": "redraft"}, {"_id": 0})
        return bal_after, rd, tx
    bal_after, rd, tx = event_loop.run_until_complete(_check())

    assert bal_before - bal_after == 101
    assert rd is not None
    ctx["created"]["redrafts"].append(rd["id"])
    ctx["_rd_main"] = rd["id"]
    assert rd["credits"] == 101
    assert rd["creator_credits"] == 101  # 100% creator share
    assert rd["company_credits"] == 0
    assert rd["inr_per_credit"] == 10.0
    assert abs(rd["creator_inr"] - 1010.0) < 0.001
    assert rd["original_credit_cost"] == 337
    # Deadline ~ now + 3 days
    deadline = datetime.fromisoformat(rd["deadline"])
    delta = (deadline - datetime.now(timezone.utc)).total_seconds()
    assert 2 * 86400 < delta < 3.1 * 86400

    assert tx is not None
    assert tx["type"] == "redraft"
    assert tx["status"] == "held"
    assert tx["reason"] == "Re-draft — TEST Campaign"
    assert tx["purchased_credits_added"] + tx["bonus_credits_added"] == -101


# ============================================================
# 3. kind='guidelines' does NOT move credits
# ============================================================
def test_03_guidelines_kind_free(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign G"))

    async def _bal():
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))
    before = event_loop.run_until_complete(_bal())
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "please follow guidelines", "kind": "guidelines", "confirm": True},
                      timeout=15)
    assert r.status_code == 200, r.text
    assert r.json().get("charged") == 0
    after = event_loop.run_until_complete(_bal())
    assert before == after


# ============================================================
# 4. Creator sees redraft, accepts, delivers, artist approves -> paid + ledger
# ============================================================
def test_04_creator_lists_accepts_delivers_paid(event_loop, mongo, ctx):
    rid = ctx["_rd_main"]
    draft_id = ctx["_preview_draft"]

    # list
    r = requests.get(f"{BASE_URL}/api/creator/redrafts", headers=_hauth(ctx["creator_token"]), timeout=15)
    assert r.status_code == 200
    assert any(x["id"] == rid for x in r.json())

    # accept
    r = requests.post(f"{BASE_URL}/api/creator/redrafts/{rid}/accept", headers=_hauth(ctx["creator_token"]), timeout=15)
    assert r.status_code == 200, r.text

    # creator uploads revised
    r = requests.post(f"{BASE_URL}/api/creator/campaign-drafts/{draft_id}/revised",
                      headers=_hauth(ctx["creator_token"]),
                      json={"media_url": "https://example.com/v2.mp4"}, timeout=15)
    assert r.status_code == 200, r.text

    async def _rd():
        return await mongo.redrafts.find_one({"id": rid}, {"_id": 0})
    rd = event_loop.run_until_complete(_rd())
    assert rd["status"] == "delivered"

    # artist approves
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/approve",
                      headers=_hauth(ctx["artist_token"]), timeout=15)
    assert r.status_code == 200, r.text

    async def _after():
        rd2 = await mongo.redrafts.find_one({"id": rid}, {"_id": 0})
        led = await mongo.creator_wallet_ledger.find_one({"request_id": rid}, {"_id": 0})
        return rd2, led
    rd2, led = event_loop.run_until_complete(_after())
    assert rd2["status"] == "paid"
    assert led is not None
    assert led.get("wallet") == "earnings"
    assert abs(led.get("amount_inr", 0) - 1010.0) < 0.001
    assert "Re-draft" in led.get("reason", "")


# ============================================================
# 5. Decline path -> refund + credit_transactions
# ============================================================
def test_05_decline_refunds_artist(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign D"))

    async def _bal():
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        return int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))

    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "redo", "kind": "different_take", "confirm": True}, timeout=15)
    assert r.status_code == 200
    after_charge = event_loop.run_until_complete(_bal())

    async def _rd():
        return await mongo.redrafts.find_one({"draft_id": draft_id}, {"_id": 0})
    rd = event_loop.run_until_complete(_rd())
    ctx["created"]["redrafts"].append(rd["id"])

    r = requests.post(f"{BASE_URL}/api/creator/redrafts/{rd['id']}/decline",
                      headers=_hauth(ctx["creator_token"]),
                      json={"reason": "cannot deliver"}, timeout=15)
    assert r.status_code == 200, r.text

    after_refund = event_loop.run_until_complete(_bal())
    assert after_refund - after_charge == 101  # fully refunded

    async def _check():
        tx_held = await mongo.credit_transactions.find_one({"redraft_id": rd["id"], "type": "redraft"}, {"_id": 0})
        tx_ref = await mongo.credit_transactions.find_one({"redraft_id": rd["id"], "type": "redraft_refund"}, {"_id": 0})
        rd2 = await mongo.redrafts.find_one({"id": rd["id"]}, {"_id": 0})
        return tx_held, tx_ref, rd2
    tx_held, tx_ref, rd2 = event_loop.run_until_complete(_check())
    assert tx_held["status"] == "refunded"
    assert tx_ref is not None
    assert rd2["status"] == "declined"


# ============================================================
# 6. More-time once, admin extend once, second extend 400
# ============================================================
def test_06_more_time_and_admin_extend_once(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign M"))
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "redo", "kind": "different_take", "confirm": True}, timeout=15)
    assert r.status_code == 200

    async def _rd():
        return await mongo.redrafts.find_one({"draft_id": draft_id}, {"_id": 0})
    rd = event_loop.run_until_complete(_rd())
    rid = rd["id"]
    ctx["created"]["redrafts"].append(rid)

    # Accept
    r = requests.post(f"{BASE_URL}/api/creator/redrafts/{rid}/accept", headers=_hauth(ctx["creator_token"]), timeout=15)
    assert r.status_code == 200

    # Ask for more time
    r = requests.post(f"{BASE_URL}/api/creator/redrafts/{rid}/more-time",
                      headers=_hauth(ctx["creator_token"]),
                      json={"reason": "need more time, work pending"}, timeout=15)
    assert r.status_code == 200, r.text

    # Second more-time → 400
    r = requests.post(f"{BASE_URL}/api/creator/redrafts/{rid}/more-time",
                      headers=_hauth(ctx["creator_token"]),
                      json={"reason": "again"}, timeout=15)
    assert r.status_code == 400

    # Owner extends
    r = requests.post(f"{BASE_URL}/api/admin/redrafts/{rid}/extend",
                      headers=_hauth(ctx["owner_token"]),
                      json={"days": 2, "note": "Granted"}, timeout=15)
    assert r.status_code == 200, r.text

    # Second extend → 400
    r = requests.post(f"{BASE_URL}/api/admin/redrafts/{rid}/extend",
                      headers=_hauth(ctx["owner_token"]),
                      json={"days": 1, "note": "Again"}, timeout=15)
    assert r.status_code == 400


# ============================================================
# 7. Expiry via cron sweep (deadline in past)
# ============================================================
def test_07_cron_expires_redraft_and_refunds(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign E"))
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "redo", "kind": "different_take", "confirm": True}, timeout=15)
    assert r.status_code == 200

    async def _setup():
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        bal = int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))
        rd = await mongo.redrafts.find_one({"draft_id": draft_id}, {"_id": 0})
        # set deadline in past
        await mongo.redrafts.update_one({"id": rd["id"]}, {"$set": {"deadline": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}})
        return bal, rd["id"]
    bal_before, rid = event_loop.run_until_complete(_setup())
    ctx["created"]["redrafts"].append(rid)

    # Wrong secret
    r = requests.post(f"{BASE_URL}/api/cron/redrafts",
                      headers={"Authorization": "Bearer WRONG"}, timeout=10)
    assert r.status_code == 401

    # Correct secret - returns 200 immediately
    r = requests.post(f"{BASE_URL}/api/cron/redrafts",
                      headers={"Authorization": f"Bearer {CRON_SECRET}", "X-Webhook-Id": f"wh_{_rand()}"}, timeout=10)
    assert r.status_code == 200, r.text

    # Wait for background sweep
    time.sleep(3)

    async def _after():
        rd2 = await mongo.redrafts.find_one({"id": rid}, {"_id": 0})
        w = await mongo.artist_wallets.find_one({"user_id": ctx["artist_id"]}) or {}
        bal = int(w.get("purchased_credits", 0)) + int(w.get("bonus_credits", 0))
        rel = await mongo.creator_reliability.find_one({"redraft_id": rid}, {"_id": 0})
        return rd2, bal, rel
    rd2, bal_after, rel = event_loop.run_until_complete(_after())
    assert rd2["status"] == "expired", rd2
    assert bal_after - bal_before == 101
    assert rel is not None and rel["type"] == "redraft_expired"


# ============================================================
# 8. Reminder (6h or 24h) added via sweep
# ============================================================
def test_08_reminders_added_by_sweep(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign R"))
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "redo", "kind": "different_take", "confirm": True}, timeout=15)
    assert r.status_code == 200

    async def _setup():
        rd = await mongo.redrafts.find_one({"draft_id": draft_id}, {"_id": 0})
        # Deadline 5h from now → should trigger 24h reminder first (or 6h if <= 6h)
        await mongo.redrafts.update_one({"id": rd["id"]}, {"$set": {"deadline": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(), "reminders": []}})
        return rd["id"]
    rid = event_loop.run_until_complete(_setup())
    ctx["created"]["redrafts"].append(rid)

    r = requests.post(f"{BASE_URL}/api/cron/redrafts",
                      headers={"Authorization": f"Bearer {CRON_SECRET}", "X-Webhook-Id": f"wh_{_rand()}"}, timeout=10)
    assert r.status_code == 200
    time.sleep(2)

    async def _r():
        return await mongo.redrafts.find_one({"id": rid}, {"_id": 0})
    rd = event_loop.run_until_complete(_r())
    assert rd["reminders"], rd
    # one marker per sweep — code only breaks after first match (24h since 5h<=24h)
    assert rd["reminders"][0] in ("24h", "6h")


# ============================================================
# 9. Max paid re-drafts cap (4th fails with 400)
# ============================================================
def test_09_max_three_paid_redrafts_per_draft(event_loop, mongo, ctx):
    draft_id = event_loop.run_until_complete(_mk_draft(mongo, ctx, campaign_name="TEST Campaign X"))
    for i in range(3):
        r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                          headers=_hauth(ctx["artist_token"]),
                          json={"feedback": f"redo {i}", "kind": "different_take", "confirm": True}, timeout=15)
        assert r.status_code == 200, f"attempt {i}: {r.text}"
        # reset draft status so we can re-request
        async def _reset():
            await mongo.campaign_drafts.update_one({"id": draft_id}, {"$set": {"status": "submitted"}})
        event_loop.run_until_complete(_reset())

    # 4th → 400 (max 3)
    r = requests.post(f"{BASE_URL}/api/artist/campaign-drafts/{draft_id}/request-edit",
                      headers=_hauth(ctx["artist_token"]),
                      json={"feedback": "4th", "kind": "different_take", "confirm": True}, timeout=15)
    assert r.status_code == 400, r.text
    assert "limit" in r.json().get("detail", "").lower() or "3" in r.json().get("detail", "")


# ============================================================
# 10. Admin settings & credit value
# ============================================================
def test_10_admin_settings_validation_and_restore(event_loop, mongo, ctx):
    # GET
    r = requests.get(f"{BASE_URL}/api/admin/redraft-settings", headers=_hauth(ctx["owner_token"]), timeout=10)
    assert r.status_code == 200
    s = r.json()
    assert s["redraft"]["percent"] == 30.0
    assert s["credit_value"]["provisional"] is True

    # Bad shares (not summing to 100)
    r = requests.put(f"{BASE_URL}/api/admin/redraft-settings",
                     headers=_hauth(ctx["owner_token"]),
                     json={"percent": 30, "creator_share": 80, "company_share": 10, "max_paid": 3, "window_days": 3},
                     timeout=10)
    assert r.status_code == 400

    # Valid update then restore defaults
    r = requests.put(f"{BASE_URL}/api/admin/redraft-settings",
                     headers=_hauth(ctx["owner_token"]),
                     json={"percent": 30, "creator_share": 100, "company_share": 0, "max_paid": 3, "window_days": 3},
                     timeout=10)
    assert r.status_code == 200

    # Credit value
    r = requests.put(f"{BASE_URL}/api/admin/credit-value",
                     headers=_hauth(ctx["owner_token"]),
                     json={"inr_per_credit": 10, "provisional": True}, timeout=10)
    assert r.status_code == 200
    assert r.json()["inr_per_credit"] == 10.0
