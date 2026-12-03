import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";
import { Briefcase, Bell, CheckCircle2, Clock, ArrowRight, Instagram, Youtube, MapPin, ChevronLeft, Upload, ShieldCheck, XCircle } from "lucide-react";

const STATUS_META = {
  applied: { label: "Applied", cls: "bg-slate-100 text-slate-700" },
  shortlisted: { label: "Shortlisted", cls: "bg-amber-100 text-amber-800" },
  selected: { label: "Selected", cls: "bg-emerald-100 text-emerald-700" },
  not_selected: { label: "Not selected", cls: "bg-red-100 text-red-700" },
  completed: { label: "Completed", cls: "bg-blue-100 text-blue-700" },
};

function daysLeft(iso) {
  try {
    const d = new Date(iso);
    const now = new Date();
    const ms = d.getTime() - now.getTime();
    return Math.ceil(ms / (1000 * 60 * 60 * 24));
  } catch { return 0; }
}

function Teaser({ config, iOptedIn, onOptIn, busy }) {
  return (
    <div className="p-8" data-testid="brand-teaser">
      <div className="relative cm-gradient rounded-3xl p-10 md:p-14 text-white overflow-hidden">
        <div className="absolute -right-8 -top-8 w-56 h-56 rounded-full bg-white/10" />
        <div className="absolute -left-10 -bottom-10 w-72 h-72 rounded-full bg-white/10" />
        <div className="relative max-w-2xl">
          <span className="inline-block bg-white/25 rounded-full text-xs font-bold uppercase tracking-widest px-3 py-1 mb-4">Coming Soon</span>
          <h1 className="text-4xl md:text-5xl font-heading font-extrabold leading-tight mb-4">{config.teaser_headline}</h1>
          <p className="text-white/90 text-base md:text-lg mb-6">{config.teaser_body}</p>
          {iOptedIn ? (
            <div className="inline-flex items-center gap-2 bg-white/25 rounded-full px-5 py-3 font-bold" data-testid="brand-opt-in-done">
              <CheckCircle2 className="w-5 h-5" /> You're on the list — we'll ping you.
            </div>
          ) : (
            <button onClick={onOptIn} disabled={busy} className="bg-white text-pink-600 rounded-full px-5 py-3 font-bold hover:shadow-lg disabled:opacity-40" data-testid="brand-opt-in">
              <Bell className="w-4 h-4 inline mr-1" /> Notify me when this opens
            </button>
          )}
        </div>
      </div>
      <div className="grid md:grid-cols-3 gap-4 mt-8">
        <div className="card p-5"><div className="text-xs font-bold text-pink-600 uppercase mb-1">Paid campaigns</div><div className="text-sm text-slate-600">Real brand budgets, not just barter. Both are on the table.</div></div>
        <div className="card p-5"><div className="text-xs font-bold text-pink-600 uppercase mb-1">Fair filtering</div><div className="text-sm text-slate-600">Requirements are shown up front. If you're eligible, you apply — no back-channel.</div></div>
        <div className="card p-5"><div className="text-xs font-bold text-pink-600 uppercase mb-1">Cross Media backed</div><div className="text-sm text-slate-600">Every brief goes through us. No sketchy DMs. Fixed terms.</div></div>
      </div>
    </div>
  );
}

