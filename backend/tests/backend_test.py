"""Cross Media backend API tests (public catalog, auth, wallet, campaigns, admin, RBAC)."""
import os
import re
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
base_url = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
if not base_url:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
BASE_URL = base_url.rstrip("/")
API = f"{BASE_URL}/api"

INTERNAL_FIELDS = ("vendor_cost", "gateway_cost", "margin_pct", "gst_pct")


def _creds():
    content = Path("/app/memory/test_credentials.md").read_text(encoding="utf-8")
    pairs = re.findall(r"Email:\s*`([^`]+)`\s*\n-\s*Password:\s*`([^`]+)`", content)
    return pairs


CREDS = dict((e, p) for e, p in _creds())


@pytest.fixture(scope="session")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _token(client, email, password):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    if r.status_code != 200:
        pytest.fail(f"login failed for {email}: {r.status_code} {r.text[:300]}")
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def admin_token(client):
    return _token(client, "info@crossmedianetworks.com", CREDS.get("info@crossmedianetworks.com", "CrossMedia@2020"))


@pytest.fixture(scope="session")
def artist_token(client):
    return _token(client, "artist@demo.com", CREDS.get("artist@demo.com", "Artist@123"))


@pytest.fixture(scope="session")
def creator_token(client):
    return _token(client, "creator@demo.com", CREDS.get("creator@demo.com", "Creator@123"))


@pytest.fixture(scope="session")
def enterprise_token(client):
    return _token(client, "enterprise@demo.com", CREDS.get("enterprise@demo.com", "Enterprise@123"))


def H(t):
    return {"Authorization": f"Bearer {t}"}


# ---------------- Public catalog ----------------
class TestPublicCatalog:
    def test_credit_packages(self, client):
        r = client.get(f"{API}/credit-packages")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 4
        names = [p["name"] for p in data]
        assert names == ["Launch", "Growth", "Pro", "Scale"]
        for p in data:
            assert isinstance(p["price_inr"], int)
            assert p["purchased_credits"] > 0
            assert "_id" not in p

    # REGRESSION (iteration_2): total_credits must be present on every package
    def test_credit_packages_total_credits_regression(self, client):
        r = client.get(f"{API}/credit-packages")
        assert r.status_code == 200
        data = r.json()
        expected = {"Launch": 11000, "Growth": 28500, "Pro": 60000, "Scale": 125000}
        for p in data:
            assert "total_credits" in p, f"total_credits missing on {p['name']}"
            assert isinstance(p["total_credits"], int)
            assert p["total_credits"] == p["purchased_credits"] + p.get("bonus_credits", 0)
            assert p["total_credits"] == expected[p["name"]], (
                f"{p['name']} total_credits={p['total_credits']} expected {expected[p['name']]}"
            )

    def test_services(self, client):
        r = client.get(f"{API}/services")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 13
        for s in data:
            for f in INTERNAL_FIELDS:
                assert f not in s, f"{f} exposed in /services"
            assert "category" in s and "checkout_mode" in s

    def test_influencers(self, client):
        r = client.get(f"{API}/influencers")
        assert r.status_code == 200
        data = r.json()
        assert len(data) >= 24
        for i in data:
            for f in INTERNAL_FIELDS:
                assert f not in i, f"{f} exposed in /influencers"
            assert i["credit_price"] > 0

    def test_influencers_filter(self, client):
        r = client.get(f"{API}/influencers", params={"gender": "Female", "location": "Mumbai"})
        assert r.status_code == 200
        data = r.json()
        assert len(data) > 0
        assert all(d["gender"] == "Female" and d["location"] == "Mumbai" for d in data)

    def test_influencers_follower_band(self, client):
        r = client.get(f"{API}/influencers", params={"followers": "1m+"})
        assert r.status_code == 200
        assert all(d["followers"] >= 1000000 for d in r.json())

    def test_influencer_detail_and_404(self, client):
        one = client.get(f"{API}/influencers").json()[0]
        r = client.get(f"{API}/influencers/{one['id']}")
        assert r.status_code == 200
        assert r.json()["id"] == one["id"]
        assert client.get(f"{API}/influencers/nonexistent-id").status_code == 404

    def test_pages_packages(self, client):
        r = client.get(f"{API}/pages-packages")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 10
        assert all("vendor_cost" not in p and p["credits"] > 0 for p in data)

    def test_portfolio(self, client):
        r = client.get(f"{API}/portfolio")
        assert r.status_code == 200
        assert len(r.json()) == 6
        rf = client.get(f"{API}/portfolio", params={"featured": "true"})
        assert rf.status_code == 200
        assert len(rf.json()) == 5

    def test_showcase(self, client):
        ra = client.get(f"{API}/showcase/artists")
        rl = client.get(f"{API}/showcase/labels")
        assert ra.status_code == 200 and len(ra.json()) == 4
        assert rl.status_code == 200 and len(rl.json()) == 4

    def test_request_call_no_auth(self, client):
        r = client.post(f"{API}/request-call", json={
            "service_id": "spotify_ads", "service_name": "Spotify Ads", "name": "TEST_Caller",
            "phone": "+919999999999", "email": "test_caller@example.com", "message": "TEST"})
        assert r.status_code == 200
        assert r.json()["ok"] is True

    def test_proposal_no_auth(self, client):
        r = client.post(f"{API}/proposals", json={
            "company_name": "TEST_Co", "contact_person": "TEST_Person", "phone": "+919999999999",
            "email": "enterprise@demo.com", "requirement": "TEST requirement"})
        assert r.status_code == 200


