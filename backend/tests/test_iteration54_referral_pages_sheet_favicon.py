# Iteration 54: referral blocked on Influencer/Pages, Pages bundle Excel sheets, Manager view-only, favicons
import io
import os
import random
import uuid
from datetime import datetime, timezone

import bcrypt
import pytest
import requests
from openpyxl import Workbook, load_workbook
from PIL import Image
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
S = {"users": [], "pkgs": [], "svc": []}
BLOCK = "Referral credits cannot be used for Influencer Marketing or Pages."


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


def _setw(uid, p, b):
    db.artist_wallets.update_one({"user_id": uid}, {"$set": {"purchased_credits": p, "bonus_credits": b}})


def _wallet(uid):
    w = db.artist_wallets.find_one({"user_id": uid}) or {}
    return int(w.get("purchased_credits", 0)), int(w.get("bonus_credits", 0))


def xlsx(rows, headers=("Page Name", "Platform", "Handle or Link", "Followers", "Category")):
    wb = Workbook()
    ws = wb.active
    ws.append(list(headers))
    for r in rows:
        ws.append(list(r))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def rows(n, f=350000):
    return [(f"TEST_Page {i}", "Instagram", f"@testpage{i}", f, "Meme") for i in range(n)]


BRIEF = {"song_name": "TEST song", "artist_instagram": "@test", "instagram_song_link": "https://instagram.com/reel/x"}
XL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture(scope="module", autouse=True)
def setup():
    S["ref_before"] = db.settings.find_one({"id": "referral"}, {"_id": 0})
    S["artist"] = _mk_user("artist")
    S["mgr"] = _mk_user("mgr", role="admin", admin_role="manager")
    S["admin"] = _login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    S["a"] = _login(S["artist"]["email"])
    S["m"] = _login(S["mgr"]["email"])
    S["infl"] = [x["id"] for x in db.influencers.find({"status": "active", "cost_inr": {"$gt": 0, "$lte": 5000},
                                                        "availability": {"$ne": "not_taking_work"}}, {"id": 1}).limit(5)]
    svc = {"id": "TEST_svc_" + uuid.uuid4().hex[:6], "name": "TEST_Service pkg", "service_slug": "music_production", "cost_inr": 650,
           "instant_checkout_enabled": True, "status": "active"}
    db.service_packages.insert_one(dict(svc))
    S["svc"].append(svc["id"])
    yield
    ids = S["users"]
    for c in ("campaigns",):
        db[c].delete_many({"artist_id": {"$in": ids}})
    for c in ("service_orders", "credit_transactions", "notifications", "artist_wallets"):
        db[c].delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    pk = S["pkgs"] + [p["id"] for p in db.pages_packages.find({"title": {"$regex": "^TEST_"}}, {"id": 1})]
    db.pages_bundle_sheets.delete_many({"bundle_id": {"$in": pk}})
    db.pages_packages.delete_many({"id": {"$in": pk}})
    db.service_packages.delete_many({"id": {"$in": S["svc"]}})
    if S["ref_before"]:
        db.settings.replace_one({"id": "referral"}, S["ref_before"])


# ---------- REFERRAL ----------
class TestReferral:
    def test_wallet_labels(self):
        r = S["a"].get(f"{BASE_URL}/api/wallet")
        assert r.status_code == 200
        assert r.json()["referral_blocked_labels"] == ["Influencer Marketing", "Pages"]

    def test_settings_defaults(self):
        s = db.settings.find_one({"id": "referral"})
        assert s["blocked_services"] == ["influencer_marketing", "pages_network"] and s["new_user_credits"] == 0
        r = requests.get(f"{BASE_URL}/api/referral/validate", params={"code": "ZZZZ"})
        print("validate:", r.status_code, r.text[:200])


