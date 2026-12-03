# Seed for iteration 75 (RBAC + distribution stores). `python ui_seed_iter75.py` seeds TEST artist + 4 releases; `python ui_seed_iter75.py clean` removes them.
import json
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import bcrypt
from pymongo import MongoClient

env = {l.split("=", 1)[0]: l.split("=", 1)[1].strip().strip('"') for l in open("/app/backend/.env") if "=" in l}
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
STORES = [("spotify", "Spotify"), ("apple_music", "Apple Music"), ("youtube_music", "YouTube Music"), ("jiosaavn", "JioSaavn"), ("gaana", "Gaana"),
          ("amazon_music", "Amazon Music"), ("ig_fb_audio", "Instagram / Facebook audio")]

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    ids = [u["id"] for u in db.users.find({"email": {"$regex": "^test_it75_"}}, {"id": 1})]
    rels = [d["id"] for d in db.free_service_requests.find({"artist_id": {"$in": ids}}, {"id": 1})]
    db.free_service_requests.delete_many({"id": {"$in": rels}})
    db.admin_actions.delete_many({"record_ids": {"$in": rels}})
    db.notifications.delete_many({"user_id": {"$in": ids}})
    db.notification_log.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    print("cleaned", len(ids), len(rels))
    sys.exit()

uid = str(uuid.uuid4())
email = f"test_it75_{uid[:6]}@example.com"
now = datetime.now(timezone.utc).isoformat()
db.users.insert_one({"id": uid, "email": email, "name": "TEST_It75 Artist", "role": "artist", "auth_provider": "email",
                     "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "created_at": now,
                     "email_verified": True, "phone": "+919999999999", "city": "Pune"})
out = {"artist_id": uid, "email": email, "releases": {}}
for days in (10, 5, 1, -2):
    rid = str(uuid.uuid4())
    rd = (date.today() + timedelta(days=days)).isoformat()
    db.free_service_requests.insert_one({
        "id": rid, "artist_id": uid, "artist_name": "TEST_It75 Artist", "artist_email": email, "request_type": "distribution",
        "status": "new", "dist_status": "under_review", "fix_reason": "", "admin_notes": "", "assignee": "",
        "payload": {"song_title": f"TEST_It75 Song {days}", "release_type": "single", "language": "Hindi", "primary_genre": "Pop", "release_date": rd,
                    "platforms": [{"key": k, "name": n, "status": "not_started", "live_url": ""} for k, n in STORES], "audio": None, "artwork": None, "reports": []},
        "status_history": [{"status": "submitted", "at": now, "by": "TEST_It75 Artist"}], "created_at": now, "updated_at": now})
    out["releases"][str(days)] = rid
print(json.dumps(out))