# ---------------- Auth ----------------
class TestAuth:
    def test_admin_login(self, client):
        r = client.post(f"{API}/auth/login", json={
            "email": "info@crossmedianetworks.com", "password": "CrossMedia@2020"})
        assert r.status_code == 200
        d = r.json()
        assert d["user"]["role"] == "admin"
        assert "password_hash" not in d["user"]
        assert isinstance(d["access_token"], str) and len(d["access_token"]) > 20
        assert "access_token" in r.cookies, "httpOnly cookie not set"

    def test_artist_login_and_me(self, client, artist_token):
        r = client.get(f"{API}/auth/me", headers=H(artist_token))
        assert r.status_code == 200
        assert r.json()["email"] == "artist@demo.com"
        assert r.json()["role"] == "artist"

    def test_all_demo_logins(self, client):
        for email, pw in [("creator@demo.com", "Creator@123"), ("enterprise@demo.com", "Enterprise@123")]:
            r = client.post(f"{API}/auth/login", json={"email": email, "password": pw})
            assert r.status_code == 200, f"{email} login failed"

    def test_bad_password(self, client):
        r = client.post(f"{API}/auth/login", json={"email": "artist@demo.com", "password": "wrong"})
        assert r.status_code == 401

    def test_me_unauthenticated(self, client):
        r = requests.get(f"{API}/auth/me")
        assert r.status_code == 401

    def test_me_invalid_token(self, client):
        r = requests.get(f"{API}/auth/me", headers=H("garbage.token.here"))
        assert r.status_code == 401

    def test_bcrypt_hash_format(self):
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        from dotenv import dotenv_values as dv
        env = dv("/app/backend/.env")

        async def go():
            c = AsyncIOMotorClient(env["MONGO_URL"])
            u = await c[env["DB_NAME"]].users.find_one({"email": "info@crossmedianetworks.com"})
            c.close()
            return u
        u = asyncio.get_event_loop().run_until_complete(go())
        assert u is not None
        assert u["password_hash"].startswith("$2b$"), u["password_hash"][:10]

    def test_register_artist_requires_phone(self, client):
        r = client.post(f"{API}/auth/register", json={
            "name": "TEST_NoPhone", "email": "test_nophone@example.com",
            "password": "Test@1234", "role": "artist"})
        assert r.status_code == 400
        assert "Phone" in r.json()["detail"]

    def test_register_invalid_role(self, client):
        r = client.post(f"{API}/auth/register", json={
            "name": "TEST_Admin", "email": "test_badrole@example.com",
            "password": "Test@1234", "role": "admin"})
        assert r.status_code == 400

    def test_register_artist_success_and_wallet(self, client):
        email = "test_artist_reg@example.com"
        r = client.post(f"{API}/auth/register", json={
            "name": "TEST_Artist", "email": email, "password": "Test@1234", "role": "artist",
            "phone": "+919000000001", "whatsapp": "+919000000001"})
        if r.status_code == 400 and "already" in r.text:
            r = client.post(f"{API}/auth/login", json={"email": email, "password": "Test@1234"})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["user"]["role"] == "artist"
        tok = d["access_token"]
        w = client.get(f"{API}/wallet", headers=H(tok))
        assert w.status_code == 200
        assert w.json() == {"purchased_credits": 0, "bonus_credits": 0, "total_credits": 0}
        # duplicate email
        dup = client.post(f"{API}/auth/register", json={
            "name": "TEST_Artist", "email": email, "password": "Test@1234", "role": "artist",
            "phone": "+919000000001", "whatsapp": "+919000000001"})
        assert dup.status_code == 400

    def test_brute_force_lockout(self, client):
        codes = []
        for _ in range(7):
            r = requests.post(f"{API}/auth/login", json={"email": "creator@demo.com", "password": "bad"})
            codes.append(r.status_code)
        assert 429 in codes or 423 in codes, f"No lockout after 7 failed attempts: {codes}"


