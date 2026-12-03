import io
import zipfile
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from admin_team_routes import require_admin_role
from billing_core import (BILLING_DEFAULTS, GST_TREATMENTS, STATES, build_tax_pdf, compute_tax, country_iso, fy_of, ist_now,
                          next_number, seller_state, validate_address)
from legal_routes import company_details


class AddressIn(BaseModel):
    billing_name: str = ""
    line1: str = ""
    line2: str = ""
    city: str = ""
    state: str = ""
    pin: str = ""
    country: str = "IN"
    gstin: str = ""
    save: bool = True


class QuoteIn(BaseModel):
    package_id: str
    address_id: str
    amount_inr: Optional[float] = None
    test: bool = False


class CreditNoteIn(BaseModel):
    invoice_id: str
    amount: float
    reason: str


class BillingSettingsIn(BaseModel):
    invoice_prefix: str
    gst_rate: float
    gst_by_country: Optional[Dict[str, str]] = None


def _pdf(content: bytes, name: str) -> Response:
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _fname(number: str) -> str:
    return number.replace("/", "-") + ".pdf"


class Billing:
    def __init__(self, db, uid, now_iso):
        self.db, self.uid, self.now_iso = db, uid, now_iso

    async def settings(self) -> Dict:
        s = await self.db.settings.find_one({"id": "billing_settings"}, {"_id": 0}) or {}
        return {**BILLING_DEFAULTS, **{k: s[k] for k in BILLING_DEFAULTS if k in s}}

    async def quote(self, user: Dict, package_id: str, address_id: str, amount_inr: Optional[float] = None, allow_test: bool = False) -> Dict:
        from credit_rates import resolve_purchase
        pkg = await resolve_purchase(package_id, amount_inr, allow_test)
        addr = await self.db.billing_addresses.find_one({"id": address_id, "user_id": user["id"]}, {"_id": 0})
        if not addr:
            raise HTTPException(400, "Add your billing details first")
        s = await self.settings()
        seller = await company_details(self.db)
        treatment = s["gst_by_country"].get(country_iso(addr.get("country")), "inclusive_18")
        q = compute_tax(pkg["price_inr"], s["gst_rate"], addr, seller_state(seller), inclusive=True, treatment=treatment)
        q["gst_setting"] = treatment
        return {"purchase": pkg, "address": addr, "quote": q}

    async def issue_invoice(self, txn: Dict, pkg: Dict) -> Optional[Dict]:
        if not txn.get("billing"):
            return None
        res = await self.db.payment_transactions.update_one({"session_id": txn["session_id"], "invoice_claimed": {"$ne": True}}, {"$set": {"invoice_claimed": True}})
        if not res.modified_count:
            return await self.db.invoices.find_one({"session_id": txn["session_id"]}, {"_id": 0})
        q, now = txn["quote"], ist_now()
        s = await self.settings()
        export = q["treatment"] == "export_pending"
        lut = q["treatment"] == "export_lut"
        test = txn.get("gateway_mode") == "test"
        kind, prefix = ("test", "TEST") if test else ("exp", s["export_prefix"]) if lut else ("inv", s["invoice_prefix"])
        doc = {
            "id": self.uid(), "kind": "invoice", "number": None if export else await next_number(self.db, kind, now, prefix), "test_mode": test,
            "fy": fy_of(now), "date": now.strftime("%d %b %Y"), "issued_at": now.isoformat(), "user_id": txn["user_id"],
            "session_id": txn["session_id"], "payment_ref": txn["session_id"], "seller": await company_details(self.db), "buyer": txn["billing"],
            "description": pkg["name"], "credits_line": f"Credits: {pkg['credits']:,}", "rates": pkg.get("rates"),
            **{k: q[k] for k in ("treatment", "rate", "taxable", "cgst", "sgst", "igst", "tax", "total")},
            "status": "export_pending" if export else "issued", "credited_taxable": 0.0, "credited_tax": 0.0, "credited_total": 0.0,
        }
        await self.db.invoices.insert_one(dict(doc))
        await self.db.payment_transactions.update_one({"session_id": txn["session_id"]}, {"$set": {"invoice_id": doc["id"], "invoice_number": doc["number"]}})
        return doc


