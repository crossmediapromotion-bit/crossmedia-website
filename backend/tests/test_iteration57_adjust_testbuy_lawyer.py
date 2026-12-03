# Iteration 57: Owner manual balance adjustment, owner test purchase (₹1), Connect to a Lawyer booking (17 credits)
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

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
ARTIST2 = ("tdgoogle@example.com", "Test@12345")
OWNER = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
CREATOR = ("test_iter57_creator@example.com", "Test@12345")
MANAGER = ("test_iter57_manager@example.com", "Test@12345")
FINANCE = ("test_iter57_finance@example.com", "Test@12345")
CREATED = {"adjustments": [], "consults": [], "addresses": [], "toggle": []}
IST = timezone(timedelta(hours=5, minutes=30))


def _login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    s.uid = db.users.find_one({"email": email})["id"]
    return s


@pytest.fixture(scope="module")
def owner():
    return _login(*OWNER)


@pytest.fixture(scope="module")
def artist():
    return _login(*ARTIST)


@pytest.fixture(scope="module")
def creator():
    return _login(*CREATOR)


@pytest.fixture(scope="module", autouse=True)
def record():
    yield
    with open("/app/test_reports/iter57_created_records.json", "w") as f:
        json.dump(CREATED, f, indent=1)


def _adj(owner, aid, **kw):
    body = {"balance": "purchased", "direction": "add", "amount": 5, "reason": "TEST_iter57", **kw}
    r = owner.post(f"{BASE_URL}/api/admin/accounts/{aid}/adjust", json=body)
    if r.status_code == 200 and r.json().get("id"):
        CREATED["adjustments"].append(r.json()["id"])
    return r


def _wallet(uid):
    return db.artist_wallets.find_one({"user_id": uid}, {"_id": 0, "purchased_credits": 1, "bonus_credits": 1}) or {}


# ---- Balance adjustment: access ----
def test_balances_owner(owner, artist):
    r = owner.get(f"{BASE_URL}/api/admin/accounts/{artist.uid}/balances")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["unit"] == "credits" and set(d["balances"]) == {"purchased", "referral"}
    assert d["labels"] == {"purchased": "Purchased credits", "referral": "Referral credits"}
    assert isinstance(d["history"], list)


@pytest.mark.parametrize("who", [MANAGER, FINANCE, ARTIST])
def test_balances_non_owner_rejected(who, artist):
    s = _login(*who)
    r = s.get(f"{BASE_URL}/api/admin/accounts/{artist.uid}/balances")
    assert r.status_code == 403, r.text
    r = s.post(f"{BASE_URL}/api/admin/accounts/{artist.uid}/adjust", json={"balance": "purchased", "direction": "add", "amount": 5, "reason": "TEST_x", "confirm": True, "idem_key": uuid.uuid4().hex})
    assert r.status_code == 403


# ---- Balance adjustment: validation ----
@pytest.mark.parametrize("kw,code", [({"reason": "   "}, 400), ({"balance": ""}, 400), ({"amount": 0}, 400),
                                     ({"amount": 2.5}, 400), ({"direction": "deduct", "amount": 99999999}, 400),
                                     ({"amount": -5}, 400)])
def test_adjust_validation(owner, artist, kw, code):
    before = _wallet(artist.uid)
    r = _adj(owner, artist.uid, confirm=True, idem_key=uuid.uuid4().hex, **kw)
    assert r.status_code == code, r.text
    assert _wallet(artist.uid) == before


def test_adjust_preview_changes_nothing(owner, artist):
    before = _wallet(artist.uid)
    n = db.credit_transactions.count_documents({"user_id": artist.uid})
    r = _adj(owner, artist.uid, confirm=False)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["before"] == before.get("purchased_credits", 0) and d["after"] == d["before"] + 5
    assert d["account_name"] == "TD Test" and d["balance_label"] == "Purchased credits"
    assert _wallet(artist.uid) == before and db.credit_transactions.count_documents({"user_id": artist.uid}) == n


