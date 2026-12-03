# UI seed for iteration 69 (draft review add-on). Usage: python ui_seed_iter69.py seed|clean
import json
import sys
import uuid
from datetime import datetime, timezone

import bcrypt
from pymongo import MongoClient


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
F = "/tmp/it69_ui.json"
PW = "Test@12345"


def seed():
    ts = datetime.now(timezone.utc).isoformat()
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ids = {"artist": str(uuid.uuid4()), "c1": str(uuid.uuid4()), "orig": mdb.settings.find_one({"id": "draft_review"}, {"_id": 0})}
    mdb.users.insert_many([
        {"id": ids["artist"], "email": "test_it69ui_artist@example.com", "email_norm": "test_it69ui_artist@example.com", "name": "TEST_It69UI Artist", "role": "artist",
         "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts, "terms_accepted": True},
        {"id": ids["c1"], "email": "test_it69ui_c1@example.com", "email_norm": "test_it69ui_c1@example.com", "name": "TEST_It69UI Creator", "role": "creator",
         "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts, "terms_accepted": True}])
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 5000, "bonus_credits": 0, "created_at": ts})
    cards = [{"id": str(uuid.uuid4()), "name": "TEST_It69UI C1", "creator_user_id": ids["c1"], "status": "active", "cost_inr": 1000, "username": "test_it69ui_c1",
              "channels": [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": "test_it69ui_c1"}]}]
    for i in range(6):
        cards.append({"id": str(uuid.uuid4()), "name": f"TEST_It69UI M{i}", "creator_user_id": None, "status": "active", "cost_inr": 1000, "username": f"test_it69ui_m{i}"})
    mdb.influencers.insert_many(cards)
    ids["cards"] = [c["id"] for c in cards]
    camp_base = lambda cid, song, dr: {  # noqa: E731
        "id": cid, "artist_id": ids["artist"], "artist_name": "TEST_It69UI Artist", "status": "pending_review", "brief": {"song_name": song, "artist_instagram": "@x"},
        "created_at": ts, "total_credits": 50, "addons": [], "paid_split": {"referral": 0, "purchased": 50}, "drafts": [],
        "line_items": [{"ref_id": c["id"], "channel_id": (c.get("channels") or [{"id": "ig"}])[0]["id"], "platform": (c.get("channels") or [{"platform": "Instagram"}])[0]["platform"],
                        "cost_inr": 1000, "credits": 10} for c in cards[:5]],
        "deliveries": [], "draft_review": dr, "draft_review_purchase": None, "creator_notes": {cards[0]["id"]: "UI note only for C1"},
        "no_draft_ack": None if dr else {"ticked": True, "at": ts, "by": ids["artist"], "text": "x"}}
    ids["nodraft"], ids["withdraft"] = str(uuid.uuid4()), str(uuid.uuid4())
    mdb.campaigns.insert_many([camp_base(ids["nodraft"], "TEST_It69UI NoDraft Song", False), camp_base(ids["withdraft"], "TEST_It69UI Draft Song", True)])
    json.dump(ids, open(F, "w"))
    print(json.dumps(ids))


def clean():
    ids = json.load(open(F))
    users = [ids["artist"], ids["c1"]]
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": ids["artist"]}, {"id": 1})]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": ids["cards"]}})
    mdb.carts.delete_many({"user_id": {"$in": users}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": "TEST_It69UI"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": ids["cards"]}})
    mdb.addon_pricing_history.delete_many({"field": {"$in": ["draft_review_enabled", "draft_review_bands"]}, "changed_at": {"$gte": "2026-01-01"}, "changed_by_email": "crossmediapromotion@gmail.com", "id": {"$exists": True}, "test_marker": {"$exists": False}} if False else {"_never": 1})
    if ids.get("orig") is None:
        mdb.settings.delete_one({"id": "draft_review"})
    else:
        mdb.settings.replace_one({"id": "draft_review"}, ids["orig"], upsert=True)
    print("cleaned", cids)


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else clean()
