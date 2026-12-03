"""Flag malformed account phone numbers: list them, clear the field, set phone_needs_update. Never guesses."""
import asyncio
import os
import sys
from datetime import datetime, timezone

import phonenumbers
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
APPLY = "--apply" in sys.argv


def reason(v: str):
    s = "".join(ch for ch in v if ch.isdigit() or ch == "+")
    if not s.startswith("+"):
        return "missing country code"
    try:
        p = phonenumbers.parse(s, None)
    except phonenumbers.NumberParseException:
        return "code merged with a number fragment"
    if phonenumbers.is_valid_number(p):
        return None
    return "too short" if len(str(p.national_number)) < 7 else "invalid for its country"


async def main():
    rows = []
    async for u in db.users.find({"role": {"$in": ["creator", "artist", "enterprise"]}}, {"_id": 0, "id": 1, "name": 1, "email": 1, "role": 1, "phone": 1, "whatsapp": 1}):
        bad = {f: reason(u[f]) for f in ("phone", "whatsapp") if u.get(f) and reason(u[f])}
        if "phone" in bad and len(u["phone"].lstrip("+")) <= 3:
            bad["phone"] = "code merged with a number fragment"
        for f, why in bad.items():
            rows.append((u, f, u[f], why))
        if bad and APPLY:
            await db.phone_cleanup_log.insert_one({"user_id": u["id"], "name": u.get("name"), "role": u.get("role"), "fields": {f: u[f] for f in bad},
                                                    "reasons": bad, "at": datetime.now(timezone.utc).isoformat()})
            await db.users.update_one({"id": u["id"]}, {"$set": {**{f: "" for f in bad}, "phone_needs_update": "phone" in bad or not u.get("phone")}})
    for u, f, v, why in rows:
        print(f"{u.get('role'):10} {u.get('name')!s:22} {u.get('email')!s:34} {f:8} {v!r:18} {why}")
    print(f"malformed fields: {len(rows)} across {len({r[0]['id'] for r in rows})} accounts; applied={APPLY}")


asyncio.run(main())
