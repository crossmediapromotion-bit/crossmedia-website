# Iteration 55: Razorpay (keys missing -> disabled), owner test toggle, GST by country, export LUT, refunds/credit notes
import asyncio
import io
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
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
PW = "Test@12345"
UNAV = "Payments are temporarily unavailable, please try again shortly"
OWNER = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
S = {"users": [], "invoices": [], "txns": [], "audit_since": datetime.now(timezone.utc).isoformat()}


def _mk_user(tag, role="artist", **extra):
    uid = str(uuid.uuid4())
    doc = {"id": uid, "email": f"test_{tag}_{uid[:6]}@example.com", "name": f"TEST_{tag}", "role": role,
           "phone": f"+9198{random.randint(10000000, 99999999)}", "auth_provider": "email", "email_verified": True,
           "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(),
           "created_at": datetime.now(timezone.utc).isoformat(), "onboarding_complete": True, "profile_complete": True, **extra}
    db.users.insert_one(dict(doc))
    if role == "artist":
        db.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "purchased_credits": 0, "bonus_credits": 0})
    S["users"].append(uid)
    return doc


def _login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module", autouse=True)
def setup():
    owner_doc = db.users.find_one({"email": OWNER[0]}, {"_id": 0})
    S["owner_id"] = owner_doc["id"]
    S["saved"] = {k: db.settings.find_one({"id": k}, {"_id": 0}) for k in ("payment_test", "billing_settings", "payment_alerts")}
    S["counters_before"] = [c["_id"] for c in db.counters.find({})]
    S["a1"] = _mk_user("rzp_a1")
    S["a2"] = _mk_user("rzp_a2")
    S["fin"] = _mk_user("rzp_fin", role="admin", admin_role="finance")
    S["mgr"] = _mk_user("rzp_mgr", role="admin", admin_role="manager")
    S["owner"] = _login(*OWNER)
    S["s1"] = _login(S["a1"]["email"])
    S["s2"] = _login(S["a2"]["email"])
    S["sfin"] = _login(S["fin"]["email"])
    S["smgr"] = _login(S["mgr"]["email"])
    yield
    ids = S["users"]
    for c in ("notifications", "artist_wallets", "billing_addresses", "legal_acceptances", "credit_transactions", "payment_transactions"):
        db[c].delete_many({"user_id": {"$in": ids}})
    db.invoices.delete_many({"user_id": {"$in": ids}})
    db.credit_notes.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    db.notifications.delete_many({"user_id": S["owner_id"], "event": {"$in": ["admin_payments_down", "admin_payment_test_on"]}, "created_at": {"$gte": S["audit_since"]}})
    db.admin_audit_log.delete_many({"action": {"$in": ["payment_test_toggle", "billing_settings_changed"]}, "at": {"$gte": S["audit_since"]}})
    for k, v in S["saved"].items():
        if v:
            db.settings.replace_one({"id": k}, v, upsert=True)
        else:
            db.settings.delete_one({"id": k})
    db.counters.delete_many({"_id": {"$nin": S["counters_before"]}})


def _addr(sess, country="IN", state="Punjab"):
    r = sess.post(f"{BASE_URL}/api/billing/addresses", json={"billing_name": "TEST_Buyer", "line1": "1 Test St", "city": "Testville",
                                                            "state": state, "pin": "141001" if country == "IN" else "10001", "country": country})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ---- Gateway disabled ----
