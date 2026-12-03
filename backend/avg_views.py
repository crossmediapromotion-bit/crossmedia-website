"""Average views per reel: stored as one number, shown to artists as a band."""
from typing import Optional

EDGES = [1000, 3000, 5000, 10000, 15000, 20000, 25000, 50000, 75000, 100000, 250000, 500000, 1000000]
FIELDS = ("avg_views", "avg_views_updated_at", "avg_views_pending", "avg_views_pending_at")


def _k(n: int) -> str:
    return f"{n // 1000000}M" if n >= 1000000 else f"{n // 1000}K"


def band(v) -> Optional[str]:
    if not v or v <= 0:
        return None
    if v < EDGES[0]:
        return "Under 1K"
    for lo, hi in zip(EDGES, EDGES[1:]):
        if lo <= v < hi:
            return f"{_k(lo)} – {_k(hi)}"
    return "1M+"
