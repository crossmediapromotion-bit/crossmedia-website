"""Cross Media — branded PDF invoice generator + Resend email sender.

Isolated helpers so server.py doesn't grow further. Follows Resend playbook G1-G5.
"""
from __future__ import annotations

import io
from typing import Optional
import os
import re
import ipaddress
import logging
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas as pdfcanvas

logger = logging.getLogger(__name__)

EMAIL_BASE_URL = "https://integrations.emergentagent.com"

_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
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
        super().__init__(convert_charrefs=True)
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
    scan = _EmailScan(); scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened/numeric-host/creds URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} != real link host {real!r} (G3)")


def build_invoice_pdf(*, invoice_number: str, artist_name: str, artist_email: str,
                      package_name: str, purchased_credits: int, bonus_credits: int,
                      amount_inr: int, paid_at: str, seller: Optional[dict] = None) -> bytes:
    """Render a branded Cross Media invoice PDF and return bytes."""
    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=A4)
    W, H = A4
    pink = HexColor("#EC4899")
    orange = HexColor("#F97316")
    dark = HexColor("#0F172A")
    muted = HexColor("#64748B")
    line = HexColor("#E2E8F0")

    # Header gradient bar
    c.setFillColor(pink)
    c.rect(0, H - 20 * mm, W, 4 * mm, stroke=0, fill=1)
    c.setFillColor(orange)
    c.rect(W / 2, H - 20 * mm, W / 2, 4 * mm, stroke=0, fill=1)

    # Brand block
    c.setFillColor(dark)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(20 * mm, H - 35 * mm, "Cross Media")
    c.setFillColor(muted)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 41 * mm, "Create • Promote • Grow")
    c.drawString(20 * mm, H - 47 * mm, "info@crossmedianetworks.com")

    # Invoice title
    c.setFillColor(dark)
    c.setFont("Helvetica-Bold", 28)
    c.drawRightString(W - 20 * mm, H - 35 * mm, "INVOICE")
    c.setFillColor(muted)
    c.setFont("Helvetica", 10)
    c.drawRightString(W - 20 * mm, H - 43 * mm, f"# {invoice_number}")
    c.drawRightString(W - 20 * mm, H - 49 * mm, f"Date: {paid_at}")

    # Bill To
    y = H - 70 * mm
    c.setFillColor(muted)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20 * mm, y, "BILL TO")
    c.setFillColor(dark)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(20 * mm, y - 6 * mm, artist_name)
    c.setFont("Helvetica", 10)
    c.setFillColor(muted)
    c.drawString(20 * mm, y - 12 * mm, artist_email)

    # Seller (tax details)
    s = seller or {}
    if s.get("entity_name"):
        x = W / 2 + 10 * mm
        c.setFillColor(muted); c.setFont("Helvetica-Bold", 9)
        c.drawString(x, y, "FROM")
        c.setFillColor(dark); c.setFont("Helvetica-Bold", 10)
        c.drawString(x, y - 6 * mm, s["entity_name"])
        c.setFillColor(muted); c.setFont("Helvetica", 8)
        addr = s.get("entity_address", "")
        cut = addr.find(", Industrial")
        lines = [f"(trading as {s.get('trading_name', '')})"] + ([addr[:cut + 1], addr[cut + 2:]] if cut > 0 else [addr])
        if s.get("gstin"):
            lines.append(f"GSTIN: {s['gstin']}")
        for i, ln in enumerate(lines):
            c.drawString(x, y - (10 + 3.6 * i) * mm, ln)

    # Line items header
    y = H - 100 * mm
    c.setFillColor(HexColor("#F8FAFC"))
    c.rect(20 * mm, y - 2 * mm, W - 40 * mm, 8 * mm, stroke=0, fill=1)
    c.setFillColor(muted)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(22 * mm, y + 1 * mm, "DESCRIPTION")
    c.drawRightString(W - 22 * mm, y + 1 * mm, "AMOUNT")

    # Line item
    y -= 12 * mm
    c.setFillColor(dark)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(22 * mm, y, f"{package_name} Credit Package")
    c.setFillColor(muted)
    c.setFont("Helvetica", 9)
    c.drawString(22 * mm, y - 5 * mm,
                 f"{purchased_credits:,} purchased credits + {bonus_credits:,} bonus credits")
    c.setFillColor(dark)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(W - 22 * mm, y, f"Rs. {amount_inr:,}")

    # Divider
    c.setStrokeColor(line)
    c.setLineWidth(0.5)
    c.line(20 * mm, y - 12 * mm, W - 20 * mm, y - 12 * mm)

    # Totals
    y -= 20 * mm
    c.setFillColor(muted); c.setFont("Helvetica", 10)
    c.drawRightString(W - 55 * mm, y, "Subtotal")
    c.setFillColor(dark); c.setFont("Helvetica", 10)
    c.drawRightString(W - 22 * mm, y, f"Rs. {amount_inr:,}")

    y -= 6 * mm
    c.setFillColor(muted)
    c.drawRightString(W - 55 * mm, y, "GST (inclusive)")
    c.setFillColor(dark)
    c.drawRightString(W - 22 * mm, y, "Included")

    y -= 12 * mm
    c.setFillColor(dark); c.setFont("Helvetica-Bold", 14)
    c.drawRightString(W - 55 * mm, y, "TOTAL PAID")
    c.setFillColor(pink)
    c.drawRightString(W - 22 * mm, y, f"Rs. {amount_inr:,}")

    # Paid stamp
    y -= 15 * mm
    c.setFillColor(HexColor("#10B981"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, y, "PAID via Stripe")

    # Footer
    c.setFillColor(muted); c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 15 * mm, "Cross Media Networks — Founded 2020 by Hitesh Jain.")
    c.drawString(20 * mm, 11 * mm, "This is a system-generated invoice. Contact info@crossmedianetworks.com for support.")
    c.drawRightString(W - 20 * mm, 11 * mm, "Thank you for your business.")

    c.showPage()
    c.save()
    return buf.getvalue()