class TestGatewayDisabled:
    def test_availability_disabled(self):
        r = S["s1"].get(f"{BASE_URL}/api/payments/availability")
        assert r.status_code == 200
        d = r.json()
        assert d["enabled"] is False and d["message"] == UNAV and d["test_option"] is False

    def test_checkout_503_and_owner_alert(self):
        db.settings.update_one({"id": "payment_alerts"}, {"$set": {"missing_keys_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()}}, upsert=True)
        aid = _addr(S["s1"])
        r = S["s1"].post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "amount_inr": 10000, "accept_terms": True, "address_id": aid})
        assert r.status_code == 503
        assert r.json()["detail"] == UNAV
        n = list(db.notifications.find({"user_id": S["owner_id"], "event": "admin_payments_down", "created_at": {"$gte": S["audit_since"]}}))
        assert len(n) == 1
        # throttled: second call must not create another
        r = S["s1"].post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "amount_inr": 10000, "accept_terms": True, "address_id": aid})
        assert r.status_code == 503
        assert db.notifications.count_documents({"user_id": S["owner_id"], "event": "admin_payments_down", "created_at": {"$gte": S["audit_since"]}}) == 1

    def test_admin_mode_missing(self):
        r = S["owner"].get(f"{BASE_URL}/api/admin/payments/mode")
        assert r.status_code == 200
        assert r.json()["mode"] == "missing" and r.json()["webhook_secret"] is False

    def test_legacy_routes_removed(self):
        assert S["s1"].post(f"{BASE_URL}/api/wallet/buy", json={"package_id": "plan_10000"}).status_code in (404, 405)
        assert requests.post(f"{BASE_URL}/api/webhook/stripe", data=b"{}").status_code in (404, 405)

    def test_razorpay_webhook_503(self):
        r = requests.post(f"{BASE_URL}/api/webhook/razorpay", data=b'{"event":"payment.captured"}', headers={"X-Razorpay-Signature": "x"})
        assert r.status_code == 503

    def test_verify_503(self):
        r = S["s1"].post(f"{BASE_URL}/api/payments/verify", json={"order_id": "o", "payment_id": "p", "signature": "s"})
        assert r.status_code == 503


