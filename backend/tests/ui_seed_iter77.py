# UI seed iter77: `python ui_seed_iter77.py seed` -> prints email and raw reset token for a TEST_ artist; `python ui_seed_iter77.py clean` removes it (fixed id).
import hashlib, secrets, sys, uuid
from datetime import datetime, timedelta, timezone
import bcrypt
from pymongo import MongoClient

db = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
UID, EMAIL = "TEST_it77_ui_artist", "test_it77_ui_artist@example.com"
if sys.argv[1] == "clean":
    print(db.users.delete_one({"id": UID}).deleted_count, db.password_reset_tokens.delete_many({"user_id": UID}).deleted_count,
          db.notifications.delete_many({"user_id": UID}).deleted_count, db.notification_log.delete_many({"user_id": UID}).deleted_count)
    sys.exit()
n = datetime.now(timezone.utc)
db.users.update_one({"id": UID}, {"$set": {"id": UID, "email": EMAIL, "email_norm": EMAIL, "name": "TEST_UI Artist", "role": "artist", "phone": "+919000000078",
                     "auth_provider": "email", "verification_status": "verified", "consent_18plus": True, "talent_popup_dismissals": 1, "created_at": n.isoformat(),
                     "password_hash": bcrypt.hashpw(b"Orig@Pass77", bcrypt.gensalt()).decode()}}, upsert=True)
tok = secrets.token_urlsafe(32)
db.password_reset_tokens.insert_one({"id": str(uuid.uuid4()), "user_id": UID, "token_hash": hashlib.sha256(tok.encode()).hexdigest(), "used_at": None,
                                     "created_at": n.isoformat(), "expires_at": (n + timedelta(minutes=30)).isoformat()})
print(tok)
