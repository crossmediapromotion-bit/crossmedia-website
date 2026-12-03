import { useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Check } from "lucide-react";
import api from "@/lib/api";

const inr = (n) => `₹${Number(n).toLocaleString("en-IN")}`;

function TalkToUs({ heading }) {
  const nav = useNavigate();
  const open = () => (window.__cmOpenEnquiry ? window.__cmOpenEnquiry("Large campaign") : nav("/contact?topic=Large%20campaign"));
  return (
    <div className="rounded-3xl p-6 md:p-7 mb-6 flex flex-wrap items-center justify-between gap-4 bg-gradient-to-r from-[#FDEBF1] via-[#FFF1E8] to-[#FFF7E0] border border-[#EDEDF0]" data-testid="talk-to-us-band">
      <div>
        <div className="font-heading font-extrabold text-xl text-slate-900" data-testid="talk-to-us-heading">{heading}</div>
        <div className="text-slate-600 text-sm mt-1">Talk to us — we'll build the plan around your release.</div>
      </div>
      <button type="button" onClick={open} className="btn-primary" data-testid="talk-to-us-btn">Talk to Us</button>
    </div>
  );
}

function Custom({ data, onChoose, initial, chosen }) {
  const [amt, setAmt] = useState(initial ? String(initial) : "");
  const v = parseFloat(amt) || 0;
  const credits = Math.floor(v / data.purchase_price_inr + 1e-9);
  const ok = v >= data.min_custom_inr;
  return (
    <div className={`mt-6 rounded-3xl p-6 bg-white border flex flex-wrap items-end gap-4 ${chosen ? "border-pink-600 ring-4 ring-pink-200" : "border-[#EDEDF0]"}`} data-testid="custom-amount" data-selected={chosen ? "true" : undefined}>
      <label className="text-sm"><span className="block font-bold text-slate-800 mb-1">Custom amount</span>
        <input type="number" inputMode="numeric" min={data.min_custom_inr} className="input-field w-48" placeholder={inr(data.min_custom_inr)} value={amt} onChange={e => setAmt(e.target.value)} data-testid="custom-amount-input" />
      </label>
      <div className="text-sm text-slate-600 pb-2" data-testid="custom-amount-credits">{ok ? <b className="text-slate-900">{credits.toLocaleString("en-IN")} credits</b> : `Minimum ${inr(data.min_custom_inr)}`}</div>
      <button type="button" disabled={!ok} onClick={() => onChoose({ id: "custom", name: `Custom ${inr(v)}`, price_inr: v, credits, amount_inr: v })} className={chosen ? "btn-primary" : "btn-outline disabled:opacity-40"} data-testid="custom-amount-btn">{chosen ? <><Check className="w-4 h-4" /> Selected</> : "Choose"}</button>
    </div>
  );
}

export function CalculatorStrip() {
  return (
    <div className="rounded-3xl px-5 py-3 mb-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 sm:gap-4 bg-[#F3EEFF] border border-[#DCCFFB]" data-testid="pricing-calculator-band">
      <div className="text-sm sm:text-base font-semibold text-slate-800">Not sure how much to spend? See what your budget could cover.</div>
      <Link to="/calculator" className="self-start sm:self-auto shrink-0 inline-flex items-center rounded-full px-4 py-1.5 text-xs font-bold text-white cm-gradient hover:opacity-90 transition-opacity" data-testid="pricing-calculator-link">Open the Calculator</Link>
    </div>
  );
}

// Calculator handoff: show both honest options, never round the artist's number.
function BudgetNote({ budget, plan }) {
  if (!budget || (plan && plan.price_inr === budget)) return null;
  return (
    <div className="rounded-2xl px-5 py-4 mb-5 bg-white border border-pink-200 text-sm text-slate-700" data-testid="budget-handoff-note">
      <b className="text-slate-900">You planned a {inr(budget)} campaign.</b>{" "}
      Buy exactly {inr(budget)} as a custom amount{plan ? <>, or take the {inr(plan.price_inr)} plan.</> : "."}
    </div>
  );
}

import { CreditsTerm } from "@/components/legal/Consents";