async def send_email_with_pdf(*, to: str, subject: str, html: str,
                              pdf_bytes: bytes, pdf_filename: str) -> str | None:
    """Send an HTML email with a PDF attachment via Emergent Resend proxy."""
    _assert_safe_email(subject, html)
    import base64
    api_key = os.environ["EMERGENT_EMAIL_KEY"]
    from_name = os.environ["EMAIL_FROM_NAME"]
    reply_to = os.environ.get("EMAIL_REPLY_TO")
    payload = {
        "to": [to],
        "subject": subject,
        "html": html,
        "from_name": from_name,
        "attachments": [{
            "filename": pdf_filename,
            "content": base64.b64encode(pdf_bytes).decode("ascii"),
        }],
    }
    if reply_to:
        payload["contact_email"] = reply_to
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{EMAIL_BASE_URL}/api/v1/email/send",
                headers={"X-Email-Key": api_key},
                json=payload,
            )
        resp.raise_for_status()
        return resp.json().get("id")
    except httpx.HTTPStatusError as e:
        logger.error(f"Email send failed: {e.response.status_code} {e.response.text}")
        return None
    except Exception as e:
        logger.error(f"Email send error: {e}")
        return None


def build_invoice_html(*, artist_name: str, package_name: str, invoice_number: str,
                       amount_inr: int, purchased_credits: int, bonus_credits: int,
                       dashboard_url: str) -> str:
    n = escape(artist_name); pkg = escape(package_name); inv = escape(invoice_number)
    url = escape(dashboard_url)
    return f"""<!DOCTYPE html><html><body style="margin:0;background:#f8fafc;font-family:Arial,sans-serif;color:#0f172a">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f8fafc;padding:40px 20px">
  <tr><td align="center">
    <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.06)">
      <tr><td style="background:linear-gradient(135deg,#E11D48 0%,#EC4899 50%,#F97316 100%);padding:32px 32px 40px">
        <div style="color:#ffffff;font-size:14px;font-weight:700;letter-spacing:2px">CROSS MEDIA</div>
        <div style="color:#ffffff;font-size:32px;font-weight:800;margin-top:8px">Payment Received</div>
        <div style="color:#ffffff;opacity:0.85;font-size:14px;margin-top:6px">Your credits are ready to use.</div>
      </td></tr>
      <tr><td style="padding:32px">
        <p style="margin:0 0 16px;font-size:16px">Hi {n},</p>
        <p style="margin:0 0 24px;color:#334155;line-height:1.6">
          Thanks for topping up your Cross Media wallet — this email confirms your payment and includes the branded PDF invoice attached for your records.
        </p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f8fafc;border-radius:12px;padding:20px;margin:0 0 24px">
          <tr><td style="padding:8px 0;color:#64748b;font-size:13px">Invoice #</td><td align="right" style="padding:8px 0;font-weight:700">{inv}</td></tr>
          <tr><td style="padding:8px 0;color:#64748b;font-size:13px">Package</td><td align="right" style="padding:8px 0;font-weight:700">{pkg}</td></tr>
          <tr><td style="padding:8px 0;color:#64748b;font-size:13px">Purchased Credits</td><td align="right" style="padding:8px 0;font-family:monospace;font-weight:700">{purchased_credits:,}</td></tr>
          <tr><td style="padding:8px 0;color:#64748b;font-size:13px">Bonus Credits</td><td align="right" style="padding:8px 0;font-family:monospace;font-weight:700;color:#EC4899">+{bonus_credits:,}</td></tr>
          <tr><td style="padding:16px 0 8px;border-top:1px solid #e2e8f0;font-weight:800;font-size:16px">Total Paid</td><td align="right" style="padding:16px 0 8px;border-top:1px solid #e2e8f0;font-weight:800;font-size:18px">Rs. {amount_inr:,}</td></tr>
        </table>
        <div style="text-align:center;margin:24px 0">
          <a href="{url}" style="display:inline-block;background:linear-gradient(135deg,#E11D48,#EC4899,#F97316);color:#ffffff;text-decoration:none;padding:14px 28px;border-radius:999px;font-weight:700;font-size:14px">Open your Dashboard</a>
        </div>
        <p style="margin:0;color:#94a3b8;font-size:12px;line-height:1.6">
          The invoice PDF is attached to this email. Cross Media never asks for your password, card number or OTP by email.
        </p>
      </td></tr>
      <tr><td style="padding:24px 32px;border-top:1px solid #e2e8f0;color:#94a3b8;font-size:12px">
        Sent by Cross Media. Founded 2020 by Hitesh Jain.
      </td></tr>
    </table>
  </td></tr>
</table></body></html>"""
