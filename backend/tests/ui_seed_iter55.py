# Seed / cleanup for iteration 55 UI test: python ui_seed_iter55.py seed|clean
import sys, uuid, json, bcrypt
from datetime import datetime, timezone
from pymongo import MongoClient
ENV = {}
for line in open("/app/backend/.env"):
    if "=" in line:
        k, v = line.strip().split("=", 1); ENV[k] = v.strip('"')
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
now = datetime.now(timezone.utc).isoformat()
if sys.argv[1] == "seed":
    ids = {}
    for tag, role, extra in (("ui_artist", "artist", {}), ("ui_fin", "admin", {"admin_role": "finance"})):
        uid = str(uuid.uuid4())
        db.users.insert_one({"id": uid, "email": f"test_{tag}55@example.com", "name": f"TEST_{tag}", "role": role, "phone": "+919800055555" if role == "artist" else "+919800055556",
                             "auth_provider": "email", "email_verified": True, "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(),
                             "created_at": now, "onboarding_complete": True, "profile_complete": True, **extra})
        if role == "artist":
            db.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "purchased_credits": 0, "bonus_credits": 0})
        ids[tag] = uid
    iid = str(uuid.uuid4())
    db.invoices.insert_one({"id": iid, "kind": "invoice", "number": "TEST/UI/0001", "user_id": ids["ui_artist"], "session_id": "TEST_ui_sess", "date": "01 Jan 2026",
                            "buyer": {"billing_name": "TEST_Buyer", "country": "IN", "state": "Punjab"}, "seller": {}, "description": "TEST", "treatment": "intra", "rate": 18,
                            "taxable": 100.0, "cgst": 9.0, "sgst": 9.0, "igst": 0, "tax": 18.0, "total": 118.0, "status": "issued", "credited_taxable": 0.0,
                            "credited_tax": 0.0, "credited_total": 0.0, "fy": "2025-26", "issued_at": now})
    print(json.dumps({**ids, "invoice": iid}))
else:
    us = [u["id"] for u in db.users.find({"email": {"$in": ["test_ui_artist55@example.com", "test_ui_fin55@example.com"]}})]
    for c in ("notifications", "artist_wallets", "billing_addresses", "invoices", "credit_notes", "legal_acceptances"):
        db[c].delete_many({"user_id": {"$in": us}})
    db.users.delete_many({"id": {"$in": us}})
    db.settings.update_one({"id": "payment_test"}, {"$set": {"enabled": False}}, upsert=False)
    print("cleaned", len(us))
