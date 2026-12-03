# Seed / cleanup TEST_ creators for iteration 49 UI tests. Usage: python seed_i49_ui.py seed|clean
import sys, json, uuid
from datetime import datetime, timedelta, timezone
import bcrypt
from pymongo import MongoClient

ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
OUT = "/tmp/i49_ui.json"


def ago(d):
    return (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()


def mk(tag, avail="available", upd_days=10, conf_days=100):
    cid, inf = str(uuid.uuid4()), str(uuid.uuid4())
    email = f"test_i49ui{tag}@example.com"
    h = f"test_ui_{tag}"
    db.users.insert_one({"id": cid, "email": email, "email_norm": email, "name": f"TEST_UI {tag}", "role": "creator", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt(4)).decode(), "verification_status": "verified",
                         "created_at": ago(200), "country": "India", "instagram": h, "profile_confirmed_at": ago(conf_days),
                         "channels": [{"id": "ig", "platform": "Instagram", "handle": h, "url": f"https://instagram.com/{h}", "followers": 20000,
                                       "followers_updated_at": ago(upd_days), "bookable": True, "handle_history": []}],
                         "availability": {"status": avail, "changed_at": ago(1), "changed_by": "Creator"}})
    db.influencers.insert_one({"id": inf, "creator_user_id": cid, "name": f"TEST_UI {tag}", "username": h, "handle": h, "cost_inr": 5000.0,
                               "category": "Music", "primary_category": "Music", "status": "active", "followers": 20000,
                               "followers_updated_at": ago(upd_days), "availability": avail})
    return {"cid": cid, "inf": inf, "email": email}


if sys.argv[1] == "seed":
    d = {"main": mk("main"), "busy": mk("busy", "busy", 200, 5), "ntw": mk("ntw", "not_taking_work", 3, 5)}
    json.dump(d, open(OUT, "w"))
    print(json.dumps(d))
else:
    ids = [u["id"] for u in db.users.find({"email": {"$regex": "^test_i49ui"}}, {"id": 1})]
    db.influencers.delete_many({"creator_user_id": {"$in": ids}})
    for c in ("creator_profile_log", "notifications"):
        db[c].delete_many({"$or": [{"creator_id": {"$in": ids}}, {"user_id": {"$in": ids}}]})
    db.admin_audit_log.delete_many({"creator_id": {"$in": ids}})
    db.uploads.update_many({"owner_id": {"$in": ids}}, {"$set": {"is_deleted": True}})
    print("deleted users", db.users.delete_many({"id": {"$in": ids}}).deleted_count)