# ---- Owner-only test toggle ----
class TestToggle:
    def test_finance_manager_forbidden(self):
        for s in (S["sfin"], S["smgr"]):
            r = s.put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": True, "account_email": S["a1"]["email"]})
            assert r.status_code == 403

    def test_unknown_email_400(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": True, "account_email": "nobody_TEST@example.com"})
        assert r.status_code == 400

    def test_enable_for_a1(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": True, "account_email": S["a1"]["email"].upper()})
        assert r.status_code == 200, r.text
        t = r.json()["test"]
        assert t["enabled"] is True and t["account_email"] == S["a1"]["email"]
        cfg = db.settings.find_one({"id": "payment_test"})
        assert cfg["account_id"] == S["a1"]["id"] and cfg["enabled_by"] == S["owner_id"]
        assert db.admin_audit_log.count_documents({"action": "payment_test_toggle", "at": {"$gte": S["audit_since"]}}) >= 1
        # keys missing -> availability test_option stays false for both
        assert S["s1"].get(f"{BASE_URL}/api/payments/availability").json()["test_option"] is False
        assert S["s2"].get(f"{BASE_URL}/api/payments/availability").json()["test_option"] is False

    def test_quote_bypass_only_for_a1(self):
        a1 = _addr(S["s1"])
        r = S["s1"].post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": a1, "test": True})
        assert r.status_code == 200, r.text
        assert r.json()["price_inr"] == 10 and r.json()["credits"] == 1
        a2 = _addr(S["s2"])
        r = S["s2"].post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": a2, "test": True, "amount_inr": 10})
        assert r.status_code == 400 and "minimum" in r.json()["detail"].lower()

    def test_checkout_test_still_503(self):
        a1 = _addr(S["s1"])
        r = S["s1"].post(f"{BASE_URL}/api/payments/checkout", json={"package_id": "custom", "accept_terms": True, "address_id": a1, "test": True})
        assert r.status_code == 503

    def test_cron_24h_alert(self):
        old = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
        db.settings.update_one({"id": "payment_test"}, {"$set": {"enabled_at": old, "alerted": False}})
        r = requests.post(f"{BASE_URL}/api/cron/promos", headers={"Authorization": f"Bearer {ENV['WEBHOOK_CRON_SECRET']}"})
        assert r.status_code == 200
        n = 0
        for _ in range(20):
            n = db.notifications.count_documents({"user_id": S["owner_id"], "event": "admin_payment_test_on", "created_at": {"$gte": S["audit_since"]}})
            if n:
                break
            import time
            time.sleep(1)
        assert n == 1
        assert db.settings.find_one({"id": "payment_test"})["alerted"] is True

    def test_disable(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/payments/test-toggle", json={"enabled": False})
        assert r.status_code == 200 and r.json()["test"]["enabled"] is False
        a1 = _addr(S["s1"])
        r = S["s1"].post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "address_id": a1, "test": True})
        assert r.status_code == 400


# ---- GST by country ----
class TestGST:
    def test_defaults(self):
        r = S["sfin"].get(f"{BASE_URL}/api/admin/finance/settings")
        assert r.status_code == 200
        g = r.json()["gst_by_country"]
        assert set(g) == {"IN", "AE", "GB", "US", "CA", "AU", "NZ"} and set(g.values()) == {"inclusive_18"}

    def test_manager_forbidden(self):
        assert S["smgr"].get(f"{BASE_URL}/api/admin/finance/settings").status_code == 403

    def test_bad_treatment(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/finance/settings", json={"invoice_prefix": "CMN", "gst_rate": 18, "gst_by_country": {"US": "bogus"}})
        assert r.status_code == 400

    def test_non_india_quote_igst(self):
        aid = _addr(S["s2"], country="US", state="NY")
        r = S["s2"].post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "amount_inr": 11800, "address_id": aid})
        assert r.status_code == 200, r.text
        q = r.json()["quote"]
        assert q["treatment"] == "inter" and q["rate"] == 18 and q["igst"] == 1800 and q["taxable"] == 10000 and q["total"] == 11800

    def test_zero_rated_quote_and_lut_invoice(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/finance/settings", json={"invoice_prefix": "CMN", "gst_rate": 18, "gst_by_country": {"us": "zero_rated"}})
        assert r.status_code == 200, r.text
        assert r.json()["gst_by_country"]["US"] == "zero_rated" and r.json()["gst_by_country"]["GB"] == "inclusive_18"
        aid = _addr(S["s2"], country="US", state="NY")
        r = S["s2"].post(f"{BASE_URL}/api/billing/quote", json={"package_id": "custom", "amount_inr": 11800, "address_id": aid})
        q = r.json()["quote"]
        assert q["treatment"] == "export_lut" and q["tax"] == 0 and q["total"] == 11800 and q["gst_setting"] == "zero_rated"
        # issue invoice via billing internals
        from motor.motor_asyncio import AsyncIOMotorClient
        import sys
        sys.path.insert(0, "/app/backend")
        from billing_routes import Billing
        from billing_core import build_tax_pdf, LUT_ENDORSEMENT
        from pypdf import PdfReader

        async def go():
            mdb = AsyncIOMotorClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
            import credit_rates
            credit_rates._S["db"] = mdb
            b = Billing(mdb, lambda: str(uuid.uuid4()), lambda: datetime.now(timezone.utc).isoformat())
            user = db.users.find_one({"id": S["a2"]["id"]}, {"_id": 0})
            bq = await b.quote(user, "custom", aid, 11800)
            sid = "TEST_sess_" + uuid.uuid4().hex[:8]
            txn = {"session_id": sid, "user_id": user["id"], "billing": bq["address"], "quote": bq["quote"]}
            await mdb.payment_transactions.insert_one({**txn, "id": sid, "gateway": "test"})
            return await b.issue_invoice(txn, bq["purchase"])
        inv = asyncio.new_event_loop().run_until_complete(go())
        S["lut_inv"] = inv
        assert inv["number"].startswith("CMNX/") and inv["treatment"] == "export_lut" and inv["tax"] == 0 and inv["total"] == 11800
        text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(build_tax_pdf(inv))).pages)
        assert LUT_ENDORSEMENT in text

    def test_restore_default(self):
        r = S["owner"].put(f"{BASE_URL}/api/admin/finance/settings", json={"invoice_prefix": "CMN", "gst_rate": 18, "gst_by_country": {"US": "inclusive_18"}})
        assert r.status_code == 200 and set(r.json()["gst_by_country"].values()) == {"inclusive_18"}


