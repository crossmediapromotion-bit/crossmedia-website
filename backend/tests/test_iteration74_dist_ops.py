# Iter74: Distribution ops — release date rules, artwork validation, admin signed downloads, live_date, date-change requests, deadlines, fix-text
import hashlib
import io
import os
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone

import bcrypt
import pytest
import requests
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]
IST = timezone(timedelta(hours=5, minutes=30))
PW = "Test@12345"
CREATED = {"users": [], "rels": []}
TODAY = datetime.now(IST).date()


def _mk_user(tag):
    u = str(uuid.uuid4())
    email = f"test_it74_{tag.lower()}_{u[:6]}@example.com"
    MONGO.users.insert_one({"id": u, "email": email, "name": f"TEST_It74 {tag}", "role": "artist", "auth_provider": "email",
                            "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
                            "email_verified": True, "phone": "+919999999999", "city": "Pune"})
    CREATED["users"].append(u)
    return u, email


def login(email, pw=PW):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids, rels = CREATED["users"], CREATED["rels"]
    rels += [d["id"] for d in MONGO.free_service_requests.find({"artist_id": {"$in": ids}}, {"id": 1})]
    MONGO.dist_download_log.delete_many({"release_id": {"$in": rels}})
    MONGO.free_service_requests.delete_many({"id": {"$in": rels}})
    MONGO.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"message": {"$regex": "TEST_It74"}}, {"title": {"$regex": "TEST_It74"}}]})
    MONGO.notification_log.delete_many({"user_id": {"$in": ids}})
    MONGO.users.delete_many({"id": {"$in": ids}})


@pytest.fixture(scope="module")
def admin_h():
    return login(*ADMIN)


def _artist(tag):
    u, e = _mk_user(tag)
    return u, login(e)


def _body(**kw):
    b = {"song_title": "TEST_It74 tu mil gai", "release_type": "single", "primary_artist": "TEST_It74 mandeep tanda", "language": "Punjabi",
         "primary_genre": "Pop", "release_date": (TODAY + timedelta(days=10)).isoformat(), "confirm_rights": True,
         "singers": ["test singer"], "lyricists": ["a lyricist"], "composers": [], "music_directors": [], "label_name": "test label"}
    b.update(kw)
    return b


def _create(h, **kw):
    r = requests.post(f"{API}/artist/distribution/requests", json=_body(**kw), headers=h)
    assert r.status_code == 200, r.text
    CREATED["rels"].append(r.json()["id"])
    return r.json()["id"]


def _img(w, h, mode="RGB", fmt="PNG"):
    b = io.BytesIO()
    Image.new(mode, (w, h), (10, 20, 30) if mode == "RGB" else (0, 0, 0, 0) if mode != "CMYK" else (1, 2, 3, 4)).save(b, fmt)
    return b.getvalue()


WAV = b"RIFF" + (36 + 4000).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") \
      + (8000).to_bytes(4, "little") + (16000).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" \
      + (4000).to_bytes(4, "little") + os.urandom(4000)


# ---- release date at create ----
class TestCreateDate:
    def test_too_early_400(self):
        _, h = _artist("early")
        r = requests.post(f"{API}/artist/distribution/requests", json=_body(release_date=(TODAY + timedelta(days=6)).isoformat()), headers=h)
        assert r.status_code == 400 and "7 days" in r.json()["detail"]

    def test_valid_and_release_info(self):
        _, h = _artist("valid")
        rid = _create(h, release_date=(TODAY + timedelta(days=7)).isoformat())
        rows = requests.get(f"{API}/artist/distribution/requests", headers=h).json()
        row = next(x for x in rows if x["id"] == rid)
        assert row["release_info"] == {"days": 7, "missed": False}
        s = requests.get(f"{API}/artist/distribution/summary", headers=h).json()
        assert s["total"] == 1 and s["in_review"] == 1 and s["live"] == 0


# ---- artwork validation ----
class TestArtwork:
    @pytest.fixture(scope="class")
    def rel(self):
        _, h = _artist("art")
        return _create(h), h

    @pytest.mark.parametrize("w,hh,mode,fmt,name,frag", [
        (1200, 1200, "RGB", "JPEG", "a.jpg", "Your cover is 1200 × 1200. Music stores need at least 3000 × 3000. Please upload a larger version."),
        (3000, 2000, "RGB", "PNG", "a.png", None),
        (4000, 3000, "RGB", "PNG", "b.png", "perfectly square"),
        (3000, 3000, "CMYK", "JPEG", "a.jpg", "CMYK"),
    ])
    def test_rejects(self, rel, w, hh, mode, fmt, name, frag):
        rid, h = rel
        r = requests.post(f"{API}/artist/distribution/requests/{rid}/artwork", files={"file": (name, _img(w, hh, mode, fmt))}, headers=h)
        assert r.status_code == 400, r.text
        d = r.json()["detail"]
        if frag:
            assert frag in d, d
        else:
            print("non-square msg:", d)
            assert "square" in d.lower() or "3000" in d

    def test_valid_png_stored(self, rel, admin_h):
        rid, h = rel
        r = requests.post(f"{API}/artist/distribution/requests/{rid}/artwork", files={"file": ("cover.png", _img(3000, 3000))}, headers=h)
        assert r.status_code == 200, r.text
        doc = MONGO.free_service_requests.find_one({"id": rid})
        art = doc["payload"]["artwork"]
        assert art["width"] == 3000 and art["height"] == 3000 and art["color_mode"] == "RGB"


