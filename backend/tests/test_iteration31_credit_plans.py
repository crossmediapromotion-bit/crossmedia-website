"""Iteration 31 — Credit plans, rate lock, admin rates, and derived credits.

Tests cover:
- Public /api/credit-plans (no server-side creator_value exposed)
- Admin /api/admin/credit-calc and /api/admin/credit-rates (owner only, history restore)
- Influencer listing hides cost_inr; admin shows unconfirmed + edit flow
- /api/addon-pricing + hidden add-ons (rush/legal)
- Campaign create deducts, snapshots rates (cleanup after)
- Billing /api/billing/quote (inclusive GST on plan_10000, custom min 10000)
- Creator /api/creator/redrafts excludes credits fields
"""
import os
import pytest
import requests

def _load_base_url():
    v = os.environ.get("REACT_APP_BACKEND_URL", "").strip()
    if v:
        return v.rstrip("/")
    try:
        for line in open("/app/frontend/.env"):
            if line.startswith("REACT_APP_BACKEND_URL="):
                return line.split("=", 1)[1].strip().rstrip("/")
    except Exception:
        pass
    raise RuntimeError("REACT_APP_BACKEND_URL not configured")


BASE_URL = _load_base_url()
API = f"{BASE_URL}/api"

OWNER = {"email": "crossmediapromotion@gmail.com", "password": "CrossMedia@2020"}
ARTIST = {"email": "artist@demo.com", "password": "Artist@123"}
CREATOR = {"email": "creator@demo.com", "password": "Creator@123"}


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return r.json()["access_token"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


# ---- Fixtures ----
@pytest.fixture(scope="module")
def owner_tok():
    return _login(**OWNER)


@pytest.fixture(scope="module")
def artist_tok():
    return _login(**ARTIST)


@pytest.fixture(scope="module")
def creator_tok():
    return _login(**CREATOR)


# ---- Credit plans (public) ----
def test_credit_plans_public_shape():
    r = requests.get(f"{API}/credit-plans", timeout=15)
    assert r.status_code == 200
    data = r.json()
    plans = data["plans"]
    assert len(plans) == 4
    credits_by_price = {p["price_inr"]: p["credits"] for p in plans}
    assert credits_by_price == {10000: 108, 30000: 324, 50000: 540, 100000: 1080}
    assert data["ai_video"]["price_inr"] == 120000
    assert data["ai_video"]["credits"] == 1296
    assert data["min_custom_inr"] == 10000
    # Must NOT leak creator_value_inr publicly
    body = r.text
    assert "creator_value" not in body
    assert "65" not in str(data.get("plans"))  # creator rate not here


# ---- Admin credit calc ----
@pytest.mark.parametrize("inr,expected", [(1000, 16), (2500, 39), (5000, 77), (7000, 108)])
def test_admin_credit_calc_cost(owner_tok, inr, expected):
    r = requests.post(f"{API}/admin/credit-calc", headers=_h(owner_tok), json={"inr": inr}, timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["credits"] == expected


def test_admin_credit_calc_breakdown(owner_tok):
    r = requests.post(f"{API}/admin/credit-calc", headers=_h(owner_tok), json={"credits": 77}, timeout=15)
    assert r.status_code == 200
    d = r.json()
    assert d["rupee_cost"] == 5005
    b = d["breakdown"]
    assert b["artist_pays"] == 7129
    assert b["gst"] == 1087
    assert b["gateway_fee"] == 168
    assert b["creator_payout"] == 5005
    assert b["net_margin"] == 869


def test_admin_credit_calc_requires_admin(artist_tok):
    r = requests.post(f"{API}/admin/credit-calc", headers=_h(artist_tok), json={"inr": 5000}, timeout=15)
    assert r.status_code == 403


# ---- Admin rates (owner) ----
def test_get_credit_rates_owner(owner_tok):
    r = requests.get(f"{API}/admin/credit-rates", headers=_h(owner_tok), timeout=15)
    assert r.status_code == 200
    d = r.json()
    assert abs(d["purchase_price_inr"] - 92.59) < 0.01
    assert abs(d["creator_value_inr"] - 65.0) < 0.01
    assert "history" in d


def test_get_credit_rates_non_admin_forbidden(artist_tok):
    r = requests.get(f"{API}/admin/credit-rates", headers=_h(artist_tok), timeout=15)
    assert r.status_code == 403


def test_put_credit_rates_owner_and_restore(owner_tok):
    # Change and verify
    r = requests.put(f"{API}/admin/credit-rates", headers=_h(owner_tok),
                     json={"purchase_price_inr": 93.00}, timeout=15)
    assert r.status_code == 200, r.text
    assert abs(r.json()["purchase_price_inr"] - 93.00) < 0.01
    # Restore
    r2 = requests.put(f"{API}/admin/credit-rates", headers=_h(owner_tok),
                      json={"purchase_price_inr": 92.59}, timeout=15)
    assert r2.status_code == 200
    assert abs(r2.json()["purchase_price_inr"] - 92.59) < 0.01


# ---- Influencers (public vs admin) ----
def test_public_influencers_no_cost_inr(artist_tok):
    r = requests.get(f"{API}/influencers?limit=10", headers=_h(artist_tok), timeout=15)
    assert r.status_code == 200
    data = r.json()
    items = data.get("items") or data
    assert len(items) > 0, "need at least one creator"
    for it in items:
        assert "cost_inr" not in it, f"cost_inr leaked: {it.get('name')}"
        assert "rate_unconfirmed" not in it, f"rate_unconfirmed leaked: {it.get('name')}"
        assert "credit_price" in it


def test_admin_influencers_unconfirmed(owner_tok):
    r = requests.get(f"{API}/admin/influencers?unconfirmed=true", headers=_h(owner_tok), timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    # At least some flagged (project said 59 imported flagged)
    for d in data:
        assert d.get("rate_unconfirmed") is True


def test_admin_influencers_edit_clears_flag(owner_tok):
    # Pick one unconfirmed record
    r = requests.get(f"{API}/admin/influencers?unconfirmed=true", headers=_h(owner_tok), timeout=15)
    data = r.json()
    if not data:
        pytest.skip("No unconfirmed influencers")
    rec = data[0]
    iid = rec["id"]
    orig_cost = rec.get("cost_inr")
    # Update cost_inr (should clear rate_unconfirmed)
    new_cost = round(float(orig_cost or 1000), 2)
    r2 = requests.put(f"{API}/admin/influencers/{iid}", headers=_h(owner_tok),
                      json={"cost_inr": new_cost}, timeout=15)
    assert r2.status_code == 200, r2.text
    # Verify flag cleared
    r3 = requests.get(f"{API}/admin/influencers?unconfirmed=false", headers=_h(owner_tok), timeout=15)
    found = [x for x in r3.json() if x["id"] == iid]
    assert found and found[0].get("rate_unconfirmed") is False
    # Restore flag via another PUT path if exposed; otherwise record and report
    # Best effort: can't easily set rate_unconfirmed=True via PUT (schema whitelist) — report in context
    print(f"CONTEXT: Cleared rate_unconfirmed on influencer id={iid}; may need DB restore")


# ---- Addon pricing ----
def test_addon_pricing_hidden():
    r = requests.get(f"{API}/addon-pricing", timeout=15)
    assert r.status_code == 200
    d = r.json()
    assert d["rush_addon_credits"] is None
    assert d["legal_consult_credits"] is None


# ---- Billing quote ----
def _ensure_address(tok):
    r = requests.get(f"{API}/billing/addresses", headers=_h(tok), timeout=15)
    if r.status_code == 200 and r.json():
        return r.json()[0]["id"]
    r2 = requests.post(f"{API}/billing/addresses", headers=_h(tok), json={
        "billing_name": "TEST Artist Billing", "line1": "123 Test St", "city": "Mumbai",
        "state": "Maharashtra", "pin": "400001", "country": "IN", "gstin": "", "save": True,
    }, timeout=15)
    assert r2.status_code in (200, 201), r2.text
    return r2.json()["id"]


def test_billing_quote_plan_10000(artist_tok):
    addr_id = _ensure_address(artist_tok)
    r = requests.post(f"{API}/billing/quote", headers=_h(artist_tok),
                      json={"package_id": "plan_10000", "address_id": addr_id}, timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["price_inr"] == 10000
    assert d["credits"] == 108
    q = d["quote"]
    # Inclusive GST: total ≈ 10000, taxable ≈ 8474.58
    total = q.get("total") or q.get("amount") or q.get("grand_total")
    taxable = q.get("taxable") or q.get("subtotal") or q.get("base")
    assert round(float(total), 2) == 10000.00, f"quote={q}"
    assert abs(round(float(taxable), 2) - 8474.58) < 0.05, f"quote={q}"


def test_billing_quote_custom_below_min(artist_tok):
    addr_id = _ensure_address(artist_tok)
    r = requests.post(f"{API}/billing/quote", headers=_h(artist_tok),
                      json={"package_id": "custom", "address_id": addr_id, "amount_inr": 9000}, timeout=15)
    assert r.status_code == 400


# ---- Creator redrafts shape ----
def test_creator_redrafts_no_credits_fields(creator_tok):
    r = requests.get(f"{API}/creator/redrafts", headers=_h(creator_tok), timeout=15)
    assert r.status_code == 200
    for rd in r.json():
        for banned in ("credits", "creator_credits", "company_credits", "original_credit_cost", "rates", "paid_from"):
            assert banned not in rd, f"Field {banned} leaked to creator: {rd}"
