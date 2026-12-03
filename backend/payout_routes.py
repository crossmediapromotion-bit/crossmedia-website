import asyncio
import csv
import hashlib
import hmac
import io
import os
import time
from datetime import datetime
from typing import Dict, Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from creator_wallet_core import CreatorWallet, fmt, hours_since, in_hours
from legal_routes import needs_fresh_tick, record_acceptance
from storage import get_object, put_object

OPEN = ["requested", "under_review", "approved"]
DOC_EXT = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "pdf": "application/pdf"}
MAX_DOC = 10 * 1024 * 1024
F = lambda key, label, confirm=False, required=True: {"key": key, "label": label, "confirm": confirm, "required": required}  # noqa: E731
BANK_COMMON = [F("bank_name", "Bank name"), F("account_holder", "Account holder name")]
FIELDS = {
    "IN_upi": [F("upi_id", "UPI ID", True)],
    "IN_bank": [F("account_number", "Account number", True), F("ifsc", "IFSC code"), F("bank_name", "Bank name"), F("account_holder", "Account holder name")],
    "AE": BANK_COMMON + [F("iban", "IBAN", True), F("swift", "SWIFT / BIC code")],
    "GB": BANK_COMMON + [F("account_number", "Account number", True), F("sort_code", "Sort code"), F("swift", "SWIFT / BIC code")],
    "US": BANK_COMMON + [F("account_number", "Account number", True), F("routing_number", "Routing number (ABA)"), F("swift", "SWIFT / BIC code")],
    "CA": BANK_COMMON + [F("account_number", "Account number", True), F("transit_number", "Transit number"), F("institution_number", "Institution number"), F("swift", "SWIFT / BIC code")],
    "AU": BANK_COMMON + [F("bsb", "BSB"), F("account_number", "Account number", True), F("swift", "SWIFT / BIC code")],
    "NZ": BANK_COMMON + [F("account_number", "Account number", True), F("swift", "SWIFT / BIC code")],
}
STATUS_LABEL = {"requested": "Requested", "under_review": "Under review", "approved": "Approved", "paid": "Paid", "rejected": "Rejected", "cancelled": "Cancelled"}


class DetailsIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    holder_name: str
    name_confirmed: bool
    method: str = "bank"
    pan: str = ""
    tax_id: str = ""


class WithdrawIn(BaseModel):
    wallet: str
    amount: float
    accept_terms: bool = False


class ReasonIn(BaseModel):
    reason: str = ""


class PaidIn(BaseModel):
    reference: str
    paid_on: str


def _norm(v) -> str:
    return "".join(str(v or "").split()).upper()


def _fields(country: str, method: str):
    if country == "IN":
        return FIELDS["IN_upi" if method == "upi" else "IN_bank"]
    return FIELDS.get(country) or FIELDS["US"]


def _mask(v: str) -> str:
    v = str(v or "")
    return ("•" * max(0, len(v) - 4) + v[-4:]) if len(v) > 4 else v


def _strip(data: bytes, ext: str) -> bytes:
    if ext == "pdf":
        import pymupdf
        d = pymupdf.open(stream=data, filetype="pdf")
        d.set_metadata({})
        d.del_xml_metadata()
        return d.tobytes(garbage=3, deflate=True)
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    clean = Image.new(im.mode, im.size)
    clean.putdata(list(im.getdata()))
    out = io.BytesIO()
    clean.save(out, format="PNG" if ext == "png" else "JPEG", quality=92)
    return out.getvalue()


def _sign(rid: str, exp: int) -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), f"{rid}:{exp}".encode(), hashlib.sha256).hexdigest()


HOOKS: Dict = {}