function CampaignCard({ c }) {
  const d = daysLeft(c.deadline);
  const elig = c.eligibility_check || { eligible: true, reasons: [] };
  const applied = c.my_application_status;
  return (
    <Link to={`/artist/brand-collabs/${c.id}`} className="card p-5 hover:shadow-lg hover:-translate-y-1 transition block" data-testid={`brand-card-${c.id}`}>
      {c.image_url && <img src={c.image_url} className="w-full h-32 object-cover rounded-lg mb-3" alt="" />}
      <div className="flex justify-between items-start gap-2 mb-1">
        <div className="font-heading font-bold text-slate-900 text-lg leading-tight">{c.title}</div>
        {applied && <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${STATUS_META[applied]?.cls}`}>{STATUS_META[applied]?.label}</span>}
      </div>
      <div className="text-xs text-slate-500 mb-3">{c.brand_name}</div>
      <div className="flex flex-wrap gap-1 mb-3">{(c.deliverables || []).slice(0, 4).map(d => <span key={d} className="text-[10px] bg-pink-50 text-pink-700 rounded-full px-2 py-0.5">{d}</span>)}</div>
      <div className="flex items-center justify-between text-xs text-slate-600 mb-3">
        <span className="font-bold cm-gradient-text">{c.compensation_type}{c.compensation_amount ? ` · ₹${c.compensation_amount}` : ""}</span>
        <span>{Math.max(0, (c.slots || 0) - (c.slots_filled || 0))} / {c.slots} slots left</span>
      </div>
      <div className="flex items-center justify-between">
        <span className={`text-[10px] font-bold rounded-full px-2 py-1 flex items-center gap-1 ${elig.eligible ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"}`} data-testid={`brand-elig-${c.id}`}>
          {elig.eligible ? <><CheckCircle2 className="w-3 h-3" /> You're eligible</> : <><Clock className="w-3 h-3" /> {(elig.reasons[0] || "Requirements not met")}</>}
        </span>
        <span className={`text-xs font-bold ${d < 3 ? "text-red-600" : "text-slate-500"}`}>{d <= 0 ? "Deadline passed" : `${d}d left`}</span>
      </div>
    </Link>
  );
}

function BrowseAndApply({ config, unlockedDaysAgo }) {
  const [tab, setTab] = useState("browse");
  const [campaigns, setCampaigns] = useState([]);
  const [applications, setApplications] = useState([]);
  const [filters, setFilters] = useState({ deliverable: "", compensation: "", onlyEligible: false });

  const load = async () => {
    const [c, a] = await Promise.all([api.get("/brand-collabs/campaigns"), api.get("/brand-collabs/applications")]);
    setCampaigns(c.data.campaigns || []);
    setApplications(a.data || []);
  };
  useEffect(() => { load(); }, []);

  const filtered = useMemo(() => campaigns.filter(c => {
    if (filters.deliverable && !(c.deliverables || []).includes(filters.deliverable)) return false;
    if (filters.compensation && c.compensation_type !== filters.compensation) return false;
    if (filters.onlyEligible && !c.eligibility_check?.eligible) return false;
    return true;
  }), [campaigns, filters]);

  return (
    <div className="p-8">
      <div className="mb-6 flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-3xl md:text-4xl font-heading font-extrabold text-slate-900">Brand Collaborations</h1>
            {unlockedDaysAgo != null && unlockedDaysAgo < 7 && <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">NEW</span>}
          </div>
          <p className="text-slate-500 text-sm mt-1">Apply to paid + barter campaigns Cross Media runs with our brand partners.</p>
        </div>
      </div>

      <div className="flex gap-2 mb-6 border-b border-slate-200">
        <button onClick={() => setTab("browse")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "browse" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="brand-tab-browse">Open campaigns ({campaigns.length})</button>
        <button onClick={() => setTab("mine")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "mine" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="brand-tab-mine">My Applications ({applications.length})</button>
      </div>

      {tab === "browse" && (
        <>
          <div className="flex flex-wrap items-center gap-2 mb-5">
            <select value={filters.deliverable} onChange={e => setFilters({ ...filters, deliverable: e.target.value })} className="input-field w-auto text-xs">
              <option value="">Any deliverable</option>
              {["Instagram Story", "Instagram Post", "Instagram Reel", "YouTube Video", "YouTube Short", "Facebook Post", "Event Appearance"].map(x => <option key={x}>{x}</option>)}
            </select>
            <select value={filters.compensation} onChange={e => setFilters({ ...filters, compensation: e.target.value })} className="input-field w-auto text-xs">
              <option value="">Any compensation</option>
              {["Paid in INR", "Barter — product", "Credits", "Paid + Barter"].map(x => <option key={x}>{x}</option>)}
            </select>
            <label className="text-xs flex items-center gap-1 cursor-pointer"><input type="checkbox" checked={filters.onlyEligible} onChange={e => setFilters({ ...filters, onlyEligible: e.target.checked })} data-testid="brand-only-eligible" /> Show only eligible</label>
          </div>
          {filtered.length === 0 ? (
            <div className="card p-10 text-center text-slate-400">No open campaigns right now. Check back soon.</div>
          ) : (
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="brand-grid">{filtered.map(c => <CampaignCard key={c.id} c={c} />)}</div>
          )}
        </>
      )}

      {tab === "mine" && (
        <div className="space-y-3">
          {applications.length === 0 ? (
            <div className="card p-10 text-center text-slate-400">You haven't applied to anything yet.</div>
          ) : applications.map(a => (
            <Link to={`/artist/brand-collabs/${a.campaign_id}`} key={a.id} className="card p-4 flex items-center justify-between hover:shadow-md" data-testid={`brand-app-${a.id}`}>
              <div>
                <div className="font-heading font-bold text-slate-900">{a.campaign_title}</div>
                <div className="text-xs text-slate-500">Applied {new Date(a.applied_at).toLocaleDateString()}</div>
                {a.reject_reason && a.status === "not_selected" && <div className="text-xs text-red-600 mt-1">Reason: {a.reject_reason}</div>}
              </div>
              <span className={`text-xs font-bold px-2 py-1 rounded-full ${STATUS_META[a.status]?.cls}`}>{STATUS_META[a.status]?.label}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

export default function BrandCollabs() {
  const [config, setConfig] = useState(null);
  const [iOptedIn, setIOptedIn] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [cfg, mine] = await Promise.all([api.get("/brand-collabs/config"), api.get("/brand-collabs/interest/me")]);
    setConfig(cfg.data);
    setIOptedIn(mine.data.opted_in);
  };
  useEffect(() => { load(); }, []);

  const optIn = async () => {
    setBusy(true);
    try { await api.post("/brand-collabs/interest"); setIOptedIn(true); toast.success("You're on the list."); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  if (!config) return <div className="p-8 text-sm text-slate-500">Loading…</div>;
  if (config.locked) return <Teaser config={config} iOptedIn={iOptedIn} onOptIn={optIn} busy={busy} />;
  const unlocked = config.unlocked_at ? Math.floor((Date.now() - new Date(config.unlocked_at).getTime()) / 86400000) : null;
  return <BrowseAndApply config={config} unlockedDaysAgo={unlocked} />;
}

export function BrandCollabDetail() {
  const { cid } = useParams();
  const nav = useNavigate();
  const [c, setC] = useState(null);
  const [form, setForm] = useState({ instagram: "", followers: 0, youtube_channel: "", subscribers: 0, city: "", languages: "", note: "", rate_expectation: "" });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const load = async () => {
    try {
      const { data } = await api.get(`/brand-collabs/campaigns/${cid}`);
      setC(data);
    } catch (err) { toast.error("Not found"); nav("/artist/brand-collabs"); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [cid]);

  const apply = async () => {
    if (!file) return toast.error("Upload your insights screenshot to confirm follower numbers");
    if (!form.instagram || !form.followers) return toast.error("Instagram handle and follower count are required");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const payload = { ...form, followers: parseInt(form.followers, 10) || 0, subscribers: parseInt(form.subscribers, 10) || 0, languages: form.languages.split(",").map(s => s.trim()).filter(Boolean) };
      await api.post(`/brand-collabs/campaigns/${cid}/apply?payload=${encodeURIComponent(JSON.stringify(payload))}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Application submitted!");
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  if (!c) return <div className="p-8 text-sm text-slate-500">Loading…</div>;
  const elig = c.eligibility_check || { eligible: true, reasons: [] };
  const d = daysLeft(c.deadline);
  const mine = c.my_application;
  return (
    <div className="p-8 max-w-4xl">
      <Link to="/artist/brand-collabs" className="text-xs text-slate-500 hover:text-pink-600 inline-flex items-center gap-1 mb-3"><ChevronLeft className="w-3 h-3" /> Back</Link>
      {c.image_url && <img src={c.image_url} className="w-full h-48 object-cover rounded-2xl mb-4" alt="" />}
      <div className="flex items-start justify-between gap-2 flex-wrap mb-2">
        <h1 className="text-3xl md:text-4xl font-heading font-extrabold text-slate-900">{c.title}</h1>
        <span className={`text-xs font-bold rounded-full px-3 py-1 ${d < 3 ? "bg-red-100 text-red-700" : "bg-pink-50 text-pink-700"}`}>{d <= 0 ? "Deadline passed" : `${d}d left`}</span>
      </div>
      <div className="text-slate-600 mb-1">{c.brand_name}{c.brand_category ? ` · ${c.brand_category}` : ""}</div>
      <div className="flex flex-wrap gap-1 mb-4">{(c.deliverables || []).map(x => <span key={x} className="text-[11px] bg-pink-50 text-pink-700 rounded-full px-2 py-0.5">{x}</span>)}</div>
      <div className="card p-4 mb-4"><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Compensation</div><div className="text-sm">{c.compensation_type}{c.compensation_amount ? ` · ₹${c.compensation_amount}` : ""}{c.compensation_description ? ` — ${c.compensation_description}` : ""}</div></div>
      <div className="card p-4 mb-4"><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Brief</div><p className="text-sm whitespace-pre-line">{c.description}</p></div>
      {c.guidelines && <div className="card p-4 mb-4"><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Content guidelines</div><p className="text-sm whitespace-pre-line">{c.guidelines}</p></div>}
      <div className="card p-4 mb-4">
        <div className="text-[10px] font-bold text-slate-500 uppercase mb-2">Requirements</div>
        <ul className="text-sm space-y-1">
          {(c.eligibility?.min_followers > 0) && <li>{c.eligibility.min_followers.toLocaleString("en-IN")}+ {c.eligibility.platform || "Instagram"} followers</li>}
          {(c.eligibility?.languages || []).length > 0 && <li>Languages: {c.eligibility.languages.join(", ")}</li>}
          {(c.eligibility?.cities || []).length > 0 && <li>Cities: {c.eligibility.cities.join(", ")}</li>}
          {(c.eligibility?.artist_roles || []).length > 0 && <li>Artist role: {c.eligibility.artist_roles.join(", ")}</li>}
        </ul>
        <div className="mt-3">
          <span className={`text-xs font-bold rounded-full px-3 py-1 inline-flex items-center gap-1 ${elig.eligible ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>
            {elig.eligible ? <><CheckCircle2 className="w-3 h-3" /> You're eligible to apply</> : <><XCircle className="w-3 h-3" /> {elig.reasons.join(" · ")}</>}
          </span>
        </div>
      </div>

      {mine ? (
        <div className="card p-5 bg-emerald-50/50 border border-emerald-200">
          <div className="text-lg font-heading font-bold mb-1">Application status: {STATUS_META[mine.status]?.label}</div>
          <div className="text-xs text-slate-500">Applied {new Date(mine.applied_at).toLocaleString()}</div>
          {mine.reject_reason && <div className="text-sm text-red-600 mt-2">Reason: {mine.reject_reason}</div>}
        </div>
      ) : (d > 0 && c.eligibility_check?.eligible) ? (
        <div className="card p-5" data-testid="brand-apply-form">
          <div className="font-heading font-bold text-lg mb-3">Apply now</div>
          <div className="grid md:grid-cols-2 gap-3">
            <input placeholder="Instagram handle *" className="input-field" value={form.instagram} onChange={e => setForm({ ...form, instagram: e.target.value })} data-testid="brand-apply-ig" />
            <input placeholder="Follower count *" className="input-field" type="number" value={form.followers} onChange={e => setForm({ ...form, followers: e.target.value })} data-testid="brand-apply-fol" />
            <input placeholder="YouTube channel" className="input-field" value={form.youtube_channel} onChange={e => setForm({ ...form, youtube_channel: e.target.value })} />
            <input placeholder="Subscribers" className="input-field" type="number" value={form.subscribers} onChange={e => setForm({ ...form, subscribers: e.target.value })} />
            <input placeholder="City" className="input-field" value={form.city} onChange={e => setForm({ ...form, city: e.target.value })} />
            <input placeholder="Languages (comma separated)" className="input-field" value={form.languages} onChange={e => setForm({ ...form, languages: e.target.value })} />
          </div>
          <textarea rows={3} className="input-field mt-3" placeholder="Why are you a fit for this campaign?" value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} data-testid="brand-apply-note" />
          <input placeholder="Rate expectation (optional)" className="input-field mt-3" value={form.rate_expectation} onChange={e => setForm({ ...form, rate_expectation: e.target.value })} />
          <div className="mt-3">
            <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Insights screenshot * (verifies your numbers, ≤ 5 MB)</div>
            <input ref={fileRef} type="file" accept="image/*" onChange={e => setFile(e.target.files?.[0])} className="text-sm" data-testid="brand-apply-file" />
          </div>
          <button onClick={apply} disabled={busy} className="btn-primary mt-4 w-full disabled:opacity-40" data-testid="brand-apply-submit">
            {busy ? "Submitting…" : "Submit application"}
          </button>
        </div>
      ) : (
        <div className="card p-5 text-slate-500 text-sm">
          {d <= 0 ? "This campaign's deadline has passed." : "You don't meet the eligibility for this campaign yet."}
        </div>
      )}
    </div>
  );
}
