# Seeds a multi-channel campaign for the iteration-50 UI check (run after seed_iter50_ui.py seed). Cleanup: seed_iter50_ui.py clean + this file with "clean"
import sys, uuid, requests, bcrypt
from pymongo import MongoClient
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
ENV = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
db = MongoClient(ENV["MONGO_URL"].strip('"'))[ENV["DB_NAME"].strip('"')]
PW = "Test@12345"


def login(e):
    r = requests.post(f"{BASE}/auth/login", json={"email": e, "password": PW}); r.raise_for_status()
    s = requests.Session(); s.headers["Authorization"] = "Bearer " + r.json()["access_token"]; return s


if sys.argv[1:] == ["clean"]:
    a = db.users.find_one({"email": "test_i50uiartistprompt@example.com"})
    if a:
        ids = [c["id"] for c in db.campaigns.find({"artist_id": a["id"]})]
        db.campaign_assignments.delete_many({"campaign_id": {"$in": ids}}); db.campaign_drafts.delete_many({"campaign_id": {"$in": ids}})
        db.campaigns.delete_many({"id": {"$in": ids}}); db.credit_transactions.delete_many({"user_id": a["id"]})
    print("campaign cleaned"); sys.exit()

infs = [db.influencers.find_one({"name": "TEST_UI Multi"})["id"]]
for i in range(4):
    uid = str(uuid.uuid4()); e = f"test_i50uiother{i}@example.com"
    db.users.insert_one({"id": uid, "email": e, "email_norm": e, "name": f"TEST_UI other{i}", "role": "creator", "auth_provider": "email",
                         "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt(4)).decode(), "verification_status": "verified"})
    inf = str(uuid.uuid4()); infs.append(inf)
    db.influencers.insert_one({"id": inf, "creator_user_id": uid, "name": f"TEST_UI other{i}", "username": f"testui_o{i}", "cost_inr": 5000, "status": "active"})
a = login("test_i50uiartistprompt@example.com")
r = a.post(f"{BASE}/campaigns", json={"influencer_ids": infs, "channel_picks": {infs[0]: ["ig", "yt_ui50"]},
                                      "brief": {"song_name": "TEST_UI Song50", "artist_instagram": "testui", "genre": "Pop"}})
print(r.status_code, r.text)
c = login("test_i50uicreatormulti@example.com" if db.users.find_one({"email": "test_i50uicreatormulti@example.com"}) else "test_i50uimulti@example.com")
print(c.post(f"{BASE}/creator/campaigns/{r.json()['campaign_id']}/accept").text)
