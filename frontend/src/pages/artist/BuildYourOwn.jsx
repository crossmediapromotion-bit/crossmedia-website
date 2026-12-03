import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Sparkles, ArrowRight, Radio, Instagram, Users, MessageSquare, X } from "lucide-react";
import { OtherCountryChip } from "@/lib/countries";

function Confetti({ show }) {
  if (!show) return null;
  const pieces = Array.from({ length: 40 });
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" data-testid="confetti">
      {pieces.map((_, i) => {
        const left = Math.random() * 100;
        const delay = Math.random() * 0.4;
        const dur = 1.2 + Math.random() * 1.2;
        const size = 6 + Math.random() * 6;
        const colors = ["#ec4899", "#f97316", "#8b5cf6", "#22c55e", "#0ea5e9"];
        const bg = colors[i % colors.length];
        return (
          <span key={i} style={{
            position: "absolute", left: `${left}%`, top: "-10px",
            width: `${size}px`, height: `${size}px`, background: bg, borderRadius: 2,
            animation: `cm-conf ${dur}s ${delay}s ease-in forwards`,
            transform: "rotate(0deg)",
          }} />
        );
      })}
      <style>{`@keyframes cm-conf { 0%{transform:translateY(0) rotate(0);opacity:1} 100%{transform:translateY(120vh) rotate(720deg);opacity:0.2} }`}</style>
    </div>
  );
}

function PhonePreview({ stageName, instagram, city, days, credits, tierLabel }) {
  const initials = (stageName || "Your Name").split(" ").map(s => s[0]).slice(0, 2).join("").toUpperCase() || "YN";
  return (
    <div className="relative float-anim" style={{ animation: "cm-float 3.6s ease-in-out infinite" }} data-testid="phone-preview">
      <div className="mx-auto w-64 bg-slate-900 rounded-[38px] p-3 shadow-2xl shadow-pink-500/30">
        <div className="bg-white rounded-[28px] overflow-hidden">
          <div className="bg-slate-50 px-3 py-2 text-[10px] flex items-center gap-1 text-slate-500">
            <span className="w-4 h-4 rounded-full cm-gradient flex items-center justify-center text-white font-bold text-[7px]">{initials}</span>
            <b className="text-slate-800 truncate">{instagram || "@yourhandle"}</b>
            <span className="ml-auto text-[8px] text-pink-600 font-bold">Sponsored</span>
          </div>
          <div className="relative cm-gradient h-40 flex flex-col items-center justify-center text-white text-center p-3">
            <div className="absolute top-2 left-2 flex items-center gap-1 text-[10px] font-bold">
              <span className="relative flex h-2 w-2"><span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span><span className="relative inline-flex rounded-full h-2 w-2 bg-red-500"></span></span>
              LIVE
            </div>
            <div className="text-xs font-bold uppercase tracking-widest opacity-80">Bookings Open</div>
            <div className="text-lg font-heading font-extrabold leading-tight">{stageName || "Your Stage Name"}</div>
            <div className="text-[10px] mt-1 opacity-90">Weddings · Fests · NRI Shows</div>
            <div className="text-[10px] mt-0.5 opacity-80">{city || "Punjab · Delhi NCR · UK · Canada"}</div>
          </div>
          <div className="p-3">
            <div className="text-[10px] text-slate-500">Book me for your show</div>
            <div className="mt-1 text-[10px] font-bold cm-gradient text-white rounded-full px-3 py-1 text-center">Send Enquiry →</div>
            <div className="mt-2 text-[9px] text-slate-400 flex justify-between"><span>{days} days · {tierLabel}</span><b>{credits.toLocaleString("en-IN")} cr</b></div>
          </div>
        </div>
      </div>
      <style>{`@keyframes cm-float { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-8px)} }`}</style>
    </div>
  );
}

