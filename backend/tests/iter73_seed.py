# Iteration 73 seed: TEST_ verified creator for dashboard card colouring UI test. Usage: python iter73_seed.py create|delete
import sys, uuid, bcrypt
from datetime import datetime, timezone
from pymongo import MongoClient


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
EMAIL = "test_it73_creator@example.com"
PW = "Test@12345"

if sys.argv[1] == "create":
    now = datetime.now(timezone.utc).isoformat()
    uid = str(uuid.uuid4())
    mdb.users.delete_many({"email": EMAIL})
    mdb.users.insert_one({"id": uid, "email": EMAIL, "email_norm": EMAIL, "name": "TEST_It73 Creator", "role": "creator", "auth_provider": "email",
                          "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "verification_status": "verified",
                          "approval_status": "approved", "country": "IN", "created_at": now})
    mdb.influencers.insert_one({"id": str(uuid.uuid4()), "name": "TEST_It73 Card", "username": "test_it73_card", "status": "active", "availability": "available",
                                "cost_inr": 3000, "followers": 15000, "platform": "Instagram", "creator_user_id": uid, "created_at": now})
    print("created", uid)
else:
    ids = [u["id"] for u in mdb.users.find({"email": EMAIL})]
    mdb.users.delete_many({"id": {"$in": ids}})
    for c, f in (("influencers", "creator_user_id"), ("creator_wallets", "user_id"), ("user_sessions", "user_id"), ("feature_interest", "user_id"), ("creator_promo_serials", "creator_id")):
        mdb[c].delete_many({f: {"$in": ids}})
    print("deleted", ids)
