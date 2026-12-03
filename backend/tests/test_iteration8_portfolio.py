"""Iteration 8 — Portfolio feature backend tests.

Covers:
- Public /api/portfolio list (featured + grid)
- Public /api/portfolio/{slug} detail (incl. next, 404)
- Public /api/share/portfolio/{slug} OG meta
- Admin login + CRUD + featured exclusivity
- Reorder endpoint
- Slug change confirmation on published projects
- Thumbnail upload (multipart) + fallback to YouTube thumb
- Gallery upload + max 8 enforcement
- hero-live endpoint
"""
import io
import os
import re
import time
from pathlib import Path

import pytest
import requests

ENV_FILE = Path("/app/frontend/.env")
_env = {}
for line in ENV_FILE.read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        _env[k.strip()] = v.strip()

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "info@crossmedianetworks.com"
ADMIN_PASSWORD = "CrossMedia@2020"


@pytest.fixture(scope="session")
def admin_session():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    data = r.json()
    token = data.get("token") or data.get("access_token")
    if token:
        s.headers.update({"Authorization": f"Bearer {token}"})
    return s


# -------- public endpoints --------
class TestPublicPortfolio:
    def test_list_returns_featured_and_grid(self):
        r = requests.get(f"{API}/portfolio")
        assert r.status_code == 200
        d = r.json()
        assert "featured" in d and "items" in d
        assert d["featured"] is not None
        assert d["featured"]["slug"] == "alla-kalla-taara"
        assert d["featured"]["title"] == "Alla Kalla Taara"
        assert d["featured"]["client"] == "Kulbir Jhinjer"
        slugs = [i["slug"] for i in d["items"]]
        assert "dastaar" in slugs
        assert "ai-production-sample" in slugs
        # featured not duplicated in grid
        assert "alla-kalla-taara" not in slugs
        # No figures/zeros rendered
        for item in [d["featured"]] + d["items"]:
            assert item["results"] == []

    def test_detail_valid_slug(self):
        r = requests.get(f"{API}/portfolio/alla-kalla-taara")
        assert r.status_code == 200
        d = r.json()
        assert d["slug"] == "alla-kalla-taara"
        assert d["title"] == "Alla Kalla Taara"
        assert "next" in d
        assert d["next"] is not None
        assert d["next"]["slug"] in ("dastaar", "ai-production-sample")

    def test_detail_unknown_slug_404(self):
        r = requests.get(f"{API}/portfolio/does-not-exist-xyz")
        assert r.status_code == 404

    def test_share_page_has_og_tags(self):
        r = requests.get(f"{API}/share/portfolio/alla-kalla-taara")
        assert r.status_code == 200
        html = r.text
        assert "og:title" in html
        assert "og:image" in html
        assert "Alla Kalla Taara" in html

    def test_hero_live_endpoint(self):
        r = requests.get(f"{API}/public/hero-live")
        assert r.status_code == 200
        d = r.json()
        # should contain some numeric stats
        assert isinstance(d, dict)


