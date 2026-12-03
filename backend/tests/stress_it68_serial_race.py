# Stress check for creator_promo_serials race (parallel first loads)
import concurrent.futures as cf
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import requests
from test_iteration68_creator_dashboard import BASE_URL, mdb, iso

NOW = datetime.now(timezone.utc)
dups = 0
for trial in range(5):
    uid, card, art = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    e = f"test_it68_race_{uuid.uuid4().hex[:6]}@example.com"
    mdb.users.insert_one({"id": uid, "email": e, "email_norm": e, "name": "TEST_race", "role": "creator", "auth_provider": "email",
                          "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "verification_status": "verified",
                          "approval_status": "approved", "country": "IN", "created_at": iso(NOW)})
    mdb.influencers.insert_one({"id": card, "name": "TEST_race card", "creator_user_id": uid, "status": "active", "cost_inr": 3000})
    for i in range(5):
        mdb.campaigns.insert_one({"id": str(uuid.uuid4()), "artist_id": art, "brief": {"song_name": f"TEST_race {i}"}, "created_at": iso(NOW - timedelta(days=i)),
                                  "line_items": [{"ref_id": card, "cost_inr": 3000}]})
    tok = requests.post(f"{BASE_URL}/api/auth/login", json={"email": e, "password": "Test@12345"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    urls = [f"{BASE_URL}/api/creator/dashboard", f"{BASE_URL}/api/creator/dashboard/promos"] * 6
    with cf.ThreadPoolExecutor(12) as ex:
        list(ex.map(lambda u: requests.get(u, headers=h), urls))
    docs = list(mdb.creator_promo_serials.find({"creator_id": uid}, {"_id": 0}))
    ok = len(docs) == 5 and sorted(d["n"] for d in docs) == [1, 2, 3, 4, 5]
    print(f"trial {trial}: docs={len(docs)} ns={sorted(d['n'] for d in docs)} ok={ok}")
    dups += 0 if ok else 1
    mdb.users.delete_one({"id": uid}); mdb.influencers.delete_one({"id": card}); mdb.campaigns.delete_many({"artist_id": art})
    mdb.creator_promo_serials.delete_many({"creator_id": uid}); mdb.creator_wallets.delete_many({"user_id": uid}); mdb.user_sessions.delete_many({"user_id": uid})
print("FAILED TRIALS", dups)
