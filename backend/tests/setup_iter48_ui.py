# UI seed for iteration 48 (TEST_ data). Run cleanup with: python setup_iter48_ui.py cleanup
import sys, json
sys.path.insert(0, "/app/backend/tests")
import test_iteration48_assignment_cancel as T
if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/t48ui.json"))
    T.C.update(d["C"])
    g = T.cleanup.__wrapped__() if hasattr(T.cleanup, "__wrapped__") else None
    ids, camps = d["C"]["users"], d["C"]["camps"]
    T.db.influencers.delete_many({"id": {"$in": d["C"]["infs"]}})
    for c, k in (("campaign_drafts", "campaign_id"), ("campaign_assignments", "campaign_id"), ("notifications", "campaign_id"), ("admin_audit_log", "campaign_id"), ("credit_transactions", "campaign_id")):
        T.db[c].delete_many({k: {"$in": camps}})
    T.db.campaigns.delete_many({"id": {"$in": camps}})
    for c, k in (("campaign_assignments", "creator_user_id"), ("notifications", "user_id"), ("creator_reliability", "creator_id"), ("admin_audit_log", "creator_id"), ("creator_wallets", "user_id")):
        T.db[c].delete_many({k: {"$in": ids}})
    T.db.users.delete_many({"id": {"$in": ids}})
    T.set_wallet(0, 0); print("cleaned"); sys.exit()
a = T._sess("uia"); b = T._sess("uib"); n = T._sess("uinew")
camp = T.mk_campaign([a.inf, b.inf], credits=10)
aid = T.accept(a, camp, days_ago=5); bid = T.accept(b, camp, days_ago=3)
T.set_wallet(100, 5)
art = T.login("tdtest@example.com", T.PW)
adm = T.login("crossmediapromotion@gmail.com", "CrossMedia@2020")
out = {"camp": camp, "aid": aid, "bid": bid, "a_email": T.db.users.find_one({"id": a.cid})["email"], "a_cid": a.cid, "new_inf": n.inf,
       "artist_token": art.headers["Authorization"][7:], "admin_token": adm.headers["Authorization"][7:],
       "a_token": a.headers["Authorization"][7:], "C": T.C}
json.dump(out, open("/tmp/t48ui.json", "w")); print(json.dumps({k: v for k, v in out.items() if "token" not in k and k != "C"}))
