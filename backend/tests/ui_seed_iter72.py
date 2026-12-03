# UI seed for iteration 72 catalogue panel tests. `python ui_seed_iter72.py` seeds, `python ui_seed_iter72.py clean` removes.
import json
import sys
import uuid
from datetime import datetime, timezone

from pymongo import MongoClient


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
PHOTO = "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=400"

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    ids = [c["id"] for c in mdb.influencers.find({"name": {"$regex": "^TEST_It72UI"}}, {"id": 1})]
    mdb.influencers.delete_many({"id": {"$in": ids}})
    mdb.people_log.delete_many({"keys": {"$in": ids}})
    print("cleaned", len(ids))
    sys.exit()

tag = uuid.uuid4().hex[:5]
base = {"status": "active", "photo_url": PHOTO, "followers": 60000, "avg_views": 8000, "content_types": ["Comedy"], "primary_category": "Comedy",
        "availability": "available", "cost_inr": 3000, "rate_unconfirmed": False, "created_at": datetime.now(timezone.utc).isoformat(), "creator_user_id": None}
out = {}
for k, extra in {"inc": {"catalogue_status": "pending", "rate_unconfirmed": True, "photo_url": None},
                 "ok": {"catalogue_status": "pending"},
                 "live": {"catalogue_status": "live"}}.items():
    cid = str(uuid.uuid4())
    h = f"test_it72ui_{k}_{tag}"
    mdb.influencers.insert_one({**base, **extra, "id": cid, "name": f"TEST_It72UI {k} {tag}", "handle": h, "instagram": h, "username": h})
    out[k] = cid
print(json.dumps(out))
