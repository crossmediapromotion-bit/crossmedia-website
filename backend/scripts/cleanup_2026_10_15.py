"""One-off cleanup + rate conversion approved by the owner on 2026-10-15. Run: python scripts/cleanup_2026_10_15.py [--write]"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
WRITE = "--write" in sys.argv
db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
NOW = datetime.now(timezone.utc).isoformat()
REASON = "Starter seed / test data, approved for deletion by the owner on 2026-10-15"


async def remove(coll, q, what):
    docs = await db[coll].find(q, {"_id": 0}).to_list(10000)
    print(f"{coll}: {len(docs)} {what}")
    if WRITE and docs:
        await db.cleanup_log.insert_many([{"id": str(uuid.uuid4()), "collection": coll, "what": what, "reason": REASON,
                                           "record": d, "deleted_at": NOW} for d in docs])
        await db[coll].delete_many(q)


async def main():
    await remove("influencers", {"source": {"$exists": False}}, "demo creator (incl. duplicate Priya Kapoor)")
    await remove("pages_packages", {}, "demo page bundle")
    await remove("service_packages", {}, "seed service package (untouched seed values)")
    camps = [c["id"] for c in await db.campaigns.find({}, {"id": 1}).to_list(1000)]
    await remove("credit_transactions", {"campaign_id": {"$in": camps}}, "test campaign wallet entry")
    await remove("campaigns", {"id": {"$in": camps}}, "test campaign (TEST_ / UI_TEST_)")
    await remove("campaign_drafts", {}, "test draft (TEST_DraftSong)")
    await remove("service_orders", {}, "test service order (Single Thumbnail)")
    await remove("credit_packages", {}, "old credit pack with bonus credits (replaced by derived plans)")

    infl = await db.influencers.find({"source": "bulk_import", "cost_inr": {"$exists": False}}, {"_id": 0, "id": 1, "name": 1, "credit_price": 1}).to_list(1000)
    print(f"influencers: {len(infl)} imported creators to convert x1 (credit_price -> cost_inr)")
    for i in infl[:5]:
        print("   ", i["name"], i.get("credit_price"))
    if WRITE:
        for i in infl:
            cp = i.get("credit_price")
            await db.influencers.update_one({"id": i["id"]}, {
                "$set": {"cost_inr": float(cp) if cp else None, "original_credit_price": cp, "rate_unconfirmed": True, "converted_at": NOW},
                "$unset": {"credit_price": "", "customer_price": "", "vendor_cost": "", "gateway_cost": "", "margin_pct": "", "gst_pct": ""}})
        await db.settings.update_one({"id": "pricing"}, {
            "$unset": {"internal_credit_rate_inr": "", "draft_addon_credits": "", "rush_addon_credits": "", "legal_consult_credits": ""},
            "$set": {"rush_addon_cost_inr": None, "legal_consult_cost_inr": None}})
        await db.settings.delete_one({"id": "credit_value"})
        await db.cleanup_log.insert_one({"id": str(uuid.uuid4()), "collection": "settings", "what": "removed internal_credit_rate_inr=8 (never read), "
                                         "draft/rush/legal credit prices (starter defaults), provisional credit_value 10", "reason": REASON, "deleted_at": NOW})
    print("WRITTEN" if WRITE else "DRY RUN — nothing written")


asyncio.run(main())