export default function BuildYourOwn({ pricing, wallet, artistName, onClose, onSubmit }) {
  const cfg = pricing?.custom || { min_days: 7, max_days: 45, default_days: 15, tiers: [] };
  const [days, setDays] = useState(cfg.default_days || 15);
  const [tierKey, setTierKey] = useState(cfg.tiers?.find(t => t.popular)?.key || cfg.tiers?.[0]?.key);
  const [step, setStep] = useState(1);
  const [brief, setBrief] = useState({
    stage_name: artistName || "", performance_format: "Solo", available_for: [], target_locations: [],
    available_dates: "", fee_range: "", whatsapp: "", instagram: "", facebook_page: "",
    past_highlights: "", photos: [], page_access_agreed: false,
  });
  const [busy, setBusy] = useState(false);
  const [confetti, setConfetti] = useState(false);

  const EVENT_TYPES = ["Weddings", "College Fests", "Corporate Events", "Private Parties", "Clubs", "Concerts/Festivals", "International/NRI Shows"];
  const LOCATIONS = ["Punjab", "Haryana", "Chandigarh Tricity", "Delhi NCR", "Himachal", "Rajasthan", "Canada", "UK", "Australia", "USA"];

  const tier = useMemo(() => cfg.tiers?.find(t => t.key === tierKey), [cfg.tiers, tierKey]);
  // Server quotes the total (rupees first, converted once, rounded up once); no rupee figure reaches the browser.
  const [q, setQ] = useState({ credits: 0, est_leads_min: 0, est_leads_max: 0 });
  useEffect(() => {
    if (!tierKey || !days) return undefined;
    const t = setTimeout(() => api.post("/show-bookings/quote", { tier: tierKey, days }).then(r => setQ(r.data)).catch(() => {}), 150);
    return () => clearTimeout(t);
  }, [tierKey, days]);
  const credits = q.credits;
  const est_min = q.est_leads_min;
  const est_max = q.est_leads_max;

  const submit = async () => {
    if (!brief.stage_name || !brief.whatsapp || !brief.instagram) return toast.error("Stage name, WhatsApp and Instagram are required");
    if (brief.available_for.length === 0) return toast.error("Pick at least one event type");
    if (brief.target_locations.length === 0) return toast.error("Pick at least one target location");
    if (!brief.page_access_agreed) return toast.error("Please tick page access consent");
    if (credits > (wallet?.purchased_credits || 0)) return toast.error(`Need ${(credits - (wallet?.purchased_credits || 0)).toLocaleString("en-IN")} more credits`);
    setBusy(true);
    try {
      await api.post("/show-bookings/campaigns", {
        package_key: "custom",
        custom: { tier: tierKey, days },
        brief,
      });
      setConfetti(true);
      toast.success(`Campaign booked! ${(wallet.purchased_credits - credits).toLocaleString("en-IN")} credits remaining.`);
      setTimeout(() => { setConfetti(false); onSubmit?.(); onClose?.(); }, 1600);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to submit");
    } finally { setBusy(false); }
  };

  const toggle = (arr, k, v) => setBrief({ ...brief, [k]: arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v] });

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-5xl max-h-[92vh] overflow-y-auto p-6 relative" onClick={e => e.stopPropagation()} data-testid="byo-modal">
        <Confetti show={confetti} />
        <div className="flex justify-between items-start mb-4">
          <div>
            <div className="flex items-center gap-2">
              <div className="text-2xl font-heading font-extrabold">Build Your Own</div>
              <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">Custom</span>
            </div>
            <div className="text-xs text-slate-500 mt-0.5">Pick your duration and daily budget. Credits update live.</div>
          </div>
          <button onClick={onClose} data-testid="byo-close"><X className="w-5 h-5 text-slate-400 hover:text-slate-700" /></button>
        </div>

        <div className="grid md:grid-cols-5 gap-6">
          <div className="md:col-span-3 space-y-5">
            {/* Duration */}
            <div>
              <div className="flex justify-between items-center mb-2">
                <div className="text-[11px] font-bold text-slate-500 uppercase">Campaign duration</div>
                <div className="text-lg font-heading font-extrabold" data-testid="byo-days">{days} <span className="text-xs font-normal text-slate-500">days</span></div>
              </div>
              <input type="range" min={cfg.min_days} max={cfg.max_days} value={days} onChange={e => setDays(parseInt(e.target.value, 10))} className="w-full accent-pink-600" data-testid="byo-days-slider" />
              <div className="flex justify-between text-[10px] text-slate-400 mt-1"><span>{cfg.min_days} days</span><span>{cfg.max_days} days</span></div>
            </div>

            {/* Tiers */}
            <div>
              <div className="text-[11px] font-bold text-slate-500 uppercase mb-2">Daily budget</div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {cfg.tiers?.map(t => (
                  <button
                    key={t.key} onClick={() => setTierKey(t.key)} type="button"
                    className={`text-left p-3 rounded-xl border transition ${tierKey === t.key ? "border-pink-500 bg-pink-50" : "border-slate-200 hover:border-slate-300"}`}
                    data-testid={`byo-tier-${t.key}`}
                  >
                    <div className="flex justify-between items-center">
                      <div className="font-heading font-bold text-slate-900 text-sm">{t.label}</div>
                      {t.popular && <span className="text-[8px] font-bold cm-gradient text-white rounded-full px-1.5 py-0.5">POPULAR</span>}
                    </div>
                    <div className="text-[11px] text-slate-500 mt-1">{t.creatives}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* Live totals */}
            <div className="rounded-2xl p-5 cm-gradient text-white relative overflow-hidden" data-testid="byo-totals">
              <div className="absolute right-3 top-3 opacity-15"><Sparkles className="w-24 h-24" /></div>
              <div className="relative">
                <div className="text-xs uppercase font-bold tracking-widest text-white/80">Total credits</div>
                <div className="text-5xl font-heading font-extrabold font-mono" data-testid="byo-total-credits">{credits.toLocaleString("en-IN")}</div>
                <div className="text-xs text-white/90 mt-1">{days} days · {tier?.label} budget</div>
                <div className="mt-3 inline-flex items-center gap-2 bg-white/20 rounded-full px-3 py-1 text-xs font-bold">
                  <Users className="w-3 h-3" /> Est. {est_min}–{est_max} leads
                </div>
                {credits > (wallet?.purchased_credits || 0) && (
                  <div className="mt-3 text-xs bg-red-500/25 rounded-lg px-3 py-2 flex justify-between items-center">
                    <span>Need {(credits - (wallet?.purchased_credits || 0)).toLocaleString("en-IN")} more</span>
                    <a href="/artist/wallet?buy=1" className="bg-white text-pink-600 rounded-full px-3 py-1 font-bold">Buy Credits</a>
                  </div>
                )}
              </div>
            </div>

            {step === 1 && (
              <button onClick={() => setStep(2)} disabled={!tier} className="btn-primary w-full disabled:opacity-40" data-testid="byo-continue">
                Continue to brief <ArrowRight className="w-3 h-3" />
              </button>
            )}
          </div>

          <div className="md:col-span-2">
            <div className="text-[11px] font-bold text-slate-500 uppercase mb-2 text-center">Live ad preview</div>
            <PhonePreview
              stageName={brief.stage_name || artistName}
              instagram={brief.instagram || "@yourhandle"}
              city={brief.target_locations[0] || ""}
              days={days} credits={credits}
              tierLabel={tier?.label || ""}
            />
          </div>
        </div>

        {step === 2 && (
          <div className="mt-6 pt-6 border-t border-slate-100 space-y-3" data-testid="byo-brief">
            <div className="grid md:grid-cols-2 gap-3">
              <input placeholder="Stage name *" className="input-field" value={brief.stage_name} onChange={e => setBrief({ ...brief, stage_name: e.target.value })} data-testid="byo-stage" />
              <select className="input-field" value={brief.performance_format} onChange={e => setBrief({ ...brief, performance_format: e.target.value })}>
                <option>Solo</option><option>With Band</option><option>Acoustic</option><option>DJ Set</option>
              </select>
              <input placeholder="Booking WhatsApp *" className="input-field" value={brief.whatsapp} onChange={e => setBrief({ ...brief, whatsapp: e.target.value })} data-testid="byo-whatsapp" />
              <input placeholder="Instagram handle *" className="input-field" value={brief.instagram} onChange={e => setBrief({ ...brief, instagram: e.target.value })} data-testid="byo-instagram" />
              <input placeholder="Facebook Page link" className="input-field" value={brief.facebook_page} onChange={e => setBrief({ ...brief, facebook_page: e.target.value })} />
              <input placeholder="Fee range (private)" className="input-field" value={brief.fee_range} onChange={e => setBrief({ ...brief, fee_range: e.target.value })} />
            </div>
            <div>
              <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Available for *</div>
              <div className="flex flex-wrap gap-1">{EVENT_TYPES.map(t => (
                <button key={t} type="button" onClick={() => toggle(brief.available_for, "available_for", t)} className={`chip text-xs ${brief.available_for.includes(t) ? "active" : ""}`}>{t}</button>
              ))}</div>
            </div>
            <div>
              <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Target locations *</div>
              <div className="flex flex-wrap gap-1">{[...LOCATIONS, ...brief.target_locations.filter(x => !LOCATIONS.includes(x))].map(t => (
                <button key={t} type="button" onClick={() => toggle(brief.target_locations, "target_locations", t)} className={`chip text-xs ${brief.target_locations.includes(t) ? "active" : ""}`}>{t}</button>
              ))}<OtherCountryChip testid="byo-other-country" onAdd={n => { if (!brief.target_locations.includes(n)) toggle(brief.target_locations, "target_locations", n); }} /></div>
            </div>
            <textarea rows={2} placeholder="Photo URLs (one per line) *" className="input-field" onChange={e => setBrief({ ...brief, photos: e.target.value.split("\n").map(s => s.trim()).filter(Boolean) })} />
            <textarea rows={2} placeholder="Past show highlights (optional)" className="input-field" value={brief.past_highlights} onChange={e => setBrief({ ...brief, past_highlights: e.target.value })} />
            <label className="flex items-start gap-2 text-sm cursor-pointer p-3 bg-slate-50 rounded-lg" data-testid="byo-consent">
              <input type="checkbox" className="mt-1" checked={brief.page_access_agreed} onChange={e => setBrief({ ...brief, page_access_agreed: e.target.checked })} />
              <span>I will give Cross Media partner access to my Facebook Page / Instagram so ads can run from my account.</span>
            </label>
            <div className="text-xs text-slate-500 border-t border-slate-100 pt-3">{pricing?.refund_policy}</div>
            <div className="flex gap-2 pt-2">
              <button onClick={() => setStep(1)} className="btn-outline flex-1">Back</button>
              <button onClick={submit} disabled={busy || credits > (wallet?.purchased_credits || 0)} className="btn-primary flex-1 disabled:opacity-40" data-testid="byo-submit">
                {busy ? "Submitting…" : `Confirm — pay ${credits.toLocaleString("en-IN")} credits`}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
