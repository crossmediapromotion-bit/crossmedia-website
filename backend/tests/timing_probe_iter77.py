# Timing probe: forgot-password for existing vs missing email (run manually)
import os, time, requests, hashlib, secrets
from pymongo import MongoClient
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
s = requests.Session()
s.get(f"{B}/api/")
ips = []
res = {"exist": [], "miss": []}
for i in range(4):
    for kind, em in (("miss", f"test_probe_nobody{i}@example.com"), ("exist", "crossmediapromotion@gmail.com_nonexistent_variant" if False else "tdtest@example.com")):
        ip = f"10.78.{i}.{secrets.randbelow(200)}"; ips.append(ip)
        t = time.monotonic()
        s.post(f"{B}/api/auth/forgot-password", json={"email": em, "origin_url": B}, headers={"X-Forwarded-For": ip})
        res[kind].append(round(time.monotonic() - t, 2))
print(res)
time.sleep(3)
for ip in ips:
    db.password_reset_requests.delete_many({"ip": ip})
td = db.users.find_one({"email": "tdtest@example.com"})
print("tdtest tokens now:", db.password_reset_tokens.count_documents({"user_id": td["id"]}))