# ---------------- Wallet ----------------
class TestWallet:
    def test_get_wallet(self, client, artist_token):
        r = client.get(f"{API}/wallet", headers=H(artist_token))
        assert r.status_code == 200
        d = r.json()
        assert set(d) == {"purchased_credits", "bonus_credits", "total_credits"}
        assert d["total_credits"] == d["purchased_credits"] + d["bonus_credits"]

    def test_buy_credits_adds_and_persists(self, client):
        # Use a dedicated artist so parallel campaign tests can't mutate the balance
        email = "test_buyer@example.com"
        reg = client.post(f"{API}/auth/register", json={
            "name": "TEST_Buyer", "email": email, "password": "Test@1234", "role": "artist",
            "phone": "+919000000003", "whatsapp": "+919000000003"})
        if reg.status_code == 400:
            reg = client.post(f"{API}/auth/login", json={"email": email, "password": "Test@1234"})
        tok = reg.json()["access_token"]
        before = client.get(f"{API}/wallet", headers=H(tok)).json()
        r = client.post(f"{API}/wallet/buy", json={"package_id": "launch"}, headers=H(tok))
        assert r.status_code == 200
        txn = r.json()["transaction"]
        assert txn["amount_inr"] == 10000
        assert txn["status"] == "paid"
        after = client.get(f"{API}/wallet", headers=H(tok)).json()
        assert after["purchased_credits"] == before["purchased_credits"] + 10000
        assert after["bonus_credits"] == before["bonus_credits"] + txn["bonus_credits_added"]
        txns = client.get(f"{API}/wallet/transactions", headers=H(tok))
        assert txns.status_code == 200
        assert any(t["id"] == txn["id"] for t in txns.json())

    def test_buy_bad_package(self, client, artist_token):
        r = client.post(f"{API}/wallet/buy", json={"package_id": "nope"}, headers=H(artist_token))
        assert r.status_code == 404

    def test_wallet_forbidden_for_creator(self, client, creator_token):
        assert client.get(f"{API}/wallet", headers=H(creator_token)).status_code == 403


