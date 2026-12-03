import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { Plus, X } from "lucide-react";
import BuyCredits from "./BuyCredits";
import { InvoiceHistory } from "@/components/billing/InvoiceHistory";

const fmt = (n) => (n || 0).toLocaleString("en-IN");

function AdjustmentRow({ t, credits }) {
  return (
    <tr className="border-b border-slate-50" data-testid={`txn-${t.id}`}>
      <td className="py-3 text-xs text-slate-500 whitespace-nowrap">{new Date(t.created_at).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })}</td>
      <td><span className="text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full bg-amber-100 text-amber-800" data-testid={`txn-type-${t.id}`}>Adjustment</span></td>
      <td data-testid={`txn-details-${t.id}`}>{t.note}</td>
      <td className={`font-mono font-bold ${credits < 0 ? "text-slate-900" : "text-emerald-600"}`}>{credits < 0 ? "" : "+"}{fmt(credits)}</td>
      <td className="font-mono" data-testid={`txn-amount-${t.id}`}>—</td>
      <td data-testid={`txn-status-${t.id}`}>—</td>
    </tr>
  );
}

function TxnRow({ t, camps }) {
  const credits = (t.purchased_credits_added || 0) + (t.bonus_credits_added || 0);
  const spent = credits < 0;
  const refund = !spent && /refund/.test(t.type || "");
  const camp = t.campaign_id ? camps[t.campaign_id] : null;
  if (t.type === "adjustment") return <AdjustmentRow t={t} credits={credits} />;
  return (
    <tr className="border-b border-slate-50" data-testid={`txn-${t.id}`}>
      <td className="py-3 text-xs text-slate-500 whitespace-nowrap">{t.created_at ? new Date(t.created_at).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—"}</td>
      <td><span className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full ${spent ? "bg-slate-100 text-slate-600" : refund ? "bg-sky-100 text-sky-700" : "bg-emerald-100 text-emerald-700"}`}>{spent ? "Spent" : refund ? "Refund" : "Bought"}</span></td>
      <td>
        {t.campaign_id
          ? <Link to={`/artist/campaigns/${t.campaign_id}`} className="text-pink-600 font-semibold hover:underline">Campaign: {camp?.brief?.song_name || t.campaign_id.slice(0, 8)}</Link>
          : (t.package_name || t.reason || t.type?.replace(/_/g, " "))}
      </td>
      <td className={`font-mono font-bold ${spent ? "text-slate-900" : "text-emerald-600"}`}>{spent ? "" : "+"}{fmt(credits)}</td>
      <td className="font-mono">{t.amount_inr ? `₹${fmt(t.amount_inr)}` : "—"}</td>
      <td><span className={`status-badge ${t.status}`}>{t.status}</span></td>
    </tr>
  );
}

export default function Wallet() {
  const [w, setW] = useState({ purchased_credits: 0, bonus_credits: 0, total_credits: 0 });
  const [txns, setTxns] = useState([]);
  const [camps, setCamps] = useState({});
  const [tab, setTab] = useState("transactions");
  const [params, setParams] = useSearchParams();
  const buying = params.get("buy") === "1";

  useEffect(() => {
    api.get("/wallet").then(r => setW(r.data));
    api.get("/wallet/transactions").then(r => setTxns(r.data));
    api.get("/campaigns").then(r => setCamps(Object.fromEntries((r.data || []).map(c => [c.id, c])))).catch(() => {});
  }, []);

  return (
    <div className="p-8">
      <div className="flex items-center justify-between gap-4 flex-wrap mb-6">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Credit Wallet</h1>
        <button onClick={() => setParams(buying ? {} : { buy: "1" })} className={buying ? "btn-outline" : "btn-primary"} data-testid="wallet-buy-toggle">
          {buying ? <><X className="w-4 h-4" /> Close</> : <><Plus className="w-4 h-4" /> Buy Credits</>}
        </button>
      </div>

      <div className="grid md:grid-cols-2 gap-4 mb-8">
        <div className="cm-gradient rounded-2xl p-6 text-white" data-testid="wallet-purchased"><div className="text-xs uppercase tracking-widest text-white/80 mb-2">Credits</div><div className="text-3xl font-mono font-extrabold">{fmt(w.purchased_credits)}</div><div className="text-sm text-white/90 mt-1">usable on everything</div></div>
        <div className="card p-6" data-testid="wallet-referral"><div className="text-xs uppercase tracking-widest text-slate-500 mb-2">Referral credits</div><div className="text-3xl font-mono font-extrabold text-slate-900">{fmt(w.bonus_credits)}</div><div className="text-sm text-slate-600 mt-1" data-testid="wallet-referral-restriction">not valid on {(w.referral_blocked_labels || ["Influencer Marketing", "Pages"]).join(" or ")}</div></div>
      </div>

      {buying && <div className="card p-6 mb-8 border-pink-200"><BuyCredits embedded /></div>}

      <div className="flex gap-2 mb-4">
        <button onClick={() => setTab("transactions")} className={`chip ${tab === "transactions" ? "active" : ""}`} data-testid="wallet-tab-transactions">Transaction history</button>
        <button onClick={() => setTab("invoices")} className={`chip ${tab === "invoices" ? "active" : ""}`} data-testid="wallet-tab-invoices">Invoice history</button>
        <Link to="/artist/billing" className="chip" data-testid="wallet-billing-link">Billing details</Link>
      </div>

      {tab === "transactions" && (
        <div className="card p-6 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Date</th><th>Type</th><th>Details</th><th>Credits</th><th>Amount</th><th>Status</th></tr></thead>
            <tbody>{txns.map(t => <TxnRow key={t.id} t={t} camps={camps} />)}</tbody>
          </table>
          {txns.length === 0 && <div className="text-center py-8 text-slate-400 text-sm">No transactions yet</div>}
        </div>
      )}

      {tab === "invoices" && <InvoiceHistory />}
    </div>
  );
}
