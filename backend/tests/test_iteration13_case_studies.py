"""Iteration 13 — Portfolio case studies: Prabh Gill + Ranjit Bawa."""
import os
import re
import requests
from dotenv import load_dotenv
load_dotenv("/app/frontend/.env")

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")


def test_portfolio_lists_two_case_studies_in_order():
    r = requests.get(f"{BASE}/api/portfolio", timeout=15)
    assert r.status_code == 200
    data = r.json()
    slugs = [c["slug"] for c in data.get("case_studies", [])]
    assert slugs == ["mera-a-ve-tu", "ranjit-bawa-campaign"], slugs
    # featured + items untouched
    assert data.get("featured") is not None


def test_prabh_public_detail():
    r = requests.get(f"{BASE}/api/portfolio/mera-a-ve-tu", timeout=15)
    assert r.status_code == 200
    d = r.json()
    cs = d["cs"]
    assert d["client"] == "Prabh Gill"
    assert d["video_url"] == "https://youtu.be/S115R8T0zRE"
    assert cs["benefits_heading"] == "What this actually bought the artist"
    assert cs["brief_heading"] == "The brief"
    assert cs["call_heading"] == "The call we made"
    tiles = cs["result_tiles"]
    assert tiles[3]["number"] == "₹0"
    assert tiles[3].get("platform") in ("", None)
    weeks_fig = [w.get("figure") for w in cs["weeks"]]
    assert all(weeks_fig), f"all 4 weeks must have figure: {weeks_fig}"
    icons = [h["icon"] for h in cs["hit_cards"]]
    assert "playlist" in icons
    assert d.get("next", {}).get("slug") == "ranjit-bawa-campaign"


def test_ranjit_public_detail():
    r = requests.get(f"{BASE}/api/portfolio/ranjit-bawa-campaign", timeout=15)
    assert r.status_code == 200
    d = r.json()
    cs = d["cs"]
    assert d["client"] == "Ranjit Bawa"
    assert cs["benefits_heading"] == "What a hit actually buys an artist"
    weeks_fig = [w.get("figure") for w in cs["weeks"]]
    assert weeks_fig[0] == "" and weeks_fig[1] == "" and weeks_fig[2] == ""
    assert weeks_fig[3]
    assert len(cs.get("creative", [])) >= 1
    assert d.get("next", {}).get("slug") == "mera-a-ve-tu"


def test_old_slug_404():
    r = requests.get(f"{BASE}/api/portfolio/ranjit-bawa-reel-led-campaign", timeout=15)
    assert r.status_code == 404


def test_share_prabh():
    r = requests.get(f"{BASE}/api/share/portfolio/mera-a-ve-tu", timeout=15)
    assert r.status_code == 200
    html = r.text
    m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    assert m and m.group(1).startswith("Case study:"), m.group(1) if m else None
    mi = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    assert mi and mi.group(1).endswith("mera-a-ve-tu-poster.jpg"), mi.group(1) if mi else None


def test_share_ranjit():
    r = requests.get(f"{BASE}/api/share/portfolio/ranjit-bawa-campaign", timeout=15)
    assert r.status_code == 200
    assert 'og:title' in r.text and 'Case study:' in r.text
