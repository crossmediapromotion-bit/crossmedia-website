import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Mail, Wallet } from "lucide-react";
import PublicHeader from "@/components/layout/PublicHeader";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { rememberNext } from "@/lib/postLogin";

const HANDOFF_KEY = "cm_calc_handoff";

const inr = (n) => `₹${Number(n).toLocaleString("en-IN")}`;

export function budgetStops(cfg) {
  const out = new Set([cfg.min_budget, cfg.max_budget]);
  for (const [a, b, s] of cfg.budget_steps || []) {
    for (let v = a; v <= b + 1e-9; v += s) if (v >= cfg.min_budget && v <= cfg.max_budget) out.add(Math.round(v));
  }
  return [...out].sort((x, y) => x - y);
}

const nearest = (stops, v) => stops.reduce((bi, x, i) => (Math.abs(x - v) < Math.abs(stops[bi] - v) ? i : bi), 0);

function Budget({ cfg, budget, setBudget }) {
  const stops = budgetStops(cfg);
  const [txt, setTxt] = useState(String(budget));
  useEffect(() => { setTxt(String(budget)); }, [budget]);
  const n = Number(txt);
  const bad = txt !== "" && (!Number.isFinite(n) || n < cfg.min_budget || n > cfg.max_budget);
  const typed = (v) => { setTxt(v); const x = Number(v); if (v !== "" && x >= cfg.min_budget && x <= cfg.max_budget) setBudget(Math.round(x)); };
  const blur = () => { const x = Math.round(Math.min(Math.max(Number(txt) || cfg.min_budget, cfg.min_budget), cfg.max_budget)); setBudget(x); setTxt(String(x)); };
  return (
    <div className="card p-6" data-testid="calc-budget">
      <div className="flex items-baseline justify-between"><span className="font-bold text-slate-800">Budget</span>
        <span className="font-heading font-extrabold text-2xl text-slate-900" data-testid="calc-budget-value">{inr(budget)}</span></div>
      <input type="range" min={0} max={stops.length - 1} step={1} value={nearest(stops, budget)} onChange={e => setBudget(stops[+e.target.value])} aria-valuetext={inr(budget)} className="w-full mt-4 accent-pink-600" data-testid="calc-slider" />
      <div className="flex justify-between text-xs text-slate-400 mt-1"><span>{inr(cfg.min_budget)}</span><span>{inr(cfg.max_budget)}</span></div>
      <div className="flex flex-wrap gap-2 mt-3">
        {(cfg.quick_amounts || []).map(c => <button key={c} type="button" onClick={() => setBudget(c)} className={`chip ${budget === c ? "active" : ""}`} data-testid={`calc-chip-${c}`}>{inr(c)}</button>)}
        <input type="number" inputMode="numeric" min={cfg.min_budget} max={cfg.max_budget} className="input-field !w-40" value={txt} onChange={e => typed(e.target.value)} onBlur={blur} data-testid="calc-budget-input" aria-label="Budget amount" />
      </div>
      {bad && <p className="text-xs text-amber-700 mt-2" data-testid="calc-budget-range-hint">Enter an amount from {inr(cfg.min_budget)} to {inr(cfg.max_budget)}.</p>}
    </div>
  );
}

