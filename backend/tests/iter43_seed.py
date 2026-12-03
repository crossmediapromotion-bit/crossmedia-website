# Seed/cleanup helper for iteration 42: TEST_ artist + TEST_ verified creator (password Test@12345)
import os, sys, uuid, bcrypt
from datetime import datetime, timezone
from pymongo import MongoClient
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
A = "test_iter43_artist@example.com"
C = "test_iter43_creator@example.com"
PW = bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode()
now = datetime.now(timezone.utc).isoformat()

COLLS = ["artist_wallets", "wallet_transactions", "show_bookings_campaigns", "notifications", "carts", "cart_items",
         "calculator_leads", "referral_codes", "referrals", "creator_wallets", "user_sessions", "login_attempts"]


def clean():
    for e in (A, C):
        u = db.users.find_one({"email": e})
        if u:
            for c in COLLS:
                db[c].delete_many({"$or": [{"user_id": u["id"]}, {"artist_id": u["id"]}, {"creator_id": u["id"]}]})
        db.users.delete_many({"email": e})


if sys.argv[1] == "seed":
    clean()
    base = {"password_hash": PW, "auth_provider": "email", "created_at": now, "two_factor_enabled": False,
            "profile_photo": None, "phone": "+919876500042", "whatsapp": "+919876500042", "phone_country": "IN",
            "location": "Mumbai", "instagram": "test_iter43", "artist_label_name": "", "company_name": "", "category": ""}
    db.users.insert_one({**base, "id": str(uuid.uuid4()), "email": A, "email_norm": A, "name": "TEST_ Iter43 Artist",
                         "role": "artist", "verification_status": "verified", "artist_roles": ["singer"], "artist_gender": "male",
                         "talent_listing_consent": False, "consent_18plus": True})
    db.users.insert_one({**base, "id": str(uuid.uuid4()), "email": C, "email_norm": C, "name": "TEST_ Iter43 Creator",
                         "role": "creator", "verification_status": "verified", "category": "Music"})
    print("seeded")
else:
    clean()
    print("cleaned")
