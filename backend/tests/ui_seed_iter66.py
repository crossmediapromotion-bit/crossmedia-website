# Seed / cleanup TEST_ data for iteration 66 UI checks. Usage: python ui_seed_iter66.py seed|draft|cleanup
import json
import sys

sys.path.insert(0, "/app/backend/tests")
import test_iteration66_managed_delivery as t  # noqa: E402

cmd = sys.argv[1]
if cmd == "seed":
    g = t.setup.__wrapped__() if hasattr(t.setup, "__wrapped__") else None
    next(g)
    ids = t.S["ids"]
    ids["tag"] = t.TAG
    # also a platform (login) creator card for the negative UI check
    json.dump(ids, open("/tmp/it66_ui.json", "w"))
    print(json.dumps(ids))
elif cmd == "draft":
    ids = json.load(open("/tmp/it66_ui.json"))
    H = t._login("crossmediapromotion@gmail.com", "CrossMedia@2020")
    r = t.requests.post(f"{t.BASE_URL}/api/admin/campaign-drafts", headers=H, json={"campaign_id": ids["campaign"], "influencer_id": ids["card"], "media_url": "/api/files/test.mp4", "content_type": "Instagram Reel"})
    did = r.json()["id"]
    t.mdb.campaign_drafts.update_one({"id": did}, {"$set": {"status": "approved", "approved_at": t.now().isoformat()}})
    ids["drafts"].append(did)
    json.dump(ids, open("/tmp/it66_ui.json", "w"))
    print(did)
elif cmd == "cleanup":
    ids = json.load(open("/tmp/it66_ui.json"))
    t.cleanup_all(ids)
    print("cleaned")
