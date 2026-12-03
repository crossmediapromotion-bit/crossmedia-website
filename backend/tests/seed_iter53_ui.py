# Seed / cleanup TEST_ data for iteration 53 UI test (channel mix cart). Usage: python seed_iter53_ui.py seed|clean
import sys, json, uuid
from datetime import datetime, timezone
import bcrypt
from pymongo import MongoClient

ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
PW = "Test@12345"
STATE = "/tmp/iter53_ui.json"


def user(tag, role, **extra):
    u = str(uuid.uuid4()); email = f"test_i53ui{tag}_{u[:6]}@example.com"
    db.users.insert_one({"id": u, "email": email, "email_norm": email, "name": f"TEST_UI{tag}", "role": role, "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified",
                         "email_verified": True, "created_at": datetime.now(timezone.utc).isoformat(), "country": "India", "phone": "+919876543210", **extra})
    return u, email


if sys.argv[1] == "seed":
    st = {"users": [], "infs": []}
    a, ae = user("artist", "artist"); st["users"].append(a); st["artist"] = {"id": a, "email": ae}
    db.artist_wallets.update_one({"user_id": a}, {"$set": {"purchased_credits": int(sys.argv[2]) if len(sys.argv) > 2 else 100000, "bonus_credits": 0}}, upsert=True)
    yt = "yt_" + uuid.uuid4().hex[:6]
    for i in range(5):
        chs = None
        if i == 0:
            chs = [{"id": "ig", "platform": "Instagram", "handle": "test_ui_multi", "url": "", "followers": 50000, "bookable": True, "handle_history": []},
                   {"id": yt, "platform": "YouTube", "handle": "test_ui_multi_yt", "url": "", "followers": 90000, "bookable": True, "rate_inr": 13000, "handle_history": []}]
        c, _ = user(f"cr{i}", "creator", **({"channels": chs} if chs else {}))
        inf = str(uuid.uuid4())
        db.influencers.insert_one({"id": inf, "creator_user_id": c, "name": f"TEST_UIcr{i}", "username": f"test_uicr{i}", "cost_inr": 5000.0 + i * 500,
                                   "category": "Music", "status": "active", "followers": 40000, **({"channels": chs} if chs else {})})
        st["users"].append(c); st["infs"].append(inf)
    pkg = str(uuid.uuid4())
    db.pages_packages.insert_one({"id": pkg, "title": "TEST_UIBundle", "cost_inr": 20000, "num_pages": 12, "status": "active", "published": True, "category": "Music"})
    st["pkg"], st["yt"] = pkg, yt
    st["cart"] = {"influencers": st["infs"], "pages": [pkg], "channels": {st["infs"][0]: ["ig", yt]}}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st))
else:
    st = json.load(open(STATE))
    ids = st["users"]
    camps = [c["id"] for c in db.campaigns.find({"artist_id": {"$in": ids}}, {"id": 1})]
    for col, q in (("campaign_drafts", {"campaign_id": {"$in": camps}}), ("campaign_assignments", {"campaign_id": {"$in": camps}}),
                   ("campaigns", {"id": {"$in": camps}}), ("influencers", {"id": {"$in": st["infs"]}}), ("pages_packages", {"id": st["pkg"]}),
                   ("artist_wallets", {"user_id": {"$in": ids}}), ("credit_transactions", {"user_id": {"$in": ids}}),
                   ("notifications", {"$or": [{"user_id": {"$in": ids}}, {"campaign_id": {"$in": camps}}]}), ("users", {"id": {"$in": ids}})):
        print(col, db[col].delete_many(q).deleted_count)