def build_billing_router(db, require_role, uid, now_iso, billing: Billing, refs):
    from notifications import notify
    r = APIRouter(prefix="/api")
    artist = require_role("artist")
    finance = require_admin_role(require_role, "owner", "finance")

    @r.get("/billing/states")
    async def states():
        return sorted(STATES)

    @r.get("/billing/addresses")
    async def my_addresses(user: Dict = Depends(artist)):
        return await db.billing_addresses.find({"user_id": user["id"], "saved": True}, {"_id": 0}).sort("updated_at", -1).to_list(20)

    async def _save(user: Dict, data: AddressIn, aid: str = "") -> Dict:
        v = validate_address(data.model_dump(), user.get("signup_path") == "business")
        if v["errors"]:
            raise HTTPException(400, " · ".join(v["errors"]))
        doc = {**v["address"], "saved": data.save, "updated_at": now_iso()}
        if aid:
            res = await db.billing_addresses.update_one({"id": aid, "user_id": user["id"]}, {"$set": doc})
            if not res.matched_count:
                raise HTTPException(404, "Address not found")
            return await db.billing_addresses.find_one({"id": aid}, {"_id": 0})
        doc.update({"id": uid(), "user_id": user["id"], "created_at": now_iso()})
        await db.billing_addresses.insert_one(dict(doc))
        return doc

    @r.post("/billing/addresses")
    async def add_address(data: AddressIn, user: Dict = Depends(artist)):
        return await _save(user, data)

    @r.put("/billing/addresses/{aid}")
    async def edit_address(aid: str, data: AddressIn, user: Dict = Depends(artist)):
        return await _save(user, data, aid)

    @r.delete("/billing/addresses/{aid}")
    async def del_address(aid: str, user: Dict = Depends(artist)):
        await db.billing_addresses.update_one({"id": aid, "user_id": user["id"]}, {"$set": {"saved": False}})
        return {"ok": True}

    @r.post("/billing/quote")
    async def quote(data: QuoteIn, user: Dict = Depends(artist)):
        t = await db.settings.find_one({"id": "payment_test"}, {"_id": 0}) or {}
        allow = bool(data.test and t.get("enabled") and t.get("account_id") == user["id"])
        q = await billing.quote(user, data.package_id, data.address_id, data.amount_inr, allow_test=allow)
        return {"quote": q["quote"], "price_inr": q["purchase"]["price_inr"], "credits": q["purchase"]["credits"]}

    def _cust(d: Dict) -> Dict:
        keep = ("id", "kind", "number", "fy", "date", "description", "taxable", "tax", "total", "status", "treatment", "rate", "invoice_id", "reason")
        return {k: d.get(k) for k in keep}

    @r.get("/billing/invoices")
    async def my_invoices(fy: str = "", user: Dict = Depends(artist)):
        q = {"user_id": user["id"], **({"fy": fy} if fy else {})}
        invs = await db.invoices.find(q, {"_id": 0}).sort("issued_at", -1).to_list(500)
        cns = await db.credit_notes.find({"user_id": user["id"]}, {"_id": 0}).sort("issued_at", 1).to_list(500)
        years = sorted(await db.invoices.distinct("fy", {"user_id": user["id"]}), reverse=True)
        out = []
        for i in invs:
            row = _cust(i)
            row["credit_notes"] = [_cust(c) for c in cns if c["invoice_id"] == i["id"]]
            out.append(row)
        legacy = [] if fy else await db.payment_transactions.find(
            {"user_id": user["id"], "payment_status": "paid", "invoice_id": {"$exists": False}}, {"_id": 0, "session_id": 1, "amount_inr": 1, "package_id": 1, "created_at": 1}).sort("created_at", -1).to_list(200)
        return {"invoices": out, "years": years, "legacy": legacy}

    async def _own(coll: str, did: str, user: Dict) -> Dict:
        d = await db[coll].find_one({"id": did, "user_id": user["id"]}, {"_id": 0})
        if not d or not d.get("number"):
            raise HTTPException(404, "Document not found")
        return d

    async def _cn_pdf(cn: Dict) -> bytes:
        inv = await db.invoices.find_one({"id": cn["invoice_id"]}, {"_id": 0})
        return build_tax_pdf(cn, "credit_note", inv)

    @r.get("/billing/invoices/{iid}/pdf")
    async def my_invoice_pdf(iid: str, user: Dict = Depends(artist)):
        d = await _own("invoices", iid, user)
        return _pdf(build_tax_pdf(d), _fname(d["number"]))

    @r.get("/billing/credit-notes/{cid}/pdf")
    async def my_cn_pdf(cid: str, user: Dict = Depends(artist)):
        d = await _own("credit_notes", cid, user)
        return _pdf(await _cn_pdf(d), _fname(d["number"]))

    @r.get("/billing/invoices-zip")
    async def my_zip(fy: str, user: Dict = Depends(artist)):
        invs = await db.invoices.find({"user_id": user["id"], "fy": fy, "number": {"$ne": None}}, {"_id": 0}).to_list(500)
        if not invs:
            raise HTTPException(404, "No invoices for this year")
        cns = await db.credit_notes.find({"user_id": user["id"], "invoice_id": {"$in": [i["id"] for i in invs]}}, {"_id": 0}).to_list(500)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i in invs:
                zf.writestr(_fname(i["number"]), build_tax_pdf(i))
            for c in cns:
                zf.writestr(_fname(c["number"]), await _cn_pdf(c))
        return Response(content=buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="CrossMediaNetworks-invoices-{fy}.zip"'})

    # ---- Finance (Owner + Finance only) ----
    @r.get("/admin/finance/settings")
    async def fin_settings(user: Dict = Depends(finance)):
        return await billing.settings()

    @r.put("/admin/finance/settings")
    async def fin_settings_save(data: BillingSettingsIn, user: Dict = Depends(finance)):
        p = data.invoice_prefix.strip().upper()
        if not p.isalnum() or len(p) > 6 or not (0 <= data.gst_rate <= 40):
            raise HTTPException(400, "Prefix must be up to 6 letters/numbers and the rate between 0 and 40")
        bad = [k for k, v in (data.gst_by_country or {}).items() if v not in GST_TREATMENTS]
        if bad:
            raise HTTPException(400, "Unknown GST treatment")
        sets = {"invoice_prefix": p, "gst_rate": data.gst_rate}
        if data.gst_by_country:
            sets["gst_by_country"] = {**(await billing.settings())["gst_by_country"], **{k.upper(): v for k, v in data.gst_by_country.items()}}
        await db.settings.update_one({"id": "billing_settings"}, {"$set": sets}, upsert=True)
        await db.admin_audit_log.insert_one({"id": uid(), "action": "billing_settings_changed", "by": user["id"], **sets, "at": now_iso()})
        return await billing.settings()

    @r.get("/admin/finance/invoices")
    async def fin_invoices(fy: str = "", status: str = "", user: Dict = Depends(finance)):
        q = {**({"fy": fy} if fy else {}), **({"status": status} if status else {})}
        invs = await db.invoices.find(q, {"_id": 0}).sort("issued_at", -1).to_list(1000)
        emails = {u["id"]: u.get("email") for u in await db.users.find({"id": {"$in": list({i["user_id"] for i in invs})}}, {"_id": 0, "id": 1, "email": 1}).to_list(1000)}
        for i in invs:
            i["buyer_email"] = emails.get(i["user_id"])
        return {"invoices": invs, "years": sorted(await db.invoices.distinct("fy"), reverse=True)}

    @r.get("/admin/finance/credit-notes")
    async def fin_cns(user: Dict = Depends(finance)):
        return await db.credit_notes.find({}, {"_id": 0}).sort("issued_at", -1).to_list(1000)

    @r.get("/admin/finance/invoices/{iid}/pdf")
    async def fin_inv_pdf(iid: str, user: Dict = Depends(finance)):
        d = await db.invoices.find_one({"id": iid, "number": {"$ne": None}}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Invoice not found")
        return _pdf(build_tax_pdf(d), _fname(d["number"]))

    @r.get("/admin/finance/credit-notes/{cid}/pdf")
    async def fin_cn_pdf(cid: str, user: Dict = Depends(finance)):
        d = await db.credit_notes.find_one({"id": cid}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Credit note not found")
        return _pdf(await _cn_pdf(d), _fname(d["number"]))

    async def _cn_calc(data: CreditNoteIn) -> Dict:
        inv = await db.invoices.find_one({"id": data.invoice_id}, {"_id": 0})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        if inv["status"] == "export_pending" or not inv.get("number"):
            raise HTTPException(400, "Export — tax treatment pending. Issue this credit note by hand.")
        if not data.reason.strip():
            raise HTTPException(400, "A reason is required")
        amt = round(float(data.amount), 2)
        left = round(inv["taxable"] - inv["credited_taxable"], 2)
        if amt <= 0 or amt > left:
            raise HTTPException(400, f"Amount must be between 0.01 and {left:,.2f} (the uncredited taxable value)")
        if amt == left:
            t = {k: round(inv[k] - inv.get(f"credited_{k}", 0), 2) for k in ("cgst", "sgst", "igst")}
            t["tax"] = round(t["cgst"] + t["sgst"] + t["igst"], 2)
        else:
            t = compute_tax(amt, inv["rate"], inv["buyer"], inv["buyer"].get("state") if inv["treatment"] == "intra" else "__other__",
                            treatment="zero_rated" if inv["treatment"] == "export_lut" else "inclusive_18")
        return {"invoice": inv, "taxable": amt, "cgst": t["cgst"], "sgst": t["sgst"], "igst": t["igst"], "tax": t["tax"],
                "total": round(amt + t["tax"], 2), "treatment": inv["treatment"], "rate": inv["rate"], "remaining_after": round(left - amt, 2)}

    @r.post("/admin/finance/credit-notes/preview")
    async def cn_preview(data: CreditNoteIn, user: Dict = Depends(finance)):
        c = await _cn_calc(data)
        inv = c.pop("invoice")
        return {**c, "invoice_number": inv["number"], "invoice_date": inv["date"], "invoice_total": inv["total"], "buyer": inv["buyer"]["billing_name"]}

    @r.post("/admin/finance/credit-notes")
    async def cn_create(data: CreditNoteIn, user: Dict = Depends(require_admin_role(require_role, "owner"))):
        """Owner-only exception path: money was returned outside the gateway. Normal refunds go through /admin/finance/refunds."""
        return await issue_cn(data, user)

    async def issue_cn(data: CreditNoteIn, user: Dict, extra: Optional[Dict] = None) -> Dict:
        c = await _cn_calc(data)
        inv = c.pop("invoice")
        res = await db.invoices.update_one(
            {"id": inv["id"], "$expr": {"$lte": [{"$add": ["$credited_taxable", c["taxable"]]}, {"$add": ["$taxable", 0.001]}]}},
            {"$inc": {"credited_taxable": c["taxable"], "credited_tax": c["tax"], "credited_total": c["total"],
                      "credited_cgst": c["cgst"], "credited_sgst": c["sgst"], "credited_igst": c["igst"]}})
        if not res.modified_count:
            raise HTTPException(409, "This would credit more than the invoice total")
        now = ist_now()
        s = await billing.settings()
        cn = {"id": uid(), "kind": "credit_note", "number": await next_number(db, "cn", now, s["invoice_prefix"]), "fy": fy_of(now),
              "date": now.strftime("%d %b %Y"), "issued_at": now.isoformat(), "invoice_id": inv["id"], "user_id": inv["user_id"],
              "reason": data.reason.strip()[:300], "seller": inv["seller"], "buyer": inv["buyer"], "description": f"Credit against {inv['description']}",
              "payment_ref": inv.get("payment_ref"), "issued_by": user["id"], **(extra or {}), **c}
        cn.pop("remaining_after", None)
        await db.credit_notes.insert_one(dict(cn))
        status = "refunded" if c["remaining_after"] <= 0 else "partially_refunded"
        await db.invoices.update_one({"id": inv["id"]}, {"$set": {"status": status}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "credit_note_issued", "by": user["id"], "by_email": user.get("email"), "invoice": inv["number"],
                                             "credit_note": cn["number"], "amount_taxable": c["taxable"], "amount_total": c["total"], "reason": cn["reason"], "at": now_iso()})
        ref = await db.referrals.find_one({"purchase_session_id": inv["session_id"], "status": "earned"}, {"_id": 0, "id": 1})
        if ref:
            await refs.reverse(ref["id"], user["id"], f"Purchase refunded — credit note {cn['number']}", "refunded")
        await notify(inv["user_id"], "credit_note_issued", {"credit_note": cn["number"], "total": f"{c['total']:,.2f}", "invoice_number": inv["number"],
                                                           "_attachment": (await _cn_pdf(cn), _fname(cn["number"]))})
        cn.pop("_id", None)
        return cn

    @r.get("/admin/finance/billing-addresses")
    async def fin_addresses(q: str = "", user: Dict = Depends(finance)):
        flt = {"$or": [{"billing_name": {"$regex": q, "$options": "i"}}, {"city": {"$regex": q, "$options": "i"}}]} if q else {}
        rows = await db.billing_addresses.find(flt, {"_id": 0}).sort("updated_at", -1).to_list(300)
        emails = {u["id"]: u.get("email") for u in await db.users.find({"id": {"$in": list({a["user_id"] for a in rows})}}, {"_id": 0, "id": 1, "email": 1}).to_list(300)}
        for a in rows:
            a["user_email"] = emails.get(a["user_id"])
        return rows

    @r.put("/admin/finance/billing-addresses/{aid}")
    async def fin_address_fix(aid: str, data: AddressIn, user: Dict = Depends(finance)):
        a = await db.billing_addresses.find_one({"id": aid}, {"_id": 0})
        if not a:
            raise HTTPException(404, "Address not found")
        owner = await db.users.find_one({"id": a["user_id"]}, {"_id": 0, "signup_path": 1})
        v = validate_address(data.model_dump(), (owner or {}).get("signup_path") == "business")
        if v["errors"]:
            raise HTTPException(400, " · ".join(v["errors"]))
        await db.billing_addresses.update_one({"id": aid}, {"$set": {**v["address"], "updated_at": now_iso()}})
        await db.admin_audit_log.insert_one({"id": uid(), "action": "billing_address_corrected", "by": user["id"], "address_id": aid, "at": now_iso()})
        return await db.billing_addresses.find_one({"id": aid}, {"_id": 0})

    r.issue_cn = issue_cn
    r.CreditNoteIn = CreditNoteIn
    return r
