# Iter60: Distribution featured artist profiles + automated pre-review checks (artwork/audio/fields) + admin review queue
import os
import io
import time
import uuid
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
import pytest
import requests
import bcrypt
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "crossmedia_db")]
IST = timezone(timedelta(hours=5, minutes=30))
PW = "Test@12345"
CREATED = {"users": [], "rels": []}
TMP = tempfile.mkdtemp(prefix="it60_")


def _date(days):
    return (datetime.now(IST).date() + timedelta(days=days)).isoformat()


def _mk_user(tag):
    uid = str(uuid.uuid4())
    email = f"test_it60_{tag.lower()}_{uid[:6]}@example.com"
    MONGO.users.insert_one({"id": uid, "email": email, "name": f"TEST_ {tag}", "role": "artist", "auth_provider": "email",
                            "password_hash": bcrypt.hashpw(PW.encode(), bcrypt.gensalt()).decode(), "created_at": "2026-01-01T00:00:00+00:00",
                            "email_verified": True, "phone": "+919999999999", "city": "Pune"})
    CREATED["users"].append(uid)
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return uid, {"Authorization": f"Bearer {r.json()['access_token']}"}


def _img(size, fmt):
    img = Image.new("RGB", (size, size), (200, 30, 90))
    for x in range(0, size, 50):
        img.putpixel((x, x), (0, 0, 0))
    b = io.BytesIO()
    img.save(b, fmt)
    return b.getvalue()


def _audio(name, args):
    p = os.path.join(TMP, name)
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args + [p], check=True)
    return open(p, "rb").read()


GOOD_PNG = _img(3000, "PNG")
SMALL_JPG = _img(1400, "JPEG")
TONE_WAV = _audio("tone.wav", ["-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=44100", "-c:a", "pcm_s16le"])
SILENT_WAV = _audio("silent.wav", ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "8", "-c:a", "pcm_s16le"])
LOW_MP3 = _audio("low.mp3", ["-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=44100", "-b:a", "128k"])
WAV_22K = _audio("k22.wav", ["-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=22050", "-c:a", "pcm_s16le"])


def _payload(**kw):
    p = {"song_title": f"TEST_ Song {uuid.uuid4().hex[:5]}", "release_type": "Single", "primary_artist": "TEST_ Artist",
         "language": "Hindi", "primary_genre": "Pop", "release_date": _date(9), "explicit": False, "explicit_answered": True,
         "singers": ["S"], "lyricists": ["L"], "composers": ["C"], "music_directors": ["M"], "label_name": "TEST_ Label",
         "p_line": "2026 TEST_", "c_line": "2026 TEST_", "instagram": "@test_it60", "confirm_rights": True, "isrc": ""}
    p.update(kw)
    return p


def _create(h, **kw):
    r = requests.post(f"{API}/artist/distribution/requests", json=_payload(**kw), headers=h)
    assert r.status_code == 200, r.text
    CREATED["rels"].append(r.json()["id"])
    return r.json()["id"]


def _up(h, rid, kind, name, data, ct):
    r = requests.post(f"{API}/artist/distribution/requests/{rid}/{kind}", files={"file": (name, data, ct)}, headers=h)
    assert r.status_code == 200, r.text


