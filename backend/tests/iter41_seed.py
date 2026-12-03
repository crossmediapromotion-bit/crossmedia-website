# Seed/cleanup helper for iteration 41: TEST_ artist cloned from tdtest@example.com (password Test@12345)
import os, sys, uuid
from pymongo import MongoClient
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
EMAIL = "test_iter41_artist@example.com"

if sys.argv[1] == "seed":
    db.users.delete_many({"email": EMAIL})
    src = db.users.find_one({"email": "tdtest@example.com"})
    src.pop("_id")
    src.update({"id": str(uuid.uuid4()), "email": EMAIL, "email_norm": EMAIL, "name": "TEST_ Iter41 Artist",
                "referral_code": "T41" + uuid.uuid4().hex[:6].upper(), "two_factor_enabled": False})
    src.pop("last_calculator_plan", None)
    db.users.insert_one(src)
    print("seeded", src["id"])
elif sys.argv[1] == "show":
    u = db.users.find_one({"email": EMAIL}, {"_id": 0, "last_calculator_plan": 1, "id": 1})
    print(u)
    for l in db.calculator_leads.find({"email": EMAIL}, {"_id": 0}):
        print(l)
else:
    u = db.users.find_one({"email": EMAIL})
    if u:
        db.calculator_leads.delete_many({"user_id": u["id"]})
    db.calculator_leads.delete_many({"email": EMAIL})
    print(db.users.delete_many({"email": EMAIL}).deleted_count)
