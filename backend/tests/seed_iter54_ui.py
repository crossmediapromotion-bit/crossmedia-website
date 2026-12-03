# Seed / cleanup TEST_ artist + manager for iteration 54 UI checks. Usage: python seed_iter54_ui.py seed|clean
import io
import json
import sys
import uuid
from datetime import datetime, timezone

from openpyxl import Workbook
from test_iteration54_referral_pages_sheet_favicon import _mk_user, db, S, xlsx, rows

F = "/tmp/iter54_ui.json"
if sys.argv[1] == "seed":
    a = _mk_user("uiartist")
    db.artist_wallets.update_one({"user_id": a["id"]}, {"$set": {"bonus_credits": 500, "purchased_credits": 0}})
    m = _mk_user("uimgr", role="admin", admin_role="manager")
    for name, data in [("twelve.xlsx", xlsx(rows(12))), ("nofollowers.xlsx", xlsx(rows(3), headers=("Page Name", "Platform", "Handle or Link", "Category"))),
                       ("onebad.xlsx", xlsx(rows(6) + [("", "Instagram", "@x", 1000, "Meme")])), ("five.xlsx", xlsx(rows(5, 100000)))]:
        open(f"/tmp/iter54_{name}", "wb").write(data)
    json.dump({"artist": a["email"], "artist_id": a["id"], "mgr": m["email"], "ids": S["users"]}, open(F, "w"))
    print(open(F).read())
else:
    st = json.load(open(F))
    ids = st["ids"]
    db.campaigns.delete_many({"artist_id": {"$in": ids}})
    for c in ("service_orders", "credit_transactions", "notifications", "artist_wallets"):
        db[c].delete_many({"user_id": {"$in": ids}})
    db.users.delete_many({"id": {"$in": ids}})
    pk = [p["id"] for p in db.pages_packages.find({"title": {"$regex": "^TEST_"}}, {"id": 1})]
    db.pages_bundle_sheets.delete_many({"bundle_id": {"$in": pk}})
    db.pages_packages.delete_many({"id": {"$in": pk}})
    print("cleaned", len(ids), len(pk))
