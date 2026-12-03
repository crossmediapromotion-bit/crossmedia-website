"""Iteration 4 tests: Live Feed, Invoicing, Auto-Invoice grant path (mocked stripe)."""
import os
import sys
import base64
import asyncio
import pytest
import requests
from types import SimpleNamespace
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
base_url = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
BASE_URL = base_url.rstrip("/")
API = f"{BASE_URL}/api"

sys.path.insert(0, "/app/backend")


def H(t): return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def client():
    s = requests.Session(); s.headers.update({"Content-Type": "application/json"}); return s


def _login(client, email, password):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text[:200]
    return r.json()["access_token"], r.json()["user"]


@pytest.fixture(scope="module")
def admin(client): return _login(client, "info@crossmedianetworks.com", "CrossMedia@2020")
@pytest.fixture(scope="module")
def artist(client): return _login(client, "artist@demo.com", "Artist@123")
@pytest.fixture(scope="module")
def creator(client): return _login(client, "creator@demo.com", "Creator@123")


# ---------------- Live Feed ----------------
class TestLiveFeed:
    def test_requires_auth(self, client):
        r = client.get(f"{API}/activity/live-feed")
        assert r.status_code in (401, 403)

    def test_creator_forbidden(self, client, creator):
        tok, _ = creator
        r = client.get(f"{API}/activity/live-feed", headers=H(tok))
        assert r.status_code == 403

    def test_artist_ok_returns_list(self, client, artist):
        tok, _ = artist
        r = client.get(f"{API}/activity/live-feed", headers=H(tok))
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) <= 30
        for e in data:
            for k in ("campaign_id", "song_name", "delivery_id", "creator_handle",
                      "delivery_type", "status", "live_link", "date"):
                assert k in e, f"missing key {k}"
            assert e["status"] in ("Posted", "Verified", "Completed")
            assert e["live_link"] is not None

    def test_only_posted_verified_completed_with_link(self, client, artist, admin):
        """After marking a delivery Posted with live_link, it should appear in feed."""
        art_tok, _ = artist
        adm_tok, _ = admin
        # Pick artist's most recent campaign
        camps = client.get(f"{API}/campaigns", headers=H(art_tok)).json()
        assert camps, "artist has no campaigns"
        cid = camps[0]["id"]
        camp = client.get(f"{API}/campaigns/{cid}", headers=H(art_tok)).json()
        did = camp["deliveries"][0]["id"]
        # Ensure Posted state
        upd = client.post(f"{API}/admin/campaigns/{cid}/delivery/{did}/update",
                          json={"status": "Posted", "live_link": "https://instagram.com/p/iter4"},
                          headers=H(adm_tok))
        assert upd.status_code == 200
        feed = client.get(f"{API}/activity/live-feed", headers=H(art_tok)).json()
        # This posted delivery should be present
        hits = [e for e in feed if e["delivery_id"] == did]
        assert hits, f"Posted delivery not in feed. Feed size={len(feed)}"
        assert hits[0]["live_link"] == "https://instagram.com/p/iter4"


# ---------------- Invoicing unit ----------------
class TestInvoicingModule:
    def test_build_invoice_pdf_returns_bytes(self):
        from invoicing import build_invoice_pdf
        pdf = build_invoice_pdf(
            invoice_number="CM-202601-TEST01", artist_name="TEST_Artist",
            artist_email="test@example.com", package_name="Launch",
            purchased_credits=1000, bonus_credits=200,
            amount_inr=4999, paid_at="15 Jan 2026",
        )
        assert isinstance(pdf, (bytes, bytearray))
        assert pdf.startswith(b"%PDF"), "not a valid PDF"
        assert len(pdf) > 1000

    def test_build_invoice_html_has_fields(self):
        from invoicing import build_invoice_html
        html = build_invoice_html(
            artist_name="TEST_Artist", package_name="Launch",
            invoice_number="CM-202601-ABC123", amount_inr=4999,
            purchased_credits=1000, bonus_credits=200,
            dashboard_url="https://create-promote-grow.preview.emergentagent.com/artist/wallet",
        )
        assert "TEST_Artist" in html
        assert "CM-202601-ABC123" in html
        assert "4,999" in html
        assert "https://" in html

    def test_safe_email_gate_ok(self):
        from invoicing import _assert_safe_email, build_invoice_html
        html = build_invoice_html(
            artist_name="A", package_name="Launch", invoice_number="CM-202601-XYZ",
            amount_inr=4999, purchased_credits=1000, bonus_credits=200,
            dashboard_url="https://create-promote-grow.preview.emergentagent.com/artist/wallet",
        )
        # Should not raise
        _assert_safe_email("Your Cross Media invoice", html)

    def test_safe_email_rejects_form(self):
        from invoicing import _assert_safe_email
        with pytest.raises(ValueError):
            _assert_safe_email("hi", '<form action="https://x.com"><input /></form>')

    def test_safe_email_rejects_password_ask(self):
        from invoicing import _assert_safe_email
        with pytest.raises(ValueError):
            _assert_safe_email("verify", "<p>Please reply with your password now.</p>")

    def test_safe_email_rejects_shortener(self):
        from invoicing import _assert_safe_email
        with pytest.raises(ValueError):
            _assert_safe_email("hi", '<a href="https://bit.ly/xyz">click</a>')


