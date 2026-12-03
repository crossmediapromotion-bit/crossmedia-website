"""Razorpay credit purchases. INR only, no conversion. Live/test is read from the key itself; missing keys disable payments."""
import asyncio
import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

import razorpay
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

log = logging.getLogger("payments")
UNAVAILABLE = "Payments are temporarily unavailable, please try again shortly"
REFUND_WINDOW_DAYS = 180


def _keys():
    return os.environ.get("RAZORPAY_KEY_ID") or "", os.environ.get("RAZORPAY_KEY_SECRET") or ""


def mode() -> Optional[str]:
    kid, sec = _keys()
    if not kid or not sec:
        return None
    return "live" if kid.startswith("rzp_live_") else "test" if kid.startswith("rzp_test_") else None


def _client():
    return razorpay.Client(auth=_keys())


async def _rz(fn, *a):
    return await asyncio.to_thread(fn, *a)


class CheckoutIn(BaseModel):
    package_id: str
    amount_inr: Optional[float] = None
    accept_terms: bool = False
    address_id: str = ""
    test: bool = False


class VerifyIn(BaseModel):
    order_id: str = ""
    payment_id: str = ""
    signature: str = ""


class RefundIn(BaseModel):
    invoice_id: str
    amount: float
    reason: str = ""
    owner_override: bool = False


class TestToggleIn(BaseModel):
    enabled: bool
    account_email: str = ""