# ---------- BUNDLE EDITOR ----------
class TestBundleSheet:
    def test_credit_calc_bundle(self):
        r = S["admin"].post(f"{BASE_URL}/api/admin/credit-calc", json={"inr": 6000, "kind": "bundle"})
        if r.status_code == 404:
            r = S["admin"].post(f"{BASE_URL}/api/credit-calc", json={"inr": 6000, "kind": "bundle"})
        print("credit-calc", r.status_code, r.text[:200])
        assert r.status_code == 200 and r.json()["credits"] == 65

    def test_create_bundle(self):
        r = S["admin"].post(f"{BASE_URL}/api/admin/pages-packages", json={"title": "TEST_Bundle Sheet", "cost_inr": 6000, "published": True, "sort_order": 999})
        assert r.status_code == 200, r.text
        d = r.json()
        S["pid"] = d["id"]
        S["pkgs"].append(d["id"])
        assert d["num_pages"] == 0
        lst = S["admin"].get(f"{BASE_URL}/api/admin/pages-packages").json()
        me = next(x for x in lst if x["id"] == S["pid"])
        assert me["credits"] == 65 and me["cost_inr"] == 6000
        # hidden from artists with 0 pages
        assert all(x["id"] != S["pid"] for x in requests.get(f"{BASE_URL}/api/pages-packages").json())

    def _prev(self, s, body, name="t.xlsx", pid=None):
        return s.post(f"{BASE_URL}/api/admin/pages-packages/{pid or S['pid']}/sheet/preview", files={"file": (name, body, XL)})

    def test_upload_12_and_commit(self):
        r = self._prev(S["admin"], xlsx(rows(12)), "twelve.xlsx")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["page_count"] == 12 and d["rejected"] == [] and d["combined_followers"] == 12 * 350000
        c = S["admin"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/{d['sheet_id']}/commit")
        assert c.status_code == 200 and c.json()["page_count"] == 12
        S["sid12"] = d["sheet_id"]
        p = db.pages_packages.find_one({"id": S["pid"]})
        assert p["num_pages"] == 12 and p["combined_followers"] == 4200000

    def test_missing_followers_column(self):
        r = self._prev(S["admin"], xlsx(rows(3), headers=("Page Name", "Platform", "Handle or Link", "Category")))
        assert r.status_code == 400 and "Followers" in r.json()["detail"]

    def test_rejected_row(self):
        data = rows(4) + [("", "Instagram", "@x", 1000, "Meme"), ("TEST_NoFol", "Instagram", "@y", None, "Meme")]
        r = self._prev(S["admin"], xlsx(data))
        assert r.status_code == 200
        d = r.json()
        assert d["page_count"] == 4
        assert [x["row"] for x in d["rejected"]] == [6, 7]
        # do not commit; bundle unchanged
        assert db.pages_packages.find_one({"id": S["pid"]})["num_pages"] == 12

    def test_followers_formats(self):
        data = [("A", "IG", "@a", "1.2M", "x"), ("B", "IG", "@b", "250k", "x"), ("C", "IG", "@c", "1,500", "x"), ("D", "IG", "@d", "abc", "x")]
        d = self._prev(S["admin"], xlsx(data)).json()
        assert d["combined_followers"] == 1200000 + 250000 + 1500 and len(d["rejected"]) == 1

    def test_artist_card_public(self):
        lst = requests.get(f"{BASE_URL}/api/pages-packages").json()
        me = next(x for x in lst if x["id"] == S["pid"])
        assert me["num_pages"] == 12 and me["credits"] == 65 and me["combined_followers"] == 4200000
        assert "cost_inr" not in me and "rows" not in me
        assert "TEST_Page" not in str(lst) and "@testpage" not in str(lst)

    def test_reupload_5_history(self):
        d = self._prev(S["admin"], xlsx(rows(5, 100000)), "five.xlsx").json()
        assert S["admin"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/{d['sheet_id']}/commit").status_code == 200
        p = db.pages_packages.find_one({"id": S["pid"]})
        assert p["num_pages"] == 5 and p["combined_followers"] == 500000
        h = S["admin"].get(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheets").json()
        assert [x["filename"] for x in h][:2] == ["five.xlsx", "twelve.xlsx"]
        assert {x["status"] for x in h} == {"active", "replaced"}
        f = S["admin"].get(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheets/{S['sid12']}/file")
        assert f.status_code == 200 and load_workbook(io.BytesIO(f.content)).active.max_row == 13

    def test_sample_roundtrip(self):
        r = S["admin"].get(f"{BASE_URL}/api/admin/pages-packages/sample-sheet")
        assert r.status_code == 200 and "pages-bundle-sample.xlsx" in r.headers.get("content-disposition", "")
        ws = load_workbook(io.BytesIO(r.content)).active
        assert [c.value for c in ws[1]] == ["Page Name", "Platform", "Handle or Link", "Followers", "Category"] and ws.max_row == 3
        d = self._prev(S["admin"], r.content, "sample.xlsx").json()
        assert d["page_count"] == 2 and d["rejected"] == []
        assert S["admin"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/{d['sheet_id']}/commit").json()["page_count"] == 2
        # back to 12 for UI checks
        d = self._prev(S["admin"], xlsx(rows(12)), "twelve-again.xlsx").json()
        S["admin"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/{d['sheet_id']}/commit")

    def test_bad_file(self):
        r = self._prev(S["admin"], b"not an excel file", "x.xlsx")
        assert r.status_code == 400


# ---------- MANAGER ----------
class TestManager:
    def test_manager_view_only(self):
        m = S["m"]
        lst = m.get(f"{BASE_URL}/api/admin/pages-packages")
        assert lst.status_code == 200 and all("cost_inr" not in x for x in lst.json())
        assert m.post(f"{BASE_URL}/api/admin/pages-packages", json={"title": "TEST_mgr", "cost_inr": 100}).status_code == 403
        assert m.put(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}", json={"title": "TEST_hack"}).status_code == 403
        assert m.delete(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}").status_code == 403
        assert m.post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/preview", files={"file": ("a.xlsx", xlsx(rows(2)), XL)}).status_code == 403
        assert m.post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet/xyz/commit").status_code == 403
        assert db.pages_packages.find_one({"id": S["pid"]})["title"] == "TEST_Bundle Sheet"


# ---------- REFERRAL SPLIT ----------
class TestSplit:
    def test_pages_only_blocked(self):
        aid = S["artist"]["id"]
        _setw(aid, 0, 500)
        body = {"page_package_ids": [S["pid"]]}
        p = S["a"].post(f"{BASE_URL}/api/wallet/split-preview", json=body).json()
        assert p["restricted_label"] == "Pages" and p["referral"] == 0 and p["ok"] is False and p["restricted"] == 65
        assert p["block_message"] == BLOCK
        r = S["a"].post(f"{BASE_URL}/api/campaigns", json={**body, "brief": BRIEF})
        assert r.status_code == 402 and BLOCK in r.json()["detail"], r.text
        assert _wallet(aid) == (0, 500)

    def test_influencer_pages_blocked(self):
        if len(S["infl"]) < 5:
            pytest.skip("not enough influencers")
        body = {"influencer_ids": S["infl"], "page_package_ids": [S["pid"]]}
        p = S["a"].post(f"{BASE_URL}/api/wallet/split-preview", json=body).json()
        assert p["restricted_label"] == "Influencer Marketing and Pages" and p["referral"] == 0 and p["flexible"] == 0
        r = S["a"].post(f"{BASE_URL}/api/campaigns", json={**body, "brief": BRIEF})
        assert r.status_code == 402 and BLOCK in r.json()["detail"]

    def test_mixed_purchased(self):
        if len(S["infl"]) < 5:
            pytest.skip("not enough influencers")
        aid = S["artist"]["id"]
        _setw(aid, 2000, 500)
        body = {"influencer_ids": S["infl"], "page_package_ids": [S["pid"]]}
        r = S["a"].post(f"{BASE_URL}/api/campaigns", json={**body, "brief": BRIEF})
        assert r.status_code == 200, r.text
        c = db.campaigns.find_one({"id": r.json()["campaign_id"]})
        assert c["paid_split"]["referral"] == 0 and c["paid_split"]["purchased"] == c["total_credits"]
        assert _wallet(aid) == (2000 - c["total_credits"], 500)

    def test_service_order_uses_referral(self):
        aid = S["artist"]["id"]
        _setw(aid, 0, 500)
        r = S["a"].post(f"{BASE_URL}/api/artist/paid-services/checkout", json={"package_id": S["svc"][0]})
        assert r.status_code == 200, r.text
        n = r.json()["credits_charged"]
        assert _wallet(aid) == (0, 500 - n)
        o = db.service_orders.find_one({"id": r.json()["order_id"]})
        assert o["paid_split"] == {"referral": n, "purchased": 0}


# ---------- FAVICON ----------
class TestFavicon:
    @pytest.mark.parametrize("path,size", [("/favicon-16x16.png", 16), ("/favicon-32x32.png", 32), ("/apple-touch-icon.png", 180),
                                           ("/icon-192.png", 192), ("/icon-512.png", 512)])
    def test_png(self, path, size):
        r = requests.get(BASE_URL + path)
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG", r.headers.get("content-type")
        im = Image.open(io.BytesIO(r.content)).convert("RGBA")
        assert im.size == (size, size)
        if size >= 180:
            l, t, rr, b = im.getchannel("A").getbbox()
            print(path, "bbox", (l, t, rr, b), "margins", l / size, t / size, (size - rr) / size, (size - b) / size)
            assert abs(l - (size - rr)) <= 2 and abs(t - (size - b)) <= 2
            assert 0.07 <= l / size <= 0.13 and 0.07 <= t / size <= 0.13
            assert abs((rr - l) - (b - t)) <= 3

    def test_index_and_manifest(self):
        h = requests.get(BASE_URL + "/").text
        for s in ('href="/favicon-16x16.png"', 'href="/favicon-32x32.png"', 'href="/icon-192.png"', 'href="/apple-touch-icon.png"', 'rel="manifest"'):
            assert s in h.replace("%PUBLIC_URL%", ""), s
        m = requests.get(BASE_URL + "/manifest.json").json()
        srcs = {i["src"].lstrip("/"): i.get("sizes") for i in m["icons"]}
        assert srcs.get("icon-192.png") == "192x192" and srcs.get("icon-512.png") == "512x512"
