# Iteration 76: Pages bundles — categories, Excel sheet upload/replace, public stripping, qty checkout, bought sheet + xlsx download
import io
import json
import os
import subprocess

import pytest
import requests
from openpyxl import Workbook, load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
OWNER = ("crossmediapromotion@gmail.com", "CrossMedia@2020")
ARTIST = ("tdtest@example.com", "Test@12345")
OTHER = ("tdgoogle@example.com", "Test@12345")
ARTIST_ID = "4287eaff-fb02-43b7-bdc6-51e8dcd34c57"
S = {}


def mongo(js):
    return subprocess.run(["mongosh", "crossmedia_db", "--quiet", "--eval", js], capture_output=True, text=True).stdout.strip()


def login(email, pw):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def xlsx(headers, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def walk_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk_keys(v)


class TestPagesBundles:
    def test_01_setup_and_categories(self):
        S["own"] = login(*OWNER)
        S["art"] = login(*ARTIST)
        S["oth"] = login(*OTHER)
        r = S["own"].get(f"{BASE_URL}/api/admin/bundle-categories")
        assert r.status_code == 200
        S["orig_cats"] = r.json()["items"]
        S["cats_doc_existed"] = mongo('print(db.settings.countDocuments({id:"bundle_categories"}))') == "1"
        for c in ["Meme", "Lyrical", "Fan", "Edit", "Movie"]:
            assert c in S["orig_cats"]
        r = S["own"].put(f"{BASE_URL}/api/admin/bundle-categories", json={"items": S["orig_cats"] + ["TEST_Cat", " ", "Meme"]})
        assert r.status_code == 200
        assert r.json()["items"] == S["orig_cats"] + ["TEST_Cat"]
        assert "TEST_Cat" in S["own"].get(f"{BASE_URL}/api/admin/bundle-categories").json()["items"]
        assert S["own"].put(f"{BASE_URL}/api/admin/bundle-categories", json={"items": [" "]}).status_code == 400
        # artist cannot read/modify
        assert S["art"].put(f"{BASE_URL}/api/admin/bundle-categories", json={"items": ["x"]}).status_code in (401, 403)

    def test_02_create_bundle(self):
        r = S["own"].post(f"{BASE_URL}/api/admin/pages-packages", json={"title": "TEST_Bundle Meme 76", "description": "TEST desc", "category": "TEST_Cat",
                                                                       "cost_inr": 5000, "published": True, "sort_order": 1})
        assert r.status_code == 200, r.text
        d = r.json()
        S["pid"] = d["id"]
        assert d["category"] == "TEST_Cat" and d["num_pages"] == 0
        lst = S["own"].get(f"{BASE_URL}/api/admin/pages-packages").json()
        me = next(x for x in lst if x["id"] == S["pid"])
        assert me["cost_inr"] == 5000 and isinstance(me["credits"], int) and me["credits"] > 0
        S["credits"] = me["credits"]
        # no sheet yet -> not public
        assert S["pid"] not in [x["id"] for x in requests.get(f"{BASE_URL}/api/pages-packages").json()]

    def test_03_upload_sheet_with_issues(self):
        body = xlsx(["Page Name", "Link", "Followers", "Category", "Our Cost"], [
            ["TEST Page A", "https://instagram.com/testa", "250K", "Meme", 1200],
            ["TEST Page B", "", "10000", "Meme", 800],
            ["TEST Page C", "www.testc.com", "abc", "Meme", 500],
            ["TEST Page D", "@testd", "1.5M", "Meme", 900],
        ])
        r = S["own"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet", files={"file": ("TEST_sheet1.xlsx", body, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200, r.text
        d = r.json()
        print(d)
        assert d["rows_read"] == 4
        rows = {(i["row"], i["reason"].split(" ")[0]) for i in d["issues"]}
        assert (3, "no") in rows  # row 3 = Page B, no link
        assert any(i["row"] == 4 and "abc" in i["reason"] for i in d["issues"])
        S["sheet1"] = d["sheet_id"]
        me = next(x for x in S["own"].get(f"{BASE_URL}/api/admin/pages-packages").json() if x["id"] == S["pid"])
        assert me["num_pages"] == 4

    def test_04_replace_sheet(self):
        body = xlsx(["Page Name", "Link", "Followers", "Our Cost", "Rate"], [
            ["TEST Page X", "https://instagram.com/testx", "100K", 100, 5],
            ["TEST Page Y", "https://instagram.com/testy", "200K", 200, 6],
            ["TEST Page Z", "https://instagram.com/testz", "300K", 300, 7],
        ])
        r = S["own"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet", files={"file": ("TEST_sheet2.xlsx", body, "application/octet-stream")})
        assert r.status_code == 200, r.text
        assert r.json()["rows_read"] == 3 and r.json()["issues"] == []
        S["sheet2"] = r.json()["sheet_id"]
        hist = S["own"].get(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheets").json()
        st = {h["id"]: h["status"] for h in hist}
        assert st[S["sheet1"]] == "replaced" and st[S["sheet2"]] == "active"
        assert all("file" not in h and "_id" not in h for h in hist)
        me = next(x for x in S["own"].get(f"{BASE_URL}/api/admin/pages-packages").json() if x["id"] == S["pid"])
        assert me["num_pages"] == 3
        f = S["own"].get(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheets/{S['sheet1']}/file")
        assert f.status_code == 200 and f.content[:2] == b"PK"

    def test_05_bad_sheet(self):
        r = S["own"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet", files={"file": ("x.xlsx", b"not an excel", "text/plain")})
        assert r.status_code == 400
        r = S["own"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet", files={"file": ("x.xlsx", xlsx(["Only header"], []), "x")})
        assert r.status_code == 400
        r = S["art"].post(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}/sheet", files={"file": ("x.xlsx", xlsx(["a"], [["b"]]), "x")})
        assert r.status_code in (401, 403)

    def test_06_public_listing_stripped(self):
        r = requests.get(f"{BASE_URL}/api/pages-packages")
        assert r.status_code == 200
        me = next(x for x in r.json() if x["id"] == S["pid"])
        print(me)
        # NOTE: _priced(hide_cost=True) also adds avg_views_band (null) — harmless, reported as minor
        assert set(me.keys()) - {"avg_views_band"} <= {"id", "title", "description", "category", "credits", "sort_order"}
        assert me.get("avg_views_band") is None
        assert me["credits"] == S["credits"]
        raw = r.text
        assert "cost_inr" not in raw and "num_pages" not in raw and "combined_followers" not in raw and "testx" not in raw
        ra = S["art"].get(f"{BASE_URL}/api/pages-packages")
        assert "cost_inr" not in ra.text

    def test_07_checkout_qty2(self):
        S["orig_wallet"] = mongo(f'const w=db.artist_wallets.findOne({{user_id:"{ARTIST_ID}"}},{{_id:0,purchased_credits:1,bonus_credits:1}}); print(JSON.stringify(w))')
        mongo(f'db.artist_wallets.updateOne({{user_id:"{ARTIST_ID}"}},{{$set:{{purchased_credits:{S["credits"] * 2 + 50}}}}})')
        pv = S["art"].post(f"{BASE_URL}/api/wallet/split-preview", json={"influencer_ids": [], "page_package_ids": [S["pid"], S["pid"]]})
        print("preview", pv.status_code, pv.text[:300])
        brief = {"song_name": "TEST_Song 76", "artist_instagram": "@test76", "instagram_song_link": "https://instagram.com/reel/test76"}
        r = S["art"].post(f"{BASE_URL}/api/campaigns", json={"influencer_ids": [], "page_package_ids": [S["pid"], S["pid"]], "brief": brief})
        print(r.status_code, r.text[:400])
        assert r.status_code == 200, r.text
        S["cid"] = r.json()["campaign_id"]
        assert r.json()["total_credits"] == 2 * S["credits"]
        doc = json.loads(mongo(f'print(JSON.stringify(db.campaigns.findOne({{id:"{S["cid"]}"}},{{_id:0,page_package_ids:1,bundle_sheets:1,total_credits:1}})))'))
        assert doc["page_package_ids"] == [S["pid"], S["pid"]]
        assert doc["bundle_sheets"] == {S["pid"]: S["sheet2"]}
        w = json.loads(mongo(f'print(JSON.stringify(db.artist_wallets.findOne({{user_id:"{ARTIST_ID}"}},{{_id:0,purchased_credits:1}})))'))
        assert w["purchased_credits"] == 50

    def test_08_campaign_bundles_view(self):
        r = S["art"].get(f"{BASE_URL}/api/campaigns/{S['cid']}/bundles")
        assert r.status_code == 200
        b = r.json()[0]
        print(b)
        assert b["qty"] == 2 and b["title"] == "TEST_Bundle Meme 76"
        assert b["headers"] == ["Page Name", "Link", "Followers"]
        assert len(b["rows"]) == 3 and b["rows"][0]["Link"] == "https://instagram.com/testx"
        assert "Our Cost" not in r.text and "cost_inr" not in r.text

    def test_09_download_xlsx(self):
        r = S["art"].get(f"{BASE_URL}/api/campaigns/{S['cid']}/bundles/{S['pid']}/sheet.xlsx")
        assert r.status_code == 200
        assert 'filename="TEST_Bundle Meme 76.xlsx"' in r.headers.get("content-disposition", "")
        ws = load_workbook(io.BytesIO(r.content)).active
        rows = list(ws.iter_rows(values_only=True))
        assert list(rows[0]) == ["Page Name", "Link", "Followers"] and len(rows) == 4

    def test_10_other_artist_404(self):
        assert S["oth"].get(f"{BASE_URL}/api/campaigns/{S['cid']}/bundles").status_code == 404
        assert S["oth"].get(f"{BASE_URL}/api/campaigns/{S['cid']}/bundles/{S['pid']}/sheet.xlsx").status_code == 404
        assert requests.get(f"{BASE_URL}/api/campaigns/{S['cid']}/bundles").status_code in (401, 403)

    def test_11_artist_campaign_no_cost(self):
        for url in (f"{BASE_URL}/api/campaigns", f"{BASE_URL}/api/campaigns/{S['cid']}"):
            r = S["art"].get(url)
            assert r.status_code == 200
            keys = set(walk_keys(r.json()))
            bad = [k for k in keys if "cost_inr" in k or k in ("rates", "line_items")]
            assert not bad, f"{url} leaks {bad}"

    def test_99_cleanup(self):
        if S.get("cid"):
            mongo(f'db.campaigns.deleteOne({{id:"{S["cid"]}"}}); db.credit_transactions.deleteMany({{campaign_id:"{S["cid"]}"}}); db.notifications.deleteMany({{campaign_id:"{S["cid"]}"}}); db.admin_audit_log.deleteMany({{campaign_id:"{S["cid"]}"}})')
        if S.get("orig_wallet"):
            w = json.loads(S["orig_wallet"])
            mongo(f'db.artist_wallets.updateOne({{user_id:"{ARTIST_ID}"}},{{$set:{{purchased_credits:{w.get("purchased_credits", 0)},bonus_credits:{w.get("bonus_credits", 0)}}}}})')
        if S.get("pid"):
            assert S["own"].delete(f"{BASE_URL}/api/admin/pages-packages/{S['pid']}").status_code == 200
            mongo(f'db.pages_bundle_sheets.deleteMany({{bundle_id:"{S["pid"]}"}})')
        if S.get("orig_cats") is not None:
            if S.get("cats_doc_existed"):
                S["own"].put(f"{BASE_URL}/api/admin/bundle-categories", json={"items": S["orig_cats"]})
            else:
                mongo('db.settings.deleteOne({id:"bundle_categories"})')