def test_adjust_apply_once_and_records(owner, artist):
    inv0, pt0 = db.invoices.count_documents({}), db.payment_transactions.count_documents({})
    before = _wallet(artist.uid).get("purchased_credits", 0)
    key = "TEST_" + uuid.uuid4().hex
    r1 = _adj(owner, artist.uid, amount=40, reason="TEST_iter57 goodwill", confirm=True, idem_key=key)
    assert r1.status_code == 200, r1.text
    r2 = _adj(owner, artist.uid, amount=40, reason="TEST_iter57 goodwill", confirm=True, idem_key=key)
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert _wallet(artist.uid)["purchased_credits"] == before + 40
    w = artist.get(f"{BASE_URL}/api/wallet").json()
    assert w["purchased_credits"] == before + 40
    tx = [t for t in artist.get(f"{BASE_URL}/api/wallet/transactions").json() if t.get("adjustment_id") == r1.json()["id"]]
    assert len(tx) == 1
    assert tx[0]["type"] == "adjustment" and tx[0]["amount_inr"] is None and tx[0]["status"] is None
    assert tx[0]["note"] == "Added by admin — TEST_iter57 goodwill"
    assert db.invoices.count_documents({}) == inv0 and db.payment_transactions.count_documents({}) == pt0
    a = db.admin_audit_log.find_one({"action": "balance_adjustment", "adjustment_id": r1.json()["id"]})
    assert a and a["before"] == before and a["after"] == before + 40 and a["direction"] == "add" and a["reason"] == "TEST_iter57 goodwill"
    assert a["by_email"] == OWNER[0] and a["at"]
    assert db.balance_adjustments.find_one({"id": r1.json()["id"]})["status"] == "done"
    h = owner.get(f"{BASE_URL}/api/admin/accounts/{artist.uid}/balances").json()["history"]
    row = [x for x in h if x["details"] == "Added by admin — TEST_iter57 goodwill"][0]
    assert row["type"] == "ADJUSTMENT" and row["amount_inr"] is None and row["status"] is None and row["change"] == 40


def test_adjust_concurrent_same_key(owner, artist):
    before = _wallet(artist.uid).get("bonus_credits", 0)
    key = "TEST_" + uuid.uuid4().hex
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda _: _adj(owner, artist.uid, balance="referral", amount=3, confirm=True, idem_key=key), range(4)))
    assert all(r.status_code == 200 for r in res), [r.text for r in res]
    assert _wallet(artist.uid)["bonus_credits"] == before + 3
    assert db.balance_adjustments.count_documents({"idem_key": key}) == 1


def test_adjust_deduct_referral(owner, artist):
    before = _wallet(artist.uid)["bonus_credits"]
    r = _adj(owner, artist.uid, balance="referral", direction="deduct", amount=3, reason="TEST_iter57 revert", confirm=True, idem_key=uuid.uuid4().hex)
    assert r.status_code == 200, r.text
    assert _wallet(artist.uid)["bonus_credits"] == before - 3
    t = db.credit_transactions.find_one({"adjustment_id": r.json()["id"]})
    assert t["bonus_credits_added"] == -3 and t["note"] == "Deducted by admin — TEST_iter57 revert"


def test_adjust_non_account_404(owner):
    r = _adj(owner, "d22e98c1-c912-4643-95e3-00e902e9b129", confirm=False)
    assert r.status_code == 404


