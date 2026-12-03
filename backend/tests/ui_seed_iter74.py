# UI seed for iteration 74 distribution UI tests. `python ui_seed_iter74.py` seeds artist + files, `python ui_seed_iter74.py clean` removes.
import json
import os
import sys
import uuid

import bcrypt
from PIL import Image
from pymongo import MongoClient


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    ids = [u["id"] for u in mdb.users.find({"email": {"$regex": "^test_it74ui_"}}, {"id": 1})]
    rels = [d["id"] for d in mdb.free_service_requests.find({"artist_id": {"$in": ids}}, {"id": 1})]
    mdb.dist_download_log.delete_many({"release_id": {"$in": rels}})
    mdb.free_service_requests.delete_many({"id": {"$in": rels}})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"message": {"$regex": "TEST_It74UI"}}, {"title": {"$regex": "TEST_It74UI"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": ids}})
    mdb.users.delete_many({"id": {"$in": ids}})
    print("cleaned", len(ids), len(rels))
    sys.exit()

uid = str(uuid.uuid4())
email = f"test_it74ui_{uid[:6]}@example.com"
mdb.users.insert_one({"id": uid, "email": email, "name": "TEST_It74UI Artist", "role": "artist", "auth_provider": "email",
                      "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
                      "email_verified": True, "phone": "+919999999999", "city": "Pune"})
os.makedirs("/tmp/it74", exist_ok=True)
Image.new("CMYK", (3000, 3000), (1, 2, 3, 4)).save("/tmp/it74/cmyk.jpg", "JPEG")
Image.new("RGB", (3000, 3000), (200, 30, 90)).save("/tmp/it74/good.png", "PNG")
Image.new("RGB", (1200, 1200), (200, 30, 90)).save("/tmp/it74/small.jpg", "JPEG")
wav = b"RIFF" + (36 + 16000).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") \
      + (8000).to_bytes(4, "little") + (16000).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" \
      + (16000).to_bytes(4, "little") + bytes(16000)
open("/tmp/it74/song.wav", "wb").write(wav)
print(json.dumps({"id": uid, "email": email}))
