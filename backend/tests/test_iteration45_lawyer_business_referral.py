# Iteration 45: Connect to a Lawyer, Business accounts (Talk to Us / Custom Proposal), two-bucket referral wallet
import io
import os
import random
import uuid
import zipfile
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
mc = MongoClient(ENV["MONGO_URL"])
db = mc[ENV["DB_NAME"]]
PW = "Test@12345"
IST = timezone(timedelta(hours=5, minutes=30))
STATE = {}


def _mk_user(tag, role="artist", **extra):
    uid = str(uuid.uuid4())
    doc = {"id": uid, "email": f"test_{tag}_{uid[:6]}@example.com", "name": f"TEST_{tag}", "role": role,
           "phone": f"+9198{random.randint(10000000, 99999999)}", "auth_provider": "email", "email_verified": True,
           "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(),
           "created_at": datetime.now(timezone.utc).isoformat(), **extra}
    db.users.insert_one(dict(doc))
    if role == "artist":
        db.artist_wallets.insert_one({"id": str(uuid.uuid4()), "user_id": uid, "purchased_credits": 0, "bonus_credits": 0,
                                      "created_at": doc["created_at"]})
    STATE.setdefault("users", []).append(uid)
    return doc


def _login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def _wallet(uid):
    w = db.artist_wallets.find_one({"user_id": uid}) or {}
    return int(w.get("purchased_credits", 0)), int(w.get("bonus_credits", 0))


def _setw(uid, p, b):
    db.artist_wallets.update_one({"user_id": uid}, {"$set": {"purchased_credits": p, "bonus_credits": b}})


@pytest.fixture(scope="module", autouse=True)
def setup():
    STATE["artist"] = _mk_user("artist")
    STATE["friend"] = _mk_user("friend")
    STATE["biz"] = _mk_user("biz", describes="business", signup_path="business", company_name="TEST_Co", tax_id="TEST")
    STATE["mgr"] = _mk_user("mgr", role="admin", admin_role="manager")
    pkg = {"id": "TEST_pkg_" + uuid.uuid4().hex[:6], "title": "TEST_Pages bundle", "cost_inr": 4630, "status": "active",
           "published": False, "scope": [], "sort_order": 999, "category": "music", "created_at": datetime.now(timezone.utc).isoformat()}
    db.pages_packages.insert_one(dict(pkg))
    STATE["pkg"] = pkg["id"]
    STATE["infl"] = [x["id"] for x in db.influencers.find({"status": "active", "cost_inr": {"$gt": 0, "$lte": 5000}}, {"id": 1}).limit(5)]
    STATE["admin"] = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    STATE["a"] = _login(STATE["artist"]["email"])
    STATE["b"] = _login(STATE["biz"]["email"])
    STATE["m"] = _login(STATE["mgr"]["email"])
    yield
    if os.environ.get("KEEP_TEST_DATA"):
        import json
        json.dump({k: STATE[k]["email"] for k in ("artist", "friend", "biz", "mgr")} | {"ids": STATE["users"], "pkg": STATE["pkg"]},
                  open("/tmp/iter45_state.json", "w"))
        return
    # restore pricing include fields
    db.settings.update_one({"id": "pricing"}, {"$set": {"legal_consult_duration": "", "legal_consult_call_type": "",
                                                         "legal_consult_follow_up": "", "legal_consult_cost_inr": 1500}})
    ids = STATE["users"]
    db.legal_consultations.delete_many({"artist_id": {"$in": ids}})
    db.business_enquiries.delete_many({"user_id": {"$in": ids}})
    db.campaigns.delete_many({"artist_id": {"$in": ids}})
    db.credit_transactions.delete_many({"user_id": {"$in": ids}})
    db.wallet_transactions.delete_many({"user_id": {"$in": ids}})
    db.referrals.delete_many({"$or": [{"referrer_id": {"$in": ids}}, {"referred_id": {"$in": ids}}]})
    db.notifications.delete_many({"user_id": {"$in": ids}})
    db.artist_wallets.delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    db.pages_packages.delete_many({"id": STATE["pkg"]})


