# Iteration 51: retest of iteration-50 fixes (UK -> GB mapping, enterprise phone prompt API, draft channel_id validation, no phone flag on profile save) + quick regression
import uuid
import pytest, requests
from test_iteration50_phone_channel_booking import API, PW, ADMIN, MIN_MSG, C, db, login, mk_user, mk_creator, now
from phone_util import phone_error, parse_phone

S = {}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    db.users.delete_many({"id": {"$in": C["users"]}})
    db.influencers.delete_many({"id": {"$in": C["infs"]}})
    db.campaigns.delete_many({"artist_id": {"$in": C["users"]}})
    for col in ("campaign_assignments", "campaign_drafts"):
        db[col].delete_many({"creator_user_id": {"$in": C["users"]}})
    for col, k in (("artist_wallets", "user_id"), ("credit_transactions", "user_id"), ("creator_profile_log", "creator_id"),
                   ("notifications", "user_id"), ("creator_reliability", "creator_id")):
        db[col].delete_many({k: {"$in": C["users"]}})


# FIX 1: UK numbers stored as GB
class TestUKMapping:
    def test_util(self):
        assert parse_phone("+447911123456") == ("+447911123456", "GB")
        assert parse_phone("7911123456", "+44")[1] == "GB"
        assert parse_phone("+12015550123")[1] == "US"
        assert "UK" in phone_error("+447911") and "US" in phone_error("+1201")

    def test_creator_profile_gb(self):
        cid, email = mk_user("uk", "creator")
        s = login(email, PW)
        r = s.put(f"{API}/creator/my-profile", json={"phone": "+447911123456"})
        assert r.status_code == 200, r.text
        assert db.users.find_one({"id": cid})["phone_country"] == "GB"
        assert s.get(f"{API}/creator/my-profile").json()["phone"] == "+447911123456"

    def test_me_phone_gb(self):
        cid, email = mk_user("ukme", "artist", phone="", phone_needs_update=True)
        s = login(email, PW)
        r = s.put(f"{API}/me/phone", json={"phone": "+447911123456"})
        assert r.status_code == 200, r.text
        u = db.users.find_one({"id": cid})
        assert u["phone_country"] == "GB" and u["phone_needs_update"] is False

    def test_errors(self):
        cid, email = mk_user("uker", "creator")
        s = login(email, PW)
        r = s.put(f"{API}/creator/my-profile", json={"phone": "+447911"})
        assert r.status_code == 400 and "valid UK mobile number" in r.text
        r = s.put(f"{API}/creator/my-profile", json={"phone": "+1201"})
        assert r.status_code == 400 and "valid US mobile number" in r.text
        r = s.put(f"{API}/creator/my-profile", json={"phone": "+9112345"})
        assert r.status_code == 400 and "valid Indian mobile number" in r.text


# FIX 3 (API part): enterprise phone prompt
class TestEnterprisePhone:
    def test_enterprise_me_phone(self):
        eid, email = mk_user("ent", "enterprise", phone="", phone_needs_update=True)
        s = login(email, PW)
        me = s.get(f"{API}/auth/me").json()
        flag = me.get("phone_needs_update", (me.get("user") or {}).get("phone_needs_update"))
        assert flag is True, me
        r = s.put(f"{API}/me/phone", json={"phone": "+919876543210"})
        assert r.status_code == 200, r.text
        me = s.get(f"{API}/auth/me").json()
        assert not me.get("phone_needs_update", (me.get("user") or {}).get("phone_needs_update"))


# FIX 5: profile save without phone does not flag
class TestNoPhoneFlag:
    def test_profile_save_no_phone(self):
        cid, email = mk_user("nophone", "creator")
        s = login(email, PW)
        r = s.put(f"{API}/creator/my-profile", json={"phone": "", "bio": "TEST bio", "city": "Pune"})
        assert r.status_code == 200, r.text
        u = db.users.find_one({"id": cid})
        assert not u.get("phone_needs_update"), u.get("phone_needs_update")
        assert db.creator_profile_log.count_documents({"creator_id": cid, "field": "phone"}) == 0
        assert list(db.creator_profile_log.find({"creator_id": cid}, {"_id": 0}))  # bio/city logged

    def test_profile_save_same_phone(self):
        cid, email = mk_user("samephone", "creator", phone="+919876543210", phone_country="IN")
        s = login(email, PW)
        r = s.put(f"{API}/creator/my-profile", json={"phone": "+91 98765 43210", "city": "Delhi"})
        assert r.status_code == 200
        assert not db.users.find_one({"id": cid}).get("phone_needs_update")
        assert db.creator_profile_log.count_documents({"creator_id": cid, "field": "phone"}) == 0


