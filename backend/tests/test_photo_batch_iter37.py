# Iteration 37: bulk photo matching (/api/admin/photo-batch) + pricing credit-plans backend
import io
import os
import uuid
import asyncio
import pytest
import requests
from PIL import Image
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
EMAIL = "crossmediapromotion@gmail.com"
PASSWORD = "CrossMedia@2020"


def _db():
    return AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


def jpg(color=(200, 50, 50)):
    b = io.BytesIO()
    Image.new("RGB", (300, 300), color).save(b, "JPEG")
    return b.getvalue()


TEST_INFS = {
    "alpha": {"name": "TEST_Alpha", "handle": "test_alpha", "username": "@test_alpha"},
    "beta": {"name": "TEST_Beta", "handle": "test_beta", "username": "@test_beta"},
    "gamma": {"name": "TEST_Gamma", "handle": "test_gamma", "username": "@test_gamma", "photo_url": "/api/files/profile-photos/test-existing.jpg", "profile_image": "/api/files/profile-photos/test-existing.jpg"},
    "delta": {"name": "TEST_Delta", "handle": "test_delta", "username": "@test_delta"},
    "eps": {"name": "TEST_Epsilon", "handle": "test_epsilon", "username": "@test_epsilon"},
}


@pytest.fixture(scope="module")
def s():
    ss = requests.Session()
    r = ss.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:200]}")
    ss.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return ss


@pytest.fixture(scope="module")
def infs():
    ids = {}

    async def setup():
        db = _db()
        for k, v in TEST_INFS.items():
            i = str(uuid.uuid4())
            await db.influencers.insert_one({"id": i, "status": "active", "platform": "Instagram", "created_at": "2026-01-01T00:00:00+00:00", **v})
            ids[k] = i
    run(setup())
    yield ids

    async def teardown():
        db = _db()
        batches = await db.photo_batches.find({"items.file": {"$regex": "^(test_|zzqx)"}}, {"_id": 0}).to_list(100)
        for b in batches:
            for it in b["items"]:
                await db.uploads.update_one({"storage_path": it["url"].replace("/api/files/", "", 1)}, {"$set": {"is_deleted": True, "deleted_reason": "TEST cleanup"}})
            await db.photo_batches.delete_one({"id": b["id"]})
        await db.influencers.delete_many({"name": {"$regex": "^TEST_"}})
    run(teardown())


def up(s, bid, name, color=(10, 200, 10)):
    return s.post(f"{API}/admin/photo-batch/{bid}/files", files={"file": (name, jpg(color), "image/jpeg")})


def inf(iid):
    async def g():
        return await _db().influencers.find_one({"id": iid}, {"_id": 0})
    return run(g())


class TestAuthAndLegacy:
    def test_requires_auth(self):
        assert requests.post(f"{API}/admin/photo-batch").status_code == 401
        assert requests.get(f"{API}/admin/photo-batch/abc").status_code == 401

    def test_old_bulk_endpoint_removed(self, s):
        r = s.post(f"{API}/admin/influencers/bulk-photos", files={"files": ("test_alpha.jpg", jpg(), "image/jpeg")})
        assert r.status_code in (404, 405), r.status_code

    def test_unknown_batch_404(self, s):
        assert s.get(f"{API}/admin/photo-batch/nope-{uuid.uuid4()}").status_code == 404


