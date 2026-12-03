"""Iteration 3 tests: Stripe payments, Draft flow, Delivery Tracker, Homepage CMS."""
import os
import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
base_url = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
BASE_URL = base_url.rstrip("/")
API = f"{BASE_URL}/api"


def H(t): return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _login(client, email, password):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed {email}: {r.text[:200]}"
    return r.json()["access_token"], r.json()["user"]


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "info@crossmedianetworks.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def artist(client):
    return _login(client, "artist@demo.com", "Artist@123")


@pytest.fixture(scope="module")
def creator(client):
    return _login(client, "creator@demo.com", "Creator@123")


# ---------------- Stripe Payments ----------------
class TestStripePayments:
    def test_checkout_creates_session_and_txn(self, client, artist):
        tok, _ = artist
        r = client.post(f"{API}/payments/checkout",
                        json={"package_id": "launch", "origin_url": BASE_URL},
                        headers=H(tok))
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert "checkout_url" in d and d["checkout_url"].startswith("https://")
        assert "session_id" in d and len(d["session_id"]) > 5
        # Verify txn doc via status endpoint (unauthenticated)
        s = requests.get(f"{API}/payments/status/{d['session_id']}")
        assert s.status_code == 200
        sd = s.json()
        assert sd["session_id"] == d["session_id"]
        assert sd["status"] in ("initiated", "completed")
        assert sd["payment_status"] in ("pending", "paid", "unpaid", "no_payment_required")

    def test_checkout_bad_package(self, client, artist):
        tok, _ = artist
        r = client.post(f"{API}/payments/checkout",
                        json={"package_id": "nope", "origin_url": BASE_URL},
                        headers=H(tok))
        assert r.status_code == 404

    def test_checkout_requires_artist(self, client, creator):
        tok, _ = creator
        r = client.post(f"{API}/payments/checkout",
                        json={"package_id": "launch", "origin_url": BASE_URL},
                        headers=H(tok))
        assert r.status_code == 403

    def test_status_404_for_unknown(self, client):
        r = requests.get(f"{API}/payments/status/does-not-exist-session-id")
        assert r.status_code == 404

    def test_webhook_rejects_invalid_signature(self, client):
        r = requests.post(f"{API}/webhook/stripe", data=b"{}",
                          headers={"Stripe-Signature": "invalid"})
        # 400 is correct behavior when signature verification fails
        assert r.status_code == 400


# ---------------- Homepage CMS ----------------
class TestHomepageCMS:
    def test_get_public_defaults(self, client):
        r = client.get(f"{API}/homepage-content")
        assert r.status_code == 200
        d = r.json()
        for k in ("hero_badge", "hero_title_line1", "hero_title_line2", "hero_subtitle",
                  "stat_creators", "stat_pages", "stat_campaigns", "featured_work_title",
                  "cta_headline", "cta_subline", "featured_portfolio_ids"):
            assert k in d, f"missing {k}"
        assert isinstance(d["featured_portfolio_ids"], list)

    def test_admin_update_and_render(self, client, admin):
        tok, _ = admin
        payload = {
            "hero_badge": "TEST_BADGE",
            "cta_headline": "TEST_CTA_HEADLINE",
            "featured_portfolio_ids": [],
        }
        r = client.put(f"{API}/admin/homepage-content", json=payload, headers=H(tok))
        assert r.status_code == 200
        # Public GET reflects change
        pub = client.get(f"{API}/homepage-content").json()
        assert pub["hero_badge"] == "TEST_BADGE"
        assert pub["cta_headline"] == "TEST_CTA_HEADLINE"
        # Restore defaults
        client.put(f"{API}/admin/homepage-content", json={
            "hero_badge": "Music • Marketing • AI Studio",
            "cta_headline": "Turn Your Music Into a Movement.",
        }, headers=H(tok))

    def test_non_admin_cannot_put(self, client, artist):
        tok, _ = artist
        r = client.put(f"{API}/admin/homepage-content",
                       json={"hero_badge": "HACK"}, headers=H(tok))
        assert r.status_code == 403


# ---------------- Draft & Delivery flow ----------------
@pytest.fixture(scope="module")
def campaign_with_delivery(client, artist):
    tok, _ = artist
    # ensure enough purchased credits
    infl = client.get(f"{API}/influencers").json()[0]
    # top up if needed
    w = client.get(f"{API}/wallet", headers=H(tok)).json()
    if w["purchased_credits"] < infl["credit_price"]:
        client.post(f"{API}/wallet/buy", json={"package_id": "launch"}, headers=H(tok))
    brief = {"song_name": "TEST_DraftSong", "artist_instagram": "@testartist",
             "genre": "Pop", "content_requirement": "Let Influencer Decide"}
    r = client.post(f"{API}/campaigns", json={
        "influencer_ids": [infl["id"]], "page_package_ids": [],
        "brief": brief, "addons": {}}, headers=H(tok))
    assert r.status_code == 200, r.text[:300]
    cid = r.json()["campaign_id"]
    camp = client.get(f"{API}/campaigns/{cid}", headers=H(tok)).json()
    did = camp["deliveries"][0]["id"]
    return cid, did