def _wait(h, rid, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        d = requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()
        if (d.get("checks") or {}).get("state") in ("passed", "failed", "error"):
            return d
        time.sleep(2)
    return d


def _full(h, art=("a.png", GOOD_PNG, "image/png"), aud=("t.wav", TONE_WAV, "audio/wav"), **kw):
    rid = _create(h, **kw)
    if aud:
        _up(h, rid, "audio", *aud)
    if art:
        _up(h, rid, "artwork", *art)
    r = requests.post(f"{API}/artist/distribution/requests/{rid}/run-checks", headers=h)
    assert r.status_code == 200, r.text
    return rid, _wait(h, rid)


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    ids = CREATED["users"]
    MONGO.free_service_requests.delete_many({"$or": [{"id": {"$in": CREATED["rels"]}}, {"artist_id": {"$in": ids}}]})
    MONGO.notifications.delete_many({"$or": [{"user_id": {"$in": ids}}, {"title": {"$regex": "TEST_ "}}, {"message": {"$regex": "TEST_ "}}]})
    MONGO.notification_log.delete_many({"user_id": {"$in": ids}})
    MONGO.users.delete_many({"id": {"$in": ids}})


@pytest.fixture(scope="module")
def admin_h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---- featured_profiles payload ----
def test_featured_profiles_stored_aligned():
    _, h = _mk_user("feat")
    rid = _create(h, featured_artists=["Alpha", "Beta"],
                  featured_profiles=[{"spotify_profile": "https://open.spotify.com/artist/a", "instagram": "@alpha"}, {}])
    d = requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()
    fp = d["payload"]["featured_profiles"]
    assert [x["name"] for x in fp] == ["Alpha", "Beta"]
    assert fp[0]["spotify_profile"] == "https://open.spotify.com/artist/a" and fp[0]["instagram"] == "@alpha"
    assert fp[0]["apple_profile"] == "" and fp[1] == {"name": "Beta", "spotify_profile": "", "apple_profile": "", "instagram": "", "youtube_channel": ""}


def test_featured_profiles_none():
    _, h = _mk_user("nofeat")
    rid = _create(h)
    d = requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()
    assert d["payload"]["featured_profiles"] == [] and d["payload"]["explicit_answered"] is True


# ---- checks: pass, then admin approve ----
def test_checks_pass_then_admin_approve(admin_h):
    _, h = _mk_user("pass")
    rid, d = _full(h)
    assert d["checks"]["state"] == "passed", d.get("fix_reason")
    assert d["dist_status"] == "under_review" and d["checks"].get("finished_at")
    assert d["fix_reason"] == ""
    q = requests.get(f"{API}/admin/distribution/requests?status=under_review", headers=admin_h).json()
    assert any(x["id"] == rid and x["checks"]["state"] == "passed" for x in q)
    time.sleep(3)
    assert requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()["dist_status"] == "under_review"
    # run-checks again on under_review is a no-op
    requests.post(f"{API}/artist/distribution/requests/{rid}/run-checks", headers=h)
    time.sleep(2)
    assert requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()["dist_status"] == "under_review"
    r = requests.patch(f"{API}/admin/distribution/requests/{rid}", json={"dist_status": "approved"}, headers=admin_h)
    assert r.status_code == 200 and r.json()["dist_status"] == "approved"


# ---- checks: small artwork fails, resubmit with good file passes, admin reject ----
def test_small_artwork_fail_resubmit_pass_reject(admin_h):
    _, h = _mk_user("art")
    rid, d = _full(h, art=("small.jpg", SMALL_JPG, "image/jpeg"))
    assert d["dist_status"] == "needs_fixing" and d["checks"]["state"] == "failed"
    assert "Your artwork is 1400 x 1400. Platforms need at least 3000 x 3000. Upload a larger file and submit again." in d["fix_reason"]
    _up(h, rid, "artwork", "a.png", GOOD_PNG, "image/png")
    r = requests.post(f"{API}/artist/distribution/requests/{rid}/resubmit", headers=h)
    assert r.status_code == 200
    d = _wait(h, rid)
    assert d["checks"]["state"] == "passed" and d["dist_status"] == "under_review", d.get("fix_reason")
    r = requests.patch(f"{API}/admin/distribution/requests/{rid}", json={"dist_status": "needs_fixing", "fix_reason": ""}, headers=admin_h)
    assert r.status_code == 400
    r = requests.patch(f"{API}/admin/distribution/requests/{rid}", json={"dist_status": "needs_fixing", "fix_reason": "TEST_ cover sample not licensed"}, headers=admin_h)
    assert r.status_code == 200
    d = requests.get(f"{API}/artist/distribution/requests/{rid}", headers=h).json()
    assert d["dist_status"] == "needs_fixing" and d["fix_reason"] == "TEST_ cover sample not licensed"


def test_silent_audio_fails():
    _, h = _mk_user("silent")
    rid, d = _full(h, aud=("s.wav", SILENT_WAV, "audio/wav"))
    assert d["dist_status"] == "needs_fixing" and "silent" in d["fix_reason"].lower()


def test_low_bitrate_mp3_and_22k_fail():
    _, h = _mk_user("mp3")
    rid, d = _full(h, aud=("l.mp3", LOW_MP3, "audio/mpeg"))
    assert d["dist_status"] == "needs_fixing" and "128 kbps" in d["fix_reason"], d["fix_reason"]
    _, h2 = _mk_user("k22")
    rid, d = _full(h2, aud=("k.wav", WAV_22K, "audio/wav"))
    assert "22.05 kHz" in d["fix_reason"], d["fix_reason"]


def test_corrupt_audio_and_missing_files():
    _, h = _mk_user("corrupt")
    rid, d = _full(h, aud=("c.wav", os.urandom(50000), "audio/wav"), art=None)
    assert d["dist_status"] == "needs_fixing"
    assert "can't be read" in d["fix_reason"] or "damaged" in d["fix_reason"], d["fix_reason"]
    assert "No artwork was uploaded" in d["fix_reason"]


def test_bad_isrc_and_date_too_soon():
    _, h = _mk_user("isrc")
    rid, d = _full(h, isrc="BADISRC", release_date=_date(3))
    assert d["dist_status"] == "needs_fixing"
    assert 'The ISRC "BADISRC" isn\'t valid' in d["fix_reason"]
    assert "Your release date is" in d["fix_reason"] and "at least 7 days" in d["fix_reason"]
    # artist fixes via PATCH and resubmits
    r = requests.patch(f"{API}/artist/distribution/requests/{rid}", json={"isrc": "IN-ABC-24-00001", "release_date": _date(10)}, headers=h)
    assert r.status_code == 200
    requests.post(f"{API}/artist/distribution/requests/{rid}/resubmit", headers=h)
    d = _wait(h, rid)
    assert d["dist_status"] == "under_review", d.get("fix_reason")


def test_explicit_not_answered_fails():
    _, h = _mk_user("expl")
    rid, d = _full(h, explicit_answered=False)
    assert "explicit lyrics" in d["fix_reason"]


def test_run_checks_ownership_and_admin_queue_role():
    _, h = _mk_user("own1")
    _, h2 = _mk_user("own2")
    rid = _create(h)
    r = requests.post(f"{API}/artist/distribution/requests/{rid}/run-checks", headers=h2)
    assert r.status_code == 403
    r = requests.get(f"{API}/admin/distribution/requests?status=under_review", headers=h)
    assert r.status_code == 403
