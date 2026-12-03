"""Iteration 12 — Portfolio case studies tests.

Covers:
- Public /api/portfolio returns case_studies [] when Ranjit is DRAFT
- GET /api/portfolio/<slug> 404 for draft
- Admin preview endpoint auth-gated and returns cs
- Publishing Ranjit surfaces it in public list; then restored to draft
- Independent reorder (projects only) leaves case studies untouched
- Share HTML for a published case study has og:title 'Case study:'
"""
import os
import time

import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
RANJIT = "ranjit-bawa-reel-led-campaign"


@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{BASE}/api/auth/login", json={
        "email": "info@crossmedianetworks.com",
        "password": "CrossMedia@2020",
    }, timeout=30)
    assert r.status_code == 200, r.text
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok
    return tok


@pytest.fixture(scope="session")
def h(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


# ---------------- Public list w/ Ranjit draft ----------------

def test_public_portfolio_hides_draft_case_study():
    r = requests.get(f"{BASE}/api/portfolio", timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "case_studies" in data
    assert isinstance(data["case_studies"], list)
    slugs = [c["slug"] for c in data["case_studies"]]
    assert RANJIT not in slugs, f"Draft Ranjit must not be public: {slugs}"
    # Projects should contain the known seed slugs
    item_slugs = [i["slug"] for i in data.get("items", [])] + ([data["featured"]["slug"]] if data.get("featured") else [])
    assert "alla-kalla-taara" in item_slugs or data.get("featured", {}).get("slug") == "alla-kalla-taara"


def test_public_detail_404_for_draft():
    r = requests.get(f"{BASE}/api/portfolio/{RANJIT}", timeout=30)
    assert r.status_code == 404


def test_admin_preview_requires_auth():
    r = requests.get(f"{BASE}/api/admin/portfolio/preview/{RANJIT}", timeout=30)
    assert r.status_code in (401, 403)


def test_admin_preview_returns_case_study(h):
    r = requests.get(f"{BASE}/api/admin/portfolio/preview/{RANJIT}", headers=h, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["slug"] == RANJIT
    assert d.get("is_case_study") is True
    cs = d.get("cs") or {}
    assert cs.get("headline_1")
    assert cs.get("headline_2")
    assert cs.get("key_line")
    assert len(cs.get("result_tiles") or []) == 4
    # Only week 4 has a figure
    weeks = cs.get("weeks") or []
    assert len(weeks) == 4
    figs = [w.get("figure") for w in weeks]
    assert figs[0] == "" and figs[1] == "" and figs[2] == "" and figs[3]
    # video_url should be the youtube link
    assert "6kBkiENmCag" in (d.get("video_url") or "")
    # No creative for seed
    assert cs.get("creative") == []


# ---------------- Publish → verify → unpublish ----------------

@pytest.fixture
def ranjit_doc(h):
    """Fetch the full admin list and return the Ranjit document."""
    r = requests.get(f"{BASE}/api/admin/portfolio", headers=h, timeout=30)
    assert r.status_code == 200, r.text
    docs = r.json()
    doc = next((d for d in docs if d["slug"] == RANJIT), None)
    assert doc, "Ranjit not found in admin list"
    return doc


def _put_payload(doc, **overrides):
    cs = doc.get("cs") or {}
    # Strip server-side creative serialisation (not accepted on PUT body cleanly, but allowed by Dict[str,Any])
    payload = {
        "title": doc["title"],
        "slug": doc["slug"],
        "client": doc.get("client", ""),
        "month": doc.get("month"),
        "year": doc.get("year"),
        "label": doc.get("label", ""),
        "video_url": doc.get("video_url", ""),
        "short_description": doc.get("short_description", ""),
        "brief": doc.get("brief", ""),
        "what_we_did": doc.get("what_we_did", ""),
        "result_text": doc.get("result_text", ""),
        "results": doc.get("results", []),
        "chips": doc.get("chips", []),
        "credits": doc.get("credits", ""),
        "published": doc.get("published", False),
        "featured": doc.get("featured", False),
        "is_case_study": doc.get("is_case_study", False),
        "cs": cs,
        "confirm_slug_change": False,
    }
    payload.update(overrides)
    return payload


def test_publish_then_unpublish_ranjit(h, ranjit_doc):
    pid = ranjit_doc["id"]
    try:
        pub = _put_payload(ranjit_doc, published=True)
        r = requests.put(f"{BASE}/api/admin/portfolio/{pid}", headers=h, json=pub, timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["published"] is True

        # Public list should now contain it in case_studies
        lst = requests.get(f"{BASE}/api/portfolio", timeout=30).json()
        slugs = [c["slug"] for c in lst.get("case_studies", [])]
        assert RANJIT in slugs

        # Public detail available
        det = requests.get(f"{BASE}/api/portfolio/{RANJIT}", timeout=30)
        assert det.status_code == 200
        assert det.json().get("is_case_study") is True

        # Share endpoint og:title starts with 'Case study:'
        share = requests.get(f"{BASE}/api/share/portfolio/{RANJIT}", timeout=30)
        assert share.status_code == 200
        assert 'og:title" content="Case study:' in share.text
    finally:
        # Restore draft — critical cleanup
        back = _put_payload(ranjit_doc, published=False)
        r2 = requests.put(f"{BASE}/api/admin/portfolio/{pid}", headers=h, json=back, timeout=30)
        assert r2.status_code == 200, r2.text
        assert r2.json()["published"] is False
        # confirm draft hidden again
        det2 = requests.get(f"{BASE}/api/portfolio/{RANJIT}", timeout=30)
        assert det2.status_code == 404


# ---------------- Independent reorder ----------------

def test_reorder_projects_only_keeps_case_studies(h):
    before = requests.get(f"{BASE}/api/admin/portfolio", headers=h, timeout=30).json()
    projects = [d for d in before if not d.get("is_case_study")]
    cs_before = [(d["id"], d.get("order")) for d in before if d.get("is_case_study")]
    assert projects, "need some projects"

    ids = [p["id"] for p in projects]
    r = requests.post(f"{BASE}/api/admin/portfolio/reorder", headers=h, json={"ids": ids}, timeout=30)
    assert r.status_code == 200

    after = requests.get(f"{BASE}/api/admin/portfolio", headers=h, timeout=30).json()
    cs_after = [(d["id"], d.get("order")) for d in after if d.get("is_case_study")]
    # Case study orders untouched (same ids present and orders match)
    assert cs_after == cs_before


# ---------------- Case study cannot be featured ----------------

def test_case_study_cannot_be_featured(h, ranjit_doc):
    """Submitting featured=True on a case study must be stripped; restore prior featured project after."""
    # Snapshot current featured project (if any) so we can restore it,
    # since apply_featured side-effect would clear it.
    docs = requests.get(f"{BASE}/api/admin/portfolio", headers=h, timeout=30).json()
    prior_featured = next((d for d in docs if d.get("featured") and not d.get("is_case_study")), None)
    pid = ranjit_doc["id"]
    try:
        payload = _put_payload(ranjit_doc, featured=True)
        r = requests.put(f"{BASE}/api/admin/portfolio/{pid}", headers=h, json=payload, timeout=30)
        assert r.status_code == 200
        assert r.json().get("featured") is False
    finally:
        if prior_featured:
            restore = {
                "title": prior_featured["title"], "slug": prior_featured["slug"],
                "client": prior_featured.get("client", ""), "month": prior_featured.get("month"),
                "year": prior_featured.get("year"), "label": prior_featured.get("label", ""),
                "video_url": prior_featured.get("video_url", ""),
                "short_description": prior_featured.get("short_description", ""),
                "brief": prior_featured.get("brief", ""), "what_we_did": prior_featured.get("what_we_did", ""),
                "result_text": prior_featured.get("result_text", ""),
                "results": prior_featured.get("results", []), "chips": prior_featured.get("chips", []),
                "credits": prior_featured.get("credits", ""), "published": prior_featured.get("published", True),
                "featured": True, "is_case_study": False, "cs": {}, "confirm_slug_change": False,
            }
            requests.put(f"{BASE}/api/admin/portfolio/{prior_featured['id']}", headers=h, json=restore, timeout=30)


# ---------------- Create + delete a TEST_ case study with creative link ----------------

def test_create_test_case_study_with_creative_link(h):
    created_id = None
    try:
        payload = {
            "title": "TEST_ CS Playground",
            "slug": "test-cs-playground",
            "client": "TEST_Client",
            "year": 2026,
            "label": "CASE STUDY",
            "video_url": "https://www.youtube.com/watch?v=6kBkiENmCag",
            "short_description": "",
            "brief": "TEST brief",
            "what_we_did": "",
            "result_text": "",
            "results": [],
            "chips": [],
            "credits": "",
            "published": False,
            "featured": False,
            "is_case_study": True,
            "cs": {
                "hook": "TEST hook",
                "card_figures": [{"number": "1M", "label": "Views"}],
                "eyebrow": "TEST EYEBROW",
                "headline_1": "TEST headline one",
                "headline_2": "TEST headline two",
                "lead": "lead",
                "key_line_label": "LABEL", "key_line": "line",
                "credit_chips": ["A", "B"],
                "video_button": "Watch",
                "result_tiles": [{"number": "1M", "label": "views", "source": "YouTube", "platform": "youtube"}],
                "result_note": "",
                "weeks": [{"label": "WEEK 01", "title": "t", "description": "d", "figure": ""}],
                "moment": {"label": "M", "headline": "h", "line": "l", "body": "b"},
                "call_we_made": "call",
                "hit_cards": [{"icon": "mic", "title": "T", "body": "B"}],
            },
        }
        r = requests.post(f"{BASE}/api/admin/portfolio", headers=h, json=payload, timeout=30)
        assert r.status_code == 200, r.text
        created = r.json()
        created_id = created["id"]
        assert created["is_case_study"] is True

        # Add creative link (poster)
        link = requests.post(
            f"{BASE}/api/admin/portfolio/{created_id}/creative-link",
            headers=h,
            json={"url": "https://via.placeholder.com/800x1200.png", "type": "poster"},
            timeout=30,
        )
        assert link.status_code == 200, link.text
        creative = (link.json().get("cs") or {}).get("creative") or []
        assert len(creative) == 1
        assert creative[0]["type"] == "poster"

        # Preview should include the creative
        prev = requests.get(f"{BASE}/api/admin/portfolio/preview/test-cs-playground", headers=h, timeout=30)
        assert prev.status_code == 200
        prev_cs = prev.json().get("cs") or {}
        assert len(prev_cs.get("creative") or []) == 1
    finally:
        if created_id:
            d = requests.delete(f"{BASE}/api/admin/portfolio/{created_id}", headers=h, timeout=30)
            assert d.status_code == 200
