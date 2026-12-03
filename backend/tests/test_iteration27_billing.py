"""
Iteration 27 — Admin team invite + GST invoicing + credit notes.
Covers: billing addresses validation, quote, checkout gating, admin team (owner-only),
invoice issuance (via in-process billing_core/billing_routes), credit note preview + create,
PDF + ZIP downloads, FY filter, and cleanup of all TEST-prefixed artefacts.
"""
import asyncio
import os
import random
import string
import sys
from pathlib import Path

import httpx
import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE}/api"

ARTIST_EMAIL = "artist@demo.com"
ARTIST_PASS = "Artist@123"
OWNER_EMAIL = os.environ.get("ADMIN_EMAIL", "")
OWNER_PASS = "CrossMedia@2020"
ORIGIN = BASE  # https


def _rand(n=6):
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


# ---------------- Fixtures ----------------
@pytest.fixture(scope="session")
def artist():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": ARTIST_EMAIL, "password": ARTIST_PASS})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    s.user = r.json()["user"]
    return s


@pytest.fixture(scope="session")
def owner():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": OWNER_EMAIL, "password": OWNER_PASS})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    s.user = r.json()["user"]
    return s


# -------- 1. Admin team: list/invite/token --------
class TestAdminTeam:
    def test_owner_can_list_team(self, owner):
        r = owner.get(f"{API}/admin/team")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "admins" in data and "invites" in data
        # real invite for info@crossmedianetworks.com must NOT be touched
        real = [i for i in data["invites"] if i.get("email") == "info@crossmedianetworks.com"]
        print(f"Found {len(real)} real invite(s) for info@crossmedianetworks.com — preserved.")

    def test_artist_cannot_access_team(self, artist):
        r = artist.get(f"{API}/admin/team")
        assert r.status_code in (401, 403), r.text

    def test_bad_token_rejected(self):
        r = requests.get(f"{API}/team-invite/badtoken_xxx")
        assert r.status_code == 400, r.text

    def test_invite_creates_pending(self, owner):
        email = f"test_invite_{_rand()}@example.com"
        r = owner.post(f"{API}/admin/team/invite",
                       json={"email": email, "name": "TEST invite",
                             "admin_role": "finance", "origin_url": ORIGIN})
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True
        # confirm visible in listing
        r2 = owner.get(f"{API}/admin/team")
        emails = [i["email"] for i in r2.json()["invites"]]
        assert email in emails
        # cleanup via direct DB — use another test later; stash email
        pytest.TEST_INVITE_EMAIL = email

    def test_invite_bad_origin(self, owner):
        r = owner.post(f"{API}/admin/team/invite",
                       json={"email": f"test_bo_{_rand()}@example.com",
                             "admin_role": "finance", "origin_url": "http://insecure.local"})
        assert r.status_code == 400


# -------- 2. Billing addresses --------
class TestBillingAddresses:
    def test_india_pin_must_be_6(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_bad_pin", "line1": "A", "city": "Mohali",
            "state": "Punjab", "pin": "12345", "country": "IN"})
        assert r.status_code == 400
        assert "6 digits" in r.text

    def test_india_state_required(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_no_state", "line1": "A", "city": "Mohali",
            "state": "", "pin": "160062", "country": "IN"})
        assert r.status_code == 400
        assert "state" in r.text.lower()

    def test_foreign_accepts_non6_pin(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_UK", "line1": "10 Downing", "city": "London",
            "state": "", "pin": "SW1A2AA", "country": "GB"})
        assert r.status_code == 200, r.text
        pytest.GB_ADDR_ID = r.json()["id"]

    def test_gstin_ignored_for_non_business(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_Punjab", "line1": "Phase 8", "city": "Mohali",
            "state": "Punjab", "pin": "160062", "country": "IN",
            "gstin": "03ABCDE1234F1Z5"})
        assert r.status_code == 200
        assert r.json().get("gstin", "") == ""  # ignored for non-business
        pytest.PB_ADDR_ID = r.json()["id"]

    def test_delhi_address(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_Delhi", "line1": "Connaught Pl", "city": "Delhi",
            "state": "Delhi", "pin": "110001", "country": "IN"})
        assert r.status_code == 200
        pytest.DL_ADDR_ID = r.json()["id"]

    def test_edit_and_soft_delete(self, artist):
        r = artist.post(f"{API}/billing/addresses", json={
            "billing_name": "TEST_toedit", "line1": "A", "city": "Mohali",
            "state": "Punjab", "pin": "160062", "country": "IN"})
        aid = r.json()["id"]
        r2 = artist.put(f"{API}/billing/addresses/{aid}", json={
            "billing_name": "TEST_edited", "line1": "B", "city": "Mohali",
            "state": "Punjab", "pin": "160062", "country": "IN"})
        assert r2.status_code == 200 and r2.json()["billing_name"] == "TEST_edited"
        r3 = artist.delete(f"{API}/billing/addresses/{aid}")
        assert r3.status_code == 200
        # verify no longer in listing
        r4 = artist.get(f"{API}/billing/addresses")
        assert aid not in [a["id"] for a in r4.json()]


