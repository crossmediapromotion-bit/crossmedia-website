# Iteration 56: Razorpay TEST-mode keys live — availability, create order, verify signature rejection, admin mode
import json
import os

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().strip('"').rstrip("/")
ENV = {}
for line in open("/app/backend/.env"):
    if "=" in line:
        k, v = line.strip().split("=", 1)
        ENV[k] = v.strip('"')
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
ARTIST = ("tdtest@example.com", "Test@12345")
OWNER = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
ADDR = "20f82c6e-7118-425a-8204-939492eca969"
CREATED = []  # order ids created by this run


def _login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def artist():
    return _login(*ARTIST)


@pytest.fixture(scope="module")
def admin():
    return _login(*OWNER)


@pytest.fixture(scope="module", autouse=True)
def record():
    yield
    with open("/app/test_reports/iter56_created_orders.json", "w") as f:
        json.dump(CREATED, f)


def _wallet(uid):
    return db.artist_wallets.find_one({"user_id": uid}, {"_id": 0, "purchased_credits": 1, "bonus_credits": 1}) or {}


# Availability
def test_availability_enabled(artist):
    r = artist.get(f"{BASE_URL}/api/payments/availability")
    assert r.status_code == 200
    d = r.json()
    assert d["enabled"] is True and d["message"] is None
    assert d["test_option"] is False


# Admin mode
def test_admin_mode_test(admin):
    r = admin.get(f"{BASE_URL}/api/admin/payments/mode")
    assert r.status_code == 200
    assert r.json()["mode"] == "test"


# Checkout create order
def test_checkout_creates_order(artist):
    r = artist.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "plan_10000", "address_id": ADDR, "accept_terms": True})
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED.append(d["order_id"])
    assert d["order_id"].startswith("order_")
    assert d["amount"] == 1000000 and d["currency"] == "INR"
    assert d["key_id"].startswith("rzp_test_")
    assert "secret" not in json.dumps(d).lower()
    assert ENV.get("RAZORPAY_KEY_SECRET", "x") not in json.dumps(d)
    txn = db.payment_transactions.find_one({"order_id": d["order_id"]}, {"_id": 0})
    assert txn and txn["status"] == "initiated" and txn["credits_granted"] is False and txn["gateway_mode"] == "test"
    assert txn["amount_paise"] == 1000000


def test_checkout_no_terms(artist):
    r = artist.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "plan_10000", "address_id": ADDR, "accept_terms": False})
    assert r.status_code == 400 and "Terms" in r.json()["detail"]


def test_checkout_no_address(artist):
    r = artist.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "plan_10000", "accept_terms": True})
    assert r.status_code == 400 and "billing" in r.json()["detail"].lower()


def test_checkout_below_min(artist):
    r = artist.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "amount_inr": 500, "address_id": ADDR, "accept_terms": True})
    assert r.status_code == 400 and "minimum" in r.json()["detail"].lower()


def test_checkout_test_flag_forbidden(artist):
    r = artist.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "test": True, "address_id": ADDR, "accept_terms": True})
    assert r.status_code == 403


# Verify
def test_verify_empty(artist):
    r = artist.post(f"{BASE_URL}/api/payments/verify", json={})
    assert r.status_code == 400 and r.json()["detail"] == "Payment details are missing"


def test_verify_wrong_signature(artist):
    me = artist.get(f"{BASE_URL}/api/auth/me").json()
    uid = me.get("id") or me.get("user", {}).get("id")
    before = _wallet(uid)
    oid = CREATED[0]
    r = artist.post(f"{BASE_URL}/api/payments/verify", json={"order_id": oid, "payment_id": "pay_FAKE123", "signature": "deadbeef" * 8})
    assert r.status_code == 400 and r.json()["detail"] == "Payment could not be verified"
    txn = db.payment_transactions.find_one({"order_id": oid}, {"_id": 0})
    assert txn["payment_status"] == "pending" and txn["credits_granted"] is False
    assert _wallet(uid) == before


def test_status_pending(artist):
    r = artist.get(f"{BASE_URL}/api/payments/status/{CREATED[0]}")
    assert r.status_code == 200
    assert r.json()["payment_status"] == "pending"


def test_status_unknown_404(artist):
    assert artist.get(f"{BASE_URL}/api/payments/status/order_doesnotexist").status_code == 404


def test_webhook_bad_sig():
    r = requests.post(f"{BASE_URL}/api/webhook/razorpay", data=b"{}", headers={"X-Razorpay-Signature": "bad"})
    assert r.status_code in (400, 503)
