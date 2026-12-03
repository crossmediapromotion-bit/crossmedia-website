# UI seed for iteration 76 admin row-click tests. `python ui_seed_iter76.py <campaign_id>` seeds, `python ui_seed_iter76.py clean` removes (by fixed ids).
import sys

from pymongo import MongoClient


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')


mdb = MongoClient(_env("MONGO_URL"))[_env("DB_NAME")]
ART = "4287eaff-fb02-43b7-bdc6-51e8dcd34c57"
NOW = "2026-11-10T07:00:00+00:00"
if sys.argv[1] == "clean":
    print(mdb.free_service_requests.delete_many({"id": "TEST_it76_dist"}).deleted_count, mdb.campaign_drafts.delete_many({"id": "TEST_it76_draft"}).deleted_count,
          mdb.redrafts.delete_many({"id": "TEST_it76_rd"}).deleted_count, mdb.show_bookings_campaigns.delete_many({"id": "TEST_it76_show"}).deleted_count)
    sys.exit()
cid = sys.argv[1]
mdb.free_service_requests.insert_one({"id": "TEST_it76_dist", "request_type": "distribution", "artist_id": ART, "artist_name": "TD Test", "dist_status": "under_review",
                                      "payload": {"song_title": "TEST_It76 Song", "release_type": "Single", "language": "Hindi", "release_date": "2026-12-01"}, "created_at": NOW, "status": "pending"})
mdb.campaign_drafts.insert_one({"id": "TEST_it76_draft", "campaign_id": cid, "campaign_name": "TEST_UISong2 76", "artist_id": ART, "influencer_id": "TEST_inf", "status": "pending_review",
                                "current_version": 1, "versions": [{"version": 1, "media_url": "", "poster_url": "", "uploaded_at": NOW}], "content_type": "reel",
                                "live": {"status": "pending", "url": "https://instagram.com/p/test76", "submitted_at": NOW}, "created_at": NOW})
mdb.redrafts.insert_one({"id": "TEST_it76_rd", "campaign_id": cid, "campaign_name": "TEST_UISong2 76", "artist_id": ART, "influencer_id": "TEST_inf", "credits": 10, "creator_credits": 10,
                         "creator_inr": 100, "status": "awaiting_creator", "deadline": "2026-11-20T07:00:00+00:00", "created_at": NOW})
mdb.show_bookings_campaigns.insert_one({"id": "TEST_it76_show", "artist_id": ART, "artist_name": "TD Test", "package_name": "TEST_Basic", "credits_paid": 100, "days": 7, "leads_count": 0,
                                        "status": "active", "created_at": NOW})
print("seeded")