export function PlansGrid({ onChoose, chosenId, cta = "Choose", publicPricing = false, budget = null }) {
  const nav = useNavigate();
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/credit-plans").then(r => setD(r.data)); }, []);
  if (!d) return null;
  const near = budget ? [...d.plans].sort((a, b) => a.price_inr - b.price_inr).find(p => p.price_inr >= budget) : null;
  return (
    <div data-testid="plans-grid">
      <CalculatorStrip />
      <BudgetNote budget={budget} plan={near} />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {d.plans.map(p => (
          <div key={p.id} className={`relative rounded-3xl p-6 bg-white border transition-colors ${chosenId === p.id ? "border-pink-600 ring-4 ring-pink-200" : near?.id === p.id ? "border-pink-500 ring-2 ring-pink-200" : "border-[#EDEDF0] hover:border-pink-300"}`} data-testid={`plan-${p.id}`} data-highlighted={near?.id === p.id ? "true" : undefined} data-selected={chosenId === p.id ? "true" : undefined}>
            {chosenId === p.id && <span className="absolute top-4 right-4 inline-flex items-center gap-1 rounded-full bg-pink-600 px-2.5 py-1 text-xs font-bold text-white" data-testid={`plan-selected-badge-${p.id}`}><Check className="w-3 h-3" /> Selected</span>}
            <div className="text-3xl font-heading font-extrabold text-slate-900" data-testid={`plan-price-${p.id}`}>{inr(p.price_inr)}</div>
            <div className="text-slate-600 mt-1 mb-5"><b className="font-mono text-slate-900" data-testid={`plan-credits-${p.id}`}>{p.credits.toLocaleString("en-IN")}</b> credits</div>
            <button type="button" onClick={() => onChoose({ ...p, name: `${inr(p.price_inr)} plan` })} className="btn-primary w-full justify-center" data-testid={`plan-btn-${p.id}`}>{chosenId === p.id ? <><Check className="w-4 h-4" /> Selected</> : cta}</button>
          </div>
        ))}
      </div>
      <div className={`mt-5 rounded-3xl p-6 md:p-8 bg-[#FDEBF1] border flex flex-wrap items-center justify-between gap-5 ${!publicPricing && chosenId === d.ai_video.id ? "border-pink-600 ring-4 ring-pink-200" : "border-[#F8D3E0]"}`} data-testid="plan-ai-video">
        <div className="max-w-2xl">
          <div className="text-xs font-bold uppercase tracking-widest text-[#E0245E]">In-house production</div>
          <div className="text-2xl font-heading font-extrabold text-slate-900 mt-1">AI Music Video</div>
          <p className="text-slate-600 text-sm mt-2">Planning a realistic AI music video? This plan covers one complete video — concept, generation and edit. No shoot, no crew, no location.</p>
        </div>
        {publicPricing ? (
          <div className="text-right">
            <button type="button" onClick={() => nav("/contact")} className="btn-primary" data-testid="plan-btn-ai-video-contact">Contact Us</button>
          </div>
        ) : (
        <div className="text-right">
          <div className="text-slate-600 mb-3"><b className="text-3xl font-heading font-extrabold text-slate-900" data-testid="plan-ai-video-credits">{d.ai_video.credits.toLocaleString("en-IN")}</b> credits</div>
          <button type="button" onClick={() => onChoose({ ...d.ai_video, name: "AI Music Video plan" })} className="btn-primary" data-testid="plan-btn-ai-video">{chosenId === d.ai_video.id ? <><Check className="w-4 h-4" /> Selected</> : "Get Started"}</button>
        </div>
        )}
      </div>
      <p className="mt-2 text-xs text-slate-400" data-testid="plan-ai-video-note">Credits can be used on anything — whatever your video does not use stays in your wallet.</p>
      <Custom data={d} onChoose={onChoose} initial={budget} chosen={chosenId === "custom"} />
      {publicPricing && <div className="mt-5"><CreditsTerm testid="pricing-credits-term" /></div>}
      <div className="mt-8"><TalkToUs heading="Planning something bigger?" /></div>
    </div>
  );
}
