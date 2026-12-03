# UI seed 2 for iteration 46 (advance requests for admin UI)
import sys, json
sys.path.insert(0, "/app/backend/tests")
import test_iteration46_promo_lifecycle as T
ui = json.load(open("/tmp/t46/ui.json"))
for tag in ("a1", "a2"):
    cid, inf, s = T.mk_creator("t6" + tag, eligible=True)
    camp = T.mk_campaign(inf, 20000, assign_cid=cid)
    ui["adv_" + tag] = s.post(f"{T.API}/creator/advances", json={"campaign_id": camp}).json()["id"]
    ui["adv_" + tag + "_email"] = T.db.users.find_one({"id": cid})["email"]
u = T.db.users.find_one({"email": ui["t8u"]})
ui["t8u_rid"] = T.db.rate_change_requests.find_one({"creator_id": u["id"]})["id"]
ui["t7_id"] = open("/tmp/t46/t7_id").read()
json.dump(ui, open("/tmp/t46/ui.json", "w")); print(ui)
