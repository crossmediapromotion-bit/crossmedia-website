"""Moves the shared import gender/location/category on unconfirmed imported creators to imported_* fields (logged)."""
import asyncio
import os
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
FIELDS = ("gender", "location", "primary_category")


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    q = {"original_credit_price": {"$exists": True}, "profile_unconfirmed": {"$ne": False}, "imported_gender": {"$exists": False}}
    docs = await db.influencers.find(q, {"_id": 0, "id": 1, "name": 1, **{f: 1 for f in FIELDS}}).to_list(1000)
    now = datetime.now(timezone.utc).isoformat()
    for d in docs:
        await db.influencers.update_one({"id": d["id"]}, {"$set": {**{f"imported_{f}": d.get(f) for f in FIELDS}, **{f: None for f in FIELDS},
                                                                   "profile_unconfirmed": True}})
    if docs:
        await db.cleanup_log.insert_one({"id": str(uuid.uuid4()), "collection": "influencers", "at": now, "count": len(docs),
                                         "what": "moved shared import gender=Male, location=Pan India, category=Music to imported_* fields",
                                         "reason": "identical filler on all imported creators; shown as 'Being updated' until confirmed in Rate Review",
                                         "ids": [d["id"] for d in docs]})
    print("updated", len(docs))


asyncio.run(main())
