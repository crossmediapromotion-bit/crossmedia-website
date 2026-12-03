import io
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from pymongo import ReturnDocument
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

IST = timezone(timedelta(hours=5, minutes=30))

STATES = {
    "Jammu and Kashmir": "01", "Himachal Pradesh": "02", "Punjab": "03", "Chandigarh": "04", "Uttarakhand": "05",
    "Haryana": "06", "Delhi": "07", "Rajasthan": "08", "Uttar Pradesh": "09", "Bihar": "10", "Sikkim": "11",
    "Arunachal Pradesh": "12", "Nagaland": "13", "Manipur": "14", "Mizoram": "15", "Tripura": "16", "Meghalaya": "17",
    "Assam": "18", "West Bengal": "19", "Jharkhand": "20", "Odisha": "21", "Chhattisgarh": "22", "Madhya Pradesh": "23",
    "Gujarat": "24", "Dadra and Nagar Haveli and Daman and Diu": "26", "Maharashtra": "27", "Karnataka": "29", "Goa": "30",
    "Lakshadweep": "31", "Kerala": "32", "Tamil Nadu": "33", "Puducherry": "34", "Andaman and Nicobar Islands": "35",
    "Telangana": "36", "Andhra Pradesh": "37", "Ladakh": "38",
}
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
BILLING_DEFAULTS = {"invoice_prefix": "CMN", "gst_rate": 18.0, "export_prefix": "CMNX",
                    "gst_by_country": {k: "inclusive_18" for k in ("IN", "AE", "GB", "US", "CA", "AU", "NZ")}}
GST_TREATMENTS = {"inclusive_18": "18% inclusive", "zero_rated": "Zero-rated export under LUT"}
LUT_ENDORSEMENT = "Supply meant for export under LUT without payment of IGST"
COUNTRY_NAMES = {"IN": "India", "GB": "United Kingdom", "US": "United States", "CA": "Canada", "AU": "Australia", "NZ": "New Zealand", "AE": "United Arab Emirates"}


def ist_now() -> datetime:
    return datetime.now(IST)


def fy_of(d: datetime) -> str:
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


