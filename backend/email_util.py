"""Emergent-managed Resend email helper for Cross Media.

Provides `send_email(to, subject, html, reply_to=None)` with the mandatory
G2/G3 structural guardrail gate. Templates are server-side only — never accept
HTML or recipients from request bodies.
"""
import os
import re
import ipaddress
import logging
import httpx
from html.parser import HTMLParser
from html import escape as html_escape
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

EMAIL_BASE_URL = "https://integrations.emergentagent.com"
EMAIL_KEY = os.environ.get("EMERGENT_EMAIL_KEY", "")
EMAIL_FROM_NAME = os.environ.get("EMAIL_FROM_NAME", "Cross Media")
EMAIL_REPLY_TO = os.environ.get("EMAIL_REPLY_TO")

_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = (
    "reply with your password", "reply with the code", "send your password", "cvv",
    "send us your password", "enter your password below", "confirm your card number",
    "your full card number", "seed phrase", "recovery phrase", "verify your card",
    "social security number", "confirm your bank details",
)
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened/numeric/credential URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real host {real!r} (G3)")


async def send_email(*, to: str, subject: str, html: str, reply_to: str | None = None):
    """Fire-and-log: never raises up to the caller. Ops path shouldn't block on email."""
    if not EMAIL_KEY:
        logger.warning("EMERGENT_EMAIL_KEY not set — skipping email send")
        return None
    try:
        _assert_safe_email(subject, html)
    except ValueError as e:
        logger.error(f"Email guardrail blocked send: {e}")
        return None
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if reply_to or EMAIL_REPLY_TO:
        payload["contact_email"] = reply_to or EMAIL_REPLY_TO
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{EMAIL_BASE_URL}/api/v1/email/send",
                headers={"X-Email-Key": EMAIL_KEY},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.error(f"Email send failed {resp.status_code}: {resp.text[:200]}")
            return None
        return resp.json().get("id")
    except Exception as e:
        logger.error(f"Email send error: {e}")
        return None


# ============ Server-side templates ============
BRAND = EMAIL_FROM_NAME
COMPANY = {"line": ""}


def set_company_line(c: dict) -> None:
    COMPANY["line"] = f"{c.get('entity_name')}, trading as {c.get('trading_name')} · {c.get('entity_address')}" if c.get("entity_name") else ""

def _wrap(inner_html: str) -> str:
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:#f8fafc;padding:24px 0;font-family:Arial,sans-serif;">'
        f'<tr><td align="center"><table role="presentation" width="560" cellpadding="0" '
        f'cellspacing="0" style="background:#ffffff;border-radius:16px;overflow:hidden;'
        f'box-shadow:0 4px 12px rgba(15,23,42,0.06)"><tr><td style="padding:28px 32px;">'
        f'<div style="font-size:22px;font-weight:800;background:linear-gradient(90deg,#ec4899,#f97316);'
        f'-webkit-background-clip:text;-webkit-text-fill-color:transparent;">{BRAND}</div>'
        f'<hr style="border:0;border-top:1px solid #e2e8f0;margin:16px 0" />'
        f'{inner_html}'
        f'<hr style="border:0;border-top:1px solid #e2e8f0;margin:24px 0" />'
        f'<p style="font-size:12px;color:#94a3b8;margin:0">Sent by {BRAND}. '
        f'We never ask for your password or card details by email.</p>'
        + (f'<p style="font-size:11px;color:#94a3b8;margin:6px 0 0">{html_escape(COMPANY["line"])}</p>' if COMPANY["line"] else '') +
        f'</td></tr></table></td></tr></table>'
    )


def stale_rows_html(stale_rows: list, days: int) -> str:
    if not stale_rows:
        return (f'<p style="color:#334155;font-size:14px;margin-top:12px">Nothing to recheck this month — every confirmed creator was updated within {days} days.</p>')
    td = 'style="padding:8px 10px"'
    out = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:12px 0">'
           f'<tr style="background:#f8f8fa;color:#475569;font-size:12px;text-align:left"><th {td}>Creator</th><th {td}>Recheck</th>'
           f'<th {td}>Followers updated</th><th {td}>Rate updated</th></tr>')
    for r in stale_rows[:100]:
        out += (f'<tr style="border-top:1px solid #EDEDF0;font-size:13px;color:#0f172a"><td {td}>{html_escape(r.get("name", ""))}'
                f'<div style="color:#64748b;font-size:12px">@{html_escape(r.get("handle", ""))}</div></td><td {td}>{r.get("what", "")}</td>'
                f'<td {td}>{r.get("followers_on", "")}</td><td {td}>{r.get("rate_on", "")}</td></tr>')
    out += "</table>"
    if len(stale_rows) > 100:
        out += f'<p style="color:#64748b;font-size:12px">+ {len(stale_rows) - 100} more in the admin creator list.</p>'
    return out


def brand_collab_html(*, deliverables: list, compensation: str, requirements: list, unsubscribe_url: str) -> str:
    e = html_escape
    delivs = "".join(f'<span style="display:inline-block;background:#fdf2f8;color:#be185d;border-radius:999px;padding:2px 10px;font-size:12px;margin:2px 4px 2px 0">{e(d)}</span>' for d in deliverables)
    reqs = "".join(f'<li style="margin:4px 0">{e(r)}</li>' for r in requirements) or "<li>No specific requirements</li>"
    return (f'<p style="color:#334155;margin:0 0 6px"><b>Deliverables:</b></p><div style="margin:0 0 12px">{delivs}</div>'
            f'<p style="color:#334155;margin:0 0 6px"><b>Compensation:</b> {e(compensation or "")}</p>'
            f'<p style="color:#334155;margin:0 0 6px"><b>Requirements:</b></p><ul style="color:#334155;padding-left:18px;margin:0 0 12px">{reqs}</ul>'
            f'<p style="color:#64748b;font-size:12px">You\'re receiving this because brand collaboration alerts are on. '
            f'<a href="{unsubscribe_url}" style="color:#64748b">Unsubscribe from brand alerts</a>.</p>')