# -------- 3. Quote --------
class TestQuote:
    def test_punjab_intra(self, artist):
        r = artist.post(f"{API}/billing/quote",
                        json={"package_id": "launch", "address_id": pytest.PB_ADDR_ID})
        assert r.status_code == 200, r.text
        q = r.json()["quote"]
        assert q["treatment"] == "intra"
        assert q["cgst"] == 900 and q["sgst"] == 900 and q["igst"] == 0
        assert q["total"] == 11800

    def test_delhi_inter(self, artist):
        r = artist.post(f"{API}/billing/quote",
                        json={"package_id": "launch", "address_id": pytest.DL_ADDR_ID})
        q = r.json()["quote"]
        assert q["treatment"] == "inter" and q["igst"] == 1800 and q["total"] == 11800

    def test_gb_export(self, artist):
        r = artist.post(f"{API}/billing/quote",
                        json={"package_id": "launch", "address_id": pytest.GB_ADDR_ID})
        q = r.json()["quote"]
        assert q["treatment"] == "export_pending"
        assert q["tax"] == 0 and q["total"] == 10000


# -------- 4. Checkout gating --------
class TestCheckout:
    def test_checkout_requires_address(self, artist):
        r = artist.post(f"{API}/payments/checkout",
                        json={"package_id": "launch", "accept_terms": True,
                              "address_id": "", "origin_url": ORIGIN})
        assert r.status_code == 400
        assert "billing details" in r.text.lower()

    def test_checkout_requires_terms(self, artist):
        r = artist.post(f"{API}/payments/checkout",
                        json={"package_id": "launch", "accept_terms": False,
                              "address_id": pytest.PB_ADDR_ID, "origin_url": ORIGIN})
        assert r.status_code == 400
        assert "terms" in r.text.lower()


