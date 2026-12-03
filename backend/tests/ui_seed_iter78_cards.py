# Iter 78 UI seed: TEST creators for UI flows. Writes ids to /tmp/iter78_ui.json. `--drop` cleans them.
import json, os, sys, uuid, requests
from pymongo import MongoClient
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
d = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
if "--drop" in sys.argv:
    s = json.load(open("/tmp/iter78_ui.json"))
    ids = list(s["cards"].values()) + s.get("extra", [])
    print(d.influencers.delete_many({"id": {"$in": ids}}).deleted_count, d.creator_payments.delete_many({"card_id": {"$in": ids}}).deleted_count,
          d.people_log.delete_many({"keys": {"$in": ids}}).deleted_count, d.creator_bin.delete_many({"handle": {"$regex": f"^test_ui78.*{s['tag']}$"}}).deleted_count)
    sys.exit()
H = {"Authorization": "Bearer " + requests.post(f"{BASE}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}).json()["access_token"]}
tag = uuid.uuid4().hex[:5]
P = "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=200"
out = {"tag": tag, "cards": {}}
for k, f in (("u1", 25000), ("u2", 120000), ("u3", 1200000), ("u4", 2500)):
    h = f"test_ui78_{k}{tag}"
    r = requests.post(f"{BASE}/api/admin/people/creators", headers=H, json={"name": f"TEST UI78 {k}", "instagram": h, "country": "IN", "city": "Pune", "content_types": ["Dance"],
                      "followers": f, "avg_views": 2500, "rate_amount": 900, "availability": "available", "photo_url": P})
    assert r.status_code == 200, r.text
    out["cards"][k] = r.json()["id"]
r = requests.post(f"{BASE}/api/admin/people/creators/card/{out['cards']['u2']}/payments", headers=H, json={"paid_on": "2026-01-05", "amount": 5200, "currency": "INR", "method": "UPI", "reason": "TEST"})
assert r.status_code == 200, r.text
json.dump(out, open("/tmp/iter78_ui.json", "w"))
print(out)