# FIX 4: draft channel validation + regression min distinct
class TestDraftChannel:
    def test_01_setup(self):
        chs = [{"id": "ig", "platform": "Instagram", "handle": "t51", "url": "", "followers": 50000, "bookable": True, "handle_history": []},
               {"id": "yt_" + uuid.uuid4().hex[:6], "platform": "YouTube", "handle": "t51yt", "url": "", "followers": 90000, "bookable": False, "handle_history": []}]
        cid, inf, email = mk_creator("m51", 6500.0, channels=chs)
        S.update(cid=cid, inf=inf, email=email, yt=chs[1]["id"])
        adm = login(*ADMIN)
        assert adm.put(f"{API}/admin/creators/{cid}/channels/{S['yt']}", json={"bookable": True, "rate_inr": 13000}).status_code == 200
        artist, aemail = mk_user("a51", "artist")
        db.artist_wallets.insert_one({"user_id": artist, "purchased_credits": 100000, "bonus_credits": 0})
        a = login(aemail, PW)
        others = [mk_creator(f"o51{i}", 5000.0) for i in range(4)]
        brief = {"song_name": "TEST_Song51", "artist_instagram": "t", "genre": "Pop"}
        ids3 = [inf] + [o[1] for o in others[:3]]
        r = a.post(f"{API}/campaigns", json={"influencer_ids": ids3, "channel_picks": {inf: ["ig", S["yt"]]}, "brief": brief})
        assert r.status_code == 400 and MIN_MSG in r.text, r.text
        r = a.post(f"{API}/campaigns", json={"influencer_ids": [inf] + [o[1] for o in others], "channel_picks": {inf: ["ig", S["yt"]]}, "brief": brief})
        assert r.status_code == 200, r.text
        S["camp"] = r.json()["campaign_id"]
        S["other_email"] = others[0][2]
        s = login(email, PW)
        S["c"] = s
        assert s.post(f"{API}/creator/campaigns/{S['camp']}/accept").status_code == 200

    def test_02_bogus_channel(self):
        r = S["c"].post(f"{API}/creator/campaign-drafts", json={"campaign_id": S["camp"], "channel_id": "bogus", "media_url": "https://example.com/a.mp4"})
        assert r.status_code == 400 and "You aren't booked on that channel for this campaign." in r.text, r.text
        assert db.campaign_drafts.count_documents({"campaign_id": S["camp"], "channel_id": "bogus"}) == 0

    def test_03_omitted_channel(self):
        r = S["c"].post(f"{API}/creator/campaign-drafts", json={"campaign_id": S["camp"], "media_url": "https://example.com/a.mp4"})
        assert r.status_code == 400 and "Pick which channel" in r.text, r.text

    def test_04_valid_channel(self):
        r = S["c"].post(f"{API}/creator/campaign-drafts", json={"campaign_id": S["camp"], "channel_id": "ig", "media_url": "https://example.com/a.mp4"})
        assert r.status_code == 200, r.text
        d = db.campaign_drafts.find_one({"id": r.json()["id"]})
        assert d["channel_id"] == "ig" and d["channel_platform"] == "Instagram"

    def test_05_single_booking_omitted_ok(self):
        s = login(S["other_email"], PW)
        assert s.post(f"{API}/creator/campaigns/{S['camp']}/accept").status_code == 200
        r = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": S["camp"], "channel_id": "bogus", "media_url": "https://example.com/b.mp4"})
        assert r.status_code == 400, r.text
        r = s.post(f"{API}/creator/campaign-drafts", json={"campaign_id": S["camp"], "media_url": "https://example.com/b.mp4"})
        assert r.status_code == 200, r.text
