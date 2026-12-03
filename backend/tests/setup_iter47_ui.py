# UI seed for iteration 47 (TEST_ data; removed by cleanup_iter46.py)
import sys, json
sys.path.insert(0, "/app/backend/tests")
import test_iteration46_promo_lifecycle as T
cid, inf, _ = T.mk_creator("t47u"); camp = T.mk_campaign(inf, 3000, assign_cid=cid)
T.db.campaigns.update_one({"id": camp}, {"$set": {"name": "TEST_Song", "brief.song_name": "TEST_Song"}})
did = T.mk_draft(cid, inf, camp, status="approved", auto_approved=True)
pend = T.mk_draft(cid, inf, camp, status="pending_review", review_due_at=T.now(hours=10))
out = {"camp": camp, "did": did, "pend": pend, "email": T.db.users.find_one({"id": cid})["email"]}
json.dump(out, open("/tmp/t47ui.json", "w")); print(out)
