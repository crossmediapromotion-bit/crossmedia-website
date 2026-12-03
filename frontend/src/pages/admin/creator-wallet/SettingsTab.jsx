import { useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const CURS = ["USD", "GBP", "AED", "CAD", "AUD", "NZD"];
const Num = ({ label, value, onChange, testid, step = "1" }) => (
  <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">{label}</div><input type="number" step={step} min="0" className="input-field" value={value} onChange={e => onChange(e.target.value)} data-testid={testid} /></label>
);

export function SettingsTab({ initial, onSaved }) {
  const [s, setS] = useState(initial);
  const save = async () => {
    const body = { enabled: s.enabled, auto_credit_earnings: s.auto_credit_earnings, welcome_inr: +s.welcome_inr, threshold_inr: +s.threshold_inr, max_bonus_inr: +s.max_bonus_inr, min_withdraw_inr: +s.min_withdraw_inr,
      rules: Object.fromEntries(Object.entries(s.rules).map(([k, v]) => [k, +v])), rates: Object.fromEntries(Object.entries(s.rates).map(([k, v]) => [k, +v])) };
    try { const { data } = await api.put("/admin/creator-bonus/settings", body); setS(data); toast.success("Settings saved"); onSaved(data); } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); }
  };
  return (
    <div className="space-y-4" data-testid="bonus-settings-tab">
      <div className="card p-5 space-y-4">
        <h2 className="font-heading font-bold text-slate-900">Programme</h2>
        <div className="flex flex-wrap gap-6 text-sm font-semibold">
          <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={s.enabled} onChange={e => setS({ ...s, enabled: e.target.checked })} data-testid="bonus-setting-enabled" />Creator bonus programme on</label>
          <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={s.auto_credit_earnings} onChange={e => setS({ ...s, auto_credit_earnings: e.target.checked })} data-testid="bonus-setting-auto" />Auto-credit earnings when a deliverable is approved</label>
        </div>
        <div className="grid sm:grid-cols-3 gap-3">
          <Num label="Creator welcome bonus (₹)" value={s.welcome_inr} onChange={v => setS({ ...s, welcome_inr: v })} testid="bonus-setting-welcome" />
          <Num label="Maximum bonus earnable per creator (₹)" value={s.max_bonus_inr} onChange={v => setS({ ...s, max_bonus_inr: v })} testid="bonus-setting-max" />
          <Num label="Bonus withdrawal threshold (₹)" value={s.threshold_inr} onChange={v => setS({ ...s, threshold_inr: v })} testid="bonus-setting-threshold" />
          <Num label="Minimum earnings withdrawal (₹)" value={s.min_withdraw_inr} onChange={v => setS({ ...s, min_withdraw_inr: v })} testid="bonus-setting-min" />
        </div>
      </div>
      <div className="card p-5 space-y-3">
        <h2 className="font-heading font-bold text-slate-900">Bonus rules (₹ per reel unless stated)</h2>
        <div className="grid sm:grid-cols-2 gap-3">{s.rule_list.map(r => (
          <Num key={r.key} label={`${r.amount_inr < 0 ? "Deduct" : "Award"} — ${r.label}${r.auto_capable ? " (can be automated later)" : ""}`} value={s.rules[r.key]} onChange={v => setS({ ...s, rules: { ...s.rules, [r.key]: v } })} testid={`bonus-rule-${r.key}`} />
        ))}</div>
      </div>
      <div className="card p-5 space-y-3">
        <h2 className="font-heading font-bold text-slate-900">Currency rates (fixed — not live)</h2>
        <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2" data-testid="rates-review-note">Review these rates regularly. Changing a rate only affects future awards — amounts already credited keep the rate they were awarded at.{s.rates_updated_at ? ` Last changed ${new Date(s.rates_updated_at).toLocaleDateString()}.` : ""}</p>
        <div className="grid sm:grid-cols-3 gap-3">{CURS.map(c => (
          <Num key={c} step="0.0001" label={`1 INR = ? ${c}`} value={s.rates[c]} onChange={v => setS({ ...s, rates: { ...s.rates, [c]: v } })} testid={`bonus-rate-${c}`} />
        ))}</div>
      </div>
      <button type="button" onClick={save} className="btn-primary" data-testid="bonus-settings-save">Save settings</button>
    </div>
  );
}