# ---- Creator adjustment ----
def test_creator_earnings_add_deduct(owner, creator):
    r = owner.get(f"{BASE_URL}/api/admin/accounts/{creator.uid}/balances")
    assert r.status_code == 200 and r.json()["unit"] == "inr"
    assert r.json()["labels"] == {"earnings": "Earnings balance", "bonus": "Bonus balance"}
    b0 = r.json()["balances"]["earnings"]
    r = _adj(owner, creator.uid, balance="earnings", amount=150.5, reason="TEST_iter57 creator", confirm=True, idem_key=uuid.uuid4().hex)
    assert r.status_code == 200, r.text
    assert r.json()["after"] == round(b0 + 150.5, 2)
    row = db.creator_wallet_ledger.find_one({"creator_id": creator.uid, "source": "adjustment", "reason": "Added by admin — TEST_iter57 creator"})
    assert row and row["amount_inr"] == 150.5
    r = _adj(owner, creator.uid, balance="earnings", direction="deduct", amount=50, reason="TEST_iter57 creator d", confirm=True, idem_key=uuid.uuid4().hex)
    assert r.status_code == 200, r.text
    bal = owner.get(f"{BASE_URL}/api/admin/accounts/{creator.uid}/balances").json()
    assert bal["balances"]["earnings"] == round(b0 + 100.5, 2)
    assert any(h["type"] == "ADJUSTMENT" and h["details"] == "Deducted by admin — TEST_iter57 creator d" for h in bal["history"])


def test_creator_bonus_cap_409(owner, creator):
    r = _adj(owner, creator.uid, balance="bonus", amount=10_000_000, confirm=False)
    assert r.status_code == 409, r.text


def test_creator_purchased_balance_invalid(owner, creator):
    r = _adj(owner, creator.uid, balance="purchased", confirm=False)
    assert r.status_code == 400


# ---- Summary ----
def test_summary(owner):
    r = owner.get(f"{BASE_URL}/api/admin/adjustments/summary")
    assert r.status_code == 200, r.text
    d = r.json()
    start = datetime.now(IST).replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    rows = list(db.balance_adjustments.find({"status": "done", "direction": "add", "unit": "credits", "at": {"$gte": start}}))
    assert d["credits"] == sum(x["amount"] for x in rows) and d["credit_accounts"] == len({x["account_id"] for x in rows})
    assert d["credits"] >= 43


# ---- Lawyer ----
def _book(s, key, **kw):
    today = datetime.now(IST).date()
    data = {"topic": "Contract review", "description": "TEST_iter57 lawyer", "preferred_date": (today + timedelta(days=3)).isoformat(),
            "preferred_time": "Morning", "language": "English", "phone": "+919876543210", "idem_key": key, **kw}
    return s.post(f"{BASE_URL}/api/legal-consult/bookings", data=data)


def test_lawyer_offer(artist):
    r = artist.get(f"{BASE_URL}/api/legal-consult/offer")
    assert r.status_code == 200
    d = r.json()
    assert d["credits"] == 17 and d["bookable"] is True
    assert d["disclaimer"] == "We connect you with an independent lawyer. Cross Media Networks does not provide legal advice itself."


def test_lawyer_validation(artist):
    far = (datetime.now(IST).date() + timedelta(days=20)).isoformat()
    assert _book(artist, uuid.uuid4().hex, preferred_date=far).status_code == 400
    assert _book(artist, uuid.uuid4().hex, topic="Bogus").status_code == 400
    assert _book(artist, uuid.uuid4().hex, description="  ").status_code == 400


