# Iter60 UI helper: create a passed (under_review) release for test_it60_ui_b via API, and print artist A payload featured_profiles
import os
import time
import requests
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
a = DB.free_service_requests.find_one({"artist_id": "it60-ui-a"}, {"_id": 0, "payload.featured_profiles": 1, "payload.featured_artists": 1, "dist_status": 1, "checks": 1, "id": 1})
print("A:", a)
h = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "test_it60_ui_b@example.com", "password": "Test@12345"}).json()["access_token"]}
d = (datetime.now(timezone(timedelta(hours=5, minutes=30))).date() + timedelta(days=9)).isoformat()
r = requests.post(f"{API}/artist/distribution/requests", headers=h, json={
    "song_title": "TEST_ UI B Song", "release_type": "Single", "primary_artist": "TEST_ B", "language": "Hindi", "primary_genre": "Pop",
    "release_date": d, "singers": ["S"], "lyricists": ["L"], "composers": ["C"], "music_directors": ["M"], "label_name": "TEST_ L",
    "p_line": "x", "c_line": "y", "instagram": "@b", "confirm_rights": True, "explicit_answered": True})
rid = r.json()["id"]
requests.post(f"{API}/artist/distribution/requests/{rid}/audio", headers=h, files={"file": ("t.wav", open("/tmp/it60_tone.wav", "rb"), "audio/wav")})
requests.post(f"{API}/artist/distribution/requests/{rid}/artwork", headers=h, files={"file": ("a.png", open("/tmp/it60_good.png", "rb"), "image/png")})
requests.post(f"{API}/artist/distribution/requests/{rid}/run-checks", headers=h)
for _ in range(30):
    x = requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()
    if x.get("checks", {}).get("state") != "running":
        break
    time.sleep(2)
print("B:", rid, x["dist_status"], x["checks"]["state"])
