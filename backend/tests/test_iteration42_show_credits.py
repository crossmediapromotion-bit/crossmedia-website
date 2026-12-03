# Iteration 42: Show Bookings credit pricing (artist sees credits only; admin sees cost_inr) + custom quote
import os, json, math
import requests
import pytest
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
A = "test_iter42_artist@example.com"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
RUPEE_KEYS = ("inr", "rupee", "cost", "price", "rate", "creator_value", "purchase_price")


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


def _keys(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield f"{path}.{k}", k
            yield from _keys(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _keys(v, f"{path}[{i}]")


# Artist pricing view: credits only
def test_artist_pricing_credits_only(ah):
    r = requests.get(f"{BASE_URL}/api/show-bookings/pricing", headers=ah)
    assert r.status_code == 200
    d = r.json()
    txt = json.dumps(d)
    assert "cost_inr" not in txt and "daily_inr" not in txt
    pk = {p["key"]: p for p in d["packages"]}
    assert [p["key"] for p in d["packages"]] == ["basic", "standard", "growth", "premium"]
    assert pk["basic"]["credits"] == 87 and pk["standard"]["credits"] == 108
    assert pk["growth"]["credits"] == 162 and pk["premium"]["credits"] == 270
    assert pk["standard"]["popular"] is True and pk["standard"]["ready"] is False
    assert pk["growth"]["days"] == 15 and pk["growth"]["creatives"] == "2 Posts + 1 Reel"
    assert (pk["growth"]["est_leads_min"], pk["growth"]["est_leads_max"]) == (25, 60)
    assert [t["label"] for t in d["custom"]["tiers"]] == ["Starter", "Growth", "Pro", "Boost", "Max"]
    leaked = [p for p, k in _keys(d) if any(s in k.lower() for s in RUPEE_KEYS)]
    print("rupee-like keys in artist pricing:", leaked)


# Admin pricing view: cost_inr + credits
def test_admin_pricing_has_cost(adm):
    r = requests.get(f"{BASE_URL}/api/show-bookings/pricing", headers=adm)
    assert r.status_code == 200
    pk = {p["key"]: p for p in r.json()["packages"]}
    assert pk["basic"]["cost_inr"] == 8000 and pk["basic"]["credits"] == 87
    assert pk["premium"]["cost_inr"] == 25000 and pk["premium"]["credits"] == 270
    assert r.json()["custom"]["tiers"][2]["daily_inr"] == 800


# Custom quote computed once
@pytest.mark.parametrize("tier,days,daily", [("pro", 15, 800), ("starter", 7, 300), ("max", 45, 2000), ("growth", 22, 500), ("boost", 13, 1200)])
def test_quote(ah, tier, days, daily):
    r = requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": tier, "days": days})
    assert r.status_code == 200
    d = r.json()
    assert d["credits"] == math.ceil(days * daily / 92.59 - 0.01)
    assert set(d.keys()) == {"credits", "est_leads_min", "est_leads_max"}


def test_quote_pro15_is_130(ah):
    assert requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": "pro", "days": 15}).json()["credits"] == 130


def test_quote_invalid(ah, adm):
    assert requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": "pro", "days": 3}).status_code == 400
    assert requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=ah, json={"tier": "zzz", "days": 15}).status_code == 400
    assert requests.post(f"{BASE_URL}/api/show-bookings/quote", headers=adm, json={"tier": "pro", "days": 15}).status_code == 403


BRIEF = {"stage_name": "TEST_ Stage", "available_for": "Weddings", "target_locations": "Mumbai", "whatsapp": "+919876500042",
         "instagram": "test_iter42", "page_access_agreed": True}


# Purchase: insufficient credits, standard not available
def test_purchase_insufficient(ah):
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah, json={"package_key": "basic", "brief": BRIEF})
    assert r.status_code == 400 and "Insufficient credits" in r.json()["detail"]
    assert "87" in r.json()["detail"]


def test_purchase_standard_unavailable(ah):
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah, json={"package_key": "standard", "brief": BRIEF})
    assert r.status_code == 400 and "isn't available" in r.json()["detail"]


# Purchase success for TEST artist only (credits granted via Mongo)
def test_purchase_custom_success_and_response_has_no_rupees(ah):
    u = db.users.find_one({"email": A})
    db.artist_wallets.update_one({"user_id": u["id"]}, {"$set": {"purchased_credits": 500}}, upsert=True)
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah,
                      json={"package_key": "custom", "custom": {"tier": "pro", "days": 15}, "brief": BRIEF})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["credits_remaining"] == 370
    print("purchase response package:", d["package"])
    lst = requests.get(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah).json()
    assert lst and lst[0]["credits_paid"] == 130
    assert "cost_inr" not in json.dumps(lst)
    assert "cost_inr" not in d["package"], f"rupee leak in POST /show-bookings/campaigns response: {d['package']}"


def test_purchase_fixed_growth(ah):
    r = requests.post(f"{BASE_URL}/api/show-bookings/campaigns", headers=ah, json={"package_key": "growth", "brief": BRIEF})
    assert r.status_code == 200, r.text
    assert r.json()["credits_remaining"] == 370 - 162
    assert "cost_inr" not in r.json()["package"], f"rupee leak: {r.json()['package']}"