class TestFlow:
    def test_full_flow(self, s, infs):
        bid = s.post(f"{API}/admin/photo-batch").json()["id"]
        assert isinstance(bid, str)
        for n in ["test_alpha.jpg", "TEST_Beta.png", "test_gamma.jpg", "test_delta.jpg", "test-delta.jpeg", "zzqx_nomatch_9.jpg", "test_epsilon.jpg"]:
            r = up(s, bid, n)
            assert r.status_code == 200, (n, r.text)
        # bad type
        assert s.post(f"{API}/admin/photo-batch/{bid}/files", files={"file": ("test_x.txt", b"hi", "text/plain")}).status_code == 400
        # nothing changed on any influencer after upload
        for k in ("alpha", "beta", "delta", "eps"):
            d = inf(infs[k])
            assert not d.get("photo_url"), k
        assert inf(infs["gamma"])["photo_url"] == TEST_INFS["gamma"]["photo_url"]

        v = s.get(f"{API}/admin/photo-batch/{bid}").json()
        items = {i["file"]: i for i in v["items"]}
        assert len(items) == 7
        assert items["test_alpha.jpg"]["creator"]["id"] == infs["alpha"]
        assert items["TEST_Beta.png"]["creator"]["id"] == infs["beta"]
        assert items["test_gamma.jpg"]["creator"]["has_photo"] is True
        assert items["test_delta.jpg"]["duplicate"] and items["test-delta.jpeg"]["duplicate"]
        assert items["zzqx_nomatch_9.jpg"]["creator"] is None
        assert v["summary"] == {"applied": 0, "skipped": 0, "unmatched": 1, "pending": 7}
        assert all(i["status"] == "pending" for i in v["items"])

        # 409 on creator with existing photo without replace
        g = items["test_gamma.jpg"]
        r = s.post(f"{API}/admin/photo-batch/{bid}/items/{g['id']}/confirm", json={"influencer_id": infs["gamma"], "replace": False})
        assert r.status_code == 409
        assert inf(infs["gamma"])["photo_url"] == TEST_INFS["gamma"]["photo_url"]

        # confirm-all: applies only alpha, beta, eps (not gamma, not duplicates, not unmatched)
        all_ids = [i["id"] for i in v["items"]]
        r = s.post(f"{API}/admin/photo-batch/{bid}/confirm-all", json={"item_ids": all_ids})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["applied_now"] == 3
        assert inf(infs["alpha"])["photo_url"] == items["test_alpha.jpg"]["url"]
        assert inf(infs["eps"])["photo_url"] == items["test_epsilon.jpg"]["url"]
        assert not inf(infs["delta"]).get("photo_url")
        assert inf(infs["gamma"])["photo_url"] == TEST_INFS["gamma"]["photo_url"]
        assert out["summary"]["applied"] == 3

        # duplicate: confirm one, other becomes unmatched
        d1 = items["test_delta.jpg"]
        r = s.post(f"{API}/admin/photo-batch/{bid}/items/{d1['id']}/confirm", json={"influencer_id": infs["delta"], "replace": False})
        assert r.status_code == 200
        o = {i["file"]: i for i in r.json()["items"]}
        assert o["test-delta.jpeg"]["creator"] is None and not o["test-delta.jpeg"]["duplicate"]
        assert inf(infs["delta"])["photo_url"] == d1["url"]

        # already decided -> 409
        assert s.post(f"{API}/admin/photo-batch/{bid}/items/{d1['id']}/confirm", json={"influencer_id": infs["delta"]}).status_code == 409

        # skip second delta
        r = s.post(f"{API}/admin/photo-batch/{bid}/items/{o['test-delta.jpeg']['id']}/skip")
        assert r.status_code == 200 and r.json()["summary"]["skipped"] == 1

        # replace gamma with replace=true
        r = s.post(f"{API}/admin/photo-batch/{bid}/items/{g['id']}/confirm", json={"influencer_id": infs["gamma"], "replace": True})
        assert r.status_code == 200
        assert inf(infs["gamma"])["photo_url"] == g["url"]

        # unmatched -> manually assign to beta? beta now has photo -> 409
        u = items["zzqx_nomatch_9.jpg"]
        assert s.post(f"{API}/admin/photo-batch/{bid}/items/{u['id']}/confirm", json={"influencer_id": infs["beta"]}).status_code == 409
        r = s.post(f"{API}/admin/photo-batch/{bid}/items/{u['id']}/skip")
        assert r.json()["summary"] == {"applied": 5, "skipped": 2, "unmatched": 0, "pending": 0}

        # latest returns this batch
        assert s.get(f"{API}/admin/photo-batch").json()["id"] == bid


class TestPricingBackend:
    def test_credit_plans_has_ai_video_price(self):
        d = requests.get(f"{API}/credit-plans").json()
        assert d["ai_video"]["price_inr"] > 0
        assert len(d["plans"]) == 4
