# Iteration 64: Admin People restructure — creators list, add/edit card, signup linking, duplicates, accounts, resolver, search, privacy
import os
import random
import uuid

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
BASE_URL = BASE_URL.rstrip("/")


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
TAG = uuid.uuid4().hex[:6]
PRIVATE = ("contact_phone", "contact_email", "internal_notes", "creator_type", "rate_local", "rate_local_currency", "source")
CREATED = {"cards": [], "users": []}


def rnd_phone():
    return "+9198" + "".join(random.choice("0123456789") for _ in range(8))


@pytest.fixture(scope="module")
def H():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"})
    if r.status_code != 200:
        pytest.skip("admin login failed")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = CREATED["cards"] + CREATED["users"]
    mdb.influencers.delete_many({"id": {"$in": CREATED["cards"]}})
    mdb.users.delete_many({"id": {"$in": CREATED["users"]}})
    for col in ("rate_change_requests",):
        mdb[col].delete_many({"creator_id": {"$in": CREATED["users"]}})
    for col in ("creator_wallets", "artist_wallets", "wallets"):
        mdb[col].delete_many({"user_id": {"$in": CREATED["users"]}})
    mdb.people_log.delete_many({"keys": {"$in": ids}})
    mdb.creator_dup_dismissals.delete_many({"pair": {"$regex": "|".join(ids) or "^$"}})
    mdb.legal_acceptances.delete_many({"user_id": {"$in": CREATED["users"]}})


def card_payload(**kw):
    p = {"name": f"TEST_Card {TAG}", "instagram": f"test_it64_{TAG}_{random.randint(1000, 9999)}", "phone": rnd_phone(),
         "email": f"test_it64_{TAG}_{random.randint(1000, 9999)}@example.com", "country": "IN", "city": "Mohali",
         "content_languages": ["Punjabi"], "content_types": ["Music"], "followers": 12000, "avg_views": 3000, "posts": 40,
         "rate_amount": 1500, "bio": "test", "availability": "available", "photo_url": "/api/files/profile-photos/test.jpg"}
    p.update(kw)
    return p


def create_card(H, **kw):
    p = card_payload(**kw)
    r = requests.post(f"{BASE_URL}/api/admin/people/creators", json=p, headers=H)
    assert r.status_code == 200, r.text
    CREATED["cards"].append(r.json()["id"])
    return r.json()["id"], p


def register_creator(instagram, phone, email):
    body = {"path": "creator", "terms_accepted": True, "name": f"TEST_Signup {TAG}", "phone": phone, "country": "IN", "city": "Delhi",
            "email": email, "password": "Test@12345", "instagram": instagram, "follower_range": "10K–50K", "content_types": ["Music"],
            "audience_region": "Punjab", "rate_amount": "2000", "profile_photo": "/api/files/profile-photos/test.jpg", "content_languages": ["Punjabi"]}
    r = requests.post(f"{BASE_URL}/api/auth/v2/register", json=body)
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    CREATED["users"].append(u["id"])
    return u


def rows(H):
    r = requests.get(f"{BASE_URL}/api/admin/people/creators", headers=H)
    assert r.status_code == 200
    return r.json()


# --- Creators list
class TestCreatorsList:
    def test_list_counts(self, H):
        d = rows(H)
        assert d["counts"]["all"] == len(d["rows"])
        assert d["counts"]["all"] >= 64
        assert sum(d["counts"][s] for s in ("live", "managed", "pending", "not_taking_work", "declined")) == d["counts"]["all"]
        r0 = d["rows"][0]
        for k in ("key", "card_id", "account_id", "state", "state_label", "duplicates", "phone_fix", "no_photo"):
            assert k in r0

    def test_quote_currency(self, H):
        q = requests.get(f"{BASE_URL}/api/admin/people/quote", params={"amount": 100, "country": "GB"}, headers=H).json()
        assert q["currency"] == "GBP" and q["inr"] > 100 and q["credits"]
        q2 = requests.get(f"{BASE_URL}/api/admin/people/quote", params={"amount": 1000, "country": "IN"}, headers=H).json()
        assert q2["currency"] == "INR" and q2["inr"] == 1000

    def test_requires_admin(self):
        assert requests.get(f"{BASE_URL}/api/admin/people/creators").status_code in (401, 403)


