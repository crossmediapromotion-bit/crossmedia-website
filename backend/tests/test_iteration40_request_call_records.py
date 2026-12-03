# Iteration 40: Our Services restructure, Request a Call, Call Requests inbox, Service records (Order Now guard)
import os
import random
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
RND = random.randint(100000, 999999)


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip(f"admin login failed {r.status_code} {r.text[:200]}")
    tok = r.json().get("token") or r.json().get("access_token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


def _pages():
    r = requests.get(f"{BASE_URL}/api/service-pages")
    assert r.status_code == 200
    return r.json()


# --- Public catalogue structure ---
class TestCatalogue:
    def test_no_cost_inr_public(self):
        pages = _pages()
        assert all("cost_inr" not in p for p in pages)
        r = requests.get(f"{BASE_URL}/api/services/create-promote-grow")
        if r.status_code == 200:
            assert "cost_inr" not in r.json()
        for slug in ("movie_marketing", "youtube_ads", "reels_editing"):
            d = requests.get(f"{BASE_URL}/api/services/{slug}").json()
            assert "cost_inr" not in d

    def test_music_movie_order(self):
        paid = [p for p in _pages() if p.get("category") == "Music & Movie Marketing"]
        assert [p["slug"] for p in paid] == ["influencer_marketing", "pages_marketing", "movie_marketing"]
        mm = paid[2]
        assert mm["one_liner"] == "End-to-end film promotion — movie pages, meme creation and seeding, ORM, trailer and song promotion, creator reels and paid reach."

    def test_youtube_order_no_subgroups(self):
        yt = [p for p in _pages() if p.get("category") == "YouTube Growth, Monetization & Paid Ads"]
        assert [p["name"] for p in yt] == ["YouTube Ads", "Meta Ads (Insta & FB)", "Show Bookings", "YouTube Channel Setup",
                                           "YouTube Channel Management", "YouTube Growth & Monetisation", "Monetized YouTube Channel Purchase"]
        assert all(not p.get("subgroup") for p in yt)

    def test_groups(self):
        g = requests.get(f"{BASE_URL}/api/service-groups").json()["groups"]
        assert "Music & Movie Marketing" in g
        assert "Movie Marketing" not in g
        cats = {p.get("category") for p in _pages()}
        assert "Movie Marketing" not in cats

    def test_default_button_action(self):
        assert all(p.get("button_action") == "request_call" for p in _pages() if not p.get("is_free"))


# --- Public Request a Call ---
class TestRequestCall:
    created = {}

    def test_missing_email_400(self):
        r = requests.post(f"{BASE_URL}/api/public/request-call", json={
            "slug": "youtube_ads", "service_name": "YouTube Ads", "name": "TEST_Caller", "phone_code": "+91",
            "phone": "9876500011", "privacy_accepted": True})
        assert r.status_code == 400, r.text
        assert "email" in r.text.lower()

    def test_guest_submit(self, admin):
        email = f"test_call_{RND}@example.com"
        r = requests.post(f"{BASE_URL}/api/public/request-call", json={
            "slug": "meta_ads", "service_name": "Meta Ads (Insta & FB)", "name": "TEST_Caller", "phone_code": "+91",
            "phone": f"98765{RND % 100000:05d}", "email": email, "message": "pytest", "privacy_accepted": True})
        assert r.status_code == 200, r.text
        rid = r.json()["id"]
        TestRequestCall.created["id"] = rid
        items = admin.get(f"{BASE_URL}/api/admin/call-requests").json()["items"]
        it = next(i for i in items if i["id"] == rid)
        assert it["service_name"] == "Meta Ads (Insta & FB)"
        assert it["signed_in"] is False
        assert it["call_status"] == "New"
        assert it["email"] == email
        assert "phone_digits" not in it

    def test_duplicate_409(self):
        r = requests.post(f"{BASE_URL}/api/public/request-call", json={
            "slug": "meta_ads", "service_name": "Meta Ads (Insta & FB)", "name": "TEST_Caller", "phone_code": "+91",
            "phone": f"98765{RND % 100000:05d}", "email": f"test_call_{RND}@example.com", "privacy_accepted": True})
        assert r.status_code == 409

    def test_patch_and_persist(self, admin):
        rid = TestRequestCall.created.get("id")
        if not rid:
            pytest.skip("no request")
        r = admin.patch(f"{BASE_URL}/api/admin/call-requests/{rid}", json={"call_status": "Contacted", "assignee": "TEST Assignee", "note": "TEST_note pytest"})
        assert r.status_code == 200
        it = next(i for i in admin.get(f"{BASE_URL}/api/admin/call-requests").json()["items"] if i["id"] == rid)
        assert it["call_status"] == "Contacted"
        assert it["assignee"] == "TEST Assignee"
        assert it["notes"][-1]["text"] == "TEST_note pytest"
        bad = admin.patch(f"{BASE_URL}/api/admin/call-requests/{rid}", json={"call_status": "Weird"})
        assert bad.status_code == 400
        f = admin.get(f"{BASE_URL}/api/admin/call-requests?status=Contacted").json()["items"]
        assert any(i["id"] == rid for i in f)

    def test_call_requests_requires_auth(self):
        assert requests.get(f"{BASE_URL}/api/admin/call-requests").status_code in (401, 403)


# --- Service records / Order Now guard ---
class TestServiceRecords:
    def test_list_and_block_order_now(self, admin):
        rows = admin.get(f"{BASE_URL}/api/admin/service-records").json()
        assert len(rows) > 10
        assert all("credits" in r and "cost_inr" in r for r in rows)
        rec = next(r for r in rows if r["slug"] == "youtube_ads")
        body = {k: rec[k] for k in ("name", "one_liner", "what_you_get", "cost_inr", "published", "order")}
        body["button_action"] = "order_now"
        body["cost_inr"] = None
        r = admin.put(f"{BASE_URL}/api/admin/service-records/youtube_ads", json=body)
        assert r.status_code == 400
        assert "needs a published credit price" in r.json()["detail"]
        # cost but unpublished -> blocked too
        body2 = dict(body, cost_inr=5000, published=False)
        r2 = admin.put(f"{BASE_URL}/api/admin/service-records/youtube_ads", json=body2)
        assert r2.status_code == 400
        after = next(r for r in admin.get(f"{BASE_URL}/api/admin/service-records").json() if r["slug"] == "youtube_ads")
        assert after == rec

    def test_create_promote_grow_put(self, admin):
        r = admin.put(f"{BASE_URL}/api/admin/service-records/create-promote-grow", json={"name": "x", "button_action": "order_now"})
        assert r.status_code in (400, 404), r.text

    def test_unknown_slug_404(self, admin):
        r = admin.put(f"{BASE_URL}/api/admin/service-records/nope_xyz", json={"name": "x"})
        assert r.status_code == 404
