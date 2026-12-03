import { useEffect, useState } from "react";
import api from "@/lib/api";
import { LeaveGuard } from "@/components/nav/LeaveGuard";
import { useNavigate, Link } from "react-router-dom";
import { toast } from "sonner";
import { Sparkles, ArrowRight, CheckCircle2, Radio, MapPin, Music, Calendar, Users, MessageSquare, Phone, Wand2 } from "lucide-react";
import BuildYourOwn from "./BuildYourOwn";
import { OtherCountryChip } from "@/lib/countries";
import { PhoneE164Input, PhoneDisplay, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";

const EVENT_TYPES = ["Weddings", "College Fests", "Corporate Events", "Private Parties", "Clubs", "Concerts/Festivals", "International/NRI Shows"];
const LOCATIONS = ["Punjab", "Haryana", "Chandigarh Tricity", "Delhi NCR", "Himachal", "Rajasthan", "Canada", "UK", "Australia", "USA"];
const STATUS_ORDER = ["brief_submitted", "creative_in_progress", "awaiting_approval", "ads_live", "completed"];
const STATUS_LABEL = {
  brief_submitted: "Brief Submitted", creative_in_progress: "Creative in Progress",
  awaiting_approval: "Awaiting Your Approval", ads_live: "Ads Live", completed: "Completed",
  cancelled: "Cancelled", refunded: "Refunded",
};

function StatusStepper({ status }) {
  const idx = STATUS_ORDER.indexOf(status);
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs" data-testid="show-status-stepper">
      {STATUS_ORDER.map((s, i) => (
        <span key={s} className={`px-2 py-1 rounded-full font-semibold ${i < idx ? "bg-emerald-100 text-emerald-700" : i === idx ? "cm-gradient text-white" : "bg-slate-100 text-slate-400"}`}>
          {i === idx && status === "ads_live" && <span className="inline-block w-2 h-2 rounded-full bg-white animate-pulse mr-1" />}
          {STATUS_LABEL[s]}
        </span>
      ))}
    </div>
  );
}

