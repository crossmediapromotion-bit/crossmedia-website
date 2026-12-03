import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { money } from "@/lib/download";
import { TermsConsent, CreditsTerm } from "@/components/legal/Consents";
import { AddressSummary, BillingForm } from "./BillingForm";
import { revealSection } from "@/lib/scroll";

const loadRazorpay = () => new Promise((ok, fail) => {
  if (window.Razorpay) return ok();
  const s = document.createElement("script");
  s.src = "https://checkout.razorpay.com/v1/checkout.js";
  s.onload = ok; s.onerror = () => fail(new Error("Could not load the payment window"));
  document.body.appendChild(s);
});

function Breakdown({ q }) {
  if (q.treatment === "export_pending") {
    return <div className="text-sm text-slate-600" data-testid="checkout-export-note">Total {money(q.total)}. Our team will send your invoice by hand, because tax rules for buyers outside India are being confirmed.</div>;
  }
  return (
    <div className="text-sm space-y-1" data-testid="checkout-breakdown">
      <div className="flex justify-between font-bold text-slate-900"><span>Total to pay</span><span className="font-mono" data-testid="checkout-total">{money(q.total)}</span></div>
    </div>
  );
}

export function CheckoutPanel({ pkg, onClose }) {
  const [addrs, setAddrs] = useState(null);
  const [sel, setSel] = useState("");
  const [editing, setEditing] = useState(null);
  const [q, setQ] = useState(null);
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [quoteErr, setQuoteErr] = useState("");
  const panelRef = useRef(null);
  const loaded = addrs !== null;
  useEffect(() => { if (loaded) { requestAnimationFrame(() => revealSection(panelRef.current)); } }, [loaded]);

  const load = (pick) => api.get("/billing/addresses").then(r => { setAddrs(r.data); setSel(pick || r.data[0]?.id || ""); });
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!sel) { setQ(null); return; }
    setQuoteErr("");
    api.post("/billing/quote", { package_id: pkg.id, amount_inr: pkg.amount_inr, address_id: sel, test: !!pkg.test }).then(r => setQ(r.data.quote)).catch(e => setQuoteErr(formatErr(e.response?.data?.detail)));
  }, [sel, pkg.id]);

  const pay = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/payments/checkout", { package_id: pkg.id, amount_inr: pkg.amount_inr, accept_terms: true, address_id: sel, test: !!pkg.test });
      await loadRazorpay();
      const rz = new window.Razorpay({
        key: data.key_id, order_id: data.order_id, amount: data.amount, currency: data.currency, name: data.name, description: data.description, prefill: data.prefill,
        handler: async (res) => {
          try { await api.post("/payments/verify", { order_id: res.razorpay_order_id, payment_id: res.razorpay_payment_id, signature: res.razorpay_signature }); } catch { /* the status page and webhook still confirm it */ }
          window.location.href = `/payment/success?session_id=${data.order_id}`;
        },
        modal: { ondismiss: () => { setBusy(false); toast("Payment cancelled. No money was taken."); } },
      });
      rz.on("payment.failed", (r) => {
        api.post("/payments/failed", { order_id: data.order_id, reason: r.error?.description }).catch(() => {});
        toast.error(`Your payment did not go through${r.error?.description ? `: ${r.error.description}` : ""}. No credits were added. You can try again.`);
        setBusy(false);
      });
      rz.open();
    } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not start checkout"); setBusy(false); }
  };

  if (!addrs) return null;
  const current = addrs.find(a => a.id === sel);
  const showForm = editing !== null || addrs.length === 0;
  const summary = pkg.credits ? `₹${Number(pkg.price_inr ?? pkg.amount_inr).toLocaleString("en-IN")} · ${Number(pkg.credits).toLocaleString("en-IN")} credits` : pkg.name;
  return (
    <div ref={panelRef} className="card p-6 mt-6 space-y-4 scroll-mt-6" data-testid="checkout-panel">
      <div className="flex justify-between items-center gap-3"><div><div className="text-xs font-bold uppercase tracking-widest text-[#E0245E]">You are paying for</div><h2 className="font-heading font-extrabold text-xl text-slate-900" data-testid="checkout-selection">{summary}</h2></div><button onClick={onClose} className="text-sm text-slate-500" data-testid="checkout-close">Change pack</button></div>
      {showForm ? (
        <BillingForm initial={editing || undefined} onCancel={addrs.length ? () => setEditing(null) : undefined} onSaved={(a) => { setEditing(null); if (a.saved) load(a.id); else { setAddrs([...addrs, a]); setSel(a.id); } }} />
      ) : (
        <div className="space-y-2">
          {addrs.length > 1 && <select className="input-field" value={sel} onChange={e => setSel(e.target.value)} data-testid="checkout-address-select">{addrs.map(a => <option key={a.id} value={a.id}>{a.billing_name} — {a.city}</option>)}</select>}
          {current && <div className="flex justify-between gap-3 items-start"><AddressSummary a={current} /><button onClick={() => setEditing(current)} className="text-sm text-pink-600 underline" data-testid="checkout-address-edit">Edit</button></div>}
          <button onClick={() => setEditing({})} className="text-xs text-slate-500 underline" data-testid="checkout-address-new">Use a different billing address</button>
        </div>
      )}
      {q && !showForm && <Breakdown q={q} />}
      {quoteErr && <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm font-semibold text-amber-900" data-testid="checkout-quote-error">{quoteErr}</div>}
      {q && !showForm && <CreditsTerm testid="checkout-credits-term" />}
      {q && !showForm && <TermsConsent checked={agree} onChange={setAgree} />}
      {q && !showForm && <button onClick={pay} disabled={busy || !agree} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="checkout-pay">{busy ? "Redirecting…" : `Pay ${money(q.total)}`}</button>}
    </div>
  );
}
