import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import api from "@/lib/api";
import { CheckoutPanel } from "@/components/billing/CheckoutPanel";
import { PlansGrid } from "@/components/credits/PlansGrid";
import { CreditsTerm } from "@/components/legal/Consents";

function TestPurchase({ onChoose }) {
  const [amt, setAmt] = useState("10");
  const n = Math.round(Number(amt) * 100) / 100;
  return (
    <div className="mb-6 rounded-2xl border-2 border-dashed border-rose-300 bg-rose-50 p-4 text-sm text-rose-900" data-testid="test-purchase-option">
      <b>Owner test purchase</b> — any amount from ₹1. Only this account can see it.
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span>₹</span><input type="number" min="1" step="1" value={amt} onChange={e => setAmt(e.target.value)} className="input-field w-32" data-testid="test-purchase-amount" />
        <button type="button" disabled={!(n >= 1)} onClick={() => onChoose({ id: "custom", amount_inr: n, price_inr: n, name: `₹${n} test purchase`, test: true })}
          className="btn-primary text-xs disabled:opacity-40" data-testid="test-purchase-btn">Use this amount</button>
      </div>
    </div>
  );
}

export const HANDOFF_KEY = "cm_calc_handoff";

export default function BuyCredits({ embedded = false }) {
  const [chosen, setChosen] = useState(null);
  const [avail, setAvail] = useState(null);
  useEffect(() => { api.get("/payments/availability").then(r => setAvail(r.data)).catch(() => setAvail({ enabled: false, message: "Payments are temporarily unavailable, please try again shortly" })); }, []);
  const [params] = useSearchParams();
  const budget = Math.round(Number(params.get("budget"))) || null;
  useEffect(() => {
    // Save the calculator plan that brought the artist here (once), so the team knows what they planned.
    const raw = localStorage.getItem(HANDOFF_KEY);
    if (!budget || !raw) return;
    localStorage.removeItem(HANDOFF_KEY);
    try { api.post("/artist/calc/handoff", { ...JSON.parse(raw), budget }).catch(() => {}); } catch { /* ignore bad data */ }
  }, [budget]);
  return (
    <div className={embedded ? "" : "p-8"} data-testid="buy-credits-panel">
      {!embedded && <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">Buy Credits</h1>}
      <div className="mb-6 space-y-1">
        <CreditsTerm testid="buy-credits-term" />
      </div>
      {avail && !avail.enabled && <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm font-semibold text-amber-900" data-testid="payments-unavailable">{avail.message}</div>}
      {avail?.test_option && <TestPurchase onChoose={setChosen} />}
      <PlansGrid onChoose={(p) => (avail?.enabled ? setChosen(p) : toast.error(avail?.message || "Payments are temporarily unavailable, please try again shortly"))} chosenId={chosen?.test ? null : chosen?.id} budget={budget} />
      {chosen && avail?.enabled && <CheckoutPanel key={`${chosen.id}-${chosen.price_inr}`} pkg={chosen} onClose={() => setChosen(null)} />}
    </div>
  );
}