# ---------------- Auto-Invoice grant path (mocked) ----------------
class TestAutoInvoiceGrantPath:
    """Mock the paid state by monkey-patching _stripe_checkout and calling
    _grant_credits_if_paid in-process against the real (local) MongoDB.
    Verifies: credits granted exactly once + invoice_number set on txn."""

    def test_grant_and_invoice(self, monkeypatch):
        asyncio.run(self._grant_and_invoice(monkeypatch))

    async def _grant_and_invoice(self, monkeypatch):
        # Import server & motor client (uses same MONGO_URL)
        import server  # noqa
        from server import db, uid, now_iso, _grant_credits_if_paid

        # Ensure the launch package exists (seed does this)
        pkg = await db.credit_packages.find_one({"id": "launch"}, {"_id": 0})
        assert pkg, "launch package missing from seed"

        # Find artist user
        artist_user = await db.users.find_one({"email": "artist@demo.com"}, {"_id": 0})
        assert artist_user, "artist user missing"

        # Wallet before
        w0 = await db.artist_wallets.find_one({"user_id": artist_user["id"]}, {"_id": 0}) or {}
        pc_before = int(w0.get("purchased_credits", 0))
        bc_before = int(w0.get("bonus_credits", 0))

        # Insert a fake pending txn
        session_id = f"cs_test_MOCK_{uid()}"
        await db.payment_transactions.insert_one({
            "id": uid(), "session_id": session_id,
            "user_id": artist_user["id"], "package_id": pkg["id"],
            "amount_inr": pkg["price_inr"], "amount_usd": pkg["price_inr"] / 83,
            "status": "initiated", "payment_status": "pending",
            "credits_granted": False, "created_at": now_iso(), "updated_at": now_iso(),
        })

        # Mock stripe returning paid
        class _FakeStripe:
            async def get_checkout_status(self, sid):
                return SimpleNamespace(payment_status="paid", status="complete", session_id=sid)

        monkeypatch.setattr(server, "_stripe_checkout", lambda request: _FakeStripe())

        # Fake request (only used to get base_url for stripe; not used with fake)
        class _R: pass

        result = await _grant_credits_if_paid(session_id, _R())
        assert result.get("granted") is True, result

        # Verify wallet was credited exactly once
        w1 = await db.artist_wallets.find_one({"user_id": artist_user["id"]}, {"_id": 0}) or {}
        assert int(w1.get("purchased_credits", 0)) == pc_before + pkg["purchased_credits"]
        assert int(w1.get("bonus_credits", 0)) == bc_before + pkg["bonus_credits"]

        # Verify txn now has invoice_number
        txn = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
        assert txn["credits_granted"] is True
        assert txn["payment_status"] == "paid"
        assert "invoice_number" in txn and txn["invoice_number"].startswith("CM-")
        # email_id may be None in sandbox (email proxy might fail); code should not crash
        assert "email_id" in txn

        # Idempotent: second call should NOT credit again
        result2 = await _grant_credits_if_paid(session_id, _R())
        assert result2.get("already_granted") is True
        w2 = await db.artist_wallets.find_one({"user_id": artist_user["id"]}, {"_id": 0}) or {}
        assert int(w2.get("purchased_credits", 0)) == int(w1.get("purchased_credits", 0))

        # Cleanup
        await db.payment_transactions.delete_one({"session_id": session_id})
        await db.credit_transactions.delete_many({"session_id": session_id})