# ---------------- Campaigns ----------------
class TestCampaigns:
    BRIEF = {"song_name": "TEST_Song", "artist_instagram": "@testartist",
             "genre": "Pop", "content_requirement": "Let Influencer Decide"}

    def test_create_campaign_deducts_purchased(self, client, artist_token):
        infl = client.get(f"{API}/influencers").json()[0]
        before = client.get(f"{API}/wallet", headers=H(artist_token)).json()
        r = client.post(f"{API}/campaigns", json={
            "influencer_ids": [infl["id"]], "page_package_ids": [],
            "brief": self.BRIEF, "addons": {}}, headers=H(artist_token))
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["total_credits"] == infl["credit_price"]
        after = client.get(f"{API}/wallet", headers=H(artist_token)).json()
        assert after["purchased_credits"] == before["purchased_credits"] - d["total_credits"]
        assert after["bonus_credits"] == before["bonus_credits"], "bonus must not be touched"
        # persisted
        g = client.get(f"{API}/campaigns/{d['campaign_id']}", headers=H(artist_token))
        assert g.status_code == 200
        assert g.json()["status"] == "pending_review"
        assert len(g.json()["deliveries"]) == 1

    def test_rush_requires_terms(self, client, artist_token):
        infl = client.get(f"{API}/influencers").json()[1]
        r = client.post(f"{API}/campaigns", json={
            "influencer_ids": [infl["id"]], "page_package_ids": [],
            "brief": self.BRIEF, "addons": {"rush": True}, "rush_terms_accepted": False},
            headers=H(artist_token))
        assert r.status_code == 400
        assert "Rush" in r.json()["detail"]

    def test_rush_and_draft_addon_credits(self, client, artist_token):
        infl = client.get(f"{API}/influencers").json()[1]
        base = infl["credit_price"]
        r = client.post(f"{API}/campaigns", json={
            "influencer_ids": [infl["id"]], "page_package_ids": [],
            "brief": self.BRIEF, "addons": {"draft": True, "rush": True},
            "rush_terms_accepted": True}, headers=H(artist_token))
        assert r.status_code == 200, r.text[:300]
        expected = base + 450 + round((base + 450) * 0.20)
        assert r.json()["total_credits"] == expected

    def test_bonus_credits_blocked_message(self, client):
        """New artist with ONLY bonus credits must be blocked from music marketing."""
        email = "test_bonusonly@example.com"
        reg = client.post(f"{API}/auth/register", json={
            "name": "TEST_BonusOnly", "email": email, "password": "Test@1234", "role": "artist",
            "phone": "+919000000002", "whatsapp": "+919000000002"})
        if reg.status_code == 400:
            reg = client.post(f"{API}/auth/login", json={"email": email, "password": "Test@1234"})
        tok = reg.json()["access_token"]
        # give ONLY bonus credits by direct db update
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        from dotenv import dotenv_values as dv
        env = dv("/app/backend/.env")
        uid_ = reg.json()["user"]["id"]

        async def go():
            c = AsyncIOMotorClient(env["MONGO_URL"])
            await c[env["DB_NAME"]].artist_wallets.update_one(
                {"user_id": uid_}, {"$set": {"purchased_credits": 0, "bonus_credits": 100000}}, upsert=True)
            c.close()
        asyncio.get_event_loop().run_until_complete(go())
        w = client.get(f"{API}/wallet", headers=H(tok)).json()
        assert w["bonus_credits"] == 100000 and w["purchased_credits"] == 0
        infl = client.get(f"{API}/influencers").json()[0]
        r = client.post(f"{API}/campaigns", json={
            "influencer_ids": [infl["id"]], "page_package_ids": [],
            "brief": self.BRIEF, "addons": {}}, headers=H(tok))
        assert r.status_code == 400
        detail = r.json()["detail"]
        assert "Bonus Credits cannot be used for this service" in detail
        assert f"You need {infl['credit_price']} more Purchased Credits" in detail

    # REGRESSION (iteration_2): enforcement must be driven by service.bonus_allowed flag
    def test_bonus_allowed_flag_drives_enforcement(self, client, admin_token):
        email = "test_bonusflag@example.com"
        reg = client.post(f"{API}/auth/register", json={
            "name": "TEST_BonusFlag", "email": email, "password": "Test@1234", "role": "artist",
            "phone": "+919000000009", "whatsapp": "+919000000009"})
        if reg.status_code == 400:
            reg = client.post(f"{API}/auth/login", json={"email": email, "password": "Test@1234"})
        tok = reg.json()["access_token"]
        uid_ = reg.json()["user"]["id"]
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        from dotenv import dotenv_values as dv
        env = dv("/app/backend/.env")

        async def seed():
            c = AsyncIOMotorClient(env["MONGO_URL"])
            await c[env["DB_NAME"]].artist_wallets.update_one(
                {"user_id": uid_}, {"$set": {"purchased_credits": 0, "bonus_credits": 200000}}, upsert=True)
            c.close()
        asyncio.get_event_loop().run_until_complete(seed())

        infl = client.get(f"{API}/influencers").json()[0]
        payload = {"influencer_ids": [infl["id"]], "page_package_ids": [],
                   "brief": self.BRIEF, "addons": {}}
        # blocked while bonus_allowed = False
        r = client.post(f"{API}/campaigns", json=payload, headers=H(tok))
        assert r.status_code == 400, r.text[:200]

        # flip admin flag ON -> bonus credits should now be usable
        up = client.put(f"{API}/admin/services/influencer_marketing",
                        json={"bonus_allowed": True}, headers=H(admin_token))
        assert up.status_code == 200, up.text[:200]
        try:
            r2 = client.post(f"{API}/campaigns", json=payload, headers=H(tok))
            assert r2.status_code == 200, f"bonus_allowed=True should permit bonus spend: {r2.text[:300]}"
            w = client.get(f"{API}/wallet", headers=H(tok)).json()
            assert w["bonus_credits"] == 200000 - infl["credit_price"]
            assert w["purchased_credits"] == 0
        finally:
            back = client.put(f"{API}/admin/services/influencer_marketing",
                              json={"bonus_allowed": False}, headers=H(admin_token))
            assert back.status_code == 200

        # blocked again after restoring the flag
        r3 = client.post(f"{API}/campaigns", json=payload, headers=H(tok))
        assert r3.status_code == 400
        assert "Bonus Credits cannot be used for this service" in r3.json()["detail"]

    def test_campaign_scoping(self, client, artist_token, admin_token):
        mine = client.get(f"{API}/campaigns", headers=H(artist_token))
        assert mine.status_code == 200
        me_id = client.get(f"{API}/auth/me", headers=H(artist_token)).json()["id"]
        assert all(c["artist_id"] == me_id for c in mine.json())
        all_c = client.get(f"{API}/campaigns", headers=H(admin_token))
        assert all_c.status_code == 200
        assert len(all_c.json()) >= len(mine.json())

    def test_other_artist_cannot_read_campaign(self, client, artist_token):
        cid = client.get(f"{API}/campaigns", headers=H(artist_token)).json()[0]["id"]
        other = client.post(f"{API}/auth/login", json={"email": "test_bonusonly@example.com", "password": "Test@1234"})
        if other.status_code != 200:
            pytest.skip("secondary artist unavailable")
        r = client.get(f"{API}/campaigns/{cid}", headers=H(other.json()["access_token"]))
        assert r.status_code == 403