def _set_includes(on: bool):
    v = {"legal_consult_duration": "TEST 30 min", "legal_consult_call_type": "TEST Video call", "legal_consult_follow_up": "TEST 1 follow-up"} if on \
        else {"legal_consult_duration": "", "legal_consult_call_type": "", "legal_consult_follow_up": ""}
    r = STATE["admin"].put(f"{BASE_URL}/api/admin/addon-pricing", json={"legal_consult_cost_inr": 1500, **v})
    assert r.status_code == 200, r.text


def _book(s, key, date=None, topic="Contract review", files=None, **kw):
    d = date or (datetime.now(IST).date() + timedelta(days=2)).isoformat()
    data = {"topic": topic, "description": "TEST need help", "preferred_date": d, "preferred_time": "Morning",
            "language": "Hindi", "phone": STATE["artist"]["phone"], "idem_key": key, **kw}
    return s.post(f"{BASE_URL}/api/legal-consult/bookings", data=data, files=files)


# ---------- LAWYER ----------
class TestLawyer:
    def test_offer_closed(self):
        _set_includes(False)
        r = STATE["a"].get(f"{BASE_URL}/api/legal-consult/offer")
        assert r.status_code == 200
        d = r.json()
        assert d["credits"] == 17 and d["available"] is True and d["bookable"] is False
        assert _book(STATE["a"], "k0").status_code == 409

    def test_offer_open_and_validation(self):
        _set_includes(True)
        d = STATE["a"].get(f"{BASE_URL}/api/legal-consult/offer").json()
        assert d["bookable"] is True and d["includes"]["duration"] == "TEST 30 min"
        _setw(STATE["artist"]["id"], 100, 0)
        today = datetime.now(IST).date()
        assert _book(STATE["a"], "v1", date=today.isoformat()).status_code == 400
        assert _book(STATE["a"], "v2", date=(today + timedelta(days=15)).isoformat()).status_code == 400
        assert _book(STATE["a"], "v3", topic="Bogus").status_code == 400
        assert _book(STATE["a"], "v4", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 400
        big = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 10)
        assert _book(STATE["a"], "v5", files={"file": ("big.pdf", big, "application/pdf")}).status_code == 400
        assert _wallet(STATE["artist"]["id"]) == (100, 0)

    def test_book_with_pdf_and_idempotent(self):
        from pypdf import PdfWriter
        w = PdfWriter()
        w.add_blank_page(100, 100)
        w.add_metadata({"/Author": "SecretAuthor", "/Title": "SecretTitle"})
        buf = io.BytesIO()
        w.write(buf)
        _setw(STATE["artist"]["id"], 100, 10)
        r1 = _book(STATE["a"], "idem-A", files={"file": ("contract.pdf", buf.getvalue(), "application/pdf")})
        assert r1.status_code == 200, r1.text
        r2 = _book(STATE["a"], "idem-A", files={"file": ("contract.pdf", buf.getvalue(), "application/pdf")})
        assert r2.status_code == 200 and r2.json()["id"] == r1.json()["id"]
        assert r1.json()["status"] == "requested" and r1.json()["credits_charged"] == 17
        assert db.legal_consultations.count_documents({"artist_id": STATE["artist"]["id"], "idem_key": "idem-A"}) == 1
        # referral first (legal not blocked): 10 referral + 7 purchased
        assert _wallet(STATE["artist"]["id"]) == (93, 0)
        STATE["lc1"] = r1.json()["id"]
        mine = STATE["a"].get(f"{BASE_URL}/api/legal-consult/bookings").json()
        assert any(x["id"] == STATE["lc1"] and x["document_name"] == "contract.pdf" for x in mine)

    def test_book_docx(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<w:document/>")
            z.writestr("docProps/core.xml", "<cp:coreProperties><dc:creator>SecretAuthor</dc:creator></cp:coreProperties>")
        r = _book(STATE["a"], "idem-B", files={"file": ("nda.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
        assert r.status_code == 200, r.text
        STATE["lc2"] = r.json()["id"]
        assert _wallet(STATE["artist"]["id"]) == (76, 0)

    def test_admin_flow_and_document_acl(self):
        adm, mgr = STATE["admin"], STATE["m"]
        lst = adm.get(f"{BASE_URL}/api/admin/legal-consults").json()
        assert any(x["id"] == STATE["lc1"] for x in lst["items"])
        # manager can list but not download unassigned doc
        assert mgr.get(f"{BASE_URL}/api/admin/legal-consults").status_code == 200
        assert mgr.get(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/document").status_code == 403
        # owner download: metadata stripped
        r = adm.get(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/document")
        assert r.status_code == 200
        from pypdf import PdfReader
        meta = PdfReader(io.BytesIO(r.content)).metadata or {}
        assert not meta.get("/Author") and not meta.get("/Title"), meta
        r = adm.get(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc2']}/document")
        assert r.status_code == 200
        core = zipfile.ZipFile(io.BytesIO(r.content)).read("docProps/core.xml").decode()
        assert "SecretAuthor" not in core
        # assign manager -> manager can download
        assert adm.patch(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}", json={"assignee_id": STATE["mgr"]["id"], "note": "TEST note"}).status_code == 200
        assert mgr.get(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/document").status_code == 200
        d = db.legal_consultations.find_one({"id": STATE["lc1"]})
        assert d["assignee_id"] == STATE["mgr"]["id"] and d["notes"][0]["text"] == "TEST note"
        # complete before confirm -> 409
        assert adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/complete").status_code == 409
        day = (datetime.now(IST).date() + timedelta(days=3)).isoformat()
        assert adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/confirm", json={"date": day, "time": "11:00 AM"}).status_code == 200
        mine = {x["id"]: x for x in STATE["a"].get(f"{BASE_URL}/api/legal-consult/bookings").json()}
        assert mine[STATE["lc1"]]["status"] == "confirmed" and mine[STATE["lc1"]]["confirmed_time"] == "11:00 AM"
        assert adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc1']}/complete").status_code == 200
        # cancel-refund on lc2
        assert adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc2']}/cancel-refund", json={"reason": " "}).status_code == 400
        before = _wallet(STATE["artist"]["id"])
        r = adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc2']}/cancel-refund", json={"reason": "TEST lawyer unavailable"})
        assert r.status_code == 200 and r.json()["refunded"] == 17
        assert _wallet(STATE["artist"]["id"]) == (before[0] + 17, before[1])
        assert adm.post(f"{BASE_URL}/api/admin/legal-consults/{STATE['lc2']}/cancel-refund", json={"reason": "again"}).status_code == 409
        mine = {x["id"]: x for x in STATE["a"].get(f"{BASE_URL}/api/legal-consult/bookings").json()}
        assert mine[STATE["lc2"]]["status"] == "cancelled_refunded" and mine[STATE["lc2"]]["cancel_reason"] == "TEST lawyer unavailable"

    def test_refund_same_bucket_referral(self):
        _setw(STATE["artist"]["id"], 0, 20)
        r = _book(STATE["a"], "idem-C")
        assert r.status_code == 200
        assert _wallet(STATE["artist"]["id"]) == (0, 3)
        assert STATE["admin"].post(f"{BASE_URL}/api/admin/legal-consults/{r.json()['id']}/cancel-refund", json={"reason": "TEST"}).status_code == 200
        assert _wallet(STATE["artist"]["id"]) == (0, 20)

    def test_cron_and_overdue(self):
        import time
        assert requests.post(f"{BASE_URL}/api/cron/legal-consults").status_code == 401
        assert requests.post(f"{BASE_URL}/api/cron/legal-consults", headers={"Authorization": "Bearer wrong"}).status_code == 401
        r = _book(STATE["a"], "idem-D")
        cid = r.json()["id"]
        old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
        db.legal_consultations.update_one({"id": cid}, {"$set": {"created_at": old}})
        lst = STATE["admin"].get(f"{BASE_URL}/api/admin/legal-consults").json()["items"]
        assert next(x for x in lst if x["id"] == cid)["overdue"] is True
        r = requests.post(f"{BASE_URL}/api/cron/legal-consults", headers={"Authorization": f"Bearer {ENV['WEBHOOK_CRON_SECRET']}"})
        assert r.status_code == 200
        time.sleep(3)
        assert db.legal_consultations.find_one({"id": cid}).get("overdue_flagged_at")
        assert requests.post(f"{BASE_URL}/api/cron/referral-expiry", headers={"Authorization": f"Bearer {ENV['WEBHOOK_CRON_SECRET']}"}).status_code == 200
        _set_includes(False)


# ---------- BUSINESS ----------
class TestBusiness:
    def _payload(self, **kw):
        return {"company_name": "TEST_Co", "contact_person": "TEST Person", "phone": STATE["biz"]["phone"],
                "email": STATE["biz"]["email"], "planning": "Multi-artist campaign", "details": "TEST details",
                "budget": "₹1–5 lakh", "live_date": "2026-12-01", **kw}

    def test_non_business_403(self):
        assert STATE["a"].post(f"{BASE_URL}/api/business/enquiries", json=self._payload()).status_code == 403

    def test_talk_and_proposal(self):
        b = STATE["b"]
        r1 = b.post(f"{BASE_URL}/api/business/enquiries", json=self._payload())
        assert r1.status_code == 200, r1.text
        assert b.post(f"{BASE_URL}/api/business/enquiries", json=self._payload(planning="Custom proposal")).status_code == 400
        r2 = b.post(f"{BASE_URL}/api/business/enquiries", json=self._payload(planning="Custom proposal", source="custom_proposal"))
        assert r2.status_code == 200
        items = {x["id"]: x for x in STATE["admin"].get(f"{BASE_URL}/api/admin/business-enquiries").json()["items"]}
        assert items[r1.json()["id"]]["is_proposal"] is False and items[r2.json()["id"]]["is_proposal"] is True
        eid = r1.json()["id"]
        r = STATE["admin"].patch(f"{BASE_URL}/api/admin/business-enquiries/{eid}",
                                 json={"status": "Contacted", "assignee_id": STATE["mgr"]["id"], "note": "TEST called"})
        assert r.status_code == 200
        assert STATE["admin"].patch(f"{BASE_URL}/api/admin/business-enquiries/{eid}", json={"status": "Bogus"}).status_code == 400
        d = db.business_enquiries.find_one({"id": eid})
        assert d["status"] == "Contacted" and d["assignee_id"] == STATE["mgr"]["id"] and d["notes"][0]["text"] == "TEST called"
        assert STATE["m"].get(f"{BASE_URL}/api/admin/business-enquiries").status_code == 200


# ---------- REFERRAL TWO-BUCKET ----------
class TestReferralWallet:
    def _brief(self):
        return {"song_name": "TEST song", "artist_instagram": "@test", "instagram_song_link": "https://instagram.com/reel/x"}

    def test_influencer_blocked_on_referral(self):
        aid = STATE["artist"]["id"]
        _setw(aid, 0, 50)
        assert len(STATE["infl"]) == 5
        p = STATE["a"].post(f"{BASE_URL}/api/wallet/split-preview", json={"influencer_ids": STATE["infl"]}).json()
        assert p["ok"] is False and p["referral"] == 0 and p["restricted"] == p["influencers"]
        r = STATE["a"].post(f"{BASE_URL}/api/campaigns", json={"influencer_ids": STATE["infl"], "brief": self._brief()})
        assert r.status_code == 402, r.text
        assert "Referral credits cannot be used for Influencer Marketing" in r.json()["detail"]
        assert _wallet(aid) == (0, 50)

    def test_pages_referral_first(self):
        aid = STATE["artist"]["id"]
        _setw(aid, 100, 40)
        r = STATE["a"].post(f"{BASE_URL}/api/campaigns", json={"page_package_ids": [STATE["pkg"]], "brief": self._brief()})
        assert r.status_code == 200, r.text
        c = db.campaigns.find_one({"id": r.json()["campaign_id"]})
        assert c["paid_split"]["referral"] == 40 and c["paid_split"]["purchased"] == c["total_credits"] - 40
        assert _wallet(aid) == (100 - (c["total_credits"] - 40), 0)

    def test_mixed_cart_and_refund(self):
        aid = STATE["artist"]["id"]
        _setw(aid, 1000, 30)
        body = {"influencer_ids": STATE["infl"], "page_package_ids": [STATE["pkg"]]}
        p = STATE["a"].post(f"{BASE_URL}/api/wallet/split-preview", json=body).json()
        assert p["restricted"] == p["influencers"] and p["flexible"] == p["pages"] and p["referral"] == min(30, p["pages"])
        r = STATE["a"].post(f"{BASE_URL}/api/campaigns", json={**body, "brief": self._brief()})
        assert r.status_code == 200, r.text
        cid = r.json()["campaign_id"]
        c = db.campaigns.find_one({"id": cid})
        assert c["paid_split"] == {"referral": p["referral"], "purchased": p["purchased"]}
        assert _wallet(aid) == (1000 - p["purchased"], 30 - p["referral"])
        r = STATE["admin"].post(f"{BASE_URL}/api/admin/campaigns/{cid}/refund", json={"reason": "TEST refund"})
        assert r.status_code == 200
        assert _wallet(aid) == (1000, 30)
        assert STATE["admin"].post(f"{BASE_URL}/api/admin/campaigns/{cid}/refund", json={"reason": "TEST again"}).status_code == 400

    def test_referral_pending_then_earned(self):
        import asyncio
        import sys
        ref, fr = STATE["artist"], STATE["friend"]
        _setw(ref["id"], 0, 0)
        db.referrals.insert_one({"id": "TEST_ref_" + uuid.uuid4().hex[:6], "code": "TESTCODE", "referrer_id": ref["id"],
                                 "referrer_name": ref["name"], "referrer_email": ref["email"], "referred_id": fr["id"],
                                 "referred_name": fr["name"], "referred_first_name": "TEST", "referred_email": fr["email"],
                                 "referred_email_norm": fr["email"], "status": "signed_up", "flags": [], "welcome_credits": 5,
                                 "referrer_credits": 50, "welcome_paid": False, "referrer_paid": False, "purchased": False,
                                 "created_at": datetime.now(timezone.utc).isoformat()})
        me = STATE["a"].get(f"{BASE_URL}/api/referrals/me").json()
        txt = str(me)
        assert "Pending — your friend has not bought credits yet" in txt, txt[:500]
        assert _wallet(ref["id"]) == (0, 0)
        sys.path.insert(0, "/app/backend")
        from motor.motor_asyncio import AsyncIOMotorClient
        import referral_routes

        async def go():
            adb = AsyncIOMotorClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
            import notifications
            notifications.init(adb, lambda: str(uuid.uuid4()), lambda: datetime.now(timezone.utc).isoformat())
            refs = referral_routes.Referrals(adb, lambda: str(uuid.uuid4()), lambda: datetime.now(timezone.utc).isoformat())
            await refs.on_purchase(fr["id"], "TEST_session")
        asyncio.run(go())
        assert _wallet(ref["id"]) == (0, 50)
        me = STATE["a"].get(f"{BASE_URL}/api/referrals/me").json()
        assert "Earned" in str(me)

    def test_admin_settings_and_account(self):
        adm = STATE["admin"]
        cur = adm.get(f"{BASE_URL}/api/admin/referrals/settings").json()
        assert cur.get("blocked_services") == ["influencer_marketing"] and cur.get("expiry_enabled") is False
        bad = {**cur, "expiry_enabled": True, "expiry_days": None}
        bad.pop("updated_at", None); bad.pop("updated_by", None); bad.pop("id", None)
        assert adm.put(f"{BASE_URL}/api/admin/referrals/settings", json=bad).status_code == 400
        acc = adm.get(f"{BASE_URL}/api/admin/referrals/account", params={"email": STATE["artist"]["email"]})
        assert acc.status_code == 200
        STATE["acc"] = acc.json()
        print("ACCOUNT KEYS", list(acc.json().keys()))
