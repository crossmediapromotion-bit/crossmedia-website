import argparse
import asyncio
import json
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from phone_util import PHONE_TARGETS as TARGETS, classify_phone as classify, get_path as get  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))


async def main(apply):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    stats = {"prefix91": [], "intl": [], "review": [], "already": 0}
    for coll, fields in TARGETS:
        async for d in db[coll].find({}, {"_id": 1, "id": 1, **{f: 1 for f in fields}}):
            sets = {}
            for f in fields:
                raw = get(d, f)
                kind, e164 = classify(raw)
                if kind == "empty":
                    continue
                if kind == "already":
                    stats["already"] += 1
                    continue
                row = {"collection": coll, "field": f, "id": d.get("id") or str(d["_id"]), "from": raw, "to": e164}
                stats[kind].append(row)
                if kind in ("prefix91", "intl"):
                    sets[f] = e164
                    sets[f + "_original"] = raw
                    if f in ("phone", "contact.phone") and coll in ("enquiries", "home_leads"):
                        sets["phone_digits"] = e164.lstrip("+")
            if apply and sets:
                await db[coll].update_one({"_id": d["_id"]}, {"$set": sets})
    print(json.dumps({
        "mode": "APPLIED" if apply else "DRY RUN",
        "already_e164": stats["already"],
        "will_prefix_91": len(stats["prefix91"]),
        "will_convert_international": len(stats["intl"]),
        "left_for_review": len(stats["review"]),
        "sample_prefix_91": stats["prefix91"][:5],
        "sample_international": stats["intl"][:5],
        "review_list": stats["review"],
    }, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    asyncio.run(main(ap.parse_args().apply))
