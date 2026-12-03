import re
from urllib.parse import quote


async def deliver(channel: str, to: str, *, text: str = "") -> dict:
    """Manual wa.me links for staff to send by hand. Automated messages go through notifications.notify."""
    if channel == "whatsapp":
        digits = re.sub(r"\D", "", to or "")
        return {"mode": "manual", "url": f"https://wa.me/{digits}?text={quote(text)}"}
    raise ValueError(f"Unknown channel {channel}")