def build(db, *, require_role, uid, now_iso, billing, grant_purchase, referrals, notify, build_tax_pdf, ensure_account_ready, billing_router):
    r = APIRouter(prefix="/api")
    from admin_team_routes import require_admin_role
    owner = require_admin_role(require_role, "owner")
    finance = require_admin_role(require_role, "owner", "finance")

    async def alert_missing(where: str):
        log.error("Payment gateway keys missing or invalid (%s)", where)
        s = await db.settings.find_one({"id": "payment_alerts"}, {"_id": 0}) or {}
        last = s.get("missing_keys_at")
        if last and datetime.fromisoformat(last) > datetime.now(timezone.utc) - timedelta(hours=1):
            return
        await db.settings.update_one({"id": "payment_alerts"}, {"$set": {"missing_keys_at": now_iso()}}, upsert=True)
        for o in await db.users.find({"role": "admin", "admin_role": {"$in": ["owner", None]}}, {"_id": 0, "id": 1}).to_list(20):
            await notify(o["id"], "admin_payments_down", {"where": where})

    async def test_cfg() -> Dict:
        return await db.settings.find_one({"id": "payment_test"}, {"_id": 0}) or {"enabled": False}

    @r.get("/payments/availability")
    async def availability(user: Dict = Depends(require_role("artist"))):
        m = mode()
        if not m:
            await alert_missing("buy credits page")
        t = await test_cfg()
        return {"enabled": bool(m), "message": None if m else UNAVAILABLE,
                "test_option": bool(m and t.get("enabled") and t.get("account_id") == user["id"])}

    @r.get("/admin/payments/mode")
    async def admin_mode(user: Dict = Depends(require_role("admin"))):
        t = await test_cfg()
        return {"mode": mode() or "missing", "webhook_secret": bool(os.environ.get("RAZORPAY_WEBHOOK_SECRET")),
                "test": {k: t.get(k) for k in ("enabled", "account_email", "enabled_at", "enabled_by_email")}}

    @r.put("/admin/payments/test-toggle")
    async def test_toggle(data: TestToggleIn, user: Dict = Depends(owner)):
        if data.enabled:
            acc = await db.users.find_one({"email": data.account_email.strip().lower(), "role": "artist"}, {"_id": 0, "id": 1, "email": 1})
            if not acc:
                raise HTTPException(400, "Enter the email of the artist account you will run the test from")
            doc = {"enabled": True, "account_id": acc["id"], "account_email": acc["email"], "enabled_at": now_iso(), "enabled_by": user["id"],
                   "enabled_by_email": user.get("email"), "alerted": False}
        else:
            doc = {"enabled": False, "disabled_at": now_iso(), "disabled_by": user["id"]}
        await db.settings.update_one({"id": "payment_test"}, {"$set": doc}, upsert=True)
        await db.admin_audit_log.insert_one({"id": uid(), "action": "payment_test_toggle", "by": user["id"], "by_email": user.get("email"), **{k: v for k, v in doc.items() if k != "enabled_by"}, "at": now_iso()})
        return await admin_mode(user)

    async def test_watch():
        t = await test_cfg()
        if t.get("enabled") and not t.get("alerted") and datetime.fromisoformat(t["enabled_at"]) < datetime.now(timezone.utc) - timedelta(hours=24):
            await db.settings.update_one({"id": "payment_test"}, {"$set": {"alerted": True}})
            await notify(t["enabled_by"], "admin_payment_test_on", {"since": t["enabled_at"][:16].replace("T", " ")})

    @r.post("/payments/checkout")
    async def checkout(data: CheckoutIn, user: Dict = Depends(require_role("artist"))):
        ensure_account_ready(user, "buy credits")
        if not mode():
            await alert_missing("checkout")
            raise HTTPException(503, UNAVAILABLE)
        if not data.accept_terms:
            raise HTTPException(400, "Please agree to the Terms and the refund policy")
        if not data.address_id:
            raise HTTPException(400, "Add your billing details first")
        is_test = False
        if data.test:
            t = await test_cfg()
            if not (t.get("enabled") and t.get("account_id") == user["id"]):
                raise HTTPException(403, "Not available")
            is_test = True
        from legal_routes import record_acceptance
        bq = await billing.quote(user, data.package_id, data.address_id, data.amount_inr, allow_test=is_test)
        await record_acceptance(db, uid, now_iso, user["id"], ["terms"], "checkout")
        pkg, q = bq["purchase"], bq["quote"]
        paise = int(round(q["total"] * 100))
        tid = uid()
        try:
            order = await _rz(_client().order.create, {"amount": paise, "currency": "INR", "receipt": tid[:40], "notes": {"user_id": user["id"], "txn_id": tid}})
        except Exception as e:
            log.exception("Razorpay order failed")
            if "auth" in str(e).lower():
                await alert_missing("order create: authentication failed")
            raise HTTPException(503, UNAVAILABLE)
        addr = bq["address"]
        await db.payment_transactions.insert_one({
            "id": tid, "gateway": "razorpay", "gateway_mode": mode(), "session_id": order["id"], "order_id": order["id"], "user_id": user["id"],
            "package_id": pkg["id"], "purchase": pkg, "amount_inr": q["total"], "amount_paise": paise, "currency": "INR", "test_purchase": is_test,
            "billing": {k: v for k, v in addr.items() if k not in ("saved", "updated_at", "created_at")}, "quote": q,
            "status": "initiated", "payment_status": "pending", "credits_granted": False, "created_at": now_iso(), "updated_at": now_iso(),
        })
        return {"order_id": order["id"], "key_id": _keys()[0], "amount": paise, "currency": "INR", "name": "Cross Media Networks",
                "description": pkg["name"], "prefill": {"name": addr.get("billing_name") or user.get("name"), "email": user.get("email"), "contact": user.get("phone") or ""}}

    async def finalize(order_id: str, payment_id: Optional[str] = None) -> Dict:
        txn = await db.payment_transactions.find_one({"order_id": order_id}, {"_id": 0})
        if not txn:
            return {"found": False}
        if txn.get("credits_granted"):
            return {"found": True, "payment_status": "paid"}
        c = _client()
        pays = [await _rz(c.payment.fetch, payment_id)] if payment_id else (await _rz(c.order.payments, order_id)).get("items", [])
        p = next((x for x in pays if x.get("status") == "captured" and x.get("order_id") == order_id), None)
        if not p:
            failed = next((x for x in pays if x.get("status") == "failed"), None)
            if failed:
                await db.payment_transactions.update_one({"order_id": order_id, "credits_granted": False}, {"$set": {
                    "status": "failed", "payment_status": "failed", "failure": failed.get("error_description"), "updated_at": now_iso()}})
                return {"found": True, "payment_status": "failed", "message": failed.get("error_description")}
            return {"found": True, "payment_status": txn.get("payment_status")}
        if p.get("amount") != txn["amount_paise"] or p.get("currency") != "INR":
            await db.payment_transactions.update_one({"order_id": order_id}, {"$set": {"status": "amount_mismatch", "gateway_payment": p, "updated_at": now_iso()}})
            await notify("admins", "admin_payment_mismatch", {"order": order_id})
            return {"found": True, "payment_status": "review"}
        basis = {"payment_id": p["id"], "method": p.get("method"), "card_international": bool(p.get("international")),
                 "card_last4": (p.get("card") or {}).get("last4"), "vpa": p.get("vpa"), "gateway_fee_inr": (p.get("fee") or 0) / 100,
                 "gateway_fee_tax_inr": (p.get("tax") or 0) / 100, "artist_country": txn["billing"].get("country"),
                 "gst_treatment": {k: txn["quote"].get(k) for k in ("treatment", "rate", "gst_setting")}, "paid_at": now_iso()}
        res = await db.payment_transactions.update_one({"order_id": order_id, "credits_granted": False}, {"$set": {
            "payment_status": "paid", "status": "completed", "credits_granted": True, "tax_basis": basis, **basis, "updated_at": now_iso()}})
        if res.modified_count != 1:
            return {"found": True, "payment_status": "paid"}
        txn = {**txn, **basis}
        pkg = txn["purchase"]
        await grant_purchase(txn["user_id"], pkg, order_id)
        if txn.get("test_purchase"):
            await db.admin_audit_log.insert_one({"id": uid(), "action": "payment_test_purchase", "by": txn["user_id"], "amount_inr": txn["amount_inr"],
                                                 "gateway_ref": p["id"], "order_id": order_id, "at": now_iso()})
        else:
            try:
                await referrals.on_purchase(txn["user_id"], order_id)
            except Exception:
                log.exception("referral purchase hook failed")
        await notify(txn["user_id"], "payment_successful", {"credits": pkg["credits"]})
        try:
            inv = await billing.issue_invoice(txn, pkg)
            artist = await db.users.find_one({"id": txn["user_id"]}, {"_id": 0})
            if inv and inv.get("number") and artist and artist.get("email"):
                await db.invoices.update_one({"id": inv["id"]}, {"$set": {"payment_ref": p["id"]}})
                inv["payment_ref"] = p["id"]
                await notify(artist, "invoice_issued", {"invoice_number": inv["number"], "total": f"{inv['total']:,.2f}", "package": pkg["name"],
                                                        "_attachment": (build_tax_pdf(inv), inv["number"].replace("/", "-") + ".pdf"), "_skip": ["in_app"]})
        except Exception:
            log.exception("invoice after payment failed")
        return {"found": True, "payment_status": "paid", "granted": True}

    @r.post("/payments/verify")
    async def verify(data: VerifyIn, user: Dict = Depends(require_role("artist"))):
        if not mode():
            raise HTTPException(503, UNAVAILABLE)
        if not (data.order_id and data.payment_id and data.signature):
            raise HTTPException(400, "Payment details are missing")
        expect = hmac.new(_keys()[1].encode(), f"{data.order_id}|{data.payment_id}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expect, data.signature):
            raise HTTPException(400, "Payment could not be verified")
        txn = await db.payment_transactions.find_one({"order_id": data.order_id, "user_id": user["id"]}, {"_id": 1})
        if not txn:
            raise HTTPException(404, "Transaction not found")
        return await finalize(data.order_id, data.payment_id)

    @r.post("/payments/failed")
    async def failed(data: Dict, user: Dict = Depends(require_role("artist"))):
        oid = str(data.get("order_id") or "")
        await db.payment_transactions.update_one({"order_id": oid, "user_id": user["id"], "credits_granted": False}, {"$set": {
            "status": "failed", "payment_status": "failed", "failure": str(data.get("reason") or "")[:300], "updated_at": now_iso()}})
        return {"ok": True}

    @r.get("/payments/status/{order_id}")
    async def status(order_id: str, user: Dict = Depends(require_role("artist"))):
        txn = await db.payment_transactions.find_one({"order_id": order_id, "user_id": user["id"]}, {"_id": 0})
        if not txn:
            raise HTTPException(404, "Transaction not found")
        if not txn.get("credits_granted") and mode():
            try:
                await finalize(order_id)
            except Exception:
                log.exception("status finalize failed")
            txn = await db.payment_transactions.find_one({"order_id": order_id}, {"_id": 0})
        return {"session_id": order_id, "status": txn.get("status"), "payment_status": txn.get("payment_status"), "message": txn.get("failure")}

    @r.post("/webhook/razorpay")
    async def webhook(request: Request):
        secret = os.environ.get("RAZORPAY_WEBHOOK_SECRET") or ""
        body = await request.body()
        if not mode():
            await alert_missing("webhook")
            raise HTTPException(503, UNAVAILABLE)
        if not secret:
            log.warning("Razorpay webhook called but RAZORPAY_WEBHOOK_SECRET is not set")
            raise HTTPException(503, "Webhook not configured")
        sig = request.headers.get("X-Razorpay-Signature", "")
        if not hmac.compare_digest(hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), sig):
            raise HTTPException(400, "Invalid signature")
        import json
        ev = json.loads(body)
        pay = ((ev.get("payload") or {}).get("payment") or {}).get("entity") or {}
        if ev.get("event") in ("payment.captured", "order.paid", "payment.failed") and pay.get("order_id"):
            await db.payment_webhooks.insert_one({"id": uid(), "event": ev["event"], "order_id": pay["order_id"], "payment_id": pay.get("id"), "at": now_iso()})
            await finalize(pay["order_id"], pay.get("id"))
        return {"ok": True}

    async def refund_calc(data: RefundIn) -> Dict:
        inv = await db.invoices.find_one({"id": data.invoice_id}, {"_id": 0})
        if not inv or not inv.get("number"):
            raise HTTPException(404, "Invoice not found")
        txn = await db.payment_transactions.find_one({"session_id": inv["session_id"]}, {"_id": 0})
        if not txn or txn.get("gateway") != "razorpay" or not txn.get("payment_id"):
            raise HTTPException(400, "This invoice was not paid through the gateway. Refund it outside the platform and ask the Owner to record the credit note.")
        left_total = round(inv["total"] - inv.get("credited_total", 0), 2)
        amt = round(float(data.amount), 2)
        if amt <= 0 or amt > left_total:
            raise HTTPException(400, f"Amount must be between ₹0.01 and ₹{left_total:,.2f}")
        paid_at = datetime.fromisoformat(txn.get("paid_at") or txn["created_at"])
        if paid_at < datetime.now(timezone.utc) - timedelta(days=REFUND_WINDOW_DAYS):
            raise HTTPException(400, f"This payment is older than {REFUND_WINDOW_DAYS} days, past the gateway refund window. It has to be paid out another way by the Owner.")
        bought = txn["purchase"]["credits"]
        already = txn.get("credits_refunded", 0)
        credits = min(bought - already, int(round(bought * amt / inv["total"]))) if amt < left_total else bought - already
        w = await db.artist_wallets.find_one({"user_id": inv["user_id"]}, {"_id": 0, "purchased_credits": 1, "bonus_credits": 1}) or {}
        unspent = int(w.get("purchased_credits", 0))
        artist = await db.users.find_one({"id": inv["user_id"]}, {"_id": 0, "name": 1, "email": 1})
        rate = inv.get("rate") or 0
        taxable = round(inv["taxable"] - inv.get("credited_taxable", 0), 2) if amt == left_total else round(amt / (1 + rate / 100), 2)
        return {"inv": inv, "txn": txn, "amount": amt, "taxable": taxable, "credits": credits, "unspent": unspent, "bought": bought,
                "spent": max(0, bought - unspent), "over_unspent": credits > unspent, "artist": artist,
                "method": txn.get("method"), "card_last4": txn.get("card_last4"), "vpa": txn.get("vpa"), "left_total": left_total}

    def _view(c: Dict) -> Dict:
        return {k: c[k] for k in ("amount", "credits", "unspent", "bought", "spent", "over_unspent", "method", "card_last4", "vpa", "left_total")} | {
            "artist_name": (c["artist"] or {}).get("name"), "invoice_number": c["inv"]["number"], "payment_id": c["txn"]["payment_id"],
            "refundable_credits": min(c["credits"], c["unspent"])}

    @r.post("/admin/finance/refunds/preview")
    async def refund_preview(data: RefundIn, user: Dict = Depends(finance)):
        return _view(await refund_calc(data))

    @r.post("/admin/finance/refunds")
    async def refund(data: RefundIn, user: Dict = Depends(finance)):
        if not mode():
            raise HTTPException(503, UNAVAILABLE)
        if not data.reason.strip():
            raise HTTPException(400, "A reason is required")
        c = await refund_calc(data)
        if c["over_unspent"]:
            if (user.get("admin_role") or "owner") != "owner":
                raise HTTPException(403, f"Only {c['unspent']} of these credits are unspent. Refunding more needs Owner approval with a written reason.")
            if not data.owner_override or len(data.reason.strip()) < 10:
                raise HTTPException(400, "Confirm the override and write the reason (at least 10 characters).")
        lock = await db.payment_transactions.update_one({"session_id": c["inv"]["session_id"], "refund_lock": {"$ne": True}}, {"$set": {"refund_lock": True}})
        if not lock.modified_count:
            raise HTTPException(409, "Another refund on this payment is in progress")
        try:
            try:
                rf = await _rz(_client().payment.refund, c["txn"]["payment_id"], {"amount": int(round(c["amount"] * 100)), "notes": {"invoice": c["inv"]["number"]}})
            except Exception as e:
                log.exception("gateway refund failed")
                raise HTTPException(502, f"The gateway refused the refund: {e}. Nothing was changed. You can retry.")
            remove = min(c["credits"], c["unspent"])
            await db.artist_wallets.update_one({"user_id": c["inv"]["user_id"]}, {"$inc": {"purchased_credits": -remove}})
            await db.credit_transactions.insert_one({"id": uid(), "user_id": c["inv"]["user_id"], "type": "refund", "purchased_credits_added": -remove,
                                                     "bonus_credits_added": 0, "amount_inr": -c["amount"], "invoice_id": c["inv"]["id"], "gateway_refund_id": rf.get("id"),
                                                     "status": "refunded", "created_at": now_iso()})
            await db.payment_transactions.update_one({"session_id": c["inv"]["session_id"]}, {"$inc": {"credits_refunded": c["credits"], "refunded_inr": c["amount"]},
                                                                                              "$push": {"refunds": {"id": rf.get("id"), "amount_inr": c["amount"], "credits": c["credits"], "removed": remove, "by": user["id"], "at": now_iso()}}})
            cn = None
            try:
                cn = await billing_router.issue_cn(billing_router.CreditNoteIn(invoice_id=c["inv"]["id"], amount=c["taxable"], reason=data.reason), user,
                                                   {"gateway_refund_id": rf.get("id"), "credits_removed": remove, "owner_override": bool(c["over_unspent"])})
            except Exception:
                log.exception("credit note after gateway refund failed")
                await db.payment_transactions.update_one({"session_id": c["inv"]["session_id"]}, {"$push": {"refund_reconcile": {"refund_id": rf.get("id"), "amount_inr": c["amount"], "at": now_iso()}}})
                await notify("admins", "admin_payment_mismatch", {"order": f"{c['txn']['order_id']} (refund {rf.get('id')} went through but the credit note failed — issue it manually)"})
                cn = {"number": None}
            await db.admin_audit_log.insert_one({"id": uid(), "action": "gateway_refund", "by": user["id"], "by_email": user.get("email"), "invoice": c["inv"]["number"],
                                                 "amount_inr": c["amount"], "credits_removed": remove, "gateway_refund_id": rf.get("id"), "credit_note": cn["number"],
                                                 "owner_override": bool(c["over_unspent"]), "reason": data.reason.strip()[:300], "test_purchase": bool(c["txn"].get("test_purchase")), "at": now_iso()})
            return {"credit_note": cn["number"], "gateway_refund_id": rf.get("id"), "credits_removed": remove}
        finally:
            await db.payment_transactions.update_one({"session_id": c["inv"]["session_id"]}, {"$set": {"refund_lock": False}})

    r.test_watch = test_watch
    return r
