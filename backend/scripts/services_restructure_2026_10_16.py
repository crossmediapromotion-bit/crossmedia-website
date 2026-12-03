"""Services page restructure (approved 2026-10-16). Idempotent; logged in cleanup_log."""
import asyncio
import os
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
MMM = "Movie & Music Marketing"
YT = "YouTube Growth, Monetization & Paid Ads"
YT_ORDER = [("yt_channel_setup", "Your Channel"), ("yt_channel_management", "Your Channel"), ("yt_growth", "Your Channel"),
            ("yt_channel_purchase", "Your Channel"), ("youtube_ads", "Paid Reach"), ("meta_ads", "Paid Reach"), ("show-bookings", "Paid Reach")]
NEW_PAGES = [
    {"slug": "yt_channel_purchase", "name": "Monetized YouTube Channel Purchase",
     "one_liner": "Subject to availability. Monetization status is reviewed and approved by YouTube, not by us.", "category": YT},
    {"slug": "ai_vfx_movies", "name": "AI VFX Movies", "one_liner": "AI visual effects for films and movie projects.", "category": "AI Production Studio", "order": 503},
]
IPRS_OFFERS = [{"title": "Registration", "line": "We help you register with IPRS and ISAMRA."},
               {"title": "Licensing", "line": "If you need an IPRS or ISAMRA licence, we arrange it for you."}]


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = datetime.now(timezone.utc).isoformat()
    log = []
    for p in NEW_PAGES:
        if not await db.service_pages.find_one({"slug": p["slug"]}):
            await db.service_pages.insert_one({"id": str(uuid.uuid4()), "is_free": False, "price_label": "Custom", "what_this_is": p["one_liner"],
                                               "cta_mode": "request_call", "cta": {"type": "request_call", "label": "Request a Call", "enabled": True},
                                               "created_at": now, "updated_at": now, **p})
            log.append(f"added {p['slug']}")
    await db.service_pages.update_many({"category": "Music Marketing & Growth"}, {"$set": {"category": MMM}})
    await db.services.update_many({"category": "Music Marketing & Growth"}, {"$set": {"category": MMM}})
    for i, (slug, sub) in enumerate(YT_ORDER):
        await db.service_pages.update_one({"slug": slug}, {"$set": {"category": YT, "subgroup": sub, "order": 301 + i, "updated_at": now}})
        await db.services.update_one({"id": slug}, {"$set": {"category": YT}})
    await db.service_pages.update_one({"slug": "rights_iprs"}, {"$set": {"offers": IPRS_OFFERS, "one_liner": "IPRS and ISAMRA registration and licensing.",
                                                                        "what_this_is": "IPRS and ISAMRA registration and licensing.",
                                                                        "what_you_get": [o["title"] + ": " + o["line"] for o in IPRS_OFFERS], "updated_at": now}})
    await db.service_pages.update_one({"slug": "spotify_pitch"}, {"$set": {"name": "Pitch Directly to Curators", "one_liner": "We pitch your song to independent playlist curators",
                                                                          "what_this_is": "We pitch your song to independent playlist curators", "updated_at": now}})
    await db.services.update_one({"id": "spotify_pitch"}, {"$set": {"name": "Pitch Directly to Curators", "description": "We pitch your song to independent playlist curators"}})
    ugc = await db.service_pages.find_one({"slug": "spotify_ads"}, {"_id": 0})
    if ugc:
        await db.service_pages.delete_one({"slug": "spotify_ads"})
        await db.services.delete_one({"id": "spotify_ads"})
        log.append("deleted UGC Ads (slug spotify_ads); no campaign, cart, order or invoice referenced it")
    doc = await db.settings.find_one({"id": "service_group_order"}) or {"groups": []}
    rest = [g for g in doc["groups"] if g not in ("Free with Every Account", "Music Marketing & Growth", MMM, "Paid Ads", "YouTube Growth & Monetisation", YT, "AI Production Studio")]
    groups = ["Free with Every Account", MMM, YT, "AI Production Studio", *rest]
    await db.settings.update_one({"id": "service_group_order"}, {"$set": {"groups": groups, "updated_at": now}}, upsert=True)
    await db.cleanup_log.insert_one({"id": str(uuid.uuid4()), "at": now, "collection": "service_pages", "what": "services page restructure: " + "; ".join(log),
                                     "reason": "approved by owner 2026-10-16", "deleted_doc": ugc})
    print(groups, log)


asyncio.run(main())