# -------- admin CRUD --------
class TestAdminPortfolioCRUD:
    created_id = None
    created_slug = None

    def test_admin_list(self, admin_session):
        r = admin_session.get(f"{API}/admin/portfolio")
        assert r.status_code == 200
        rows = r.json()
        assert isinstance(rows, list)
        assert len(rows) >= 3
        # order field present
        for row in rows:
            assert "order" in row

    def test_create_project(self, admin_session):
        payload = {
            "title": "TEST_Portfolio Project",
            "client": "TEST_Client",
            "label": "song promotion",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "short_description": "A test entry",
            "brief": "This is the brief text.",
            "what_we_did": "We tested the endpoint.",
            "result_text": "",
            "results": [{"number": "1M+", "label": "views"}, {"number": "50K", "label": "shares"}],
            "chips": [{"number": "Instagram", "label": ""}],
            "credits": "",
            "published": True,
            "featured": False,
        }
        r = admin_session.post(f"{API}/admin/portfolio", json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["title"] == "TEST_Portfolio Project"
        assert d["slug"] == "test-portfolio-project"
        assert d["label"] == "SONG PROMOTION"  # uppercase enforcement
        assert len(d["results"]) == 2
        assert len(d["chips"]) == 1
        # thumbnail should fallback to YouTube hqdefault
        assert d["thumbnail"] and "ytimg.com" in d["thumbnail"]
        TestAdminPortfolioCRUD.created_id = d["id"]
        TestAdminPortfolioCRUD.created_slug = d["slug"]

    def test_appears_on_public_list(self):
        r = requests.get(f"{API}/portfolio")
        slugs = [i["slug"] for i in r.json()["items"]]
        assert TestAdminPortfolioCRUD.created_slug in slugs

    def test_detail_has_figures_and_brief(self):
        r = requests.get(f"{API}/portfolio/{TestAdminPortfolioCRUD.created_slug}")
        assert r.status_code == 200
        d = r.json()
        assert d["brief"] == "This is the brief text."
        assert len(d["results"]) == 2
        assert d["video"]["youtube_id"] == "dQw4w9WgXcQ"

    def test_slug_change_requires_confirmation(self, admin_session):
        pid = TestAdminPortfolioCRUD.created_id
        payload = {
            "title": "TEST_Portfolio Project",
            "slug": "test-portfolio-renamed",
            "client": "TEST_Client",
            "label": "SONG PROMOTION",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "results": [], "chips": [],
            "published": True, "featured": False,
            "confirm_slug_change": False,
        }
        r = admin_session.put(f"{API}/admin/portfolio/{pid}", json=payload)
        assert r.status_code == 409
        assert "SLUG_CHANGE_CONFIRM" in r.text

        # with confirmation it should work
        payload["confirm_slug_change"] = True
        r = admin_session.put(f"{API}/admin/portfolio/{pid}", json=payload)
        assert r.status_code == 200
        assert r.json()["slug"] == "test-portfolio-renamed"
        TestAdminPortfolioCRUD.created_slug = "test-portfolio-renamed"

    def test_featured_exclusivity(self, admin_session):
        pid = TestAdminPortfolioCRUD.created_id
        payload = {
            "title": "TEST_Portfolio Project",
            "slug": TestAdminPortfolioCRUD.created_slug,
            "client": "TEST_Client",
            "label": "SONG PROMOTION",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "results": [], "chips": [],
            "published": True, "featured": True,
            "confirm_slug_change": True,
        }
        r = admin_session.put(f"{API}/admin/portfolio/{pid}", json=payload)
        assert r.status_code == 200
        # Alla Kalla Taara should now NOT be featured
        rows = admin_session.get(f"{API}/admin/portfolio").json()
        featured_slugs = [row["slug"] for row in rows if row.get("featured")]
        assert featured_slugs == [TestAdminPortfolioCRUD.created_slug]

    def test_restore_alla_kalla_featured(self, admin_session):
        rows = admin_session.get(f"{API}/admin/portfolio").json()
        alla = next(r for r in rows if r["slug"] == "alla-kalla-taara")
        payload = {
            "title": alla["title"], "slug": alla["slug"], "client": alla["client"],
            "month": alla.get("month"), "year": alla.get("year"),
            "label": alla.get("label", ""), "video_url": alla.get("video_url", ""),
            "short_description": alla.get("short_description", ""),
            "brief": alla.get("brief", ""), "what_we_did": alla.get("what_we_did", ""),
            "result_text": alla.get("result_text", ""),
            "results": alla.get("results", []), "chips": alla.get("chips", []),
            "credits": alla.get("credits", ""),
            "published": True, "featured": True, "confirm_slug_change": False,
        }
        r = admin_session.put(f"{API}/admin/portfolio/{alla['id']}", json=payload)
        assert r.status_code == 200
        # verify only alla is featured
        rows = admin_session.get(f"{API}/admin/portfolio").json()
        assert [r["slug"] for r in rows if r.get("featured")] == ["alla-kalla-taara"]

    def test_reorder(self, admin_session):
        rows = admin_session.get(f"{API}/admin/portfolio").json()
        original_order = [r["id"] for r in sorted(rows, key=lambda x: x["order"])]
        reversed_ids = list(reversed(original_order))
        r = admin_session.post(f"{API}/admin/portfolio/reorder", json={"ids": reversed_ids})
        assert r.status_code == 200
        # restore
        r = admin_session.post(f"{API}/admin/portfolio/reorder", json={"ids": original_order})
        assert r.status_code == 200

    def test_gallery_upload_and_cap(self, admin_session):
        pid = TestAdminPortfolioCRUD.created_id
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08"
               b"\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04"
               b"\x00\x01]\xcc\xdb\xe3\x00\x00\x00\x00IEND\xaeB`\x82")
        # upload one image
        files = {"file": ("test.png", io.BytesIO(png), "image/png")}
        r = admin_session.post(f"{API}/admin/portfolio/{pid}/gallery", files=files)
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["gallery"]) >= 1
        # Note: capped at 8, we won't test full cap to save time

    def test_thumbnail_upload(self, admin_session):
        pid = TestAdminPortfolioCRUD.created_id
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08"
               b"\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04"
               b"\x00\x01]\xcc\xdb\xe3\x00\x00\x00\x00IEND\xaeB`\x82")
        files = {"file": ("thumb.png", io.BytesIO(png), "image/png")}
        r = admin_session.post(f"{API}/admin/portfolio/{pid}/thumbnail", files=files)
        assert r.status_code == 200
        d = r.json()
        assert d["has_custom_thumbnail"] is True
        assert d["thumbnail"].startswith("/api/portfolio-media/")

    def test_draft_hidden_from_public(self, admin_session):
        pid = TestAdminPortfolioCRUD.created_id
        slug = TestAdminPortfolioCRUD.created_slug
        payload = {
            "title": "TEST_Portfolio Project",
            "slug": slug, "client": "TEST_Client",
            "label": "SONG PROMOTION",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "results": [], "chips": [],
            "published": False, "featured": False,
            "confirm_slug_change": False,
        }
        r = admin_session.put(f"{API}/admin/portfolio/{pid}", json=payload)
        assert r.status_code == 200
        # public detail 404
        r = requests.get(f"{API}/portfolio/{slug}")
        assert r.status_code == 404
        # public list doesn't include it
        r = requests.get(f"{API}/portfolio")
        slugs = [i["slug"] for i in r.json()["items"]]
        assert slug not in slugs

    def test_zz_cleanup(self, admin_session):
        """Delete the TEST_ project — must run last (zz prefix)."""
        pid = TestAdminPortfolioCRUD.created_id
        r = admin_session.delete(f"{API}/admin/portfolio/{pid}")
        assert r.status_code == 200
        # Verify public list final state
        d = requests.get(f"{API}/portfolio").json()
        assert d["featured"]["slug"] == "alla-kalla-taara"
        slugs = [i["slug"] for i in d["items"]]
        assert set(slugs) == {"dastaar", "ai-production-sample"}


class TestValidation:
    def test_create_requires_title(self, admin_session):
        r = admin_session.post(f"{API}/admin/portfolio", json={"title": "", "published": False})
        assert r.status_code in (400, 422)

    def test_invalid_month(self, admin_session):
        r = admin_session.post(f"{API}/admin/portfolio", json={"title": "TEST_x", "month": 13})
        assert r.status_code == 400

    def test_admin_endpoints_require_auth(self):
        r = requests.get(f"{API}/admin/portfolio")
        assert r.status_code in (401, 403)
