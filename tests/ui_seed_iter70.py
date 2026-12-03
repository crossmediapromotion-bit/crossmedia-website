# UI seed for iteration 70 (creator decline). Usage: python ui_seed_iter70.py seed|clean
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
STATE = "/tmp/ui_seed_iter70.json"
PW = "Test@12345"


def login(email):
    r = requests.post(f"{BASE}/api/auth/login", json={"email": email, "password": PW})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def seed():
    tag = uuid.uuid4().hex[:6]
    ts = datetime.now(timezone.utc).isoformat()
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode()
    ids = {k: str(uuid.uuid4()) for k in ("artist", "c1", "c2")}
    emails = {k: f"test_it70ui_{k}_{tag}@example.com" for k in ids}
    for k in ids:
        mdb.users.insert_one({"id": ids[k], "email": emails[k], "email_norm": emails[k], "name": f"TEST_It70UI {k} {tag}", "role": "artist" if k == "artist" else "creator",
                              "auth_provider": "email", "password_hash": h, "email_verified": True, "verification_status": "verified", "created_at": ts,
                              "onboarding_complete": True, "profile_complete": True})
    mdb.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": ids["artist"], "purchased_credits": 100000, "bonus_credits": 0, "created_at": ts})
    yt = lambda n: [{"id": "yt1", "platform": "YouTube", "bookable": True, "rate_inr": 1000, "handle": f"test_it70ui_{n}"}]  # noqa: E731
    cards = {"c1": str(uuid.uuid4()), "c2": str(uuid.uuid4())}
    mdb.influencers.insert_one({"id": cards["c1"], "name": f"TEST_It70UI C1 {tag}", "creator_user_id": ids["c1"], "status": "active", "cost_inr": 1000, "channels": yt("c1")})
    mdb.influencers.insert_one({"id": cards["c2"], "name": f"TEST_It70UI C2 {tag}", "creator_user_id": ids["c2"], "status": "active", "cost_inr": 1000, "channels": yt("c2")})
    managed = []
    for i in range(8):
        m = str(uuid.uuid4())
        managed.append(m)
        mdb.influencers.insert_one({"id": m, "name": f"TEST_It70UI M{i} {tag}", "creator_user_id": None, "status": "active", "cost_inr": 1000, "username": f"test_it70ui_m{i}", "channels": yt(f"m{i}")})
    A = login(emails["artist"])
    r = requests.post(f"{BASE}/api/campaigns", headers=A, json={"influencer_ids": [cards["c1"], cards["c2"]] + managed[:3],
                                                                 "brief": {"song_name": f"TEST_It70UI {tag} Song", "artist_instagram": "@t"}, "no_draft_ack": True})
    cid = r.json()["campaign_id"]
    r2 = requests.post(f"{BASE}/api/creator/campaigns/{cid}/decline", headers=login(emails["c2"]), json={"reason": "rate_too_low"})
    st = {"tag": tag, "ids": ids, "emails": emails, "cards": cards, "managed": managed, "cid": cid, "c2_decline": r2.status_code}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st, indent=1))


def clean():
    st = json.load(open(STATE))
    users = list(st["ids"].values())
    cards = list(st["cards"].values()) + st["managed"]
    cids = [c["id"] for c in mdb.campaigns.find({"artist_id": {"$in": users}}, {"_id": 0, "id": 1})]
    mdb.users.delete_many({"id": {"$in": users}})
    mdb.artist_wallets.delete_many({"user_id": {"$in": users}})
    mdb.creator_wallets.delete_many({"user_id": {"$in": users}})
    mdb.carts.delete_many({"user_id": {"$in": users}})
    mdb.influencers.delete_many({"id": {"$in": cards}})
    mdb.campaigns.delete_many({"id": {"$in": cids}})
    for col in ("campaign_assignments", "campaign_drafts", "creator_reliability", "admin_audit_log"):
        mdb[col].delete_many({"campaign_id": {"$in": cids}})
    mdb.credit_transactions.delete_many({"$or": [{"user_id": {"$in": users}}, {"campaign_id": {"$in": cids}}]})
    mdb.notifications.delete_many({"$or": [{"user_id": {"$in": users}}, {"message": {"$regex": f"TEST_It70UI.*{st['tag']}"}}]})
    mdb.notification_log.delete_many({"user_id": {"$in": users}})
    mdb.people_log.delete_many({"keys": {"$in": cards + users}})
    mdb.sessions.delete_many({"user_id": {"$in": users}}) if "sessions" in mdb.list_collection_names() else None
    print("cleaned", cids)


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else clean()
