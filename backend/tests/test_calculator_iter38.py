# Iteration 38: Music Marketing Calculator (public plan/email + admin config/leads + RBAC)
import os
import uuid
import asyncio
import json
import bcrypt
import pytest
import requests
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
EMAIL = "crossmediapromotion@gmail.com"
PASSWORD = "CrossMedia@2020"
FORBIDDEN = ["cost_inr", "credit_price", "creator_value", "margin", "divisor", "purchase_price", "spotify"]


def run(coro):
    async def w():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        return await coro(db)
    return asyncio.run(w())


def plan(budget, addons=None, **kw):
    return requests.post(f"{API}/public/calc/plan", json={"budget": budget, "addons": addons or [], **kw})


@pytest.fixture(scope="module")
def owner():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    if r.status_code != 200 or "access_token" not in r.json():
        pytest.skip(f"login failed {r.status_code}")
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module", autouse=True)
def restore_cfg():
    existed = run(lambda db: db.settings.find_one({"id": "calculator_v2"}, {"_id": 0}))
    yield
    async def r(db):
        if existed is None:
            await db.settings.delete_one({"id": "calculator_v2"})
        else:
            await db.settings.replace_one({"id": "calculator_v2"}, existed, upsert=True)
    run(r)


# Public plan: splits + reach
class TestPlan:
    @pytest.mark.parametrize("b,lo,hi", [(25000, 1.2, 2.5), (50000, 2.5, 5.0), (62500, 3.1, 6.2), (75000, 3.7, 7.5),
                                         (100000, 5.0, 10.0), (150000, 10.0, 15.0), (200000, 15.0, 20.0)])
    def test_default_split_reach(self, b, lo, hi):
        r = plan(b)
        assert r.status_code == 200
        d = r.json()
        assert d["reach"] == {"low_m": lo, "high_m": hi}, d["reach"]
        ig, yt = d["lines"]
        assert ig["pct"] == 70 and yt["pct"] == 30
        assert ig["amount"] == round(b * .7) and yt["amount"] == round(b * .3)
        assert d["addon_lines"] == [] and d["addons_pool"] == 0
        assert "Media Pitching" in d["free_included"]
        assert all(x["key"] in ("instagram", "youtube") for x in d["lines"])
        low = json.dumps(d).lower()
        for f in FORBIDDEN:
            assert f not in low, f

    def test_addons_split(self):
        d = plan(50000, ["meta_ads", "media_pitching"]).json()
        assert [l["amount"] for l in d["lines"]] == [30000, 10000]
        assert d["addons_pool"] == 10000
        assert {a["key"]: a["amount"] for a in d["addon_lines"]} == {"meta_ads": 5000, "media_pitching": 5000}
        assert any(a["label"] == "Extended Media Pitching" for a in d["addon_lines"])

    def test_talk_to_us(self):
        d = plan(200001).json()
        assert d.get("talk_to_us") is True and "lines" not in d

    def test_below_min(self):
        d = plan(24999).json()
        assert d.get("below_min") is True and d["min_budget"] == 25000

    def test_stage_days(self):
        assert plan(50000, stage="unreleased").json()["days"] == [21, 28]
        assert plan(50000, stage="releasing_soon").json()["days"] == [14, 21]

    def test_public_config_no_secrets(self):
        r = requests.get(f"{API}/public/calc/config")
        assert r.status_code == 200
        low = r.text.lower()
        for f in FORBIDDEN + ["min_inr", "reel_price", "youtube_cpv", "reach_anchors"]:
            assert f not in low, f
        assert [a["key"] for a in r.json()["addons"]] == ["ugc_playlisting", "meta_ads", "media_pitching", "show_booking_ads"]


