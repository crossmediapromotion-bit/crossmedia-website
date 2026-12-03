# Iteration 43: retest of iter42 fixes - campaign response w/o rupees, BYO leads, mgmt-360 config credits-only
import os, json, math, re
import requests
import pytest
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
A = "test_iter43_artist@example.com"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BRIEF = {"stage_name": "TEST_ Stage", "available_for": "Weddings", "target_locations": "Mumbai", "whatsapp": "+919876500043",
         "instagram": "test_iter43", "page_access_agreed": True}


def _login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200 or "access_token" not in r.json():
        pytest.skip(f"login failed {email} {r.status_code}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def ah():
    return _login(A, "Test@12345")


@pytest.fixture(scope="module")
def adm():
    return _login("crossmediapromotion@gmail.com", "CrossMedia@2020")


# Pricing regression: 4 packages in credits
def test_artist_pricing(ah):
    d = requests.get(f"{BASE_URL}/api/show-bookings/pricing", headers=ah).json()
    assert "cost_inr" not in json.dumps(d) and "daily_inr" not in json.dumps(d)
    assert [p["credits"] for p in d["packages"]] == [87, 108, 162, 270]


# Quote: Pro 15d = 130 credits and leads 17-34
def test_quote_pro15(ah):
    d = requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": "pro", "days": 15}).json()
    assert d["credits"] == 130 == math.ceil(15 * 800 / 92.59)
    assert (d["est_leads_min"], d["est_leads_max"]) == (17, 34), d


@pytest.mark.parametrize("tier,days", [("starter", 7), ("growth", 22), ("boost", 13), ("max", 45)])
def test_quote_leads_nonzero(ah, tier, days):
    d = requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": tier, "days": days}).json()
    assert d["est_leads_min"] > 0 and d["est_leads_max"] >= d["est_leads_min"], d


# Campaign purchase responses contain no rupee fields
def test_purchase_custom_no_rupees(ah):
    u = db.users.find_one({"email": A})
    db.artist_wallets.update_one({"user_id": u["id"]}, {"$set": {"purchased_credits": 500}}, upsert=True)
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah,
                      json={"package_key": "custom", "custom": {"tier": "pro", "days": 15}, "brief": BRIEF})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["credits_remaining"] == 370
    assert "cost_inr" not in json.dumps(d) and "daily_inr" not in json.dumps(d), d
    assert d["package"]["credits"] == 130 and d["package"]["est_leads_min"] == 17


def test_purchase_fixed_no_rupees(ah):
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah, json={"package_key": "growth", "brief": BRIEF})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["credits_remaining"] == 370 - 162
    assert "cost_inr" not in json.dumps(d) and "daily_inr" not in json.dumps(d), d
    lst = requests.get(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah).json()
    assert "cost_inr" not in json.dumps(lst)


# Mgmt 360 config: public credits-only, admin raw
def test_mgmt_public_config():
    d = requests.get(f"{BASE_URL}/api/mgmt-360/config").json()
    assert "starting_price_inr" not in d
    assert d["hero_note"] == "Starting from 324 credits / month", d["hero_note"]
    assert not re.search(r"Rs\.|₹|INR", json.dumps(d, ensure_ascii=False)), d


def test_mgmt_admin_config(adm):
    r = requests.get(f"{BASE_URL}/api/admin/mgmt-360/config", headers=adm)
    assert r.status_code == 200
    assert r.json()["starting_price_inr"] == 30000


def test_mgmt_admin_config_requires_admin(ah):
    assert requests.get(f"{BASE_URL}/api/admin/mgmt-360/config", headers=ah).status_code == 403
    assert requests.get(f"{BASE_URL}/api/admin/mgmt-360/config").status_code in (401, 403)
