# UI seed/cleanup for avg views iteration 58. usage: python ui_seed_iter58.py seed|clean
import sys, uuid, bcrypt
from datetime import datetime, timezone, timedelta
from pymongo import MongoClient
db = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
ago = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()

if sys.argv[1] == "seed":
    art = db.users.find_one({"email": "tdtest@example.com"})["id"]
    cu = "test58-creator"
    db.users.insert_one({"id": cu, "email": "test58_creator@example.com", "name": "TEST_Creator58", "role": "creator", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "created_at": ago(1), "email_verified": True, "phone": "+919999999999"})
    base = {"status": "active", "followers": 50000, "cost_inr": 5000, "platform": "Instagram", "created_at": ago(1)}
    db.influencers.insert_many([
        {**base, "id": "test58-fresh", "name": "TEST_Inf58 Fresh", "handle": "test58fresh", "avg_views": 12400, "avg_views_updated_at": ago(5)},
        {**base, "id": "test58-stale", "name": "TEST_Inf58 Stale", "handle": "test58stale", "avg_views": 23800, "avg_views_updated_at": ago(120)},
        {**base, "id": "test58-unset", "name": "TEST_Inf58 Unset", "handle": "test58unset"},
        {**base, "id": "test58-linked", "name": "TEST_Inf58 Linked", "handle": "test58linked", "creator_user_id": cu},
    ])
    db.credit_transactions.insert_one({"id": "test58-refund", "user_id": art, "type": "campaign_refund", "purchased_credits_added": 500,
                                       "bonus_credits_added": 0, "created_at": ago(0), "description": "TEST refund"})
    print("seeded")
else:
    print(db.influencers.delete_many({"id": {"$regex": "^test58-"}}).deleted_count,
          db.users.delete_many({"id": "test58-creator"}).deleted_count,
          db.credit_transactions.delete_many({"id": "test58-refund"}).deleted_count)