def build_payout_router(db, require_role, cw: CreatorWallet, uid, now_iso):
    r = APIRouter(prefix="/api")

    async def _country(user: Dict) -> str:
        return user.get("country") if user.get("country") in ("IN", "AE", "GB", "US", "CA", "AU", "NZ") else "IN"

    def _complete(d: Optional[Dict]) -> bool:
        return bool(d and d.get("complete") and d.get("doc_key"))

    def _view(d: Optional[Dict], country: str) -> Dict:
        if not d:
            return {"exists": False, "country": country}
        flds = _fields(d["country"], d.get("method"))
        return {"exists": True, "country": d["country"], "method": d.get("method"), "holder_name": d.get("holder_name"),
                "fields": [{"label": f["label"], "value": _mask(d.get(f["key"])) if f["confirm"] else d.get(f["key"])} for f in flds],
                "pan": _mask(d.get("pan")), "tax_id": d.get("tax_id") or "", "has_doc": bool(d.get("doc_key")), "doc_type": d.get("doc_type"),
                "locked_until": d.get("locked_until"), "complete": _complete(d)}

    @r.get("/creator/payout-config")
    async def config(user: Dict = Depends(require_role("creator"))):
        c = await _country(user)
        return {"country": c, "methods": ["upi", "bank"] if c == "IN" else ["bank"],
                "fields": {"upi": FIELDS["IN_upi"], "bank": FIELDS["IN_bank"]} if c == "IN" else {"bank": _fields(c, "bank")},
                "doc_label": "PAN card image" if c == "IN" else "Government photo ID"}

    @r.get("/creator/ifsc/{code}")
    async def ifsc(code: str, user: Dict = Depends(require_role("creator"))):
        code = _norm(code)
        if len(code) != 11:
            raise HTTPException(400, "IFSC must be 11 characters")
        try:
            async with httpx.AsyncClient(timeout=6) as c:
                res = await c.get(f"https://ifsc.razorpay.com/{code}")
        except Exception:
            raise HTTPException(502, "Couldn't look up that IFSC right now — enter the bank name yourself")
        if res.status_code != 200:
            raise HTTPException(404, "IFSC code not found")
        j = res.json()
        return {"bank_name": j.get("BANK") or "", "branch": j.get("BRANCH") or ""}

    @r.get("/creator/payout-details")
    async def get_details(user: Dict = Depends(require_role("creator"))):
        return _view(await db.payout_details.find_one({"creator_id": user["id"]}, {"_id": 0}), await _country(user))

    @r.put("/creator/payout-details")
    async def put_details(data: DetailsIn, user: Dict = Depends(require_role("creator"))):
        c = await _country(user)
        extra = data.model_extra or {}
        if not data.holder_name.strip():
            raise HTTPException(400, "Full name as it appears on the bank account is required")
        if not data.name_confirmed:
            raise HTTPException(400, "Confirm the name matches the account")
        method = data.method if c == "IN" and data.method in ("upi", "bank") else "bank"
        doc = {"creator_id": user["id"], "country": c, "method": method, "holder_name": data.holder_name.strip()[:120], "name_confirmed": True}
        for f in _fields(c, method):
            v = str(extra.get(f["key"]) or "").strip()
            if f["required"] and not v:
                raise HTTPException(400, f"{f['label']} is required")
            if f["confirm"] and _norm(v) != _norm(extra.get(f"{f['key']}_confirm")):
                raise HTTPException(400, f"The two {f['label']} entries don't match")
            doc[f["key"]] = (v.lower() if f["key"] == "upi_id" else _norm(v) if f["confirm"] or f["key"] in ("ifsc", "swift", "sort_code", "bsb") else v)[:80]
        if method == "upi" and "@" not in doc["upi_id"]:
            raise HTTPException(400, "Enter a valid UPI ID (like name@bank)")
        if c == "IN":
            pan = _norm(data.pan)
            if len(pan) != 10 or not (pan[:5].isalpha() and pan[5:9].isdigit() and pan[9].isalpha()):
                raise HTTPException(400, "Enter a valid PAN number")
            doc["pan"] = pan
        else:
            doc["tax_id"] = data.tax_id.strip()[:40]
        doc["fingerprint"] = doc.get("upi_id") or "|".join(doc.get(k, "") for k in ("iban", "account_number", "ifsc", "sort_code", "routing_number", "transit_number", "bsb"))
        prev = await db.payout_details.find_one({"creator_id": user["id"]}, {"_id": 0})
        changed = bool(prev and prev.get("complete") and any(prev.get(k) != v for k, v in doc.items()))
        dups = await db.payout_details.count_documents({"fingerprint": doc["fingerprint"], "creator_id": {"$ne": user["id"]}})
        doc.update({"complete": True, "updated_at": now_iso(), "dup_flag": dups > 0})
        if changed:
            doc["locked_until"] = in_hours(24)
        await db.payout_details.update_one({"creator_id": user["id"]}, {"$set": doc, "$setOnInsert": {"created_at": now_iso()}}, upsert=True)
        if dups:
            await db.payout_details.update_many({"fingerprint": doc["fingerprint"]}, {"$set": {"dup_flag": True}})
        if changed:
            await cw.notify(user["id"], "payout_details_changed", {})
        return _view(await db.payout_details.find_one({"creator_id": user["id"]}, {"_id": 0}), c)

    @r.post("/creator/payout-details/document")
    async def upload_doc(file: UploadFile = File(...), user: Dict = Depends(require_role("creator"))):
        ext = (file.filename or "").rsplit(".", 1)[-1].lower()
        if ext not in DOC_EXT:
            raise HTTPException(400, "Upload a JPG, PNG or PDF")
        data = await file.read(MAX_DOC + 1)
        if len(data) > MAX_DOC:
            raise HTTPException(400, "File must be 10 MB or smaller")
        try:
            data = await asyncio.to_thread(_strip, data, ext)
        except Exception:
            raise HTTPException(400, "That file couldn't be read. Try another image or PDF.")
        key = f"payout-docs/{user['id']}/{uid()}.{ext}"
        await asyncio.to_thread(put_object, key, data, DOC_EXT[ext])
        c = await _country(user)
        prev = await db.payout_details.find_one({"creator_id": user["id"]}, {"_id": 0, "doc_key": 1, "complete": 1})
        upd = {"doc_key": key, "doc_type": "PAN card" if c == "IN" else "Government photo ID", "doc_content_type": DOC_EXT[ext], "doc_uploaded_at": now_iso()}
        if prev and prev.get("doc_key") and prev.get("complete"):
            upd["locked_until"] = in_hours(24)
        await db.payout_details.update_one({"creator_id": user["id"]}, {"$set": upd, "$setOnInsert": {"creator_id": user["id"], "country": c, "created_at": now_iso()}}, upsert=True)
        return {"ok": True, "has_doc": True}

    # ---- withdrawals (creator) ----
    def _creator_req(x: Dict) -> Dict:
        return {k: x.get(k) for k in ("id", "wallet", "amount_local", "currency", "status", "reject_reason", "reference", "paid_on", "created_at", "updated_at")} | {"status_label": STATUS_LABEL[x["status"]]}

    @r.get("/creator/withdrawals")
    async def my_requests(user: Dict = Depends(require_role("creator"))):
        return [_creator_req(x) for x in await db.payout_requests.find({"creator_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)]

    @r.get("/creator/withdrawals/terms-needed")
    async def terms_needed(user: Dict = Depends(require_role("creator"))):
        first = not await db.payout_requests.find_one({"creator_id": user["id"]}, {"_id": 1})
        return {"needed": first or await needs_fresh_tick(db, user["id"], "creator-terms")}

    @r.post("/creator/withdrawals")
    async def request(data: WithdrawIn, user: Dict = Depends(require_role("creator"))):
        if data.wallet not in ("earnings", "bonus"):
            raise HTTPException(400, "Choose a wallet")
        d = await db.payout_details.find_one({"creator_id": user["id"]}, {"_id": 0})
        if not _complete(d):
            raise HTTPException(400, "Add your payout details first")
        if d.get("locked_until") and d["locked_until"] > now_iso():
            raise HTTPException(400, "Your payout details changed recently, so withdrawals are paused for 24 hours.")
        if await db.payout_requests.find_one({"creator_id": user["id"], "wallet": data.wallet, "status": {"$in": OPEN}}, {"_id": 1}):
            raise HTTPException(400, "You already have an open request on this wallet. Wait until it's settled.")
        first = not await db.payout_requests.find_one({"creator_id": user["id"]}, {"_id": 1})
        if (first or await needs_fresh_tick(db, user["id"], "creator-terms")) and not data.accept_terms:
            raise HTTPException(400, "Please confirm these payout details are yours and accept the Creator Agreement")
        if data.accept_terms:
            await record_acceptance(db, uid, now_iso, user["id"], ["creator-terms"], "withdrawal")
        s = await cw.settings()
        w = await cw.wallet(user["id"])
        rate = await cw.rate_for(w["currency"], s)
        bal = w.get(f"{data.wallet}_local", 0)
        amount = round(data.amount, 2)
        if data.wallet == "bonus" and bal < s["threshold_inr"] * rate:
            raise HTTPException(400, f"Your bonus can be withdrawn once it reaches {fmt(s['threshold_inr'] * rate, w['currency'])}.")
        if data.wallet == "earnings" and HOOKS.get("gate"):
            g = await HOOKS["gate"](user["id"])
            if not g["unlocked"]:
                raise HTTPException(400, f"Withdrawal unlocks after {g['needed']} completed promos — you have {g['count']}")
        if amount < round(s["min_withdraw_inr"] * rate, 2):
            raise HTTPException(400, f"The minimum withdrawal is {fmt(s['min_withdraw_inr'] * rate, w['currency'])}.")
        if amount > round(bal, 2) + 1e-6:
            raise HTTPException(400, "Amount is more than your available balance")
        amount = min(amount, bal)
        rid = uid()
        inr = await cw.hold(user["id"], data.wallet, amount, rid)
        snap = {k: v for k, v in d.items() if k not in ("creator_id", "fingerprint")}
        req = {"id": rid, "creator_id": user["id"], "creator_name": user.get("name") or "", "creator_email": user.get("email") or "",
               "creator_phone": user.get("phone") or "", "country": d["country"], "wallet": data.wallet, "amount_local": amount, "amount_inr": inr,
               "currency": w["currency"], "status": "requested", "payout": snap, "flags": ["Same bank / UPI as another creator"] if d.get("dup_flag") else [],
               "on_hold": False, "hold_note": "", "history": [{"status": "requested", "at": now_iso(), "by": "creator"}], "created_at": now_iso(), "updated_at": now_iso()}
        await db.payout_requests.insert_one(dict(req))
        if data.wallet == "earnings" and HOOKS.get("after"):
            await HOOKS["after"](user["id"])
        amt = fmt(amount, w["currency"])
        await cw.notify(user["id"], "withdrawal_received", {"wallet": data.wallet, "amount": amt})
        await cw.admin_alert("admin_withdrawal_request", {"creator": req["creator_name"], "wallet": data.wallet, "amount": amt})
        return _creator_req(req)

    @r.post("/creator/withdrawals/{rid}/cancel")
    async def cancel(rid: str, user: Dict = Depends(require_role("creator"))):
        req = await db.payout_requests.find_one_and_update({"id": rid, "creator_id": user["id"], "status": "requested"},
                                                           {"$set": {"status": "cancelled", "updated_at": now_iso()}, "$push": {"history": {"status": "cancelled", "at": now_iso(), "by": "creator"}}})
        if not req:
            raise HTTPException(400, "Only requests that haven't been reviewed yet can be cancelled")
        await cw.release(req, "Withdrawal cancelled — returned to balance", {"name": user.get("name") or ""})
        return {"ok": True}

    # ---- admin queue ----
    @r.get("/admin/payout-requests")
    async def queue(status: Optional[str] = None, wallet: Optional[str] = None, country: Optional[str] = None,
                    date_from: Optional[str] = None, date_to: Optional[str] = None, user: Dict = Depends(require_role("admin"))):
        q: Dict = {}
        if status == "pending":
            q["status"] = {"$in": ["requested", "under_review"]}
        elif status:
            q["status"] = status
        if wallet:
            q["wallet"] = wallet
        if country:
            q["country"] = country
        if date_from or date_to:
            q["created_at"] = {**({"$gte": date_from} if date_from else {}), **({"$lte": date_to + "T23:59:59.999999+00:00"} if date_to else {})}
        rows = await db.payout_requests.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)
        pending = await db.payout_requests.find({"status": {"$in": ["requested", "under_review"]}}, {"_id": 0, "created_at": 1}).sort("created_at", 1).to_list(5000)
        return {"requests": rows, "pending": len(pending), "oldest_hours": round(hours_since(pending[0]["created_at"]), 1) if pending else 0}

    async def _move(rid: str, frm: list, to: str, admin: Dict, extra: Optional[Dict] = None) -> Dict:
        now = now_iso()
        req = await db.payout_requests.find_one_and_update({"id": rid, "status": {"$in": frm}},
                                                           {"$set": {"status": to, "updated_at": now, **(extra or {})}, "$push": {"history": {"status": to, "at": now, "by": admin.get("name") or admin["id"]}}},
                                                           return_document=True, projection={"_id": 0})
        if not req:
            raise HTTPException(400, "This request can't move to that status from where it is now")
        return req

    @r.post("/admin/payout-requests/{rid}/review")
    async def review(rid: str, user: Dict = Depends(require_role("admin"))):
        return await _move(rid, ["requested"], "under_review", user)

    @r.post("/admin/payout-requests/{rid}/hold")
    async def hold(rid: str, data: ReasonIn, user: Dict = Depends(require_role("admin"))):
        if not data.reason.strip():
            raise HTTPException(400, "Add an internal note")
        return await _move(rid, ["requested", "under_review"], "under_review", user, {"on_hold": True, "hold_note": data.reason.strip()})

    @r.post("/admin/payout-requests/{rid}/approve")
    async def approve(rid: str, user: Dict = Depends(require_role("admin"))):
        req = await _move(rid, ["requested", "under_review"], "approved", user, {"approved_at": now_iso(), "on_hold": False})
        amt = fmt(req["amount_local"], req["currency"])
        await cw.notify(req["creator_id"], "withdrawal_approved", {"amount": amt})
        return req

    @r.post("/admin/payout-requests/{rid}/paid")
    async def paid(rid: str, data: PaidIn, user: Dict = Depends(require_role("admin"))):
        if not data.reference.strip() or not data.paid_on:
            raise HTTPException(400, "Payment reference and date are required")
        req = await _move(rid, ["approved"], "paid", user, {"reference": data.reference.strip()[:80], "paid_on": data.paid_on})
        await cw.settle(req, user)
        amt = fmt(req["amount_local"], req["currency"])
        await cw.notify(req["creator_id"], "withdrawal_paid", {"amount": amt, "reference": req["reference"]})
        return req

    @r.post("/admin/payout-requests/{rid}/reject")
    async def reject(rid: str, data: ReasonIn, user: Dict = Depends(require_role("admin"))):
        if not data.reason.strip():
            raise HTTPException(400, "A reason is required — the creator will see it")
        req = await _move(rid, ["requested", "under_review", "approved"], "rejected", user, {"reject_reason": data.reason.strip()})
        await cw.release(req, f"Withdrawal rejected — {req['reject_reason']}", user)
        amt = fmt(req["amount_local"], req["currency"])
        await cw.notify(req["creator_id"], "withdrawal_rejected", {"amount": amt, "reason": req["reject_reason"]})
        return req

    @r.get("/admin/payout-requests/{rid}/doc-link")
    async def doc_link(rid: str, user: Dict = Depends(require_role("admin"))):
        if not await db.payout_requests.find_one({"id": rid}, {"_id": 1}):
            raise HTTPException(404, "Not found")
        exp = int(time.time()) + 300
        return {"url": f"/api/payout-docs/{rid}?exp={exp}&sig={_sign(rid, exp)}", "expires_in": 300}

    @r.get("/payout-docs/{rid}")
    async def doc(rid: str, exp: int, sig: str):
        if exp < time.time() or not hmac.compare_digest(sig, _sign(rid, exp)):
            raise HTTPException(403, "This link has expired")
        req = await db.payout_requests.find_one({"id": rid}, {"_id": 0, "creator_id": 1})
        d = await db.payout_details.find_one({"creator_id": (req or {}).get("creator_id")}, {"_id": 0, "doc_key": 1, "doc_content_type": 1})
        if not d or not d.get("doc_key"):
            raise HTTPException(404, "No document")
        data, _ = await asyncio.to_thread(get_object, d["doc_key"])
        return Response(content=data, media_type=d.get("doc_content_type") or "application/octet-stream",
                        headers={"Cache-Control": "no-store", "Content-Disposition": "inline"})

    @r.get("/admin/payout-requests/export.csv")
    async def export(date: str, user: Dict = Depends(require_role("admin"))):
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(400, "Date must look like 2026-10-14")
        rows = await db.payout_requests.find({"status": "approved", "approved_at": {"$gte": date, "$lt": date + "T99"}}, {"_id": 0}).sort("approved_at", 1).to_list(5000)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Request ID", "Approved at", "Creator", "Email", "Phone", "Country", "Wallet", "Amount", "Currency", "Amount (INR)", "Method",
                    "Name on account", "UPI ID", "Account number", "IFSC", "IBAN", "Sort code", "Routing", "Transit", "Institution", "BSB", "SWIFT", "Bank", "PAN", "Tax ID"])
        for x in rows:
            p = x["payout"]
            w.writerow([x["id"], x.get("approved_at"), x["creator_name"], x["creator_email"], x["creator_phone"], x["country"], x["wallet"], round(x["amount_local"], 2), x["currency"],
                        round(x["amount_inr"], 2), p.get("method"), p.get("holder_name"), p.get("upi_id", ""), p.get("account_number", ""), p.get("ifsc", ""), p.get("iban", ""),
                        p.get("sort_code", ""), p.get("routing_number", ""), p.get("transit_number", ""), p.get("institution_number", ""), p.get("bsb", ""), p.get("swift", ""),
                        p.get("bank_name", ""), p.get("pan", ""), p.get("tax_id", "")])
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="approved-payouts-{date}.csv"'})

    return r