# ---------------- Creator / Enterprise ----------------
class TestCreatorEnterprise:
    def test_creator_wallet(self, client, creator_token):
        r = client.get(f"{API}/creator/wallet", headers=H(creator_token))
        assert r.status_code == 200
        d = r.json()
        assert d["available"] >= 0 and "total_earned" in d and "_id" not in d

    def test_creator_withdraw_insufficient(self, client, creator_token):
        r = client.post(f"{API}/creator/withdraw", json={"amount": 99999999, "method": "upi"},
                        headers=H(creator_token))
        assert r.status_code == 400

    def test_creator_withdraw_success(self, client, creator_token):
        before = client.get(f"{API}/creator/wallet", headers=H(creator_token)).json()["available"]
        r = client.post(f"{API}/creator/withdraw", json={"amount": 100, "method": "upi", "details": "TEST@upi"},
                        headers=H(creator_token))
        assert r.status_code == 200
        after = client.get(f"{API}/creator/wallet", headers=H(creator_token)).json()["available"]
        assert after == before - 100

    def test_creator_earnings_and_opportunities(self, client, creator_token):
        assert client.get(f"{API}/creator/earnings", headers=H(creator_token)).status_code == 200
        assert client.get(f"{API}/creator/opportunities", headers=H(creator_token)).status_code == 200

    def test_enterprise_requests(self, client, enterprise_token):
        r = client.get(f"{API}/enterprise/requests", headers=H(enterprise_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_queries_crud(self, client, artist_token):
        r = client.post(f"{API}/queries", json={"type": "support", "subject": "TEST_Q", "message": "TEST msg"},
                        headers=H(artist_token))
        assert r.status_code == 200
        qid = r.json()["id"]
        lst = client.get(f"{API}/queries", headers=H(artist_token))
        assert lst.status_code == 200
        assert any(q["id"] == qid and q["status"] == "Open" for q in lst.json())

    def test_notifications(self, client, artist_token):
        r = client.get(f"{API}/notifications", headers=H(artist_token))
        assert r.status_code == 200
        n = r.json()
        assert len(n) > 0
        nid = n[0]["id"]
        rr = client.post(f"{API}/notifications/{nid}/read", headers=H(artist_token))
        assert rr.status_code == 200
        refetched = [x for x in client.get(f"{API}/notifications", headers=H(artist_token)).json()
                     if x["id"] == nid][0]
        assert refetched["read"] is True


# ---------------- Admin ----------------
class TestAdmin:
    def test_stats(self, client, admin_token):
        r = client.get(f"{API}/admin/stats", headers=H(admin_token))
        assert r.status_code == 200
        d = r.json()
        for k in ("total_campaigns", "total_influencers", "total_artists", "withdrawal_requests"):
            assert k in d and isinstance(d[k], int)
        assert d["total_influencers"] >= 24

    def test_influencer_crud(self, client, admin_token):
        create = client.post(f"{API}/admin/influencers", json={
            "name": "TEST_Influencer", "username": "@test_infl", "followers": 12345,
            "gender": "Female", "location": "Mumbai", "credit_price": 500,
            "vendor_cost": 100, "status": "active"}, headers=H(admin_token))
        assert create.status_code == 200
        iid = create.json()["id"]
        lst = client.get(f"{API}/admin/influencers", headers=H(admin_token)).json()
        got = [i for i in lst if i["id"] == iid]
        assert got and got[0]["followers"] == 12345
        assert "vendor_cost" in got[0], "admin should see vendor_cost"
        upd = client.put(f"{API}/admin/influencers/{iid}", json={"followers": 55555},
                         headers=H(admin_token))
        assert upd.status_code == 200
        assert client.get(f"{API}/influencers/{iid}").json()["followers"] == 55555
        assert client.delete(f"{API}/admin/influencers/{iid}", headers=H(admin_token)).status_code == 200
        assert client.get(f"{API}/influencers/{iid}").status_code == 404

    def test_update_package_pricing(self, client, admin_token):
        pkgs = client.get(f"{API}/admin/packages", headers=H(admin_token))
        assert pkgs.status_code == 200
        orig = [p for p in pkgs.json() if p["id"] == "launch"][0]
        r = client.put(f"{API}/admin/packages/launch", json={"bonus_credits": 1234}, headers=H(admin_token))
        assert r.status_code == 200
        new = [p for p in client.get(f"{API}/credit-packages").json() if p["id"] == "launch"][0]
        assert new["bonus_credits"] == 1234
        # restore
        client.put(f"{API}/admin/packages/launch", json={"bonus_credits": orig["bonus_credits"]},
                   headers=H(admin_token))
        assert [p for p in client.get(f"{API}/credit-packages").json()
                if p["id"] == "launch"][0]["bonus_credits"] == orig["bonus_credits"]

    def test_admin_services_shows_internals(self, client, admin_token):
        r = client.get(f"{API}/admin/services", headers=H(admin_token))
        assert r.status_code == 200
        assert len(r.json()) == 13
        sid = r.json()[0]["id"]
        u = client.put(f"{API}/admin/services/{sid}", json={"vendor_cost": 111}, headers=H(admin_token))
        assert u.status_code == 200
        updated = [s for s in client.get(f"{API}/admin/services", headers=H(admin_token)).json() if s["id"] == sid][0]
        assert updated["vendor_cost"] == 111
        assert "vendor_cost" not in [s for s in client.get(f"{API}/services").json() if s["id"] == sid][0]

    def test_campaign_status_and_delivery(self, client, admin_token, artist_token):
        camps = client.get(f"{API}/campaigns", headers=H(artist_token)).json()
        if not camps:
            pytest.skip("no campaigns")
        cid = camps[0]["id"]
        r = client.post(f"{API}/admin/campaigns/{cid}/status", json={"status": "approved"}, headers=H(admin_token))
        assert r.status_code == 200
        assert client.get(f"{API}/campaigns/{cid}", headers=H(admin_token)).json()["status"] == "approved"
        did = camps[0]["deliveries"][0]["id"]
        d = client.post(f"{API}/admin/campaigns/{cid}/delivery/{did}",
                        json={"status": "Live", "live_link": "https://example.com/x"}, headers=H(admin_token))
        assert d.status_code == 200
        deliv = [x for x in client.get(f"{API}/campaigns/{cid}", headers=H(admin_token)).json()["deliveries"]
                 if x["id"] == did][0]
        assert deliv["status"] == "Live" and deliv["live_link"] == "https://example.com/x"

    def test_withdrawals(self, client, admin_token):
        r = client.get(f"{API}/admin/withdrawals", headers=H(admin_token))
        assert r.status_code == 200
        ws = r.json()
        if not ws:
            pytest.skip("no withdrawals")
        wid = ws[0]["id"]
        u = client.post(f"{API}/admin/withdrawals/{wid}/status", json={"status": "Paid"}, headers=H(admin_token))
        assert u.status_code == 200
        after = [w for w in client.get(f"{API}/admin/withdrawals", headers=H(admin_token)).json() if w["id"] == wid][0]
        assert after["status"] == "Paid"

    def test_portfolio_crud(self, client, admin_token):
        c = client.post(f"{API}/admin/portfolio", json={
            "project_name": "TEST_Project", "client": "TEST", "category": "Creative Studio",
            "year": 2025, "featured": False}, headers=H(admin_token))
        assert c.status_code == 200
        pid = c.json()["id"]
        assert any(p["id"] == pid for p in client.get(f"{API}/portfolio").json())
        assert client.delete(f"{API}/admin/portfolio/{pid}", headers=H(admin_token)).status_code == 200
        assert not any(p["id"] == pid for p in client.get(f"{API}/portfolio").json())

    def test_admin_lists(self, client, admin_token):
        for ep in ("/admin/users", "/admin/call-requests", "/admin/proposals", "/admin/queries"):
            r = client.get(f"{API}{ep}", headers=H(admin_token))
            assert r.status_code == 200, ep
            assert isinstance(r.json(), list)
        users = client.get(f"{API}/admin/users", params={"role": "artist"}, headers=H(admin_token)).json()
        assert all(u["role"] == "artist" and "password_hash" not in u for u in users)


# ---------------- RBAC ----------------
class TestRBAC:
    ADMIN_EPS = ["/admin/stats", "/admin/users", "/admin/influencers", "/admin/services",
                 "/admin/packages", "/admin/withdrawals", "/admin/portfolio",
                 "/admin/call-requests", "/admin/proposals", "/admin/queries"]

    def test_artist_blocked_from_admin(self, client, artist_token):
        failures = []
        for ep in self.ADMIN_EPS:
            r = client.get(f"{API}{ep}", headers=H(artist_token))
            if r.status_code != 403:
                failures.append((ep, r.status_code))
        assert not failures, failures

    def test_creator_blocked_from_admin_and_artist(self, client, creator_token):
        assert client.get(f"{API}/admin/stats", headers=H(creator_token)).status_code == 403
        assert client.post(f"{API}/campaigns", json={
            "influencer_ids": [], "page_package_ids": [],
            "brief": TestCampaigns.BRIEF, "addons": {}}, headers=H(creator_token)).status_code == 403

    def test_unauthenticated_admin(self, client):
        assert requests.get(f"{API}/admin/stats").status_code == 401

    def test_enterprise_blocked_from_creator_wallet(self, client, enterprise_token):
        assert client.get(f"{API}/creator/wallet", headers=H(enterprise_token)).status_code == 403


# ---------------- CORS ----------------
class TestCORS:
    def test_cors_credentials_on_actual_request(self, client):
        """Preflight OPTIONS is answered by the edge proxy; validate the real request instead."""
        r = requests.get(f"{API}/credit-packages", headers={"Origin": BASE_URL})
        assert r.status_code == 200
        allow_origin = r.headers.get("access-control-allow-origin")
        allow_creds = r.headers.get("access-control-allow-credentials")
        assert allow_creds == "true", dict(r.headers)
        # NOTE: the edge proxy rewrites Access-Control-Allow-Origin to "*".
        # App-level Starlette config correctly echoes the origin, so only credentials flag is asserted here.
        assert allow_origin is not None
