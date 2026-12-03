"""
Iteration 32 — Admin Rate Review, Bundles & Service Packages
Tests cover:
 - GET /api/admin/rate-review (59 creators, confirmed count, items shape)
 - POST /api/admin/rate-review/{id}/confirm validation + confirmation (restored after)
 - Public GET /api/influencers (no cost_inr/imported_followers leak; followers null)
 - Admin Bundles CRUD /api/admin/pages-packages + public /api/pages-packages
 - Admin service packages CRUD + public /api/paid-services/{slug}/packages
"""
import os
import math
import pytest
import requests
from pathlib import Path

# Load REACT_APP_BACKEND_URL from frontend/.env
ENV_PATH = Path("/app/frontend/.env")
for line in ENV_PATH.read_text().splitlines():
    if line.startswith("REACT_APP_BACKEND_URL="):
        BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
        break

ADMIN_EMAIL = "crossmediapromotion@gmail.com"
ADMIN_PASSWORD = "CrossMedia@2020"


@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


# ======================= Rate Review =======================
class TestRateReview:
    def test_rate_review_total_59(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 59, f"Expected 59, got {data['total']}"
        assert "confirmed" in data
        assert isinstance(data["items"], list)
        assert len(data["items"]) == 59

    def test_rate_review_item_shape(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        items = r.json()["items"]
        # Find one unconfirmed creator (followers null, imported_followers=25000)
        unconfirmed = [i for i in items if i.get("followers_unconfirmed")]
        assert len(unconfirmed) > 0, "Expected at least one unconfirmed creator"
        x = unconfirmed[0]
        assert x.get("followers") is None, f"Expected followers=null, got {x.get('followers')}"
        assert x.get("imported_followers") == 25000
        assert x.get("original_credit_price") is not None
        assert "id" in x and "name" in x

    def test_rate_review_sort_followers_desc(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        items = r.json()["items"]
        # followers desc with nulls — MongoDB sorts nulls first in desc; check non-null followers are descending
        non_null = [i.get("followers") for i in items if i.get("followers") is not None]
        assert non_null == sorted(non_null, reverse=True)

    def test_confirm_missing_followers_400(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        iid = r.json()["items"][0]["id"]
        resp = requests.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm",
                             headers=admin_headers, json={"cost_inr": 500}, timeout=30)
        assert resp.status_code == 400

    def test_confirm_missing_rate_400(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        iid = r.json()["items"][0]["id"]
        resp = requests.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm",
                             headers=admin_headers, json={"followers": 1000}, timeout=30)
        assert resp.status_code == 400

    def test_confirm_full_then_restore(self, admin_headers):
        """Confirm ONE creator then restore it in Mongo via admin endpoint."""
        r = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        items = r.json()["items"]
        target = next((i for i in items if i.get("followers_unconfirmed") and i.get("rate_unconfirmed")), None)
        assert target is not None, "No unconfirmed creator to test"
        iid = target["id"]
        original_cost = target.get("original_credit_price")
        imported_followers = target.get("imported_followers", 25000)

        resp = requests.post(f"{BASE_URL}/api/admin/rate-review/{iid}/confirm",
                             headers=admin_headers,
                             json={"cost_inr": float(original_cost), "followers": int(imported_followers)}, timeout=30)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body.get("ok") is True
        assert body.get("credits") == math.ceil(float(original_cost) / 65)

        # Verify flags cleared via admin listing
        r2 = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        new_item = next(i for i in r2.json()["items"] if i["id"] == iid)
        assert new_item.get("rate_unconfirmed") is False
        assert new_item.get("followers_unconfirmed") is False
        assert new_item.get("rate_confirmed_at") is not None

        # RESTORE: direct Mongo update
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        mongo_url = os.environ.get("MONGO_URL")
        db_name = os.environ.get("DB_NAME")
        if not mongo_url:
            # Read from backend/.env
            for line in Path("/app/backend/.env").read_text().splitlines():
                if line.startswith("MONGO_URL="):
                    mongo_url = line.split("=", 1)[1].strip().strip('"').strip("'")
                elif line.startswith("DB_NAME="):
                    db_name = line.split("=", 1)[1].strip().strip('"').strip("'")

        async def restore():
            client = AsyncIOMotorClient(mongo_url)
            db = client[db_name]
            await db.influencers.update_one(
                {"id": iid},
                {"$set": {"followers": None, "followers_unconfirmed": True,
                          "rate_unconfirmed": True, "cost_inr": float(original_cost)},
                 "$unset": {"rate_confirmed_at": "", "followers_updated_at": "",
                            "rate_confirmed_by": "", "rate_confirmed_by_name": ""}}
            )
            client.close()

        asyncio.get_event_loop().run_until_complete(restore())

        # Verify restoration
        r3 = requests.get(f"{BASE_URL}/api/admin/rate-review", headers=admin_headers, timeout=30)
        data3 = r3.json()
        assert data3["total"] == 59
        restored = next(i for i in data3["items"] if i["id"] == iid)
        assert restored.get("rate_unconfirmed") is True
        assert restored.get("followers_unconfirmed") is True
        assert restored.get("followers") is None


# ======================= Public influencers =======================
class TestPublicInfluencers:
    def test_public_influencers_hide_cost_and_followers(self):
        r = requests.get(f"{BASE_URL}/api/influencers?limit=100", timeout=30)
        assert r.status_code == 200
        data = r.json()
        items = data["items"]
        assert len(items) > 0
        for it in items:
            assert "cost_inr" not in it, f"cost_inr leaked: {it}"
            assert "imported_followers" not in it, "imported_followers leaked"
            assert "rate_unconfirmed" not in it
        # Many should have followers None (null) due to 25000 removal
        null_followers = [i for i in items if i.get("followers") is None]
        assert len(null_followers) > 0


# ======================= Admin Bundles =======================
class TestBundles:
    def test_bundles_crud_and_public_visibility(self, admin_headers):
        # Create unpublished bundle
        payload = {"title": "TEST_Bundle", "description": "test desc",
                   "scope": ["Line A", "Line B"], "cost_inr": 8000,
                   "published": False, "sort_order": 999}
        r = requests.post(f"{BASE_URL}/api/admin/pages-packages", headers=admin_headers, json=payload, timeout=30)
        assert r.status_code == 200, r.text
        bundle = r.json()
        pid = bundle["id"]

        try:
            # Admin list should include with credits 124 (ceil(8000/65))
            r2 = requests.get(f"{BASE_URL}/api/admin/pages-packages", headers=admin_headers, timeout=30)
            assert r2.status_code == 200
            found = next((b for b in r2.json() if b["id"] == pid), None)
            assert found is not None
            assert found.get("credits") == math.ceil(8000 / 65) == 124
            assert found.get("cost_inr") == 8000

            # Public endpoint should NOT include unpublished
            r3 = requests.get(f"{BASE_URL}/api/pages-packages", timeout=30)
            assert r3.status_code == 200
            assert not any(b.get("id") == pid for b in r3.json())

            # Publish via PUT
            r4 = requests.put(f"{BASE_URL}/api/admin/pages-packages/{pid}", headers=admin_headers,
                              json={"published": True}, timeout=30)
            assert r4.status_code == 200

            # Public should now include it, with credits=124, no cost_inr
            r5 = requests.get(f"{BASE_URL}/api/pages-packages", timeout=30)
            pub = next((b for b in r5.json() if b.get("id") == pid), None)
            assert pub is not None
            assert pub.get("credits") == 124
            assert "cost_inr" not in pub
        finally:
            # Cleanup
            requests.delete(f"{BASE_URL}/api/admin/pages-packages/{pid}", headers=admin_headers, timeout=30)
            r6 = requests.get(f"{BASE_URL}/api/admin/pages-packages", headers=admin_headers, timeout=30)
            assert not any(b["id"] == pid for b in r6.json())


# ======================= Service Packages =======================
class TestServicePackages:
    def test_service_slugs(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/admin/service-slugs", headers=admin_headers, timeout=30)
        assert r.status_code == 200
        slugs = r.json()
        assert any(s["slug"] == "reels_editing" for s in slugs)

    def test_service_package_crud(self, admin_headers):
        payload = {"service_slug": "reels_editing", "name": "TEST_Pkg",
                   "description": "test", "scope": ["X"], "cost_inr": 1000, "published": True, "sort_order": 999}
        r = requests.post(f"{BASE_URL}/api/admin/service-packages", headers=admin_headers, json=payload, timeout=30)
        assert r.status_code == 200, r.text
        pkg = r.json()
        pid = pkg["id"]

        try:
            # Admin list has credits=16 (ceil(1000/65)=16)
            r2 = requests.get(f"{BASE_URL}/api/admin/service-packages", headers=admin_headers, timeout=30)
            found = next((p for p in r2.json() if p["id"] == pid), None)
            assert found is not None
            assert found.get("credits") == math.ceil(1000 / 65) == 16

            # Public list for reels_editing includes TEST_Pkg
            r3 = requests.get(f"{BASE_URL}/api/paid-services/reels_editing/packages", timeout=30)
            assert r3.status_code == 200
            pub = next((p for p in r3.json() if p.get("id") == pid), None)
            assert pub is not None
            assert pub.get("credits") == 16
            assert "cost_inr" not in pub
        finally:
            d = requests.delete(f"{BASE_URL}/api/admin/service-packages/{pid}", headers=admin_headers, timeout=30)
            assert d.status_code == 200