function LeadRow({ lead, onUpdate }) {
  const opts = ["new", "contacted", "negotiating", "booked", "not_interested"];
  return (
    <tr className="border-t border-slate-100" data-testid={`lead-${lead.id}`}>
      <td className="px-3 py-2">{lead.name || "—"}</td>
      <td><PhoneDisplay value={lead.phone} /></td>
      <td>{lead.city || "—"}</td>
      <td>{lead.event_type || "—"}</td>
      <td>{lead.event_date || "—"}</td>
      <td>{lead.budget_range || "—"}</td>
      <td>
        <select value={lead.status} onChange={e => onUpdate(lead.id, e.target.value)} className="input-field text-xs py-1 w-auto" data-testid={`lead-status-${lead.id}`}>
          {opts.map(o => <option key={o} value={o}>{o.replace(/_/g, " ")}</option>)}
        </select>
      </td>
      <td className="flex gap-1">
        {lead.phone && <a href={`https://wa.me/${String(lead.phone).replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="text-emerald-600 text-xs font-bold flex items-center gap-1"><MessageSquare className="w-3 h-3" />WA</a>}
        {lead.phone && <a href={`tel:${lead.phone}`} className="text-pink-600 text-xs font-bold flex items-center gap-1"><Phone className="w-3 h-3" />Call</a>}
      </td>
    </tr>
  );
}

export default function ShowBookings() {
  const [tab, setTab] = useState("overview");
  const [pricing, setPricing] = useState({ packages: [], refund_policy: "", custom: {} });
  const [campaigns, setCampaigns] = useState([]);
  const [selectedCid, setSelectedCid] = useState(null);
  const [chosenPkg, setChosenPkg] = useState(null);
  const [wallet, setWallet] = useState({ purchased_credits: 0 });
  const [showBrief, setShowBrief] = useState(false);
  const [showBYO, setShowBYO] = useState(false);
  const [artistName, setArtistName] = useState("");
  const [brief, setBrief] = useState({ stage_name: "", performance_format: "Solo", available_for: [], target_locations: [], available_dates: "", fee_range: "", whatsapp: "", instagram: "", facebook_page: "", past_highlights: "", photos: [], page_access_agreed: false });
  const nav = useNavigate();

  const load = async () => {
    const [pr, camps, w, me] = await Promise.all([
      api.get("/show-bookings/pricing"), api.get("/show-bookings/campaigns"), api.get("/wallet"), api.get("/auth/me").catch(() => ({ data: {} })),
    ]);
    setPricing(pr.data); setCampaigns(camps.data); setWallet(w.data);
    setArtistName(me.data?.name || "");
    if (camps.data.length > 0 && !selectedCid) setSelectedCid(camps.data[0].id);
  };
  useEffect(() => { load(); }, []);

  const [detail, setDetail] = useState(null);
  useEffect(() => {
    if (selectedCid) api.get(`/show-bookings/campaigns/${selectedCid}`).then(r => setDetail(r.data));
  }, [selectedCid]);

  const startBrief = (pkg) => { setChosenPkg(pkg); setShowBrief(true); };

  const submitBrief = async () => {
    if (!brief.page_access_agreed) return toast.error("Please tick the page access consent");
    if (brief.available_for.length === 0) return toast.error("Pick at least one event type");
    if (brief.target_locations.length === 0) return toast.error("Pick at least one target location");
    if (!brief.stage_name || !brief.whatsapp || !brief.instagram) return toast.error("Complete the required fields");
    if (!isValidE164(brief.whatsapp)) return toast.error(phoneErrorFor(brief.whatsapp));
    try {
      const { data } = await api.post("/show-bookings/campaigns", { package_key: chosenPkg.key, brief });
      toast.success(`Campaign booked! ${data.credits_remaining.toLocaleString("en-IN")} credits remaining.`);
      setShowBrief(false); setChosenPkg(null); load(); setTab("campaign");
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const updateLead = async (lid, status) => {
    try { await api.put(`/show-bookings/leads/${lid}`, { status }); toast.success("Updated"); api.get(`/show-bookings/campaigns/${selectedCid}`).then(r => setDetail(r.data)); }
    catch { toast.error("Failed"); }
  };

  const exportCsv = () => {
    if (!detail?.leads?.length) return;
    const rows = [["Name", "Phone", "City", "Event Type", "Event Date", "Budget", "Status", "Received"]];
    detail.leads.forEach(l => rows.push([l.name, l.phone, l.city, l.event_type, l.event_date, l.budget_range, l.status, l.created_at]));
    const csv = rows.map(r => r.map(v => `"${(v || "").toString().replace(/"/g, '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `show-leads-${selectedCid}.csv`; a.click();
  };

  const minPkgCredits = Math.min(...(pricing.packages || []).map(p => p.credits), 999999);

  return (
    <div className="p-8">
      <LeaveGuard when={showBrief && !!(brief.stage_name || brief.instagram || brief.whatsapp || brief.available_for.length || brief.target_locations.length || brief.available_dates || brief.fee_range || brief.facebook_page || brief.past_highlights || brief.photos.length)} />
      <div className="cm-gradient rounded-3xl p-8 mb-6 text-white relative overflow-hidden shadow-xl shadow-pink-500/25">
        <div className="absolute right-4 top-4 opacity-20"><Sparkles className="w-32 h-32" /></div>
        <div className="text-xs font-bold uppercase tracking-widest text-white/80 mb-1">SHOW BOOKINGS</div>
        <h1 className="text-4xl md:text-5xl font-heading font-extrabold mb-2">Run Your Ad. Get Show Bookings.</h1>
        <p className="text-white/90 max-w-2xl">We design your "Bookings Open" ad, run it on Instagram & Facebook, and send organiser leads straight to your dashboard.</p>
        <div className="flex flex-wrap gap-2 mt-4">
          {["Weddings", "College Fests", "Corporate", "Private Parties", "NRI Shows"].map(t => (
            <span key={t} className="px-3 py-1 rounded-full bg-white/15 text-xs font-semibold">{t}</span>
          ))}
        </div>
        {minPkgCredits < 999999 && (
          <div className="mt-4 text-sm font-semibold text-white/90">Starting from <b>{minPkgCredits.toLocaleString("en-IN")} credits</b></div>
        )}
      </div>

      <div className="flex gap-2 mb-6 overflow-x-auto pb-1 border-b border-slate-200">
        <button onClick={() => setTab("overview")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "overview" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="show-tab-overview">Packages & How it Works</button>
        {campaigns.length > 0 && <button onClick={() => setTab("campaign")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "campaign" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="show-tab-campaign">My Campaign</button>}
        {campaigns.length > 0 && <button onClick={() => setTab("leads")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "leads" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="show-tab-leads">My Show Leads</button>}
      </div>

      {tab === "overview" && (
        <>
          <div className="grid md:grid-cols-4 gap-4 mb-8">
            {[["Share your details", Users], ["We design your ad", Sparkles], ["Ads on Insta & FB", Radio], ["Leads on dashboard", MessageSquare]].map(([label, Icon], i) => (
              <div key={i} className="card p-4 text-center hover:shadow-md transition">
                <div className="w-10 h-10 mx-auto rounded-full cm-gradient flex items-center justify-center mb-2"><Icon className="w-5 h-5 text-white" /></div>
                <div className="text-sm font-bold">{i + 1}. {label}</div>
              </div>
            ))}
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6" data-testid="show-packages">
            {(pricing.packages || []).map(p => (
              <div key={p.key} className={`card p-6 hover:shadow-lg hover:-translate-y-1 transition ${chosenPkg?.key === p.key ? "border-2 border-pink-600 ring-4 ring-pink-200" : p.popular ? "border-2 border-pink-500" : ""} relative`} data-testid={`show-pkg-${p.key}`} data-selected={chosenPkg?.key === p.key ? "true" : undefined}>
                {p.popular && <span className="absolute -top-3 left-4 cm-gradient text-white text-xs font-bold px-3 py-1 rounded-full">Most Popular</span>}
                <div className="font-heading font-extrabold text-lg">{p.name}</div>
                <div className="cm-gradient-text font-mono text-3xl font-extrabold mt-1" data-testid={`show-pkg-credits-${p.key}`}>{p.credits != null ? p.credits.toLocaleString("en-IN") : "—"}</div>
                <div className="text-xs text-slate-500 mb-3">credits</div>
                <ul className="text-sm space-y-1 mb-4">
                  <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-500" /> {p.days ? `${p.days} days of ads` : "Days to be confirmed"}</li>
                  <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-500" /> {p.creatives || "Posts to be confirmed"}</li>
                  {p.est_leads_min != null && <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-500" /> Est. {p.est_leads_min}–{p.est_leads_max} leads</li>}
                </ul>
                <button disabled={!p.ready} onClick={() => startBrief(p)} className="btn-primary w-full justify-center disabled:opacity-40" data-testid={`show-pkg-select-${p.key}`}>{p.ready ? <>Choose {p.name} <ArrowRight className="w-3 h-3" /></> : "Coming soon"}</button>
              </div>
            ))}
          </div>

          {(pricing.custom?.tiers || []).length > 0 && (
            <div className="card p-6 mb-6 relative overflow-hidden border-2 border-dashed border-pink-300 bg-gradient-to-br from-pink-50 via-white to-orange-50" data-testid="show-byo-card">
              <div className="absolute right-4 top-4 opacity-10"><Wand2 className="w-24 h-24 text-pink-600" /></div>
              <span className="inline-block cm-gradient text-white text-[10px] font-bold uppercase tracking-widest rounded-full px-2 py-0.5 mb-2">Build Your Own</span>
              <div className="text-2xl font-heading font-extrabold text-slate-900 mb-1">Custom duration & budget</div>
              <p className="text-sm text-slate-600 max-w-xl mb-4">Pick any duration from {pricing.custom?.min_days || 7} to {pricing.custom?.max_days || 45} days and one of {(pricing.custom?.tiers || []).length} daily budget tiers. Credits and estimated leads update as you slide.</p>
              <div className="flex flex-wrap gap-2 mb-4">
                {(pricing.custom?.tiers || []).map(t => (
                  <span key={t.key} className="text-[11px] font-bold bg-white border border-slate-200 rounded-full px-2 py-0.5 text-slate-700" data-testid={`show-byo-chip-${t.key}`}>{t.label}</span>
                ))}
              </div>
              <button onClick={() => setShowBYO(true)} className="btn-primary" data-testid="show-byo-open">Build my campaign <ArrowRight className="w-3 h-3" /></button>
            </div>
          )}
          <p className="text-xs text-slate-400 max-w-2xl">Estimates only. Results depend on your profile, location and season. Leads are not guaranteed. {pricing.refund_policy}</p>
        </>
      )}

      {tab === "campaign" && detail && (
        <div className="space-y-4">
          <div className="card p-6">
            <div className="flex flex-wrap justify-between items-start gap-3 mb-4">
              <div>
                <div className="font-heading font-bold text-xl">{detail.package_name} · {detail.days} days</div>
                <div className="text-sm text-slate-500">{detail.credits_paid.toLocaleString("en-IN")} credits · {new Date(detail.created_at).toLocaleDateString()}</div>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-500">Total leads</div>
                <div className="cm-gradient-text font-mono text-3xl font-extrabold">{detail.leads_count || 0}</div>
              </div>
            </div>
            <StatusStepper status={detail.status} />
            {detail.page_access_pending && (
              <div className="mt-3 p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
                <b>Page access pending.</b> Give Cross Media partner access to your Instagram/Facebook so ads can go live. <a href="https://www.facebook.com/business/help/partner-access" target="_blank" rel="noreferrer" className="font-bold underline">How to give access →</a>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "leads" && detail && (
        <div className="space-y-3">
          <div className="flex flex-wrap justify-between items-center gap-2 mb-2">
            <div className="text-sm text-slate-500">{detail.leads?.length || 0} lead(s)</div>
            <button onClick={exportCsv} disabled={!detail.leads?.length} className="btn-outline text-xs disabled:opacity-40" data-testid="show-leads-export">Export CSV</button>
          </div>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="bg-slate-50 text-left text-slate-500 text-xs">
                <th className="px-3 py-2">Name</th><th>Phone</th><th>City</th><th>Event</th><th>Date</th><th>Budget</th><th>Status</th><th></th>
              </tr></thead>
              <tbody>
                {(detail.leads || []).map(l => <LeadRow key={l.id} lead={l} onUpdate={updateLead} />)}
                {(detail.leads || []).length === 0 && <tr><td colSpan={8} className="text-center py-10 text-slate-400">No leads yet — they'll appear here as your ads run.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showBrief && chosenPkg && (
        <div className="fixed inset-0 bg-black/60 z-[60] flex items-center justify-center p-4 overflow-y-auto" onClick={() => setShowBrief(false)}>
          <div className="bg-white rounded-2xl w-full max-w-2xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="show-brief-modal">
            <h3 className="text-2xl font-heading font-extrabold mb-1">Book {chosenPkg.name}</h3>
            <p className="text-sm text-slate-500 mb-4">{chosenPkg.credits.toLocaleString("en-IN")} credits · {chosenPkg.days} days · Wallet: {wallet.purchased_credits.toLocaleString("en-IN")}</p>
            <div className="space-y-3">
              <input placeholder="Stage name *" className="input-field" value={brief.stage_name} onChange={e => setBrief({...brief, stage_name: e.target.value})} data-testid="show-brief-stage-name" />
              <select className="input-field" value={brief.performance_format} onChange={e => setBrief({...brief, performance_format: e.target.value})}>
                <option>Solo</option><option>With Band</option><option>Acoustic</option><option>DJ Set</option>
              </select>
              <div>
                <div className="text-xs font-bold text-slate-500 uppercase mb-1">Available for *</div>
                <div className="flex flex-wrap gap-1">{EVENT_TYPES.map(t => (
                  <button key={t} type="button" onClick={() => setBrief({...brief, available_for: brief.available_for.includes(t) ? brief.available_for.filter(x => x !== t) : [...brief.available_for, t]})} className={`chip text-xs ${brief.available_for.includes(t) ? "active" : ""}`}>{t}</button>
                ))}</div>
              </div>
              <div>
                <div className="text-xs font-bold text-slate-500 uppercase mb-1">Target locations *</div>
                <div className="flex flex-wrap gap-1">{[...LOCATIONS, ...brief.target_locations.filter(x => !LOCATIONS.includes(x))].map(t => (
                  <button key={t} type="button" onClick={() => setBrief({...brief, target_locations: brief.target_locations.includes(t) ? brief.target_locations.filter(x => x !== t) : [...brief.target_locations, t]})} className={`chip text-xs ${brief.target_locations.includes(t) ? "active" : ""}`}>{t}</button>
                ))}<OtherCountryChip testid="show-brief-other-country" onAdd={n => setBrief(b => ({...b, target_locations: b.target_locations.includes(n) ? b.target_locations : [...b.target_locations, n]}))} /></div>
              </div>
              <input placeholder="Available months / dates (optional)" className="input-field" value={brief.available_dates} onChange={e => setBrief({...brief, available_dates: e.target.value})} />
              <input placeholder="Fee range (private — admin only)" className="input-field" value={brief.fee_range} onChange={e => setBrief({...brief, fee_range: e.target.value})} />
              <PhoneE164Input value={brief.whatsapp} onChange={v => setBrief(b => ({...b, whatsapp: v}))} testid="show-brief-whatsapp" placeholder="Booking WhatsApp *" />
              <input placeholder="Instagram handle *" className="input-field" value={brief.instagram} onChange={e => setBrief({...brief, instagram: e.target.value})} data-testid="show-brief-instagram" />
              <input placeholder="Facebook Page link" className="input-field" value={brief.facebook_page} onChange={e => setBrief({...brief, facebook_page: e.target.value})} />
              <textarea rows={2} placeholder="Photo URLs (one per line) *" className="input-field" onChange={e => setBrief({...brief, photos: e.target.value.split("\n").map(s => s.trim()).filter(Boolean)})} />
              <textarea rows={2} placeholder="Past show highlights (optional)" className="input-field" value={brief.past_highlights} onChange={e => setBrief({...brief, past_highlights: e.target.value})} />
              <label className="flex items-start gap-2 text-sm cursor-pointer p-3 bg-slate-50 rounded-lg" data-testid="show-brief-consent">
                <input type="checkbox" className="mt-1" checked={brief.page_access_agreed} onChange={e => setBrief({...brief, page_access_agreed: e.target.checked})} />
                <span>I will give Cross Media partner access to my Facebook Page / Instagram so ads can run from my account. <a href="https://www.facebook.com/business/help/partner-access" target="_blank" rel="noreferrer" className="text-pink-600 underline">How to give access</a></span>
              </label>
              <div className="text-xs text-slate-500 border-t border-slate-100 pt-3">{pricing.refund_policy}</div>
              {wallet.purchased_credits < chosenPkg.credits && (
                <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800 flex justify-between items-center flex-wrap gap-2">
                  <span>You need {(chosenPkg.credits - wallet.purchased_credits).toLocaleString("en-IN")} more credits.</span>
                  <button onClick={() => nav("/artist/wallet?buy=1")} className="btn-primary text-xs">Buy Credits</button>
                </div>
              )}
              <div className="flex gap-2 pt-2">
                <button onClick={() => setShowBrief(false)} className="btn-outline flex-1">Cancel</button>
                <button onClick={submitBrief} disabled={wallet.purchased_credits < chosenPkg.credits} className="btn-primary flex-1 disabled:opacity-40" data-testid="show-brief-submit">
                  Confirm — pay {chosenPkg.credits.toLocaleString("en-IN")} credits
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {showBYO && (
        <BuildYourOwn
          pricing={pricing}
          wallet={wallet}
          artistName={artistName}
          onClose={() => setShowBYO(false)}
          onSubmit={() => { load(); setTab("campaign"); }}
        />
      )}
    </div>
  );
}
