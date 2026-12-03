# Cleanup for iteration 46 TEST_ data
from pymongo import MongoClient
ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
ARTIST = db.users.find_one({"email": "tdtest@example.com"})["id"]
ids = [u["id"] for u in db.users.find({"role": "creator", "email": {"$regex": "^test_t\\d+"}, "name": {"$regex": "^TEST_"}})]
camps = [c["id"] for c in db.campaigns.find({"test": True, "brief.song_name": "TEST_Song"})]
dids = [d["id"] for d in db.campaign_drafts.find({"$or": [{"creator_user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}]})]
print("users", len(ids), "camps", len(camps), "drafts", len(dids))
db.influencers.delete_many({"creator_user_id": {"$in": ids}})
db.campaign_drafts.delete_many({"id": {"$in": dids}})
db.campaigns.delete_many({"id": {"$in": camps}})
db.campaign_assignments.delete_many({"creator_user_id": {"$in": ids}})
for c, k in (("creator_advances", "creator_id"), ("rate_change_requests", "creator_id"), ("creator_wallets", "user_id"), ("creator_wallet_ledger", "creator_id"),
             ("payout_requests", "creator_id"), ("payout_details", "creator_id"), ("notifications", "user_id"), ("admin_audit_log", "creator_id"), ("terms_acceptances", "user_id")):
    db[c].delete_many({k: {"$in": ids}})
db.admin_audit_log.delete_many({"draft_id": {"$in": dids}})
db.notifications.delete_many({"user_id": ARTIST, "campaign_id": {"$in": camps}})
db.notifications.delete_many({"message": {"$regex": "TEST_"}})
db.users.delete_many({"id": {"$in": ids}})
from datetime import datetime, timedelta, timezone
since = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
db.notifications.delete_many({"event": {"$in": ["admin_promo_verify_overdue", "admin_promo_no_post", "admin_advance_request", "admin_rate_request", "admin_promo_claim", "admin_withdrawal_request"]}, "created_at": {"$gt": since}, "message": {"$regex": "TEST_|promo"}})
db.admin_audit_log.delete_many({"action": "promo_rules_updated", "at": {"$gt": since}})
