# Seed / cleanup TEST_ users for iteration 51 UI retest. Usage: python seed_iter51_ui.py seed|clean
import sys, uuid, json
from datetime import datetime, timezone, timedelta
import bcrypt
from pymongo import MongoClient

ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
PW = "Test@12345"
TAG = "test_i51ui"


def user(tag, role, **kw):
    i = str(uuid.uuid4()); e = f"{TAG}{tag}@example.com"
    db.users.insert_one({"id": i, "email": e, "email_norm": e, "name": f"TEST_UI {tag}", "role": role, "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified",
                         "email_verified": True, "created_at": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(), "country": "India", **kw})
    return i, e


def clean():
    ids = [u["id"] for u in db.users.find({"email": {"$regex": f"^{TAG}"}}, {"id": 1})]
    db.influencers.delete_many({"creator_user_id": {"$in": ids}})
    for col, k in (("artist_wallets", "user_id"), ("creator_profile_log", "creator_id"), ("notifications", "user_id"),
                   ("credit_transactions", "user_id"), ("enterprise_profiles", "user_id")):
        db[col].delete_many({k: {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    print("cleaned", len(ids))


def seed():
    clean()
    out = {}
    out["creator_uk"] = user("creatoruk", "creator", phone="")[1]
    out["creator_prompt"] = user("creatorprompt", "creator", phone="", phone_needs_update=True)[1]
    aid, out["artist_prompt"] = user("artistprompt", "artist", phone="", phone_needs_update=True)
    db.artist_wallets.insert_one({"user_id": aid, "purchased_credits": 50000, "bonus_credits": 0})
    out["ent_prompt"] = user("entprompt", "enterprise", phone="", phone_needs_update=True)[1]
    chs = [{"id": "ig", "platform": "Instagram", "handle": "testui51_multi", "url": "", "followers": 50000, "bookable": True, "rate_inr": None},
           {"id": "yt_ui51", "platform": "YouTube", "handle": "testui51_multi_yt", "url": "", "followers": 90000, "bookable": True, "rate_inr": 13000}]
    mid, _ = user("multi", "creator", channels=chs)
    inf = str(uuid.uuid4())
    db.influencers.insert_one({"id": inf, "creator_user_id": mid, "name": "TEST_UI51 Multi", "username": "testui51_multi", "cost_inr": 6500,
                               "category": "Music", "status": "active", "followers": 50000, "channels": chs})
    out["multi_inf"] = inf
    print(json.dumps(out))


seed() if sys.argv[1] == "seed" else clean()
