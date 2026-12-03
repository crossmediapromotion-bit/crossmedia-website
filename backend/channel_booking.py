"""Per-channel booking: each bookable channel of a creator is its own priced line and its own promo."""
from typing import Dict, List, Optional

from fastapi import HTTPException

MIN_MSG = "Add at least {n} different creators to run a campaign. One creator booked on several channels counts as one influencer."
NOUN = {"Instagram": "reels", "YouTube": "shorts"}
POSTED = ("Posted", "Verified", "Completed")


def channel_mix(camp: Dict, live_keys: set, page_sizes: Dict[str, int]) -> Dict:
    """Per-platform breakdown of a placed campaign, with posted counts. Credits only."""
    cr = {}
    for li in camp.get("line_items", []):
        cr.setdefault((li.get("ref_id"), li.get("channel_id")), []).append(li.get("credits") or 0)
    rows: Dict[str, Dict] = {}
    creators, promos = set(), 0
    pages = {"bundles": 0, "pages": 0, "posted": 0, "bundles_posted": 0, "credits": 0}
    for d in camp.get("deliveries", []):
        if d.get("status") in ("Cancelled", "Creator unavailable"):
            continue
        credits = (cr.get((d.get("ref_id"), d.get("channel_id"))) or [0])[0]
        if d.get("type") == "page_package":
            n = page_sizes.get(d.get("ref_id"), 0)
            pages["bundles"] += 1
            pages["pages"] += n
            pages["credits"] += credits
            pages["posted"] += n if d.get("status") in POSTED else 0
            pages["bundles_posted"] += 1 if d.get("status") in POSTED else 0
            continue
        p = d.get("platform") or "Instagram"
        row = rows.setdefault(p, {"platform": p, "noun": NOUN.get(p, "posts"), "creators": set(), "count": 0, "credits": 0, "posted": 0})
        row["creators"].add(d.get("ref_id"))
        row["count"] += 1
        row["credits"] += credits
        row["posted"] += 1 if (d.get("status") in POSTED or (d.get("ref_id"), d.get("channel_id")) in live_keys) else 0
        creators.add(d.get("ref_id"))
        promos += 1
    out = [{**r, "creators": len(r["creators"])} for r in rows.values()]
    out.sort(key=lambda r: (r["platform"] != "Instagram", r["platform"]))
    return {"creators": len(creators), "promos": promos, "rows": out, "pages": pages if pages["bundles"] else None,
            "total": sum(r["credits"] for r in out) + pages["credits"]}


def bookable_channels(inf: Dict) -> List[Dict]:
    out, ig_used = [], False
    for c in inf.get("channels") or []:
        if not c.get("bookable"):
            continue
        rate = None
        if c.get("platform") == "Instagram" and not ig_used:
            rate, ig_used = inf.get("cost_inr") or c.get("rate_inr"), True
        else:
            rate = c.get("rate_inr")
        if rate:
            out.append({"id": c.get("id") or "ig", "platform": c["platform"], "handle": c.get("handle"), "followers": c.get("followers"), "cost_inr": float(rate)})
    if not inf.get("channels") and inf.get("cost_inr"):
        out = [{"id": "ig", "platform": "Instagram", "handle": inf.get("username"), "followers": inf.get("followers"), "cost_inr": float(inf["cost_inr"])}]
    return out


def pick_lines(inf: Dict, picks: Optional[List[str]]) -> List[Dict]:
    chs = bookable_channels(inf)
    if not picks:
        return chs[:1]
    sel = [c for c in chs if c["id"] in set(picks)]
    if len(sel) != len(set(picks)):
        raise HTTPException(400, f"One of the channels you picked for {inf.get('name') or 'this creator'} isn't bookable right now.")
    return sel