# -------- 5. In-process invoice issuance + credit notes --------
# Uses billing_core/billing_routes directly via motor so we never actually hit Stripe.
class TestInvoiceAndCN:
    @pytest.fixture(scope="class")
    def ctx(self, owner, artist):
        """Run async setup to issue 3 TEST invoices."""
        import importlib
        from motor.motor_asyncio import AsyncIOMotorClient
        mongo = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
        dbname = os.environ.get("DB_NAME", "crossmedia_db")
        bc = importlib.import_module("billing_core")
        br = importlib.import_module("billing_routes")

        async def _run():
            client = AsyncIOMotorClient(mongo)
            db = client[dbname]
            import uuid
            uid_fn = lambda: str(uuid.uuid4())
            now_iso = lambda: bc.ist_now().isoformat()
            billing = br.Billing(db, uid_fn, now_iso)
            # Fetch addresses + user info
            user = await db.users.find_one({"email": ARTIST_EMAIL}, {"_id": 0})
            pb = await db.billing_addresses.find_one({"id": pytest.PB_ADDR_ID}, {"_id": 0})
            dl = await db.billing_addresses.find_one({"id": pytest.DL_ADDR_ID}, {"_id": 0})
            gb = await db.billing_addresses.find_one({"id": pytest.GB_ADDR_ID}, {"_id": 0})
            pkg = await db.credit_packages.find_one({"id": "launch"}, {"_id": 0})
            seller = (await db.settings.find_one({"id": "legal"}, {"_id": 0})) or {}
            s = await billing.settings()
            created = {}
            for key, addr in [("pb", pb), ("dl", dl), ("gb", gb)]:
                q = bc.compute_tax(pkg["price_inr"], s["gst_rate"], addr, "Punjab")
                sid = f"TEST_sess_{_rand(10)}"
                txn = {"id": uid_fn(), "session_id": sid, "user_id": user["id"],
                       "package_id": pkg["id"], "amount_inr": pkg["price_inr"],
                       "payment_status": "paid", "billing": addr, "quote": q,
                       "TEST": True, "created_at": now_iso()}
                await db.payment_transactions.insert_one(dict(txn))
                inv1 = await billing.issue_invoice(txn, pkg)
                # idempotency check: second call returns same doc
                inv2 = await billing.issue_invoice(txn, pkg)
                assert inv1 and inv2 and inv1["id"] == inv2["id"]
                created[key] = inv1
            client.close()
            return created

        return asyncio.get_event_loop().run_until_complete(_run())

    def test_invoice_numbers_formatted(self, ctx):
        pb = ctx["pb"]
        dl = ctx["dl"]
        gb = ctx["gb"]
        assert pb["number"] is not None and pb["number"].startswith("CMN/")
        assert "/" in pb["number"] and pb["number"].count("/") == 2
        # format CMN/<FY>/NNNN
        parts = pb["number"].split("/")
        assert parts[0] == "CMN" and len(parts[2]) == 4 and parts[2].isdigit()
        # dl should be sequential after pb
        assert int(dl["number"].split("/")[-1]) == int(pb["number"].split("/")[-1]) + 1
        # export invoice gets number None + status export_pending
        assert gb["number"] is None
        assert gb["status"] == "export_pending"
        # stash for CN tests
        pytest.INV_PB = pb["id"]
        pytest.INV_GB = gb["id"]
        pytest.INV_PB_NUMBER = pb["number"]

    def test_cn_preview_and_partial(self, owner, ctx):
        # preview
        r = owner.post(f"{API}/admin/finance/credit-notes/preview",
                       json={"invoice_id": pytest.INV_PB, "amount": 5000, "reason": "TEST partial"})
        assert r.status_code == 200, r.text
        pv = r.json()
        assert pv["taxable"] == 5000 and pv["tax"] == 900 and pv["total"] == 5900
        # partial create
        r2 = owner.post(f"{API}/admin/finance/credit-notes",
                        json={"invoice_id": pytest.INV_PB, "amount": 5000,
                              "reason": "TEST partial refund"})
        assert r2.status_code == 200, r2.text
        cn = r2.json()
        assert cn["number"].startswith("CMN/CN/")
        pytest.CN_ID = cn["id"]

    def test_cn_reason_required(self, owner):
        r = owner.post(f"{API}/admin/finance/credit-notes",
                       json={"invoice_id": pytest.INV_PB, "amount": 100, "reason": "  "})
        assert r.status_code == 400

    def test_cn_exceeding_rejected(self, owner):
        r = owner.post(f"{API}/admin/finance/credit-notes",
                       json={"invoice_id": pytest.INV_PB, "amount": 999999,
                             "reason": "TEST over"})
        assert r.status_code in (400, 409)

    def test_cn_export_blocked(self, owner):
        r = owner.post(f"{API}/admin/finance/credit-notes",
                       json={"invoice_id": pytest.INV_GB, "amount": 100,
                             "reason": "TEST export"})
        assert r.status_code == 400
        assert "export" in r.text.lower() or "pending" in r.text.lower()

    def test_cn_full_marks_refunded(self, owner):
        # remaining 5000 → full refund
        r = owner.post(f"{API}/admin/finance/credit-notes",
                       json={"invoice_id": pytest.INV_PB, "amount": 5000,
                             "reason": "TEST final"})
        assert r.status_code == 200, r.text
        # verify invoice status
        r2 = owner.get(f"{API}/admin/finance/invoices")
        inv = next(i for i in r2.json()["invoices"] if i["id"] == pytest.INV_PB)
        assert inv["status"] == "refunded"

    def test_artist_sees_nested_cn_and_fy(self, artist):
        r = artist.get(f"{API}/billing/invoices")
        assert r.status_code == 200
        data = r.json()
        assert "years" in data and len(data["years"]) >= 1
        matching = [i for i in data["invoices"] if i["id"] == pytest.INV_PB]
        assert matching and len(matching[0]["credit_notes"]) == 2

    def test_pdf_download(self, artist):
        r = artist.get(f"{API}/billing/invoices/{pytest.INV_PB}/pdf")
        assert r.status_code == 200
        assert r.content[:4] == b"%PDF"
        r2 = artist.get(f"{API}/billing/credit-notes/{pytest.CN_ID}/pdf")
        assert r2.status_code == 200
        assert r2.content[:4] == b"%PDF"

    def test_zip_download(self, artist):
        # determine FY from PB number
        fy = pytest.INV_PB_NUMBER.split("/")[1]
        r = artist.get(f"{API}/billing/invoices-zip", params={"fy": fy})
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("application/zip")

    def test_finance_role_gating(self, artist):
        r = artist.get(f"{API}/admin/finance/invoices")
        assert r.status_code in (401, 403)