# ---- signed downloads ----
class TestDownloads:
    @pytest.fixture(scope="class")
    def rel(self):
        _, h = _artist("dl")
        rid = _create(h, song_title="Tu Mil Gai TEST_It74", primary_artist="Mandeep Tanda TEST")
        art = _img(3000, 3000)
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/audio", files={"file": ("x.wav", WAV)}, headers=h).status_code == 200
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/artwork", files={"file": ("c.png", art)}, headers=h).status_code == 200
        return rid, h, art

    def _link(self, admin_h, rid, f):
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/download-link", json={"file": f}, headers=admin_h)
        assert r.status_code == 200, r.text
        assert r.json()["expires_in"] == 600
        return BASE_URL + r.json()["url"]

    def test_audio_identical(self, rel, admin_h):
        rid, _, _ = rel
        r = requests.get(self._link(admin_h, rid, "audio"))
        assert r.status_code == 200
        assert hashlib.sha256(r.content).hexdigest() == hashlib.sha256(WAV).hexdigest()
        assert 'filename="Mandeep Tanda TEST - Tu Mil Gai TEST_It74.wav"' in r.headers["content-disposition"]
        assert MONGO.dist_download_log.find_one({"release_id": rid, "file": "audio"})

    def test_artwork_identical(self, rel, admin_h):
        rid, _, art = rel
        r = requests.get(self._link(admin_h, rid, "artwork"))
        assert r.status_code == 200 and r.content == art
        assert '.png"' in r.headers["content-disposition"]

    def test_zip(self, rel, admin_h):
        rid, _, art = rel
        r = requests.get(self._link(admin_h, rid, "all"))
        assert r.status_code == 200
        z = zipfile.ZipFile(io.BytesIO(r.content))
        names = z.namelist()
        assert len(names) == 3, names
        assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())
        assert z.read("Mandeep Tanda TEST - Tu Mil Gai TEST_It74.wav") == WAV
        assert any(n.endswith("metadata.csv") for n in names)
        hist = requests.get(f"{API}/admin/distribution/requests/{rid}/downloads", headers=admin_h).json()
        assert {x["file"] for x in hist} >= {"audio", "artwork", "all"} and hist[0]["by"]

    def test_tampered_and_artist(self, rel, admin_h):
        rid, h, _ = rel
        url = self._link(admin_h, rid, "audio")
        assert requests.get(url[:-3] + "abc").status_code == 403
        assert requests.get(f"{API}/admin/dist-download?t=garbage").status_code == 403
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/download-link", json={"file": "audio"}, headers=h)
        assert r.status_code == 403
        assert requests.post(f"{API}/admin/distribution/requests/{rid}/download-link", json={"file": "x"}, headers=admin_h).status_code == 400

    def test_expired(self, rel):
        import sys
        sys.path.insert(0, "/app/backend")
        from dotenv import load_dotenv
        load_dotenv("/app/backend/.env")
        import dist_ops
        rid, _, _ = rel
        admin_id = MONGO.users.find_one({"email": ADMIN[0]})["id"]
        t = dist_ops._sign(rid, "audio", admin_id, int(datetime.now().timestamp()) - 5)
        assert requests.get(f"{API}/admin/dist-download?t={t}").status_code == 403

    def test_non_ascii_filename(self, admin_h):
        _, h = _artist("uni")
        rid = _create(h, song_title="ਤੂ ਮਿਲ ਗਈ TEST_It74", primary_artist="Mandeep — Tanda")
        assert requests.post(f"{API}/artist/distribution/requests/{rid}/audio", files={"file": ("x.wav", WAV)}, headers=h).status_code == 200
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/download-link", json={"file": "audio"}, headers=admin_h)
        d = requests.get(BASE_URL + r.json()["url"])
        print("non-ascii download status:", d.status_code, d.headers.get("content-disposition"))
        assert d.status_code == 200


# ---- live_date ----
class TestLiveDate:
    def test_live_date_rules(self, admin_h):
        _, h = _artist("live")
        rid = _create(h)
        u = f"{API}/admin/distribution/requests/{rid}"
        assert requests.patch(u, json={"dist_status": "approved"}, headers=admin_h).status_code == 200
        r = requests.patch(u, json={"live_date": TODAY.isoformat()}, headers=admin_h)
        assert r.status_code == 400
        r = requests.patch(u, json={"dist_status": "live"}, headers=admin_h)
        assert r.status_code == 200 and r.json()["live_date"] == TODAY.isoformat()
        r = requests.patch(u, json={"dist_status": "approved"}, headers=admin_h)
        assert r.status_code == 200 and r.json().get("live_date") is None


