# Seed/clean for iter59 UI tests: TEST_ artist + 2 distribution releases (one locked, one available)
import sys
import uuid
from datetime import datetime, timedelta, timezone
import bcrypt
from pymongo import MongoClient

db = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
EMAIL = "test_it59_ui@example.com"
IST = timezone(timedelta(hours=5, minutes=30))


def seed():
    clean()
    uid = "test-it59-ui-artist"
    db.users.insert_one({"id": uid, "email": EMAIL, "name": "TEST_ UI59 Artist", "role": "artist", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
                         "email_verified": True, "phone": "+919999999999", "city": "TESTUICity", "phone_verified": True})
    db.wallets.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "available": 0, "pending": 0, "total_earned": 0, "created_at": "2026-01-01T00:00:00+00:00"})
    today = datetime.now(IST).date()
    for rid, ld in (("test-it59-rel-locked", (today - timedelta(days=20)).isoformat()), ("test-it59-rel-avail", "2025-01-10")):
        db.free_service_requests.insert_one({"id": rid, "request_type": "distribution", "artist_id": uid, "artist_name": "TEST_ UI59 Artist",
                                             "dist_status": "live", "live_date": ld, "status": "approved",
                                             "payload": {"song_title": f"TEST_ Song {rid[-5:]}", "platforms": []},
                                             "created_at": "2025-01-01T00:00:00+00:00"})
    print("seeded", uid)


def clean():
    u = db.users.find_one({"email": EMAIL})
    ids = [u["id"]] if u else []
    lids = [d["id"] for d in db.talent_listings.find({"user_id": {"$in": ids}}, {"id": 1})]
    db.talent.delete_many({"$or": [{"listing_id": {"$in": lids}}, {"user_id": {"$in": ids}}]})
    db.talent_listings.delete_many({"user_id": {"$in": ids}})
    db.dist_report_requests.delete_many({"artist_id": {"$in": ids}})
    db.free_service_requests.delete_many({"id": {"$in": ["test-it59-rel-locked", "test-it59-rel-avail"]}})
    db.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"title": {"$regex": "TEST_ "}}, {"message": {"$regex": "TEST_ UI59|TESTUICity"}}]})
    db.notification_log.delete_many({"user_id": {"$in": ids}})
    db.wallets.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    print("cleaned")


if __name__ == "__main__":
    seed() if sys.argv[1:] == ["seed"] else clean()