function Options({ cfg, s, set, toggleAddon }) {
  return (
    <div className="card p-6 space-y-4" data-testid="calc-options">
      <div className="grid sm:grid-cols-2 gap-3">
        <label className="text-sm"><span className="block font-bold text-slate-800 mb-1">Goal</span>
          <select className="input-field" value={s.goal} onChange={e => set({ goal: e.target.value, addons: cfg.goals[e.target.value] || [] })} data-testid="calc-goal">{Object.keys(cfg.goals).map(g => <option key={g}>{g}</option>)}</select></label>
        <label className="text-sm"><span className="block font-bold text-slate-800 mb-1">Release stage</span>
          <select className="input-field" value={s.stage} onChange={e => set({ stage: e.target.value })} data-testid="calc-stage">{cfg.stages.map(x => <option key={x.key} value={x.key}>{x.label}</option>)}</select></label>
        <label className="text-sm"><span className="block font-bold text-slate-800 mb-1">Language</span>
          <select className="input-field" value={s.language} onChange={e => set({ language: e.target.value })} data-testid="calc-language">{cfg.languages.map(l => <option key={l}>{l}</option>)}</select></label>
      </div>
      <p className="text-xs text-slate-500">Goal suggests an add-on, release stage sets the campaign length. Language helps us prepare your plan.</p>
      <div>
        <div className="font-bold text-slate-800 text-sm mb-2">Add-ons <span className="font-normal text-slate-500">(optional)</span></div>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {cfg.addons.map(a => (
            <label key={a.key} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.addons.includes(a.key)} onChange={() => toggleAddon(a.key)} data-testid={`calc-addon-${a.key}`} />{s.addons.includes(a.key) ? a.selected_label : a.label}</label>
          ))}
        </div>
      </div>
    </div>
  );
}

function Plan({ plan }) {
  if (plan.talk_to_us) return (
    <div className="card p-6" data-testid="calc-talk-to-us">
      <p className="font-heading font-bold text-lg text-slate-900">For campaigns above this range we build the plan around your release. Talk to us.</p>
      <Link to="/contact" className="btn-primary mt-4 inline-flex" data-testid="calc-contact-btn">Contact Us</Link>
    </div>
  );
  if (plan.below_min) return <div className="card p-6 text-slate-600" data-testid="calc-below-min">The calculator starts at {inr(plan.min_budget)}.</div>;
  const rows = [...plan.lines, ...plan.addon_lines];
  return (
    <div className="card p-6" data-testid="calc-plan">
      <div className="divide-y divide-[#EDEDF0]">
        {rows.map(l => (
          <div key={l.key} className="flex flex-wrap items-center justify-between gap-2 py-3" data-testid={`calc-line-${l.key}`}>
            <div><div className="font-semibold text-slate-900">{l.label}</div>{l.detail && <div className="text-xs text-slate-500" data-testid={`calc-detail-${l.key}`}>{l.detail}</div>}</div>
            <div className="text-right"><div className="font-mono font-bold text-slate-900" data-testid={`calc-amount-${l.key}`}>{inr(l.amount)}</div><div className="text-xs text-slate-400">{l.pct}%</div></div>
          </div>
        ))}
        {plan.addons_warning && <div className="py-3 text-sm text-amber-700" data-testid="calc-addons-warning">{plan.addons_warning}</div>}
      </div>
      <div className="mt-4 rounded-2xl bg-[#FDEBF1] p-4" data-testid="calc-reach">
        <div className="font-heading font-extrabold text-2xl text-slate-900">{plan.reach.low_m}M – {plan.reach.high_m}M <span className="text-sm font-semibold text-slate-600">estimated reach</span></div>
        {plan.days && <div className="text-sm text-slate-600 mt-1" data-testid="calc-days">Campaign length: {plan.days[0]}–{plan.days[1]} days</div>}
        <p className="text-xs text-slate-500 mt-2" data-testid="calc-disclaimer">{plan.disclaimer}</p>
      </div>
      {plan.talk_line && <TalkLine text={plan.talk_line} />}
      <div className="mt-4 text-sm" data-testid="calc-free"><span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Included free</span><div className="text-slate-600 mt-1">{plan.free_included.join(" · ")}</div></div>
    </div>
  );
}

function TalkLine({ text }) {
  const nav = useNavigate();
  const open = () => (window.__cmOpenEnquiry ? window.__cmOpenEnquiry("Large campaign") : nav("/contact?topic=Large%20campaign"));
  return (
    <div className="mt-4 rounded-2xl border border-[#EDEDF0] p-4 flex flex-wrap items-center justify-between gap-3" data-testid="calc-talk-line">
      <p className="text-sm text-slate-700 max-w-sm">{text}</p>
      <button type="button" onClick={open} className="btn-outline" data-testid="calc-talk-btn">Talk to Us</button>
    </div>
  );
}