def test_lawyer_book_double_click_and_refund(owner, artist):
    w0 = _wallet(artist.uid)
    t0 = w0.get("purchased_credits", 0) + w0.get("bonus_credits", 0)
    key = "TEST_" + uuid.uuid4().hex
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda _: _book(artist, key), range(3)))
    codes = [r.status_code for r in res]
    assert 200 in codes, [r.text for r in res]
    assert all(c in (200, 409) for c in codes), [r.text for r in res]
    bid = [r.json()["id"] for r in res if r.status_code == 200][0]
    CREATED["consults"].append(bid)
    w1 = _wallet(artist.uid)
    assert w1["purchased_credits"] + w1["bonus_credits"] == t0 - 17
    assert db.legal_consultations.count_documents({"artist_id": artist.uid, "idem_key": key}) == 1
    mine = artist.get(f"{BASE_URL}/api/legal-consult/bookings").json()
    assert any(b["id"] == bid and b["status"] == "requested" for b in mine)
    lst = owner.get(f"{BASE_URL}/api/admin/legal-consults").json()["items"]
    assert any(x["id"] == bid for x in lst)
    mgr = _login(*MANAGER)
    assert mgr.get(f"{BASE_URL}/api/admin/legal-consults").status_code == 200
    fin = _login(*FINANCE)
    assert fin.get(f"{BASE_URL}/api/admin/legal-consults").status_code == 403
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/cancel-refund", json={"reason": " "}).status_code == 400
    r = owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/cancel-refund", json={"reason": "TEST_iter57 cancel"})
    assert r.status_code == 200 and r.json()["refunded"] == 17
    w2 = _wallet(artist.uid)
    assert w2["purchased_credits"] + w2["bonus_credits"] == t0
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/cancel-refund", json={"reason": "again"}).status_code == 409
    w3 = _wallet(artist.uid)
    assert w3 == w2


def test_lawyer_confirm_complete(owner, artist):
    key = "TEST_" + uuid.uuid4().hex
    r = _book(artist, key)
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    CREATED["consults"].append(bid)
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/complete").status_code == 409
    d = (datetime.now(IST).date() + timedelta(days=4)).isoformat()
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/confirm", json={"date": d, "time": "11:00"}).status_code == 200
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/complete").status_code == 200
    st = [b for b in artist.get(f"{BASE_URL}/api/legal-consult/bookings").json() if b["id"] == bid][0]["status"]
    assert st == "completed"
    assert owner.post(f"{BASE_URL}/api/admin/legal-consults/{bid}/cancel-refund", json={"reason": "x"}).status_code == 409


# ---- Owner test purchase ----
def _addr(s):
    r = s.post(f"{BASE_URL}/api/billing/addresses", json={"billing_name": "TEST_iter57", "line1": "1 Test St", "city": "Ludhiana", "state": "Punjab", "pin": "141001", "country": "IN"})
    assert r.status_code == 200, r.text
    CREATED["addresses"].append(r.json()["id"])
    return r.json()["id"]


def test_test_purchase(owner, artist):
    a2 = _login(*ARTIST2)
    addr1, addr2 = _addr(artist), _addr(a2)
    try:
        r = owner.put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": True, "account_email": ARTIST[0]})
        assert r.status_code == 200, r.text
        CREATED["toggle"].append("on tdtest")
        assert artist.get(f"{BASE_URL}/api/payments/availability").json()["test_option"] is True
        for amt, cr in [(1, 1), (92.59, 1), (200, 2), (1000, 10)]:
            q = artist.post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": addr1, "amount_inr": amt, "test": True})
            assert q.status_code == 200, q.text
            assert q.json()["price_inr"] == amt and q.json()["credits"] == cr, (amt, q.json())
        q = artist.post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": addr1, "amount_inr": 0.5, "test": True})
        assert q.status_code == 400
        q = artist.post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": addr1, "amount_inr": 1})
        assert q.status_code == 400  # not test -> min 10,000 even for toggled account
        # Non-toggled artist
        assert a2.get(f"{BASE_URL}/api/payments/availability").json()["test_option"] is False
        c = a2.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "amount_inr": 1, "address_id": addr2, "accept_terms": True, "test": True})
        assert c.status_code == 403, c.text
        c = a2.post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "amount_inr": 5000, "address_id": addr2, "accept_terms": True})
        assert c.status_code == 400 and "10,000" in c.text, c.text
        q = a2.post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": addr2, "amount_inr": 1, "test": True})
        assert q.status_code == 400
    finally:
        r = owner.put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": False})
        CREATED["toggle"].append("off")
        assert r.status_code == 200 and r.json()["test"]["enabled"] is False


def test_toggle_non_owner_rejected():
    mgr = _login(*MANAGER)
    assert mgr.put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": False}).status_code == 403
