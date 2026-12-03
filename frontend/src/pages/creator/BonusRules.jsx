import { useEffect, useState } from "react";
import api from "@/lib/api";
import { fmtMoney } from "@/lib/money";
import { BonusPanel } from "@/components/creator/BonusPanel";

export default function BonusRules() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/creator/bonus-rules").then(r => setD(r.data)); }, []);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  return (
    <div className="p-6 md:p-8 space-y-6 max-w-3xl" data-testid="bonus-rules-page">
      <div>
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Bonus rules</h1>
        <p className="text-slate-600 mt-1">Do great work and your bonus grows. Every change shows up in your wallet with the reason.</p>
      </div>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 text-sm text-slate-700 space-y-1">
        {d.enabled && <div>Welcome bonus when you join and verify your email: <b data-testid="rules-welcome">{fmtMoney(d.welcome, d.currency)}</b></div>}
        <div>Your bonus can be withdrawn once it reaches <b data-testid="rules-threshold">{fmtMoney(d.threshold, d.currency)}</b>. Earnings can be withdrawn any time from <b>{fmtMoney(d.min_withdraw, d.currency)}</b>.</div>
      </div>
      <BonusPanel />
    </div>
  );
}
