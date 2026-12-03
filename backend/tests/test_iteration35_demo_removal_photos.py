# Iteration 35: demo account removal + creator photo pipeline (team/creator upload only, 5MB, square 800 JPEG, EXIF stripped)
import io
import os
import uuid
import bcrypt
import pytest
import requests
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
TAG = uuid.uuid4().hex[:6]
CREATOR_EMAIL = f"test_creator_{TAG}@example.com"
CREATOR_PW = "Test@12345"


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


DB = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]


def _login(creds):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=creds)
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text[:100]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


def _jpeg(w=1200, h=900, gps=False, color=(200, 30, 90)):
    im = Image.new("RGB", (w, h), color)
    out = io.BytesIO()
    if gps:
        ex = Image.Exif()
        ex[0x010F] = "TestCam"
        ex[0x0110] = "ModelX"
        ex[0x8825] = {1: "N", 2: (37.0, 46.0, 30.0), 3: "W", 4: (122.0, 25.0, 10.0)}
        im.save(out, "JPEG", exif=ex)
    else:
        im.save(out, "JPEG")
    return out.getvalue()


def _fmt(fmt):
    out = io.BytesIO()
    im = Image.new("RGB", (600, 400), (10, 120, 200))
    if fmt == "HEIF":
        import pillow_heif
        pillow_heif.register_heif_opener()
    im.save(out, fmt)
    return out.getvalue()


@pytest.fixture(scope="module")
def admin():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def created():
    state = {"infs": [], "urls": [], "users": []}
    yield state
    for iid in state["infs"]:
        DB.influencers.delete_one({"id": iid})
    for u in state["urls"]:
        DB.uploads.update_many({"storage_path": u.replace("/api/files/", "")}, {"$set": {"is_deleted": True}})
    for uid_ in state["users"]:
        DB.users.delete_one({"id": uid_})


def _new_inf(admin, created, **extra):
    r = admin.post(f"{BASE_URL}/api/admin/influencers", json={"name": f"TEST_Zara Khan {TAG}", "handle": f"test_zk_{TAG}_{len(created['infs'])}", "status": "inactive", **extra})
    assert r.status_code == 200, r.text
    iid = r.json()["id"]
    created["infs"].append(iid)
    return iid


# Demo login removal
class TestDemoRemoved:
    @pytest.mark.parametrize("email,pw", [("artist@demo.com", "Artist@123"), ("creator@demo.com", "Creator@123"),
                                          ("creator2@demo.com", "Creator@123"), ("enterprise@demo.com", "Enterprise@123")])
    def test_demo_login_401(self, email, pw):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 401

    def test_no_demo_users_in_db(self):
        assert DB.users.count_documents({"email": {"$regex": "@demo\\.com$"}}) == 0

    def test_login_page_html_clean(self):
        html = requests.get(f"{BASE_URL}/login").text
        for s in ("demo.com", "Artist@123", "Creator@123"):
            assert s not in html