# --- Add / edit creator card
class TestCardCRUD:
    def test_validation(self, H):
        u = f"{BASE_URL}/api/admin/people/creators"
        assert requests.post(u, json=card_payload(photo_url=""), headers=H).status_code == 400
        assert requests.post(u, json=card_payload(content_types=[]), headers=H).status_code == 400
        assert requests.post(u, json=card_payload(rate_amount=0), headers=H).status_code == 400
        assert requests.post(u, json=card_payload(phone="+91123"), headers=H).status_code == 400
        r = requests.post(u, json=card_payload(instagram="test_managed_one"), headers=H)
        assert r.status_code == 409 and "Same Instagram handle as" in r.json()["detail"]
        r = requests.post(u, json=card_payload(phone="+919779292989"), headers=H)
        assert r.status_code == 409 and "phone" in r.json()["detail"]

    def test_create_edit_history(self, H):
        cid, p = create_card(H, country="GB", phone="", rate_amount=100)
        rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", params={"card": cid}, headers=H).json()
        assert rec["row"]["state"] == "managed"
        assert rec["card"]["rate_local_currency"] == "GBP" and rec["card"]["cost_inr"] > 100
        assert rec["rate"]["currency"] == "GBP" and abs(rec["rate"]["local"] - 100) < 0.5
        assert any(h["field"] == "created" for h in rec["history"])
        old_f = rec["card"]["followers_updated_at"]
        e = requests.put(f"{BASE_URL}/api/admin/people/creators/card/{cid}", json={**p, "city": "London", "followers": 55555, "rate_amount": 150}, headers=H)
        assert e.status_code == 200, e.text
        assert {"city", "followers", "cost_inr"} <= set(e.json()["changed"])
        rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", params={"card": cid}, headers=H).json()
        assert rec["card"]["city"] == "London" and rec["card"]["followers"] == 55555 and rec["card"]["rate_local"] == 150
        assert rec["card"]["followers_updated_at"] >= old_f
        f = [h for h in rec["history"] if h["field"] == "followers"]
        assert f and f[0]["old"] == 12000 and f[0]["new"] == 55555 and f[0]["by"]
        # edit keeping own IG/phone is NOT a duplicate of itself
        assert requests.put(f"{BASE_URL}/api/admin/people/creators/card/{cid}", json={**p, "city": "London", "followers": 55555, "rate_amount": 150}, headers=H).json()["changed"] == []
        # availability with reason
        assert requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/availability", json={"status": "busy"}, headers=H).status_code == 400
        a = requests.post(f"{BASE_URL}/api/admin/people/creators/card/{cid}/availability", json={"status": "not_taking_work", "reason": "TEST holiday"}, headers=H)
        assert a.status_code == 200
        rec = requests.get(f"{BASE_URL}/api/admin/people/creators/record", params={"card": cid}, headers=H).json()
        assert rec["row"]["state"] == "not_taking_work"
        av = [h for h in rec["history"] if h["field"] == "availability"]
        assert av and av[0]["reason"] == "TEST holiday" and av[0]["new"] == "not_taking_work"
        assert rec["wallet"] is None and rec["bonuses"] == [] and rec["advances"] == []

    def test_edit_404(self, H):
        assert requests.put(f"{BASE_URL}/api/admin/people/creators/card/nope", json=card_payload(), headers=H).status_code == 404