class TestDrafts:
    def test_admin_upload_draft(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, _ = artist
        cid, did = campaign_with_delivery
        r = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                        json={"delivery_id": did, "file_url": "https://example.com/draft.mp4",
                              "note": "V1 draft"}, headers=H(adm_tok))
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["version"] == 1
        # campaign shows draft + delivery status=Draft
        camp = client.get(f"{API}/campaigns/{cid}", headers=H(art_tok)).json()
        drafts = [x for x in camp["drafts"] if x["delivery_id"] == did]
        assert len(drafts) >= 1
        d1 = [x for x in drafts if x["version"] == 1][0]
        assert d1["status"] == "pending_review"
        deliv = [x for x in camp["deliveries"] if x["id"] == did][0]
        assert deliv["status"] == "Draft"

        # Upload V2
        r2 = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                         json={"delivery_id": did, "file_url": "https://example.com/draft2.mp4"},
                         headers=H(adm_tok))
        assert r2.status_code == 200
        assert r2.json()["version"] == 2

    def test_artist_approve_draft(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, _ = artist
        cid, did = campaign_with_delivery
        # Create a fresh draft
        u = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                        json={"delivery_id": did, "file_url": "https://example.com/v.mp4"},
                        headers=H(adm_tok))
        draft_id = u.json()["draft_id"]

        r = client.post(f"{API}/campaigns/{cid}/drafts/{draft_id}/action",
                        json={"action": "approve", "note": "LGTM"}, headers=H(art_tok))
        assert r.status_code == 200
        assert r.json()["status"] == "approved"
        camp = client.get(f"{API}/campaigns/{cid}", headers=H(art_tok)).json()
        deliv = [x for x in camp["deliveries"] if x["id"] == did][0]
        assert deliv["status"] == "Scheduled"

    def test_artist_request_changes(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, _ = artist
        cid, did = campaign_with_delivery
        u = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                        json={"delivery_id": did, "file_url": "https://example.com/vv.mp4"},
                        headers=H(adm_tok))
        draft_id = u.json()["draft_id"]
        r = client.post(f"{API}/campaigns/{cid}/drafts/{draft_id}/action",
                        json={"action": "request_changes", "note": "please redo"},
                        headers=H(art_tok))
        assert r.status_code == 200
        assert r.json()["status"] == "changes_requested"

    def test_invalid_action_400(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, _ = artist
        cid, did = campaign_with_delivery
        u = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                        json={"delivery_id": did, "file_url": "https://example.com/x.mp4"},
                        headers=H(adm_tok))
        draft_id = u.json()["draft_id"]
        r = client.post(f"{API}/campaigns/{cid}/drafts/{draft_id}/action",
                        json={"action": "banana"}, headers=H(art_tok))
        assert r.status_code == 400

    def test_other_artist_404(self, client, admin, campaign_with_delivery):
        adm_tok, _ = admin
        cid, did = campaign_with_delivery
        u = client.post(f"{API}/admin/campaigns/{cid}/drafts",
                        json={"delivery_id": did, "file_url": "https://example.com/z.mp4"},
                        headers=H(adm_tok))
        draft_id = u.json()["draft_id"]
        # Register a fresh artist and use their token
        other = client.post(f"{API}/auth/register", json={
            "name": "TEST_OtherArtist", "email": "test_other_artist_iter3@example.com",
            "password": "Test@1234", "role": "artist",
            "phone": "+919000000077", "whatsapp": "+919000000077"})
        if other.status_code == 400:
            other = client.post(f"{API}/auth/login", json={
                "email": "test_other_artist_iter3@example.com", "password": "Test@1234"})
        tok = other.json()["access_token"]
        r = client.post(f"{API}/campaigns/{cid}/drafts/{draft_id}/action",
                        json={"action": "approve"}, headers=H(tok))
        assert r.status_code == 404


class TestDeliveryTracker:
    def test_admin_partial_update(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, _ = artist
        cid, did = campaign_with_delivery
        r = client.post(f"{API}/admin/campaigns/{cid}/delivery/{did}/update",
                        json={"date": "2026-02-01"}, headers=H(adm_tok))
        assert r.status_code == 200
        camp = client.get(f"{API}/campaigns/{cid}", headers=H(art_tok)).json()
        deliv = [x for x in camp["deliveries"] if x["id"] == did][0]
        assert deliv["date"] == "2026-02-01"

    def test_posted_sends_notification(self, client, admin, artist, campaign_with_delivery):
        adm_tok, _ = admin
        art_tok, user = artist
        cid, did = campaign_with_delivery
        before = client.get(f"{API}/notifications", headers=H(art_tok)).json()
        before_ids = {n["id"] for n in before}
        r = client.post(f"{API}/admin/campaigns/{cid}/delivery/{did}/update",
                        json={"status": "Posted", "live_link": "https://instagram.com/p/xxx"},
                        headers=H(adm_tok))
        assert r.status_code == 200
        after = client.get(f"{API}/notifications", headers=H(art_tok)).json()
        new = [n for n in after if n["id"] not in before_ids]
        assert any(n.get("title") == "New Campaign Update" for n in new), \
            f"No 'New Campaign Update' notification found. new={new[:3]}"

    def test_no_fields_400(self, client, admin, campaign_with_delivery):
        adm_tok, _ = admin
        cid, did = campaign_with_delivery
        r = client.post(f"{API}/admin/campaigns/{cid}/delivery/{did}/update",
                        json={}, headers=H(adm_tok))
        assert r.status_code == 400

    def test_bad_delivery_404(self, client, admin, campaign_with_delivery):
        adm_tok, _ = admin
        cid, _ = campaign_with_delivery
        r = client.post(f"{API}/admin/campaigns/{cid}/delivery/nope/update",
                        json={"status": "Live"}, headers=H(adm_tok))
        assert r.status_code == 404