# Admin photo upload pipeline
class TestAdminPhoto:
    def test_external_url_stored_null_on_create(self, admin, created):
        iid = _new_inf(admin, created, profile_image="https://example.com/a.jpg", photo_url="https://unavatar.io/instagram/x")
        d = DB.influencers.find_one({"id": iid})
        assert d.get("profile_image") is None and d.get("photo_url") is None

    def test_external_url_stored_null_on_put(self, admin, created):
        iid = created["infs"][0]
        r = admin.put(f"{BASE_URL}/api/admin/influencers/{iid}", json={"profile_image": "https://example.com/a.jpg"})
        assert r.status_code == 200
        d = DB.influencers.find_one({"id": iid})
        assert d.get("profile_image") is None and d.get("photo_url") is None

    def test_set_photo_exif_stripped_square(self, admin, created):
        iid = created["infs"][0]
        r = admin.post(f"{BASE_URL}/api/admin/influencers/{iid}/photo", files={"file": ("gps.jpg", _jpeg(gps=True), "image/jpeg")})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        created["urls"].append(url)
        assert url.startswith("/api/files/profile-photos/")
        d = DB.influencers.find_one({"id": iid})
        assert d["photo_url"] == url and d["profile_image"] == url and d["photo_source"] == "team"
        f = admin.get(f"{BASE_URL}{url}")
        assert f.status_code == 200
        im = Image.open(io.BytesIO(f.content))
        assert im.format == "JPEG" and im.size == (800, 800)
        assert len(im.getexif()) == 0
        assert "exif" not in im.info

    def test_put_keeps_own_upload(self, admin, created):
        iid = created["infs"][0]
        url = created["urls"][0]
        r = admin.put(f"{BASE_URL}/api/admin/influencers/{iid}", json={"profile_image": url})
        assert r.status_code == 200
        assert DB.influencers.find_one({"id": iid})["photo_url"] == url

    def test_set_photo_404(self, admin):
        r = admin.post(f"{BASE_URL}/api/admin/influencers/nope-{TAG}/photo", files={"file": ("a.jpg", _jpeg(), "image/jpeg")})
        assert r.status_code == 404

    def test_new_photo_png(self, admin, created):
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("a.png", _fmt("PNG"), "image/png")})
        assert r.status_code == 200, r.text
        created["urls"].append(r.json()["url"])
        assert r.json()["url"].startswith("/api/files/profile-photos/")

    @pytest.mark.parametrize("fmt,name", [("WEBP", "a.webp"), ("HEIF", "a.heic")])
    def test_webp_heic_accepted(self, admin, created, fmt, name):
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": (name, _fmt(fmt), "application/octet-stream")})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        created["urls"].append(url)
        im = Image.open(io.BytesIO(admin.get(f"{BASE_URL}{url}").content))
        assert im.format == "JPEG" and im.size == (800, 800)

    def test_gif_rejected(self, admin):
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("a.gif", _fmt("GIF"), "image/gif")})
        assert r.status_code == 400 and "JPG, PNG, HEIC or WEBP" in r.text

    def test_over_5mb_rejected(self, admin):
        big = _jpeg() + os.urandom(5 * 1024 * 1024 + 10)
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("big.jpg", big, "image/jpeg")})
        assert r.status_code == 400 and "over 5 MB" in r.text

    def test_garbage_jpg_rejected(self, admin):
        r = admin.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("x.jpg", b"not an image" * 50, "image/jpeg")})
        assert r.status_code == 400

    def test_requires_admin(self):
        r = requests.post(f"{BASE_URL}/api/admin/influencer-photo", files={"file": ("a.jpg", _jpeg(), "image/jpeg")})
        assert r.status_code in (401, 403)

    def test_bulk_photos_pipeline(self, admin, created):
        iid = _new_inf(admin, created)
        handle = DB.influencers.find_one({"id": iid})["handle"]
        r = admin.post(f"{BASE_URL}/api/admin/influencers/bulk-photos",
                       files=[("files", (f"{handle}.jpg", _jpeg(500, 1000, gps=True), "image/jpeg")),
                              ("files", ("x.gif", _fmt("GIF"), "image/gif")),
                              ("files", (f"nomatch_{TAG}.jpg", _jpeg(), "image/jpeg"))])
        assert r.status_code == 200, r.text
        res = {x["file"]: x for x in r.json()["results"]}
        assert res[f"{handle}.jpg"]["status"] == "ok"
        assert res["x.gif"]["status"] == "skipped_unsupported"
        assert res[f"nomatch_{TAG}.jpg"]["status"] == "no_match"
        url = res[f"{handle}.jpg"]["url"]
        created["urls"].append(url)
        im = Image.open(io.BytesIO(admin.get(f"{BASE_URL}{url}").content))
        assert im.size == (800, 800) and len(im.getexif()) == 0


# Creator self-upload sets linked influencer record
class TestCreatorPhoto:
    def test_creator_upload_sets_linked_influencer(self, admin, created):
        uid_ = f"test-{TAG}"
        DB.users.insert_one({"id": uid_, "email": CREATOR_EMAIL, "name": f"TEST_Creator {TAG}", "role": "creator",
                             "password_hash": bcrypt.hashpw(CREATOR_PW.encode(), bcrypt.gensalt()).decode(), "auth_provider": "email",
                             "created_at": "2026-01-01T00:00:00+00:00"})
        created["users"].append(uid_)
        iid = _new_inf(admin, created)
        DB.influencers.update_one({"id": iid}, {"$set": {"creator_user_id": uid_}})
        s = _login({"email": CREATOR_EMAIL, "password": CREATOR_PW})
        p = s.get(f"{BASE_URL}/api/creator/profile")
        assert p.status_code == 200 and p.json()["profile_photo"] is None and p.json()["photo_status"] == "missing"
        r = s.post(f"{BASE_URL}/api/creator/profile-photo", files={"file": ("me.jpg", _jpeg(gps=True), "image/jpeg")})
        assert r.status_code == 200, r.text
        url = r.json()["url"]
        created["urls"].append(url)
        d = DB.influencers.find_one({"id": iid})
        assert d["photo_url"] == url and d["profile_image"] == url and d["photo_source"] == "creator"
        assert s.get(f"{BASE_URL}/api/creator/profile").json()["profile_photo"] == url
