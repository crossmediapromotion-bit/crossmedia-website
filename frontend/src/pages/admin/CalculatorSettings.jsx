import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Save } from "lucide-react";
import api, { formatErr } from "@/lib/api";

const Num = ({ label, value, onChange, testid, step = "1" }) => (
  <label className="text-xs text-slate-600"><span className="block font-bold mb-1">{label}</span>
    <input type="number" step={step} className="input-field !w-32" value={value ?? ""} onChange={e => onChange(e.target.value === "" ? null : Number(e.target.value))} data-testid={testid} /></label>
);

function Card({ title, hint, children }) {
  return <div className="card p-5"><div className="font-heading font-bold text-slate-900">{title}</div>{hint && <p className="text-xs text-slate-500 mb-3">{hint}</p>}<div className="flex flex-wrap gap-4">{children}</div></div>;
}

export default function AdminCalculatorSettings() {
  const [c, setC] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/admin/calc/config").then(r => setC(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail))); }, []);
  if (!c) return <div className="p-8 text-slate-400">Loading…</div>;
  const up = (k, v) => setC(x => ({ ...x, [k]: v }));
  const save = async () => {
    setBusy(true);
    try { setC((await api.put("/admin/calc/config", c)).data); toast.success("Calculator updated"); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="p-6 md:p-8 max-w-5xl space-y-5" data-testid="admin-calc-settings">
      <div className="flex items-center justify-between"><h1 className="text-3xl font-heading font-extrabold text-slate-900">Calculator settings</h1>
        <button onClick={save} disabled={busy} className="btn-primary" data-testid="calc-settings-save"><Save className="w-4 h-4" />{busy ? "Saving…" : "Save"}</button></div>
      <Card title="Split — no add-ons" hint="Must add up to 100%.">
        <Num label="Instagram %" value={c.split_default.instagram} onChange={v => up("split_default", { ...c.split_default, instagram: v })} testid="cs-def-ig" />
        <Num label="YouTube %" value={c.split_default.youtube} onChange={v => up("split_default", { ...c.split_default, youtube: v })} testid="cs-def-yt" />
      </Card>
      <Card title="Split — with add-ons" hint="The add-on pool is shared equally between the add-ons selected.">
        {[["instagram", "Instagram %"], ["youtube", "YouTube %"], ["addons", "Add-ons %"]].map(([k, l]) => <Num key={k} label={l} value={c.split_addons[k]} onChange={v => up("split_addons", { ...c.split_addons, [k]: v })} testid={`cs-add-${k}`} />)}
      </Card>
      <Card title="Budget range" hint="The slider and the amount box accept anything between the minimum and the maximum.">
        <Num label="Minimum ₹" value={c.min_budget} onChange={v => up("min_budget", v)} testid="cs-min-budget" />
        <Num label="Maximum ₹" value={c.max_budget} onChange={v => up("max_budget", v)} testid="cs-max-budget" />
        <Num label="Show Talk to Us above ₹" value={c.talk_from} onChange={v => up("talk_from", v)} testid="cs-talk-from" />
        <label className="text-xs text-slate-600 w-full"><span className="block font-bold mb-1">Talk to Us line</span>
          <input className="input-field" value={c.talk_line || ""} onChange={e => up("talk_line", e.target.value)} data-testid="cs-talk-line" /></label>
      </Card>
      <Card title="Slider steps" hint="From ₹ – To ₹ – Step ₹ for each band.">
        {c.budget_steps.map((s, i) => (
          <div key={i} className="flex gap-2 items-end">
            {[["From ₹", 0], ["To ₹", 1], ["Step ₹", 2]].map(([l, j]) => <Num key={j} label={l} value={s[j]} onChange={v => up("budget_steps", c.budget_steps.map((r, k) => k === i ? r.map((x, m) => m === j ? v : x) : r))} testid={`cs-step-${i}-${j}`} />)}
          </div>
        ))}
      </Card>
      <Card title="Quick buttons (₹)">
        {c.quick_amounts.map((q, i) => <Num key={i} label={`Button ${i + 1}`} value={q} onChange={v => up("quick_amounts", c.quick_amounts.map((x, k) => k === i ? v : x))} testid={`cs-quick-${i}`} />)}
      </Card>
      <Card title="Estimated reach points" hint="Total reach in millions (Instagram + YouTube). Values between points are interpolated linearly. Above ₹2,00,000 the curve flattens on purpose: unique reach overlaps as more creators post.">
        {c.reach_anchors.map((a, i) => (
          <div key={i} className="flex gap-2 items-end">
            {[["Budget ₹", 0], ["Low (M)", 1], ["High (M)", 2]].map(([l, j]) => <Num key={j} label={l} step="0.1" value={a[j]} onChange={v => up("reach_anchors", c.reach_anchors.map((r, k) => k === i ? r.map((x, m) => m === j ? v : x) : r))} testid={`cs-reach-${i}-${j}`} />)}
            <button type="button" onClick={() => up("reach_anchors", c.reach_anchors.filter((_, k) => k !== i))} className="text-xs text-slate-400 hover:text-red-600 pb-3" data-testid={`cs-reach-remove-${i}`}>Remove</button>
          </div>
        ))}
        <button type="button" onClick={() => up("reach_anchors", [...c.reach_anchors, [null, null, null]])} className="btn-outline text-xs self-end" data-testid="cs-reach-add">Add point</button>
      </Card>
      <Card title="Add-on minimums" hint="If the add-on pool can't cover these, the calculator tells the artist to raise the budget or remove one.">
        {c.addons.map((a, i) => <Num key={a.key} label={`${a.selected_label} (₹)`} value={a.min_inr} onChange={v => up("addons", c.addons.map((x, k) => k === i ? { ...x, min_inr: v } : x))} testid={`cs-min-${a.key}`} />)}
      </Card>
      <Card title="Reel and view estimates" hint="Leave the reel price empty to use the median rate of published creators with a confirmed rate (shown to artists in their price). Leave cost-per-view empty to hide the YouTube view estimate.">
        <Num label="Price per creator reel (₹, optional)" value={c.reel_price_override_inr} onChange={v => up("reel_price_override_inr", v)} testid="cs-reel-price" />
        <Num label="YouTube cost per view (₹)" step="0.01" value={c.youtube_cpv_inr} onChange={v => up("youtube_cpv_inr", v)} testid="cs-cpv" />
      </Card>
      <Card title="Campaign length by release stage (days)">
        {c.stages.map((s, i) => [0, 1].map(j => <Num key={`${s.key}${j}`} label={`${s.label} ${j ? "max" : "min"}`} value={s.days[j]} onChange={v => up("stages", c.stages.map((x, k) => k === i ? { ...x, days: x.days.map((d, m) => m === j ? v : d) } : x))} testid={`cs-days-${s.key}-${j}`} />))}
      </Card>
      <Card title="Goal → suggested add-on" hint="Picking a goal pre-ticks these add-ons; the artist can untick them.">
        {Object.entries(c.goals).map(([g, keys]) => (
          <label key={g} className="text-xs text-slate-600"><span className="block font-bold mb-1">{g}</span>
            <select className="input-field !w-48" value={keys[0] || ""} onChange={e => up("goals", { ...c.goals, [g]: e.target.value ? [e.target.value] : [] })} data-testid={`cs-goal-${g}`}>
              <option value="">None</option>{c.addons.map(a => <option key={a.key} value={a.key}>{a.selected_label}</option>)}</select></label>
        ))}
      </Card>
    </div>
  );
}
