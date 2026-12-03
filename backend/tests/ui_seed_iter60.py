# Iter60 UI seed: TEST_ artists for distribution form / checks / admin review UI. Usage: python ui_seed_iter60.py seed|clean
import os
import sys
import io
import subprocess
import bcrypt
from PIL import Image
from pymongo import MongoClient

DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
USERS = [("it60-ui-a", "test_it60_ui_a@example.com"), ("it60-ui-b", "test_it60_ui_b@example.com")]


def seed():
    for uid, email in USERS:
        DB.users.update_one({"id": uid}, {"$set": {"id": uid, "email": email, "name": f"TEST_ UI {uid[-1].upper()}", "role": "artist",
                            "auth_provider": "email", "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(),
                            "created_at": "2026-01-01T00:00:00+00:00", "email_verified": True, "phone": "+919999999999", "city": "Pune"}}, upsert=True)
    img = Image.new("RGB", (3000, 3000), (200, 30, 90))
    img.save("/tmp/it60_good.png")
    Image.new("RGB", (1400, 1400), (20, 30, 90)).save("/tmp/it60_small.jpg")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=44100", "-c:a", "pcm_s16le", "/tmp/it60_tone.wav"], check=True)
    print("seeded")


def clean():
    ids = [u for u, _ in USERS]
    print("releases", DB.free_service_requests.delete_many({"artist_id": {"$in": ids}}).deleted_count)
    print("notifs", DB.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"message": {"$regex": "TEST_ "}}, {"title": {"$regex": "TEST_ "}}]}).deleted_count)
    DB.notification_log.delete_many({"user_id": {"$in": ids}})
    print("users", DB.users.delete_many({"id": {"$in": ids}}).deleted_count)


{"seed": seed, "clean": clean}[sys.argv[1]]()
