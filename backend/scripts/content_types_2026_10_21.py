"""One-off: move creator content types onto the 7-type list (approved mapping). Prints counts."""
import asyncio
import os

from motor.motor_asyncio import AsyncIOMotorClient

from creator_profile_routes import LEGACY_MAP, CONTENT_TYPES


def remap(vals):
    out = []
    for v in vals or []:
        n = v if v in CONTENT_TYPES else LEGACY_MAP.get(v, "Other")
        if n not in out:
            out.append(n)
    return out


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for coll, field in (("users", "content_types"), ("creator_records", "content_types"), ("influencers", "content_types")):
        n = 0
        async for d in db[coll].find({field: {"$exists": True, "$ne": []}}, {"_id": 1, field: 1}):
            new = remap(d[field])
            if new != d[field]:
                await db[coll].update_one({"_id": d["_id"]}, {"$set": {field: new}})
                n += 1
        print(coll, field, "changed", n)
    n = 0
    async for d in db.influencers.find({"primary_category": {"$nin": [None, ""] + CONTENT_TYPES}}, {"_id": 1, "primary_category": 1}):
        await db.influencers.update_one({"_id": d["_id"]}, {"$set": {"primary_category": LEGACY_MAP.get(d["primary_category"], "Other")}})
        n += 1
    print("influencers primary_category changed", n)


asyncio.run(main())
