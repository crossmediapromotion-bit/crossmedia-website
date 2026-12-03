# Seed / cleanup TEST_ data for iteration 70 UI tests. Usage: python seed_it70_ui.py seed|cleanup
import json
import sys
import uuid
from datetime import datetime, timezone

import bcrypt
import requests
from pymongo import MongoClient


def _env(path, key):
    for line in open(path):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


BASE = _env("/app/frontend/.env", "REACT_APP_BACKEND_URL").rstrip("/")
mdb = MongoClient(_env("/app/backend/.env", "MONGO_URL"))[_env("/app/backend/.env", "DB_NAME")]
F = "/tmp/it70_seed.json"
PW = "Test@12345"


def seed():
    tag = uuid.uuid4().hex[:6]
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ts = datetime.now(timezone.utc).isoformat()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "c1", "c2")}
    emails = {k: f"test_it70ui_{k}_{tag}@example.com" for k in ids}
    mdb.users.insert_many([{"id": ids[k], "email": emails[k], "email_norm": emails[k], "name": f"TEST_It70ui {k} {tag}", "role": "artist" if k == "artist" else "creator",
                            "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts,
                            "phone": "+919999999999", "country": "IN", "profile_complete": True} for k in ids])
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts})
    yt = lambda n: [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"t70ui_{n}"}]  # noqa: E731
    cards = []
    for k in ("c1", "c2"):
        ids[f"card_{k}"] = str(uuid.uuid4())
        cards.append({"id": ids[f"card_{k}"], "name": f"TEST_It70ui {k.upper()} {tag}", "creator_user_id": ids[k], "status": "active", "cost_inr": 1000, "channels": yt(k)})
    ids["managed"] = []
    for i in range(8):
        mid = str(uuid.uuid4())
        ids["managed"].append(mid)
        cards.append({"id": mid, "name": f"TEST_It70ui M{i} {tag}", "creator_user_id": None, "status": "active", "cost_inr": 1000, "channels": yt(f"m{i}")})
    mdb.influencers.insert_many(cards)
    ids["cards"] = [c["id"] for c in cards]
    tok = requests.post(f"{BASE}/api/auth/login", json={"email": emails["artist"], "password": PW}).json()["access_token"]
    H = {"Authorization": f"Bearer {tok}"}
    r = requests.post(f"{BASE}/api/campaigns", headers=H, json={"influencer_ids": [ids["card_c1"], ids["card_c2"]] + ids["managed"][:3],
                                                              "brief": {"song_name": f"TEST_It70ui {tag} Song", "artist_instagram": "@t", "genre": "Pop", "notes": "UI brief notes"}, "no_draft_ack": True})
    assert r.status_code == 200, r.text
    ids["cid"] = r.json()["campaign_id"]
    json.dump({"ids": ids, "emails": emails, "tag": tag}, open(F, "w"))
    print(json.dumps({"ids": ids, "emails": emails}, indent=1))


def cleanup():
    d = json.load(open(F))
    ids = d["ids"]
    us = [ids[k] for k in ("artist", "c1", "c2")]
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": ids["artist"]}, {"id": 1})]
    mdb.users.delete_many({"id": {"$in": us}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": us}})
    mdb.carts.delete_many({"user_id": {"$in": us}})
    mdb.influencers.delete_many({"id": {"$in": ids["cards"]}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": us}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"user_id": {"$in": us}})
    mdb.notifications.delete_many({"message": {"$regex": f"TEST_It70ui.*{d['tag']}"}})
    mdb.notification_log.delete_many({"user_id": {"$in": us}})
    mdb.people_log.delete_many({"keys": {"$in": ids["cards"] + us}})
    mdb.sessions.delete_many({"user_id": {"$in": us}}) if "sessions" in mdb.list_collection_names() else None
    print("cleaned", len(cids), "campaigns")


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else cleanup()
