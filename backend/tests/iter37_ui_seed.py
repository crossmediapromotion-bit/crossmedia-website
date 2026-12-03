# Seed/cleanup TEST_ influencers + TEST_ campaign_executive admin for iteration 37 UI tests. Usage: python iter37_ui_seed.py setup|cleanup
import asyncio, os, sys, uuid, io
import bcrypt
from PIL import Image
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
INFS = [
    {"name": "TEST_Alpha", "handle": "test_alpha", "username": "@test_alpha"},
    {"name": "TEST_Beta", "handle": "test_beta", "username": "@test_beta"},
    {"name": "TEST_Gamma", "handle": "test_gamma", "username": "@test_gamma", "photo_url": "/api/files/profile-photos/test-existing.jpg", "profile_image": "/api/files/profile-photos/test-existing.jpg"},
    {"name": "TEST_Delta", "handle": "test_delta", "username": "@test_delta"},
]


async def setup():
    for v in INFS:
        await db.influencers.insert_one({"id": str(uuid.uuid4()), "status": "active", "platform": "Instagram", "created_at": "2026-01-01T00:00:00+00:00", **v})
    await db.users.insert_one({"id": str(uuid.uuid4()), "email": "test_exec_iter37@example.com", "name": "TEST_Exec", "role": "admin", "admin_role": "campaign_executive",
                               "auth_provider": "email", "password_hash": bcrypt.hashpw(b"Test@12345", bcrypt.gensalt()).decode(), "verification_status": "verified", "created_at": "2026-01-01T00:00:00+00:00"})
    os.makedirs("/tmp/iter37", exist_ok=True)
    for i, n in enumerate(["test_alpha.jpg", "test_beta.jpg", "test_gamma.jpg", "test_delta.jpg", "test-delta.png", "zzqx_nomatch_9.jpg"]):
        Image.new("RGB", (200, 200), (40 * i, 100, 200)).save(f"/tmp/iter37/{n}", "PNG" if n.endswith("png") else "JPEG")
    print("seeded")


async def cleanup():
    bs = await db.photo_batches.find({"items.file": {"$regex": "^(test_|test-|zzqx)"}}, {"_id": 0}).to_list(100)
    for b in bs:
        for it in b["items"]:
            await db.uploads.update_one({"storage_path": it["url"].replace("/api/files/", "", 1)}, {"$set": {"is_deleted": True, "deleted_reason": "TEST cleanup"}})
        await db.photo_batches.delete_one({"id": b["id"]})
    empty = await db.photo_batches.delete_many({"items": {"$size": 0}})
    r = await db.influencers.delete_many({"name": {"$regex": "^TEST_"}})
    u = await db.users.delete_many({"email": "test_exec_iter37@example.com"})
    print("cleaned batches", len(bs), "empty", empty.deleted_count, "infs", r.deleted_count, "users", u.deleted_count)


asyncio.run(setup() if sys.argv[1] == "setup" else cleanup())