function BuyThese({ s, budget }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const go = () => {
    localStorage.setItem(HANDOFF_KEY, JSON.stringify({ ...s, budget }));
    const dest = `/artist/wallet?buy=1&budget=${budget}`;
    if (user?.role === "artist") return nav(dest);
    rememberNext(dest);
    nav(`/login?next=${encodeURIComponent(dest)}`);
  };
  return <button type="button" onClick={go} className="btn-primary w-full justify-center mt-4" data-testid="calc-buy-credits-btn"><Wallet className="w-4 h-4" />Buy these credits</button>;
}

function EmailPlan({ s, budget }) {
  const [email, setEmail] = useState("");
  const [hp, setHp] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault(); setBusy(true);
    try { await api.post("/public/calc/email", { ...s, budget, email, website: hp }); toast.success("Plan sent. Check your inbox."); setEmail(""); }
    catch (err) { toast.error(formatErr(err.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <form onSubmit={send} className="flex flex-wrap gap-2 mt-4" data-testid="calc-email-form">
      <input type="text" value={hp} onChange={e => setHp(e.target.value)} className="hidden" tabIndex={-1} autoComplete="off" aria-hidden />
      <input required type="email" placeholder="you@example.com" className="input-field flex-1 min-w-[200px]" value={email} onChange={e => setEmail(e.target.value)} data-testid="calc-email-input" />
      <button disabled={busy} className="btn-primary" data-testid="calc-email-btn"><Mail className="w-4 h-4" />{busy ? "Sending…" : "Email me this plan"}</button>
    </form>
  );
}

export default function Calculator() {
  const [cfg, setCfg] = useState(null);
  const [budget, setBudget] = useState(50000);
  const [s, setS] = useState({ goal: "Song Launch", stage: "unreleased", language: "Punjabi", addons: [] });
  const [plan, setPlan] = useState(null);
  const t = useRef(null);
  useEffect(() => { api.get("/public/calc/config").then(r => { setCfg(r.data); setS(x => ({ ...x, goal: Object.keys(r.data.goals)[0], stage: r.data.stages[0]?.key, language: r.data.languages[0], addons: r.data.goals[Object.keys(r.data.goals)[0]] || [] })); }); }, []);
  useEffect(() => {
    if (!cfg) return undefined;
    clearTimeout(t.current);
    t.current = setTimeout(() => api.post("/public/calc/plan", { ...s, budget }).then(r => setPlan(r.data)), 200);
    return () => clearTimeout(t.current);
  }, [cfg, s, budget]);
  const set = (p) => setS(x => ({ ...x, ...p }));
  const toggleAddon = (k) => setS(x => ({ ...x, addons: x.addons.includes(k) ? x.addons.filter(a => a !== k) : [...x.addons, k] }));
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-5xl mx-auto px-6 py-14" data-testid="calculator-page">
        <div className="badge-accent mb-3">Music Marketing Calculator</div>
        <h1 className="text-4xl sm:text-5xl lg:text-6xl font-heading font-extrabold text-slate-900 mb-3">See what your budget could cover.</h1>
        <p className="text-slate-600 max-w-2xl mb-8">Instagram creator reels and YouTube ads by default. Switch on add-ons only if you want them.</p>
        {cfg && (
          <div className="grid lg:grid-cols-2 gap-5 items-start">
            <div className="space-y-5"><Budget cfg={cfg} budget={budget} setBudget={setBudget} /><Options cfg={cfg} s={s} set={set} toggleAddon={toggleAddon} /></div>
            <div>{plan && <Plan plan={plan} />}{plan?.lines && <BuyThese s={s} budget={budget} />}<EmailPlan s={s} budget={budget} /></div>
          </div>
        )}
      </section>
    </div>
  );
}
