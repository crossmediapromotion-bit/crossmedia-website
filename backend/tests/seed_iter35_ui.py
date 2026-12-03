# Seed/cleanup TEST_ users for iteration 35 UI tests. Usage: python seed_iter35_ui.py seed|clean
import sys
import bcrypt
from pymongo import MongoClient

env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
db = MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]
H = bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode()
USERS = [
    {"id": "test-ui35-artist", "email": "test_ui35_artist@example.com", "name": "TEST_Ui Artist", "role": "artist", "phone": "+919999999999",
     "password_hash": H, "auth_provider": "email", "created_at": "2026-01-01T00:00:00+00:00", "email_verified": True},
    {"id": "test-ui35-creator", "email": "test_ui35_creator@example.com", "name": "TEST_Neha Verma", "role": "creator", "phone": "+919999999998",
     "password_hash": H, "auth_provider": "email", "created_at": "2026-01-01T00:00:00+00:00", "email_verified": True, "instagram": "test_neha"},
]
if sys.argv[1] == "seed":
    for u in USERS:
        db.users.update_one({"id": u["id"]}, {"$set": u}, upsert=True)
    print("seeded")
else:
    for u in USERS:
        db.users.delete_one({"id": u["id"]})
    for i in db.influencers.find({"name": {"$regex": "^TEST_"}}, {"_id": 0, "id": 1}):
        db.influencers.delete_one({"id": i["id"]})
    db.uploads.update_many({"owner_id": {"$in": ["test-ui35-creator"]}}, {"$set": {"is_deleted": True}})
    db.wallets.delete_many({"user_id": {"$in": [u["id"] for u in USERS]}})
    db.notifications.delete_many({"user_id": {"$in": [u["id"] for u in USERS]}})
    print("cleaned")