# -------- 6. Cleanup --------
class TestZCleanup:
    def test_cleanup(self, owner):
        """CRITICAL — delete all TEST artefacts and reset counters only if safe."""
        import importlib
        from motor.motor_asyncio import AsyncIOMotorClient
        mongo = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
        dbname = os.environ.get("DB_NAME", "crossmedia_db")
        bc = importlib.import_module("billing_core")

        async def _run():
            client = AsyncIOMotorClient(mongo)
            db = client[dbname]
            # Delete TEST payment_transactions / invoices / credit_notes by session_id prefix
            txns = await db.payment_transactions.find({"session_id": {"$regex": "^TEST_sess_"}}, {"_id": 0, "session_id": 1}).to_list(1000)
            sids = [t["session_id"] for t in txns]
            r1 = await db.invoices.delete_many({"session_id": {"$in": sids}})
            inv_ids = []  # already deleted; but need CN too
            cn_del = await db.credit_notes.delete_many({"payment_ref": {"$in": sids}})
            tx_del = await db.payment_transactions.delete_many({"session_id": {"$in": sids}})
            # TEST billing addresses
            addr_del = await db.billing_addresses.delete_many({"billing_name": {"$regex": "^TEST_"}})
            # TEST invite(s) — but NEVER delete info@crossmedianetworks.com
            inv_del = await db.admin_invites.delete_many(
                {"email": {"$regex": "^test_invite_", "$ne": "info@crossmedianetworks.com"}})
            # Restore billing settings
            await db.settings.update_one({"id": "billing_settings"},
                                         {"$set": {"invoice_prefix": "CMN", "gst_rate": 18.0}}, upsert=True)
            # Reset counters only if no invoices/CNs remain
            inv_count = await db.invoices.count_documents({})
            cn_count = await db.credit_notes.count_documents({})
            now = bc.ist_now()
            fy = bc.fy_of(now)
            if inv_count == 0 and cn_count == 0:
                await db.counters.delete_many({"_id": {"$in": [f"inv:{fy}", f"cn:{fy}"]}})
                reset = True
            else:
                reset = False
            client.close()
            return {"inv": r1.deleted_count, "cn": cn_del.deleted_count,
                    "tx": tx_del.deleted_count, "addr": addr_del.deleted_count,
                    "invites": inv_del.deleted_count, "counters_reset": reset,
                    "remaining_inv": inv_count, "remaining_cn": cn_count}

        res = asyncio.get_event_loop().run_until_complete(_run())
        print(f"CLEANUP: {res}")
        # explicitly ensure real invite remains
        import requests
        s = requests.Session()
        s.headers.update(dict(owner.headers))
        r = s.get(f"{API}/admin/team")
        real = [i for i in r.json()["invites"] if i.get("email") == "info@crossmedianetworks.com"]
        assert len(real) >= 1, "Real invite for info@crossmedianetworks.com was lost!"