# --- Public influencer API privacy
class TestPublicPrivacy:
    def test_private_fields_hidden(self, H):
        cid, _ = create_card(H)
        lst = requests.get(f"{BASE_URL}/api/influencers").json()
        items = lst if isinstance(lst, list) else (lst.get("items") or lst.get("influencers") or lst.get("rows") or [])
        assert items, f"unexpected list shape {str(lst)[:200]}"
        for it in items:
            for k in PRIVATE:
                assert k not in it, f"{k} leaked in list"
        one = requests.get(f"{BASE_URL}/api/influencers/{cid}")
        assert one.status_code == 200, one.text
        for k in PRIVATE:
            assert k not in one.json(), f"{k} leaked in detail"


# --- Signup linking + duplicate detection
class TestSignupLinkAndDuplicates:
    def test_signup_links_to_card_by_instagram(self, H):
        before = rows(H)["counts"]["all"]
        cid, p = create_card(H)
        u = register_creator("@" + p["instagram"].upper(), rnd_phone(), f"test_it64_sig_{TAG}@example.com")
        card = mdb.influencers.find_one({"id": cid})
        assert card["creator_user_id"] == u["id"]
        assert mdb.users.find_one({"id": u["id"]})["linked_card_id"] == cid
        rcr = mdb.rate_change_requests.find_one({"creator_id": u["id"], "kind": "signup"})
        assert rcr and rcr.get("is_update") is True
        assert mdb.influencers.count_documents({"handle": {"$regex": f"^{p['instagram']}$", "$options": "i"}}) == 1
        d = rows(H)
        assert d["counts"]["all"] == before + 1
        mine = [x for x in d["rows"] if x["card_id"] == cid or x["account_id"] == u["id"]]
        assert len(mine) == 1 and mine[0]["state"] == "pending" and mine[0]["update"] is True
        # resolver: user id -> card record
        res = requests.get(f"{BASE_URL}/api/admin/people/resolve/{u['id']}", headers=H).json()
        assert res["path"] == f"/admin/creators/record?card={cid}"

    def test_phone_duplicate_not_same_then_link(self, H):
        ph = rnd_phone()
        cid, p = create_card(H, phone=ph)
        u = register_creator(f"test_it64_other_{TAG}", ph, f"test_it64_dup_{TAG}@example.com")
        d = rows(H)
        c_row = next(x for x in d["rows"] if x["card_id"] == cid)
        a_row = next(x for x in d["rows"] if x["account_id"] == u["id"])
        assert c_row["duplicates"] and c_row["duplicates"][0]["on"] == ["phone"] and c_row["duplicates"][0]["can_link"] is True
        assert a_row["duplicates"][0]["key"] == c_row["key"]
        # Not the same person
        r = requests.post(f"{BASE_URL}/api/admin/people/creators/not-duplicate", json={"a": c_row["key"], "b": a_row["key"]}, headers=H)
        assert r.status_code == 200
        for _ in range(2):
            d = rows(H)
            assert next(x for x in d["rows"] if x["card_id"] == cid)["duplicates"] == []
        # remove dismissal and link them
        mdb.creator_dup_dismissals.delete_many({"pair": "|".join(sorted([c_row["key"], a_row["key"]]))})
        r = requests.post(f"{BASE_URL}/api/admin/people/creators/link", json={"card_id": cid, "user_id": u["id"]}, headers=H)
        assert r.status_code == 200, r.text
        d = rows(H)
        mine = [x for x in d["rows"] if x["card_id"] == cid or x["account_id"] == u["id"]]
        assert len(mine) == 1 and mine[0]["duplicates"] == []
        assert requests.post(f"{BASE_URL}/api/admin/people/creators/link", json={"card_id": cid, "user_id": u["id"]}, headers=H).status_code == 400

    def test_not_duplicate_bad_key(self, H):
        r = requests.post(f"{BASE_URL}/api/admin/people/creators/not-duplicate", json={"a": "bad", "b": "worse"}, headers=H)
        assert r.status_code in (400, 422), f"bad keys gave {r.status_code}"


