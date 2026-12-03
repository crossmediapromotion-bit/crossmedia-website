"""Iteration 5 tests: Object Storage video upload + serve + RBAC + regression."""
import os
import io
import struct
import sys
import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"

sys.path.insert(0, "/app/backend")


def H(t): return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    return s


def _login(client, email, password):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password},
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 200, r.text[:200]
    return r.json()["access_token"], r.json()["user"]


@pytest.fixture(scope="module")
def admin(client): return _login(client, "info@crossmedianetworks.com", "CrossMedia@2020")


@pytest.fixture(scope="module")
def artist(client): return _login(client, "artist@demo.com", "Artist@123")


# Minimal valid-ish MP4 bytes (ftyp box). Real MP4 decode not required; server only checks ext + mime.
def _fake_mp4_bytes(size=2048):
    ftyp = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41"
    return ftyp + b"\x00" * (size - len(ftyp))


class TestVideoUpload:
    def test_upload_requires_auth(self, client):
        files = {"file": ("t.mp4", _fake_mp4_bytes(1024), "video/mp4")}
        r = client.post(f"{API}/admin/upload/video", files=files)
        assert r.status_code in (401, 403)

    def test_artist_forbidden(self, client, artist):
        tok, _ = artist
        files = {"file": ("t.mp4", _fake_mp4_bytes(1024), "video/mp4")}
        r = client.post(f"{API}/admin/upload/video", files=files, headers=H(tok))
        assert r.status_code == 403

    def test_admin_upload_and_serve(self, client, admin):
        tok, _ = admin
        payload = _fake_mp4_bytes(4096)
        files = {"file": ("test_iter5.mp4", payload, "video/mp4")}
        r = client.post(f"{API}/admin/upload/video", files=files, headers=H(tok))
        # Allow 502 if storage platform unreachable — retry once
        if r.status_code == 502:
            r = client.post(f"{API}/admin/upload/video", files=files, headers=H(tok))
        assert r.status_code == 200, r.text[:300]
        data = r.json()
        assert "id" in data and "url" in data
        assert data["url"].startswith("/api/files/")
        assert data["content_type"] == "video/mp4"
        assert data["size"] == len(payload)
        # Fetch back
        r2 = client.get(f"{BASE_URL}{data['url']}")
        assert r2.status_code == 200
        assert r2.headers.get("Content-Type", "").startswith("video/mp4")
        # Note: ingress/CDN (Cloudflare) may override Cache-Control to no-store.
        # Task guidance: only verify Content-Type + Accept-Ranges are set.
        assert (r2.headers.get("Accept-Ranges") or "").lower() == "bytes"
        assert len(r2.content) == len(payload)

    def test_bad_extension_rejected(self, client, admin):
        tok, _ = admin
        files = {"file": ("evil.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100, "image/png")}
        r = client.post(f"{API}/admin/upload/video", files=files, headers=H(tok))
        assert r.status_code == 400
        assert "Unsupported" in r.text or "MP4" in r.text

    def test_webp_rejected(self, client, admin):
        tok, _ = admin
        files = {"file": ("v.webp", b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 100, "image/webp")}
        r = client.post(f"{API}/admin/upload/video", files=files, headers=H(tok))
        assert r.status_code == 400

    def test_size_limit_code_path_exists(self):
        # Assert MAX bytes constant and 413 path are in server code
        with open("/app/backend/server.py") as fh:
            src = fh.read()
        assert "_MAX_UPLOAD_BYTES" in src
        assert "250 * 1024 * 1024" in src
        assert "413" in src

    def test_serve_missing_returns_404(self, client):
        r = client.get(f"{API}/files/crossmedia/uploads/nonexistent/xyz.mp4")
        assert r.status_code == 404


class TestStorageInit:
    def test_init_storage_callable(self):
        # storage.init_storage should be importable and not crash the app on module load
        from dotenv import load_dotenv
        load_dotenv("/app/backend/.env")
        from storage import init_storage, STORAGE_URL, APP_NAME
        assert APP_NAME == "crossmedia"
        assert "/objstore/" in STORAGE_URL
        try:
            key = init_storage(force=True)
            assert isinstance(key, str) and len(key) > 0
        except requests.RequestException:
            pytest.skip("Storage platform unreachable in sandbox")


# ---------------- Regression from iteration_4 ----------------
class TestRegression:
    def test_success_stories_public(self, client):
        r = client.get(f"{API}/success-stories")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_wallet_invoices_artist(self, client, artist):
        tok, _ = artist
        r = client.get(f"{API}/wallet/invoices", headers=H(tok))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_live_feed_artist(self, client, artist):
        tok, _ = artist
        r = client.get(f"{API}/activity/live-feed", headers=H(tok))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_homepage_content(self, client):
        r = client.get(f"{API}/homepage-content")
        assert r.status_code == 200
        d = r.json()
        for k in ("hero_title_line1", "hero_title_line2", "hero_subtitle", "cta_headline"):
            assert k in d

    def test_admin_success_stories_rbac(self, client, artist):
        tok, _ = artist
        r = client.get(f"{API}/admin/success-stories", headers=H(tok))
        assert r.status_code == 403

    def test_admin_success_stories_admin(self, client, admin):
        tok, _ = admin
        r = client.get(f"{API}/admin/success-stories", headers=H(tok))
        assert r.status_code == 200
        assert isinstance(r.json(), list)