# ---- date change ----
class TestDateChange:
    def test_flow(self, admin_h):
        _, h = _artist("date")
        rid = _create(h)
        u = f"{API}/artist/distribution/requests/{rid}/release-date"
        new1 = (TODAY + timedelta(days=12)).isoformat()
        r = requests.patch(u, json={"release_date": new1}, headers=h)
        assert r.status_code == 200 and r.json()["requested"] is False
        assert MONGO.free_service_requests.find_one({"id": rid})["payload"]["release_date"] == new1
        assert requests.patch(u, json={"release_date": (TODAY + timedelta(days=3)).isoformat()}, headers=h).status_code == 400
        r = requests.put(f"{API}/admin/free-services/requests/{rid}/platform", json={"key": "spotify", "status": "in_review"}, headers=admin_h)
        assert r.status_code == 200, r.text
        new2 = (TODAY + timedelta(days=20)).isoformat()
        r = requests.patch(u, json={"release_date": new2, "note": "TEST_It74 note"}, headers=h)
        assert r.status_code == 200 and r.json()["requested"] is True
        doc = MONGO.free_service_requests.find_one({"id": rid})
        assert doc["payload"]["release_date"] == new1 and doc["date_change_request"]["status"] == "requested"
        dl = requests.get(f"{API}/admin/distribution/deadlines", headers=admin_h).json()
        assert next(x for x in dl["rows"] if x["id"] == rid)["date_change_request"] is True
        r = requests.post(f"{API}/admin/distribution/requests/{rid}/date-request/approve", headers=admin_h)
        assert r.status_code == 200
        doc = MONGO.free_service_requests.find_one({"id": rid})
        assert doc["payload"]["release_date"] == new2 and doc["date_change_request"]["status"] == "approved"
        # decline flow
        requests.patch(u, json={"release_date": (TODAY + timedelta(days=25)).isoformat()}, headers=h)
        assert requests.post(f"{API}/admin/distribution/requests/{rid}/date-request/decline", headers=admin_h).status_code == 200
        assert MONGO.free_service_requests.find_one({"id": rid})["payload"]["release_date"] == new2
        assert requests.post(f"{API}/admin/distribution/requests/{rid}/date-request/approve", headers=admin_h).status_code == 404


# ---- deadlines + fix-text ----
class TestDeadlinesFixText:
    def test_deadlines(self, admin_h):
        _, h = _artist("dead")
        rid = _create(h, release_date=(TODAY + timedelta(days=8)).isoformat())
        # force a near date (bypassing API rule) to test at_risk + bucket
        MONGO.free_service_requests.update_one({"id": rid}, {"$set": {"payload.release_date": (TODAY + timedelta(days=2)).isoformat()}})
        d = requests.get(f"{API}/admin/distribution/deadlines", headers=admin_h).json()
        row = next(x for x in d["rows"] if x["id"] == rid)
        assert row["at_risk"] is True and row["bucket"] == "this_week" and row["days"] == 2 and row["not_started"] == row["total_platforms"] > 0
        assert d["at_risk"] >= 1
        MONGO.free_service_requests.update_one({"id": rid}, {"$set": {"payload.release_date": (TODAY + timedelta(days=10)).isoformat()}})
        row = next(x for x in requests.get(f"{API}/admin/distribution/deadlines", headers=admin_h).json()["rows"] if x["id"] == rid)
        assert row["bucket"] == "next_week" and row["at_risk"] is False
        MONGO.free_service_requests.update_one({"id": rid}, {"$set": {"payload.release_date": (TODAY - timedelta(days=1)).isoformat()}})
        rows = requests.get(f"{API}/artist/distribution/requests", headers=h).json()
        assert rows[0]["release_info"]["missed"] is True

    def test_fix_text(self, admin_h):
        _, h = _artist("fix")
        rid = _create(h)
        u = f"{API}/admin/distribution/requests/{rid}/fix-text"
        assert requests.post(u, json={"field": "song_title", "value": "TEST_It74 Tu Mil Gai"}, headers=admin_h).status_code == 200
        assert requests.post(u, json={"field": "singers", "value": "Test Singer", "index": 0}, headers=admin_h).status_code == 200
        p = MONGO.free_service_requests.find_one({"id": rid})["payload"]
        assert p["song_title"] == "TEST_It74 Tu Mil Gai" and p["singers"] == ["Test Singer"]
        assert requests.post(u, json={"field": "singers", "value": "X", "index": 5}, headers=admin_h).status_code == 400
        assert requests.post(u, json={"field": "artist_id", "value": "X"}, headers=admin_h).status_code == 400
        assert requests.post(u, json={"field": "song_title", "value": "x"}, headers=h).status_code == 403
