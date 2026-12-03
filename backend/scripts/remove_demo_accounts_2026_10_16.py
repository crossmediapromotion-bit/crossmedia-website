"""Removes the demo accounts and every record tied to them; clears non-uploaded creator photos (dicebear/scraped). Logged in cleanup_log."""
import asyncio
import os
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
EMAILS = ["artist@demo.com", "creator@demo.com", "enterprise@demo.com", "creator2@demo.com"]
KEYS = ["user_id", "artist_id", "creator_user_id", "owner_id", "creator_id"]
REASON = "demo account with a public password; approved for deletion 2026-10-16"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = datetime.now(timezone.utc).isoformat()
    users = await db.users.find({"email": {"$in": EMAILS}}, {"_id": 0, "id": 1, "email": 1, "role": 1}).to_list(10)
    ids = [u["id"] for u in users]
    summary = {}
    if ids:
        q = {"$or": [{k: {"$in": ids}} for k in KEYS]}
        for coll in await db.list_collection_names():
            if coll in ("users", "cleanup_log"):
                continue
            if coll == "uploads":
                n = (await db.uploads.update_many({"owner_id": {"$in": ids}}, {"$set": {"is_deleted": True, "deleted_at": now, "deleted_reason": REASON}})).modified_count
            else:
                n = (await db[coll].delete_many(q)).deleted_count
            if n:
                summary[coll] = n
        summary["users"] = (await db.users.delete_many({"id": {"$in": ids}})).deleted_count
        await db.cleanup_log.insert_one({"id": str(uuid.uuid4()), "at": now, "collection": "users+related", "what": f"deleted demo accounts {[u['email'] for u in users]}",
                                         "reason": REASON, "ids": ids, "counts": summary})
    bad = {"$and": [{"$or": [{"photo_url": {"$nin": [None, ""]}}, {"profile_image": {"$nin": [None, ""]}}]},
                    {"photo_url": {"$not": {"$regex": "^/api/files/profile-photos/"}}}]}
    docs = await db.influencers.find(bad, {"_id": 0, "id": 1, "photo_url": 1, "profile_image": 1}).to_list(5000)
    for d in docs:
        await db.influencers.update_one({"id": d["id"]}, {"$set": {"photo_url": None, "profile_image": None, "removed_photo_url": d.get("photo_url") or d.get("profile_image")},
                                                          "$unset": {"photo_cached_for": ""}})
    if docs:
        await db.cleanup_log.insert_one({"id": str(uuid.uuid4()), "at": now, "collection": "influencers", "count": len(docs),
                                         "what": "cleared creator photos not uploaded by the team or the creator (generated initials images / Instagram-fetched)",
                                         "reason": "photos may only come from team or creator uploads", "ids": [d["id"] for d in docs]})
    print("accounts", [u["email"] for u in users], summary, "photos cleared", len(docs))


asyncio.run(main())