# Admin config
class TestAdminConfig:
    def test_get(self, owner):
        r = owner.get(f"{API}/admin/calc/config")
        assert r.status_code == 200 and r.json()["split_default"] == {"instagram": 70, "youtube": 30}

    def test_reject_bad_split(self, owner):
        c = owner.get(f"{API}/admin/calc/config").json()
        c["split_default"] = {"instagram": 70, "youtube": 20}
        r = owner.put(f"{API}/admin/calc/config", json=c)
        assert r.status_code == 400 and "100" in r.text

    def test_addon_min_warning(self, owner):
        c = owner.get(f"{API}/admin/calc/config").json()
        for a in c["addons"]:
            if a["key"] in ("meta_ads", "media_pitching"):
                a["min_inr"] = 8000
        r = owner.put(f"{API}/admin/calc/config", json=c)
        assert r.status_code == 200
        try:
            d = plan(50000, ["meta_ads", "media_pitching"]).json()
            assert d["addons_warning"] == "Your budget covers 1 add-on at this level. Increase the budget or remove one."
            assert d["addon_lines"] == []
            d2 = plan(100000, ["meta_ads", "media_pitching"]).json()
            assert d2["addons_warning"] is None and len(d2["addon_lines"]) == 2
            assert "min_inr" not in json.dumps(d)
        finally:
            for a in c["addons"]:
                a["min_inr"] = 0
            assert owner.put(f"{API}/admin/calc/config", json=c).status_code == 200

    def test_unauth(self):
        assert requests.get(f"{API}/admin/calc/config").status_code in (401, 403)
        assert requests.get(f"{API}/admin/calc/leads").status_code in (401, 403)


# RBAC: campaign_executive forbidden
class TestRBAC:
    def test_campaign_exec_403(self):
        email = f"test_calc_exec_{uuid.uuid4().hex[:6]}@example.com"
        pw = "Test@12345"
        uid = str(uuid.uuid4())
        h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
        run(lambda db: db.users.insert_one({"id": uid, "email": email, "email_norm": email, "name": "TEST_Exec", "role": "admin",
                                            "admin_role": "campaign_executive", "password_hash": h, "auth_provider": "email",
                                            "verification_status": "verified", "created_at": "2026-01-01T00:00:00+00:00"}))
        try:
            r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
            assert r.status_code == 200, r.text
            hd = {"Authorization": f"Bearer {r.json()['access_token']}"}
            assert requests.get(f"{API}/admin/calc/config", headers=hd).status_code == 403
            assert requests.put(f"{API}/admin/calc/config", headers=hd, json={}).status_code == 403
            assert requests.get(f"{API}/admin/calc/leads", headers=hd).status_code == 403
        finally:
            run(lambda db: db.users.delete_one({"id": uid}))


# Email plan + leads
class TestEmailLead:
    def test_invalid_email(self):
        r = requests.post(f"{API}/public/calc/email", json={"budget": 50000, "email": "not-an-email"})
        assert r.status_code == 400

    def test_email_saves_lead(self, owner):
        email = f"test_calc_{uuid.uuid4().hex[:6]}@example.com"
        try:
            r = requests.post(f"{API}/public/calc/email", json={"budget": 62500, "email": email, "goal": "Get Show Bookings",
                                                                 "stage": "releasing_soon", "language": "Hindi",
                                                                 "addons": ["show_booking_ads", "media_pitching"]})
            assert r.status_code == 200, r.text
            lead = run(lambda db: db.calculator_leads.find_one({"email": email}, {"_id": 0}))
            assert lead and lead["budget"] == 62500 and lead["goal"] == "Get Show Bookings"
            assert lead["release_stage"] == "Releasing soon" and lead["language"] == "Hindi"
            assert set(lead["addons"]) == {"Extended Media Pitching", "Show Booking Ads"} and lead["created_at"]
            rows = owner.get(f"{API}/admin/calc/leads").json()
            row = next(x for x in rows if x["email"] == email)
            assert "ip" not in row and "_id" not in row
        finally:
            run(lambda db: db.calculator_leads.delete_many({"email": {"$regex": "^test_calc_"}}))
