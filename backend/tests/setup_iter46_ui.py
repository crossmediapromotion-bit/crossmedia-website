# UI seed for iteration 46 (TEST_ data; removed by cleanup_iter46.py)
import sys, json
sys.path.insert(0, "/app/backend/tests")
import test_iteration46_promo_lifecycle as T
out = {}
cid, inf, _ = T.mk_creator("t8u", rate=5000); out["t8u"] = T.db.users.find_one({"id": cid})["email"]
cid, inf, _ = T.mk_creator("t13u"); camp = T.mk_campaign(inf, 3000)
out["t13u_id"] = cid
ids = []
for i, days in enumerate([6, 3, 1, 0]):
    ids.append(T.mk_draft(cid, inf, camp, fee=3000 + i * 100, live={"url": f"https://www.instagram.com/p/TESTQ{i}/", "url_norm": f"instagram.com/p/testq{i}", "status": "pending",
                         "posted_at": T.now(days=-days, hours=-1), "submitted_at": T.now(days=-days)}))
out["q_ids"] = ids
cid, inf, _ = T.mk_creator("t10u"); camp = T.mk_campaign(inf, 3000)
out["t10u"] = T.db.users.find_one({"id": cid})["email"]
out["cd_pending"] = T.mk_draft(cid, inf, camp, status="pending_review", review_due_at=T.now(hours=10), review_started_at=T.now(hours=-14))
out["cd_approved"] = T.mk_draft(cid, inf, camp, status="approved", auto_approved=True)
json.dump(out, open("/tmp/t46/ui.json", "w")); print(out)
