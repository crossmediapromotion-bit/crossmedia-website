import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

const inr = (n) => `₹${Math.round(Number(n)).toLocaleString("en-IN")}`;

function Breakdown({ b }) {
  if (!b) return null;
  const rows = [["Artist pays", b.artist_pays], ["Less GST", b.gst], ["Less gateway fee", b.gateway_fee], ["Less creator payout", b.creator_payout]];
  return (
    <div className="mt-3 text-sm max-w-xs" data-testid="calc-breakdown">
      {rows.map(([l, v]) => <div key={l} className="flex justify-between"><span className="text-slate-500">{l}</span><span className="font-mono">{inr(v)}</span></div>)}
      <div className="flex justify-between border-t border-[#EDEDF0] mt-1 pt-1 font-bold"><span>Net margin</span><span className="font-mono" data-testid="calc-net-margin">{inr(b.net_margin)} ({b.margin_pct}%)</span></div>
    </div>
  );
}

function Calculator() {
  const [cost, setCost] = useState("5000");
  const [cr, setCr] = useState("77");
  const [a, setA] = useState({});
  const [b, setB] = useState({});
  useEffect(() => { const t = setTimeout(() => { if (+cost > 0) api.post("/admin/credit-calc", { inr: +cost }).then(r => setA(r.data)); }, 200); return () => clearTimeout(t); }, [cost]);
  useEffect(() => { const t = setTimeout(() => { if (+cr > 0) api.post("/admin/credit-calc", { credits: +cr }).then(r => setB(r.data)); }, 200); return () => clearTimeout(t); }, [cr]);
  return (
    <div className="grid md:grid-cols-2 gap-4 mt-4">
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4">
        <label className="text-sm block"><span className="text-xs font-bold text-slate-500">Enter a cost in rupees</span>
          <input type="number" className="input-field mt-1" value={cost} onChange={e => setCost(e.target.value)} data-testid="calc-cost-input" /></label>
        <div className="mt-2 text-sm">Credits <b className="font-mono text-lg" data-testid="calc-cost-credits">{a.credits ?? "—"}</b></div>
        <Breakdown b={a.breakdown} />
      </div>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4">
        <label className="text-sm block"><span className="text-xs font-bold text-slate-500">Enter credits</span>
          <input type="number" className="input-field mt-1" value={cr} onChange={e => setCr(e.target.value)} data-testid="calc-credits-input" /></label>
        <div className="mt-2 text-sm">Rupee cost <b className="font-mono text-lg" data-testid="calc-rupee-cost">{b.rupee_cost != null ? inr(b.rupee_cost) : "—"}</b></div>
      </div>
    </div>
  );
}

function RatesEditor({ r, onSaved }) {
  const [f, setF] = useState({ purchase_price_inr: r.purchase_price_inr, creator_value_inr: r.creator_value_inr, gateway_fee_pct: r.gateway_fee_pct, ai_video_credits: r.ai_video_credits });
  const save = async () => {
    if (!window.confirm("Change the credit rates? Future transactions only; past ones keep their recorded rate.")) return;
    try { await api.put("/admin/credit-rates", Object.fromEntries(Object.entries(f).map(([k, v]) => [k, Number(v)]))); toast.success("Rates saved"); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const L = [["purchase_price_inr", "Artists buy at (₹/credit)"], ["creator_value_inr", "Credits convert at (₹/credit)"], ["gateway_fee_pct", "Gateway fee %"], ["ai_video_credits", "AI Music Video (credits)"]];
  return (
    <div className="mt-4 flex flex-wrap items-end gap-3" data-testid="rates-editor">
      {L.map(([k, l]) => <label key={k} className="text-xs font-bold text-slate-500">{l}<input type="number" step="0.01" className="input-field mt-1 w-40" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} data-testid={`rate-${k}`} /></label>)}
      <button type="button" onClick={save} className="btn-primary text-sm" data-testid="rates-save">Save rates</button>
    </div>
  );
}

export function CreditRatesCard() {
  const { user } = useAuth();
  const role = user?.admin_role || "owner";
  const [r, setR] = useState(null);
  const load = () => api.get("/admin/credit-rates").then(x => setR(x.data)).catch(() => setR(false));
  useEffect(() => { if (["owner", "finance"].includes(role)) load(); }, [role]);
  if (!r) return null;
  return (
    <div className="rounded-3xl border border-[#EDEDF0] bg-white p-6 mb-10" data-testid="credit-rates-card">
      <div className="text-xs font-bold uppercase tracking-widest text-slate-500">Current credit rates</div>
      <div className="mt-3 grid sm:grid-cols-2 gap-2 text-lg">
        <div>Artists buy at <b className="font-mono" data-testid="rate-purchase">₹{r.purchase_price_inr.toFixed(2)}</b> per credit</div>
        <div>Credits convert at <b className="font-mono" data-testid="rate-creator">₹{r.creator_value_inr.toFixed(2)}</b> per credit</div>
      </div>
      <p className="text-sm text-slate-500 mt-2">Every credit figure on the site is calculated from these two numbers. Changing them affects future transactions only. Past transactions keep the rate recorded at the time.</p>
      {role === "owner" && <RatesEditor key={r.updated_at || "x"} r={r} onSaved={load} />}
      <Calculator />
      {r.history?.length > 0 && <ul className="mt-4 text-xs text-slate-500 space-y-1" data-testid="rates-history">{r.history.map(h => <li key={h.id}>{new Date(h.at).toLocaleString()} · {h.by_name}: {Object.entries(h.after).map(([k, v]) => `${k} ${h.before[k]} → ${v}`).join(", ")}</li>)}</ul>}
    </div>
  );
}