# --- Accounts split, type endpoint, records
class TestAccounts:
    def test_counts_sum(self, H):
        c = requests.get(f"{BASE_URL}/api/admin/people/accounts?kind=all", headers=H).json()["counts"]
        assert sum(v for k, v in c.items() if k != "total") == c["total"]
        assert c["total"] == mdb.users.count_documents({})

    def test_type_endpoint_on_test_account(self, H):
        aid = "TEST_" + uuid.uuid4().hex
        mdb.users.insert_one({"id": aid, "email": f"test_it64_unc_{TAG}@example.com", "name": "TEST_Unclassified", "role": "artist",
                              "pending_completion": True, "created_at": "2026-01-01T00:00:00+00:00"})
        CREATED["users"].append(aid)
        rws = requests.get(f"{BASE_URL}/api/admin/people/accounts?kind=unclassified", headers=H).json()["rows"]
        assert any(x["id"] == aid for x in rws)
        assert requests.post(f"{BASE_URL}/api/admin/people/accounts/{aid}/type", json={"type": "bogus"}, headers=H).status_code == 400
        assert requests.post(f"{BASE_URL}/api/admin/people/accounts/{aid}/type", json={"type": "business"}, headers=H).status_code == 200
        acc = requests.get(f"{BASE_URL}/api/admin/people/accounts/{aid}", headers=H).json()
        assert acc["account"]["kind"] == "business"
        for k in ("wallet", "transactions", "campaigns", "distribution", "expert_talks", "legal", "queries", "show_bookings", "invoices", "business_enquiries", "proposals", "history"):
            assert k in acc
        assert "password_hash" not in acc["account"]
        assert any(h["field"] == "account_type" for h in acc["history"])
        res = requests.get(f"{BASE_URL}/api/admin/people/resolve/{aid}", headers=H).json()
        assert res["path"] == f"/admin/people/account/{aid}"

    def test_type_admin_blocked(self, H):
        admin = mdb.users.find_one({"role": "admin"})
        # just check 404 without changing anything
        assert requests.post(f"{BASE_URL}/api/admin/people/accounts/{admin['id']}/type", json={"type": "bogus"}, headers=H).status_code == 404

    def test_team(self, H):
        t = requests.get(f"{BASE_URL}/api/admin/people/team", headers=H).json()
        assert t and all("password_hash" not in x for x in t)


# --- Resolver, talent record, search
class TestResolveSearch:
    def test_resolve_card_and_talent(self, H):
        card = mdb.influencers.find_one({"creator_user_id": {"$in": [None, ""]}, "name": {"$not": {"$regex": "^TEST"}}}) or mdb.influencers.find_one({})
        r = requests.get(f"{BASE_URL}/api/admin/people/resolve/{card['id']}", headers=H).json()
        assert r["path"] == f"/admin/creators/record?card={card['id']}"
        t = mdb.talent.find_one({})
        assert t
        assert requests.get(f"{BASE_URL}/api/admin/people/resolve/{t['id']}", headers=H).json()["path"] == f"/admin/talent/record/{t['id']}"
        tr = requests.get(f"{BASE_URL}/api/admin/people/talent/{t['id']}", headers=H).json()
        assert tr["talent"]["id"] == t["id"] and "enquiries" in tr
        assert requests.get(f"{BASE_URL}/api/admin/people/resolve/nope-xyz", headers=H).status_code == 404

    def test_search(self, H):
        s = requests.get(f"{BASE_URL}/api/admin/people/search", params={"q": "deep"}, headers=H).json()
        kinds = {x["kind"] for x in s}
        assert {"artist", "business", "creator"} <= kinds
        s2 = requests.get(f"{BASE_URL}/api/admin/people/search", params={"q": "9779"}, headers=H).json()
        assert len(s2) >= 3 and all(x["path"].startswith("/admin/") for x in s2)
        assert requests.get(f"{BASE_URL}/api/admin/people/search", params={"q": "d"}, headers=H).json() == []
