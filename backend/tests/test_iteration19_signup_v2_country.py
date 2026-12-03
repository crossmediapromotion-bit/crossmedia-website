"""Iteration 19 — Signup v2: country derived from phone picker (no country field), +1 requires US/CA.

Covers:
- Country derived from phone country for non +1 (sending country='US' with +44 phone => GB).
- +1 phone with country missing/invalid => 400 'Choose United States or Canada'.
- +1 phone with CA => country saved as CA.
- Hidden-field proof: other paths' extra fields not saved.
- Business GSTIN/tax_id persisted; artist/creator required-field 400s preserved.
- Cleanup of TEST_ users (+wallets, email_verifications).
"""
import os
import time
import uuid
import requests
import pytest
from pymongo import MongoClient

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

mongo = MongoClient(MONGO_URL)[DB_NAME]


def _email():
    return f"test_i19_{uuid.uuid4().hex[:10]}@example.com"


def _base_payload(path, **over):
    p = {
        "path": path,
        "name": "TEST User",
        "phone": "+447400123456",
        "whatsapp": "",
        "country": "",
        "city": "London",
        "terms_accepted": True,
        "email": _email(),
        "password": "TestPass123!",
    }
    if path == "artist":
        p.update({"stage_name": "TEST_Stage", "instagram": "@test", "music_language": "English"})
    elif path == "business":
        p.update({"company_name": "TEST Co", "business_kind": "", "releases_per_year": ""})
    elif path == "creator":
        p.update({
            "instagram": "@test",
            "follower_range": "10K–50K",
            "content_types": ["Comedy"],
            "audience_region": "UK",
        })
    p.update(over)
    return p


@pytest.fixture(scope="module")
def s():
    return requests.Session()


def _register(s, payload):
    r = s.post(f"{BASE_URL}/api/auth/v2/register", json=payload, timeout=15)
    return r


# ---- country derivation ----

def test_country_derived_from_uk_phone_overrides_wrong_body_country(s):
    p = _base_payload("artist", phone="+447400123456", country="US")  # wrong country in body
    r = _register(s, p)
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["country"] == "GB"
    assert u["phone"].startswith("+44")


def test_country_derived_from_india_phone(s):
    p = _base_payload("business", phone="+919876543211", country="")
    r = _register(s, p)
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["country"] == "IN"


def test_plus1_requires_us_or_ca(s):
    p = _base_payload("artist", phone="+14155552671", country="")
    r = _register(s, p)
    assert r.status_code == 400
    assert "United States or Canada" in r.text


def test_plus1_with_ca_saves_country_ca(s):
    p = _base_payload("creator", phone="+14165550123", country="CA")
    r = _register(s, p)
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["country"] == "CA"


def test_plus1_with_us_saves_country_us(s):
    p = _base_payload("artist", phone="+12125550123", country="US")
    r = _register(s, p)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["country"] == "US"


# ---- hidden-field proof: extras of other paths not saved ----

def test_creator_payload_extras_from_other_paths_not_saved(s):
    email = _email()
    p = _base_payload(
        "creator",
        phone="+447400123457",
        country="",
        email=email,
        # extras that belong to artist/business paths
        stage_name="SHOULDNOT",
        music_language="Hindi",
        spotify="https://spotify.example/x",
        company_name="SHOULDNOT",
        business_kind="Brand",
        tax_id="XX",
    )
    r = _register(s, p)
    assert r.status_code == 200, r.text
    time.sleep(0.3)
    doc = mongo.users.find_one({"email": email})
    assert doc is not None
    assert doc.get("signup_path") == "creator"
    for k in ("stage_name", "music_language", "spotify", "company_name", "business_kind", "tax_id"):
        assert k not in doc, f"creator user leaked {k}: {doc.get(k)!r}"


def test_business_payload_extras_from_other_paths_not_saved(s):
    email = _email()
    p = _base_payload("business", phone="+919876543212", email=email,
                      stage_name="SHOULDNOT", follower_range="1M+", content_types=["Comedy"])
    r = _register(s, p)
    assert r.status_code == 200, r.text
    time.sleep(0.3)
    doc = mongo.users.find_one({"email": email})
    for k in ("stage_name", "follower_range", "content_types"):
        assert k not in doc, f"business user leaked {k}: {doc.get(k)!r}"


# ---- required-field 400s ----

def test_business_missing_company_name(s):
    p = _base_payload("business", company_name="")
    r = _register(s, p)
    assert r.status_code == 400
    assert "Company" in r.text or "company" in r.text


def test_artist_missing_stage_name(s):
    p = _base_payload("artist", stage_name="")
    r = _register(s, p)
    assert r.status_code == 400


def test_gstin_persists_for_india_business(s):
    email = _email()
    p = _base_payload("business", phone="+919876543213", email=email, tax_id="27AAAAA0000A1Z5")
    r = _register(s, p)
    assert r.status_code == 200, r.text
    doc = mongo.users.find_one({"email": email})
    assert doc.get("country") == "IN"
    assert doc.get("tax_id") == "27AAAAA0000A1Z5"


# ---- cleanup ----

def test_zz_cleanup():
    users = list(mongo.users.find({"email": {"$regex": "^test_i19"}}, {"id": 1, "email": 1}))
    ids = [u["id"] for u in users]
    if ids:
        mongo.artist_wallets.delete_many({"user_id": {"$in": ids}})
        mongo.creator_wallets.delete_many({"user_id": {"$in": ids}})
        mongo.email_verifications.delete_many({"user_id": {"$in": ids}})
        mongo.users.delete_many({"id": {"$in": ids}})
    remaining = mongo.users.count_documents({"email": {"$regex": "^test_i19"}})
    assert remaining == 0
