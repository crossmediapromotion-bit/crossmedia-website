# Iteration 41: calculator -> Buy credits handoff endpoint
import os
import requests
import pytest
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
EMAIL = "test_iter41_artist@example.com"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": EMAIL, "password": "Test@12345"})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text}")
    return r.json()["access_token"]


def test_handoff_requires_auth():
    r = requests.post(f"{BASE_URL}/api/artist/calc/handoff", json={"budget": 75000})
    assert r.status_code == 401


def test_handoff_admin_forbidden():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"})
    if r.status_code != 200 or "access_token" not in r.json():
        pytest.skip("admin login unavailable")
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r2 = requests.post(f"{BASE_URL}/api/artist/calc/handoff", json={"budget": 75000}, headers=h)
    assert r2.status_code == 403


def test_handoff_saves_plan_and_lead(token):
    cfg = requests.get(f"{BASE_URL}/api/public/calc/config").json()
    addon = cfg["addons"][0]
    stage = cfg["stages"][0]
    goal = list(cfg["goals"].keys())[0]
    r = requests.post(f"{BASE_URL}/api/artist/calc/handoff", headers={"Authorization": f"Bearer {token}"},
                      json={"budget": 75000, "addons": [addon["key"]], "goal": goal, "stage": stage["key"], "language": "Punjabi"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    u = db.users.find_one({"email": EMAIL})
    p = u["last_calculator_plan"]
    assert p["budget"] == 75000 and p["goal"] == goal and p["release_stage"] == stage["label"]
    assert p["addons"] == [addon.get("selected_label") or addon["label"]]
    lead = db.calculator_leads.find_one({"user_id": u["id"], "source": "buy_credits"}, sort=[("created_at", -1)])
    assert lead and lead["budget"] == 75000 and lead["email"] == EMAIL and lead["talk_to_us"] is False


def test_handoff_bad_budget(token):
    r = requests.post(f"{BASE_URL}/api/artist/calc/handoff", headers={"Authorization": f"Bearer {token}"}, json={"budget": "abc"})
    assert r.status_code == 422


def test_admin_leads_lists_buy_credits():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"})
    if r.status_code != 200 or "access_token" not in r.json():
        pytest.skip("admin login unavailable")
    leads = requests.get(f"{BASE_URL}/api/admin/calc/leads", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    mine = [l for l in leads if l.get("email") == EMAIL and l.get("source") == "buy_credits"]
    assert mine and "_id" not in mine[0]