# ---- Refunds & credit notes ----
def _seller():
    import sys
    sys.path.insert(0, "/app/backend")
    from motor.motor_asyncio import AsyncIOMotorClient
    from legal_routes import company_details
    return asyncio.new_event_loop().run_until_complete(company_details(AsyncIOMotorClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]))


def _mk_invoice(gateway="razorpay", payment_id="pay_TEST123"):
    sid = "TEST_sess_" + uuid.uuid4().hex[:8]
    iid = str(uuid.uuid4())
    db.payment_transactions.insert_one({"id": sid, "session_id": sid, "order_id": sid, "user_id": S["a1"]["id"], "gateway": gateway, "payment_id": payment_id,
                                        "purchase": {"credits": 100, "name": "TEST"}, "paid_at": datetime.now(timezone.utc).isoformat(),
                                        "created_at": datetime.now(timezone.utc).isoformat(), "method": "upi", "vpa": "test@upi"})
    db.invoices.insert_one({"id": iid, "kind": "invoice", "number": f"TEST/{uuid.uuid4().hex[:6]}", "user_id": S["a1"]["id"], "session_id": sid,
                            "date": "01 Jan 2026", "seller": _seller(), "buyer": {"billing_name": "TEST_Buyer", "country": "IN", "state": "Punjab"}, "description": "TEST",
                            "treatment": "intra", "rate": 18, "taxable": 10000.0, "cgst": 900.0, "sgst": 900.0, "igst": 0, "tax": 1800.0, "total": 11800.0,
                            "status": "issued", "credited_taxable": 0.0, "credited_tax": 0.0, "credited_total": 0.0, "fy": "2025-26", "issued_at": datetime.now(timezone.utc).isoformat()})
    db.artist_wallets.update_one({"user_id": S["a1"]["id"]}, {"$set": {"purchased_credits": 60}})
    return iid


class TestRefunds:
    def test_preview_non_gateway_400(self):
        iid = _mk_invoice(gateway="stripe", payment_id=None)
        r = S["sfin"].post(f"{BASE_URL}/api/admin/finance/refunds/preview", json={"invoice_id": iid, "amount": 100})
        assert r.status_code == 400 and "not paid through the gateway" in r.json()["detail"]

    def test_preview_gateway_ok(self):
        iid = _mk_invoice()
        r = S["sfin"].post(f"{BASE_URL}/api/admin/finance/refunds/preview", json={"invoice_id": iid, "amount": 11800})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["credits"] == 100 and d["unspent"] == 60 and d["over_unspent"] is True and d["refundable_credits"] == 60 and d["payment_id"] == "pay_TEST123"
        r = S["sfin"].post(f"{BASE_URL}/api/admin/finance/refunds/preview", json={"invoice_id": iid, "amount": 99999})
        assert r.status_code == 400

    def test_preview_manager_forbidden(self):
        iid = _mk_invoice()
        assert S["smgr"].post(f"{BASE_URL}/api/admin/finance/refunds/preview", json={"invoice_id": iid, "amount": 1}).status_code == 403

    def test_refund_503(self):
        iid = _mk_invoice()
        r = S["owner"].post(f"{BASE_URL}/api/admin/finance/refunds", json={"invoice_id": iid, "amount": 100, "reason": "TEST reason"})
        assert r.status_code == 503 and r.json()["detail"] == UNAV

    def test_manual_cn_owner_only(self):
        iid = _mk_invoice(gateway="stripe", payment_id=None)
        r = S["sfin"].post(f"{BASE_URL}/api/admin/finance/credit-notes", json={"invoice_id": iid, "amount": 100, "reason": "TEST"})
        assert r.status_code == 403
        r = S["sfin"].post(f"{BASE_URL}/api/admin/finance/credit-notes/preview", json={"invoice_id": iid, "amount": 100, "reason": "TEST"})
        assert r.status_code == 200
        r = S["owner"].post(f"{BASE_URL}/api/admin/finance/credit-notes", json={"invoice_id": iid, "amount": 100, "reason": "TEST manual"})
        assert r.status_code == 200, r.text
        assert r.json()["number"].startswith("CMN/CN/")
        assert db.invoices.find_one({"id": iid})["credited_taxable"] == 100
