import re
from typing import Optional, Tuple

import phonenumbers
from fastapi import HTTPException

PHONE_ERR = "Enter a valid phone number for the country you selected."
_STRIP = re.compile(r"[\s\-().]")
_DEMONYM = {"IN": "Indian", "AE": "UAE", "GB": "UK", "US": "US", "CA": "Canadian", "AU": "Australian", "NZ": "New Zealand"}


def phone_error(raw: Optional[str], dial: Optional[str] = None) -> str:
    s = _STRIP.sub("", raw or "")
    d = (dial or "").lstrip("+")
    if s.startswith("+"):
        try:
            d = str(phonenumbers.parse(s, None).country_code)
        except phonenumbers.NumberParseException:
            return PHONE_ERR
    region = phonenumbers.region_code_for_country_code(int(d)) if d.isdigit() else "ZZ"
    return f"That does not look like a valid {_DEMONYM[region]} mobile number" if region in _DEMONYM else PHONE_ERR


def parse_phone(raw: Optional[str], dial: Optional[str] = None) -> Optional[Tuple[str, str]]:
    s = _STRIP.sub("", raw or "")
    if not s:
        return None
    region = None
    if not s.startswith("+"):
        d = (dial or "").lstrip("+")
        if not d.isdigit():
            return None
        region = phonenumbers.region_code_for_country_code(int(d))
        if region == "ZZ":
            return None
    try:
        p = phonenumbers.parse(s, region)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(p):
        return None
    region = phonenumbers.region_code_for_number(p)
    if region in ("GG", "JE", "IM", None):
        region = phonenumbers.region_code_for_country_code(p.country_code)
    return phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164), region


def require_phone(raw: Optional[str], dial: Optional[str] = None) -> Tuple[str, str]:
    res = parse_phone(raw, dial)
    if not res:
        raise HTTPException(400, phone_error(raw, dial))
    return res


def optional_phone(raw: Optional[str], dial: Optional[str] = None) -> Tuple[str, str]:
    return require_phone(raw, dial) if (raw or "").strip() else ("", "")


def classify_phone(raw) -> Tuple[str, Optional[str]]:
    if raw is None or not isinstance(raw, str) or not raw.strip():
        return "empty", None
    s = _STRIP.sub("", raw)
    if s.startswith("+"):
        try:
            p = phonenumbers.parse(s, None)
        except phonenumbers.NumberParseException:
            return "review", None
        if phonenumbers.is_valid_number(p):
            e = phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164)
            return ("already" if e == raw else "intl"), e
        return "review", None
    if re.fullmatch(r"[6-9]\d{9}", s):
        return "prefix91", "+91" + s
    return "review", None


PHONE_TARGETS = [
    ("users", ["phone", "whatsapp"]),
    ("enquiries", ["phone"]),
    ("home_leads", ["contact.phone"]),
    ("show_booking_leads", ["phone"]),
    ("talent", ["phone", "whatsapp"]),
    ("support_queries", ["user_phone"]),
    ("mgmt_applications", ["contact_phone"]),
    ("show_bookings_campaigns", ["brief.whatsapp", "brand_contact.phone"]),
    ("brand_collabs", ["brand_contact.phone"]),
    ("talent_enquiries", ["artist_phone"]),
    ("free_service_requests", ["artist_phone"]),
]


def get_path(doc, path):
    for part in path.split("."):
        if not isinstance(doc, dict):
            return None
        doc = doc.get(part)
    return doc