async def next_number(db, kind: str, d: datetime, prefix: str) -> str:
    fy = fy_of(d)
    c = await db.counters.find_one_and_update({"_id": f"{kind}:{fy}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    mid = f"CN/{fy}" if kind == "cn" else fy
    return f"{prefix}/{mid}/{c['seq']:04d}"


def is_india(country: str) -> bool:
    return (country or "").strip().upper() in ("IN", "INDIA")


def country_iso(country: str) -> str:
    c = (country or "").strip()
    return next((k for k, v in COUNTRY_NAMES.items() if c.upper() == k or c.lower() == v.lower()), c.upper()[:2])


def compute_tax(amount: float, rate: float, buyer: Dict, seller_state: str = "Punjab", inclusive: bool = False, treatment: str = "inclusive_18") -> Dict:
    """inclusive=True: amount already includes GST (plan prices); GST is taken out of it."""
    amount = round(float(amount), 2)
    if treatment == "zero_rated":
        return {"treatment": "export_lut", "rate": 0, "taxable": amount, "cgst": 0, "sgst": 0, "igst": 0, "tax": 0, "total": amount}
    if inclusive:
        taxable = round(amount / (1 + rate / 100), 2)
        tax, total = round(amount - taxable, 2), amount
    else:
        taxable = amount
        tax = round(taxable * rate / 100, 2)
        total = round(taxable + tax, 2)
    if is_india(buyer.get("country")) and buyer.get("state") == seller_state:
        half = round(tax / 2, 2)
        return {"treatment": "intra", "rate": rate, "taxable": taxable, "cgst": half, "sgst": round(tax - half, 2), "igst": 0, "tax": tax, "total": total}
    return {"treatment": "inter", "rate": rate, "taxable": taxable, "cgst": 0, "sgst": 0, "igst": tax, "tax": tax, "total": total}


def seller_state(seller: Dict) -> str:
    code = (seller.get("gstin") or "03")[:2]
    return next((s for s, c in STATES.items() if c == code), "Punjab")


def validate_address(a: Dict, business: bool) -> Dict:
    out = {k: str(a.get(k) or "").strip()[:160] for k in ("billing_name", "line1", "line2", "city", "state", "pin", "country", "gstin")}
    out["country"] = out["country"].upper() or "IN"
    out["gstin"] = out["gstin"].upper() if business else ""
    errs = []
    for k, label in (("billing_name", "Billing name"), ("line1", "Address line 1"), ("city", "City"), ("pin", "PIN / Postal code")):
        if not out[k]:
            errs.append(f"{label} is required")
    if is_india(out["country"]):
        out["country"] = "IN"
        if out["state"] not in STATES:
            errs.append("Choose your state")
        if out["pin"] and not re.fullmatch(r"\d{6}", out["pin"]):
            errs.append("Indian PIN codes are 6 digits")
        if out["gstin"]:
            if not GSTIN_RE.match(out["gstin"]):
                errs.append("GSTIN should be 15 characters, like 03ABCDE1234F1Z5")
            elif out["state"] in STATES and out["gstin"][:2] != STATES[out["state"]]:
                errs.append(f"This GSTIN is registered in a different state (code {out['gstin'][:2]}), not {out['state']} ({STATES[out['state']]})")
    else:
        out["gstin"] = ""
    return {"address": out, "errors": errs}


def _money(v) -> str:
    return f"Rs. {float(v or 0):,.2f}"


def build_tax_pdf(doc: Dict, kind: str = "invoice", original: Optional[Dict] = None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    dark, muted, pink = HexColor("#0f172a"), HexColor("#64748b"), HexColor("#E91E63")
    title = "TAX INVOICE" if kind == "invoice" else "CREDIT NOTE"
    c.setFillColor(pink); c.rect(0, H - 6 * mm, W, 6 * mm, stroke=0, fill=1)
    c.setFillColor(dark); c.setFont("Helvetica-Bold", 18); c.drawString(20 * mm, H - 22 * mm, title)
    c.setFont("Helvetica", 9); c.setFillColor(muted)
    c.drawRightString(W - 20 * mm, H - 18 * mm, f"No. {doc['number']}")
    c.drawRightString(W - 20 * mm, H - 23 * mm, f"Date: {doc['date']}")
    y0 = H - 38 * mm
    s, b = doc["seller"], doc["buyer"]
    addr = s.get("entity_address", "")
    cut = addr.find(", Industrial")
    seller_lines = [s.get("entity_name", ""), f"(trading as {s.get('trading_name', '')})"] + ([addr[:cut + 1], addr[cut + 2:]] if cut > 0 else [addr])
    if s.get("gstin"):
        seller_lines.append(f"GSTIN: {s['gstin']}")
    buyer_lines = [b.get("billing_name", ""), b.get("line1", "")] + ([b["line2"]] if b.get("line2") else []) + \
        [f"{b.get('city', '')}, {b.get('state', '')} {b.get('pin', '')}".replace(",  ", ", ").strip(), COUNTRY_NAMES.get(b.get("country", ""), b.get("country", ""))]
    if b.get("gstin"):
        buyer_lines.append(f"GSTIN: {b['gstin']}")
    for x, head, lines in ((20 * mm, "FROM", seller_lines), (W / 2 + 5 * mm, "BILL TO", buyer_lines)):
        c.setFillColor(muted); c.setFont("Helvetica-Bold", 8); c.drawString(x, y0, head)
        for i, ln in enumerate(lines):
            c.setFillColor(dark if i == 0 else muted); c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 10 if i == 0 else 8.5)
            c.drawString(x, y0 - (6 + 4.2 * i) * mm, ln)
    y = y0 - 42 * mm
    if kind == "credit_note" and original:
        c.setFillColor(dark); c.setFont("Helvetica", 9)
        c.drawString(20 * mm, y, f"Against invoice {original['number']} dated {original['date']}")
        c.drawString(20 * mm, y - 5 * mm, f"Reason: {doc.get('reason', '')}"[:110])
        y -= 14 * mm
    c.setFillColor(HexColor("#F1F5F9")); c.rect(20 * mm, y - 2 * mm, W - 40 * mm, 8 * mm, stroke=0, fill=1)
    c.setFillColor(dark); c.setFont("Helvetica-Bold", 9)
    c.drawString(23 * mm, y + 1 * mm, "Description"); c.drawRightString(W - 23 * mm, y + 1 * mm, "Amount")
    c.setFont("Helvetica", 9.5); y -= 10 * mm
    c.drawString(23 * mm, y, doc.get("description", "")[:90]); c.drawRightString(W - 23 * mm, y, _money(doc["taxable"]))
    t = doc
    rows = [("Taxable value", t["taxable"])]
    if t.get("treatment") == "intra":
        half = t["rate"] / 2
        rows += [(f"CGST {half:g}%", t["cgst"]), (f"SGST {half:g}%", t["sgst"])]
    elif t.get("treatment") == "inter":
        rows += [(f"IGST {t['rate']:g}%", t["igst"])]
    y -= 14 * mm
    for label, val in rows:
        c.setFillColor(muted); c.setFont("Helvetica", 9.5)
        c.drawRightString(W - 60 * mm, y, label); c.setFillColor(dark); c.drawRightString(W - 23 * mm, y, _money(val)); y -= 6 * mm
    c.setStrokeColor(HexColor("#E2E8F0")); c.line(W - 100 * mm, y + 3 * mm, W - 20 * mm, y + 3 * mm)
    c.setFont("Helvetica-Bold", 11); c.drawRightString(W - 60 * mm, y - 2 * mm, "Total credited" if kind == "credit_note" else "Total")
    c.drawRightString(W - 23 * mm, y - 2 * mm, _money(t["total"]))
    y -= 16 * mm
    c.setFont("Helvetica", 8.5); c.setFillColor(muted)
    if doc.get("treatment") == "export_lut":
        c.setFont("Helvetica-Bold", 9); c.setFillColor(dark); c.drawString(20 * mm, y, LUT_ENDORSEMENT); y -= 6 * mm
        c.setFont("Helvetica", 8.5); c.setFillColor(muted)
    if doc.get("payment_ref"):
        c.drawString(20 * mm, y, f"Payment reference: {doc['payment_ref']}"); y -= 5 * mm
    if doc.get("credits_line"):
        c.drawString(20 * mm, y, doc["credits_line"])
    c.drawString(20 * mm, 15 * mm, f"Computer-generated {title.lower()}. Questions: {s.get('email', '')}")
    c.showPage(); c.save()
    return buf.getvalue()
