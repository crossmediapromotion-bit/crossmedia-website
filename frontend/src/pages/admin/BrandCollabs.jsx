import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Upload, Send, FileDown, Eye, EyeOff, Lock, Unlock, X, ShieldCheck, ShieldX } from "lucide-react";
import { PhoneE164Input } from "@/components/phone/PhoneInput";

const DELIVERABLES = ["Instagram Story", "Instagram Post", "Instagram Reel", "YouTube Video", "YouTube Short", "Facebook Post", "Event Appearance"];
const COMP_TYPES = ["Paid in INR", "Barter — product", "Credits", "Paid + Barter"];
const APP_STATUSES = ["applied", "shortlisted", "selected", "not_selected", "completed"];
const CAMP_STATUSES = ["draft", "open", "closed", "completed"];

function ConfigCard({ config, onSave }) {
  const [draft, setDraft] = useState(config);
  useEffect(() => setDraft(config), [config]);
  return (
    <div className="card p-5 mb-6" data-testid="brand-cfg">
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <div className={`w-10 h-10 rounded-full flex items-center justify-center ${config.locked ? "bg-slate-100 text-slate-500" : "bg-emerald-100 text-emerald-600"}`}>
          {config.locked ? <Lock className="w-4 h-4" /> : <Unlock className="w-4 h-4" />}
        </div>
        <div className="flex-1">
          <div className="font-heading font-bold text-slate-900">Feature status: {config.locked ? "LOCKED (teaser only)" : "LIVE"}</div>
          <div className="text-xs text-slate-500">{config.locked ? "Artists see a Coming Soon page and can opt in for updates." : `Unlocked ${config.unlocked_at ? new Date(config.unlocked_at).toLocaleDateString() : ""}.`}</div>
        </div>
        <button onClick={() => onSave({ locked: !config.locked })} className={`text-xs font-bold px-4 py-2 rounded-full ${config.locked ? "cm-gradient text-white" : "bg-slate-100 text-slate-700"}`} data-testid="brand-cfg-toggle">
          {config.locked ? "Unlock — Go Live" : "Lock Back"}
        </button>
      </div>
      <div className="grid md:grid-cols-2 gap-3">
        <input className="input-field text-sm" value={draft.teaser_headline || ""} onChange={e => setDraft({ ...draft, teaser_headline: e.target.value })} placeholder="Teaser headline" />
        <input className="input-field text-sm" value={draft.teaser_body || ""} onChange={e => setDraft({ ...draft, teaser_body: e.target.value })} placeholder="Teaser body" />
      </div>
      <button onClick={() => onSave({ teaser_headline: draft.teaser_headline, teaser_body: draft.teaser_body })} className="btn-outline text-xs mt-3">Save teaser copy</button>
    </div>
  );
}

function CampaignForm({ initial, onClose, onSaved }) {
  const [f, setF] = useState(initial || {
    title: "", brand_name: "", hide_brand_name: false, brand_category: "",
    description: "", deliverables: [], guidelines: "",
    compensation_type: "Paid in INR", compensation_amount: "", compensation_description: "",
    eligibility: { min_followers: 5000, platform: "instagram", languages: [], cities: [], states: [], genres: [], artist_roles: [] },
    slots: 5, deadline: "", campaign_start: "", campaign_end: "",
    brand_contact: { name: "", phone: "", email: "", agency: "" },
  });
  const [busy, setBusy] = useState(false);

  const toggle = (arr, k, v) => setF({ ...f, [k]: arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v] });
  const setElig = (k, v) => setF({ ...f, eligibility: { ...f.eligibility, [k]: v } });
  const csv = (arr) => (arr || []).join(", ");
  const parseCsv = (s) => s.split(",").map(x => x.trim()).filter(Boolean);

  const save = async () => {
    if (!f.title || !f.description) return toast.error("Title + description required");
    if (f.deliverables.length === 0) return toast.error("Pick at least one deliverable");
    setBusy(true);
    try {
      let r;
      if (initial?.id) r = await api.put(`/admin/brand-collabs/campaigns/${initial.id}`, f);
      else r = await api.post("/admin/brand-collabs/campaigns", f);
      toast.success("Saved");
      onSaved?.(r.data);
      onClose?.();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-3xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="brand-form-modal">
        <div className="flex justify-between items-center mb-4">
          <div className="text-2xl font-heading font-extrabold">{initial?.id ? "Edit Campaign" : "New Brand Campaign"}</div>
          <button onClick={onClose}><X className="w-5 h-5 text-slate-400" /></button>
        </div>
        <div className="space-y-3">
          <input className="input-field" placeholder="Campaign title *" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} data-testid="brand-f-title" />
          <div className="grid md:grid-cols-2 gap-3">
            <input className="input-field" placeholder="Brand name" value={f.brand_name} onChange={e => setF({ ...f, brand_name: e.target.value })} />
            <input className="input-field" placeholder='Brand category (e.g. "beverage")' value={f.brand_category} onChange={e => setF({ ...f, brand_category: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={f.hide_brand_name} onChange={e => setF({ ...f, hide_brand_name: e.target.checked })} data-testid="brand-f-hide" />
            Hide brand name until selected (show "A leading [category] brand")
          </label>
          <textarea rows={4} className="input-field" placeholder="Campaign description *" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} />
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Deliverables *</div>
            <div className="flex flex-wrap gap-1">{DELIVERABLES.map(d => (
              <button type="button" key={d} onClick={() => toggle(f.deliverables, "deliverables", d)} className={`chip text-xs ${f.deliverables.includes(d) ? "active" : ""}`}>{d}</button>
            ))}</div>
          </div>
          <textarea rows={2} className="input-field" placeholder="Content guidelines (optional)" value={f.guidelines} onChange={e => setF({ ...f, guidelines: e.target.value })} />
          <div className="grid md:grid-cols-3 gap-3">
            <select className="input-field" value={f.compensation_type} onChange={e => setF({ ...f, compensation_type: e.target.value })}>{COMP_TYPES.map(x => <option key={x}>{x}</option>)}</select>
            <input className="input-field" placeholder="Amount (₹)" value={f.compensation_amount} onChange={e => setF({ ...f, compensation_amount: e.target.value })} />
            <input className="input-field" placeholder="Product / description" value={f.compensation_description} onChange={e => setF({ ...f, compensation_description: e.target.value })} />
          </div>
          <div className="border border-slate-200 rounded-xl p-3 space-y-2">
            <div className="text-[10px] font-bold text-slate-500 uppercase">Eligibility (used to check applicants)</div>
            <div className="grid md:grid-cols-3 gap-2">
              <input type="number" className="input-field" placeholder="Min followers" value={f.eligibility.min_followers} onChange={e => setElig("min_followers", parseInt(e.target.value, 10) || 0)} />
              <select className="input-field" value={f.eligibility.platform} onChange={e => setElig("platform", e.target.value)}>
                <option value="instagram">Instagram</option><option value="youtube">YouTube</option><option value="both">Both</option>
              </select>
              <input className="input-field" placeholder="Genres (comma)" value={csv(f.eligibility.genres)} onChange={e => setElig("genres", parseCsv(e.target.value))} />
              <input className="input-field" placeholder="Languages (comma)" value={csv(f.eligibility.languages)} onChange={e => setElig("languages", parseCsv(e.target.value))} />
              <input className="input-field" placeholder="Cities (comma)" value={csv(f.eligibility.cities)} onChange={e => setElig("cities", parseCsv(e.target.value))} />
              <input className="input-field" placeholder="States (comma)" value={csv(f.eligibility.states)} onChange={e => setElig("states", parseCsv(e.target.value))} />
            </div>
            <div>
              <div className="text-[10px] font-bold text-slate-500 uppercase mt-2 mb-1">Artist roles</div>
              <div className="flex gap-1 flex-wrap">{["singer", "lyricist", "composer", "label"].map(r => (
                <button type="button" key={r} onClick={() => setElig("artist_roles", (f.eligibility.artist_roles || []).includes(r) ? f.eligibility.artist_roles.filter(x => x !== r) : [...(f.eligibility.artist_roles || []), r])} className={`chip text-xs ${(f.eligibility.artist_roles || []).includes(r) ? "active" : ""}`}>{r}</button>
              ))}</div>
            </div>
          </div>
          <div className="grid md:grid-cols-4 gap-3">
            <input type="number" className="input-field" placeholder="Slots *" value={f.slots} onChange={e => setF({ ...f, slots: parseInt(e.target.value, 10) || 0 })} />
            <input type="date" className="input-field" value={f.deadline} onChange={e => setF({ ...f, deadline: e.target.value })} />
            <input type="date" className="input-field" placeholder="Start" value={f.campaign_start} onChange={e => setF({ ...f, campaign_start: e.target.value })} />
            <input type="date" className="input-field" placeholder="End" value={f.campaign_end} onChange={e => setF({ ...f, campaign_end: e.target.value })} />
          </div>
          <div className="border border-slate-200 rounded-xl p-3 space-y-2">
            <div className="text-[10px] font-bold text-slate-500 uppercase">Brand contact (admin-only)</div>
            <div className="grid md:grid-cols-2 gap-2">
              <input className="input-field" placeholder="Name" value={f.brand_contact.name} onChange={e => setF({ ...f, brand_contact: { ...f.brand_contact, name: e.target.value } })} />
              <PhoneE164Input key={`bc-${f.id || "new"}`} value={f.brand_contact.phone} onChange={v => setF(p => ({ ...p, brand_contact: { ...p.brand_contact, phone: v } }))} testid="brand-contact-phone" placeholder="Phone" />
              <input className="input-field" placeholder="Email" value={f.brand_contact.email} onChange={e => setF({ ...f, brand_contact: { ...f.brand_contact, email: e.target.value } })} />
              <input className="input-field" placeholder="Agency (optional)" value={f.brand_contact.agency} onChange={e => setF({ ...f, brand_contact: { ...f.brand_contact, agency: e.target.value } })} />
            </div>
          </div>
          <button onClick={save} disabled={busy} className="btn-primary w-full disabled:opacity-40" data-testid="brand-f-save">{busy ? "Saving…" : "Save"}</button>
        </div>
      </div>
    </div>
  );
}

function ApplicationsPanel({ cid, onClose }) {
  const [rows, setRows] = useState([]);
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const load = async () => {
    const { data } = await api.get(`/admin/brand-collabs/campaigns/${cid}/applications`);
    setRows(data);
  };
  useEffect(() => { load(); }, [cid]);

  const patch = async (aid, p) => {
    try { await api.put(`/admin/brand-collabs/applications/${aid}`, p); toast.success("Updated"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const downloadCsv = async () => {
    const res = await api.get(`/admin/brand-collabs/campaigns/${cid}/applications.csv`, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = `applications-${cid}.csv`; a.click();
  };

  const filtered = onlyFlagged ? rows.filter(r => r.auto_flagged) : rows;
  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-5xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="brand-apps-modal">
        <div className="flex justify-between items-center mb-4 flex-wrap gap-2">
          <div className="text-2xl font-heading font-extrabold">Applications ({rows.length})</div>
          <div className="flex gap-2 items-center">
            <label className="text-xs flex items-center gap-1"><input type="checkbox" checked={onlyFlagged} onChange={e => setOnlyFlagged(e.target.checked)} /> Only auto-flagged</label>
            <button onClick={downloadCsv} className="btn-outline text-xs" data-testid="brand-apps-csv"><FileDown className="w-3 h-3" /> CSV</button>
            <button onClick={onClose}><X className="w-5 h-5 text-slate-400" /></button>
          </div>
        </div>
        <div className="space-y-3">
          {filtered.map(a => (
            <div key={a.id} className="card p-4" data-testid={`brand-app-row-${a.id}`}>
              <div className="flex flex-wrap justify-between gap-3 items-start">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <div className="font-heading font-bold text-slate-900">{a.artist_name}</div>
                    <span className="text-xs text-slate-500">{a.instagram} · {a.followers?.toLocaleString("en-IN")} followers{a.subscribers ? ` · ${a.subscribers.toLocaleString("en-IN")} subs` : ""}</span>
                    {a.verified ? <span className="text-[10px] font-bold bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5 flex items-center gap-1"><ShieldCheck className="w-3 h-3" /> Verified</span> : <span className="text-[10px] font-bold bg-amber-100 text-amber-800 rounded-full px-2 py-0.5 flex items-center gap-1"><ShieldX className="w-3 h-3" /> Unverified</span>}
                    {a.auto_flagged && <span className="text-[10px] font-bold bg-red-100 text-red-700 rounded-full px-2 py-0.5">Auto-flagged</span>}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">{a.city || ""} · {(a.languages || []).join(", ")}</div>
                  {a.note && <div className="text-xs text-slate-600 mt-2 italic">"{a.note}"</div>}
                  {a.auto_flag_reasons?.length > 0 && <div className="text-xs text-red-600 mt-1">Reasons: {a.auto_flag_reasons.join("; ")}</div>}
                </div>
                <div className="flex flex-col items-end gap-2">
                  {a.insights_screenshot_url && <a href={a.insights_screenshot_url} target="_blank" rel="noreferrer" className="text-xs text-pink-600 font-bold">View screenshot</a>}
                  <select value={a.status} onChange={e => patch(a.id, { status: e.target.value })} className="input-field text-xs w-auto">
                    {APP_STATUSES.map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                  </select>
                  {a.status === "not_selected" && (
                    <input defaultValue={a.reject_reason || ""} onBlur={e => e.target.value !== (a.reject_reason || "") && patch(a.id, { reject_reason: e.target.value })} placeholder="Reason (shown to artist)" className="input-field text-xs w-56" />
                  )}
                  <button onClick={() => patch(a.id, { verified: !a.verified })} className="text-xs text-slate-600 hover:text-pink-600">{a.verified ? "Unverify" : "Verify numbers"}</button>
                </div>
              </div>
            </div>
          ))}
          {filtered.length === 0 && <div className="card p-8 text-center text-slate-400">No applications yet.</div>}
        </div>
      </div>
    </div>
  );
}

export default function AdminBrandCollabs() {
  const [config, setConfig] = useState(null);
  const [campaigns, setCampaigns] = useState([]);
  const [interest, setInterest] = useState({ count: 0, rows: [] });
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [openAppsCid, setOpenAppsCid] = useState(null);

  const load = async () => {
    const [c, list, i] = await Promise.all([
      api.get("/admin/brand-collabs/config").catch(() => api.get("/brand-collabs/config")),
      api.get("/admin/brand-collabs/campaigns"),
      api.get("/admin/brand-collabs/interest"),
    ]);
    setConfig(c.data);
    setCampaigns(list.data);
    setInterest(i.data);
  };
  useEffect(() => { load(); }, []);

  const saveConfig = async (patch) => {
    try { await api.put("/admin/brand-collabs/config", patch); toast.success("Saved"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const publish = async (cid) => {
    if (!confirm("Publish and email all artists?")) return;
    try {
      const { data } = await api.post(`/admin/brand-collabs/campaigns/${cid}/publish`);
      toast.success(`Published — sent ${data.sent}, failed ${data.failed}, opted-out ${data.opted_out}.`);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const testEmail = async (cid) => {
    try {
      const { data } = await api.post(`/admin/brand-collabs/campaigns/${cid}/test-email`);
      toast.success(data.ok ? "Test email sent" : "Email failed (check logs)");
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const uploadImage = async (cid, file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { await api.post(`/admin/brand-collabs/campaigns/${cid}/image`, fd, { headers: { "Content-Type": "multipart/form-data" } }); toast.success("Image uploaded"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  if (!config) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  return (
    <div className="p-8">
      <div className="flex justify-between items-center flex-wrap gap-3 mb-6">
        <h1 className="text-3xl font-heading font-extrabold">Brand Collaborations</h1>
        <div className="flex gap-2">
          <div className="card p-3" data-testid="brand-interest-count">
            <div className="text-[10px] text-slate-500 uppercase font-bold">Waitlist</div>
            <div className="cm-gradient-text font-mono text-xl font-extrabold">{interest.count}</div>
          </div>
          <button onClick={() => { setEditing(null); setShowForm(true); }} className="btn-primary text-sm" data-testid="brand-new-btn"><Plus className="w-4 h-4" /> New Campaign</button>
        </div>
      </div>

      <ConfigCard config={config} onSave={saveConfig} />

      <div className="space-y-3">
        {campaigns.map(c => (
          <div key={c.id} className="card p-5" data-testid={`brand-camp-${c.id}`}>
            <div className="flex flex-wrap justify-between items-start gap-3">
              <div className="flex gap-4 min-w-0 flex-1">
                {c.image_url && <img src={c.image_url} className="w-20 h-20 rounded-lg object-cover" alt="" />}
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <div className="font-heading font-bold text-slate-900">{c.title}</div>
                    <span className={`text-[10px] font-bold uppercase rounded-full px-2 py-0.5 ${c.status === "open" ? "bg-emerald-100 text-emerald-700" : c.status === "draft" ? "bg-slate-100 text-slate-500" : "bg-amber-100 text-amber-800"}`}>{c.status}</span>
                    {c.hide_brand_name && <span className="text-[10px] bg-slate-100 text-slate-600 rounded-full px-2 py-0.5 flex items-center gap-0.5"><EyeOff className="w-3 h-3" /> Hidden</span>}
                  </div>
                  <div className="text-xs text-slate-500 mt-1">{c.brand_name || c.brand_category} · {c.applications_count || 0} apps · {c.slots_filled || 0}/{c.slots} slots</div>
                  <div className="text-xs text-slate-500 mt-1">Deadline: {c.deadline}</div>
                </div>
              </div>
              <div className="flex flex-wrap gap-1 items-center">
                <label className="text-xs cursor-pointer flex items-center gap-1 bg-slate-100 rounded-full px-2 py-1"><Upload className="w-3 h-3" /> Image<input type="file" accept="image/*" className="hidden" onChange={e => uploadImage(c.id, e.target.files?.[0])} data-testid={`brand-img-${c.id}`} /></label>
                <button onClick={() => setOpenAppsCid(c.id)} className="text-xs btn-outline" data-testid={`brand-apps-${c.id}`}>Applications ({c.applications_count || 0})</button>
                <button onClick={() => { setEditing(c); setShowForm(true); }} className="text-xs btn-outline" data-testid={`brand-edit-${c.id}`}>Edit</button>
                {c.status === "draft" && (
                  <>
                    <button onClick={() => testEmail(c.id)} className="text-xs btn-outline" data-testid={`brand-test-${c.id}`}>Test email</button>
                    <button onClick={() => publish(c.id)} className="text-xs btn-primary" data-testid={`brand-publish-${c.id}`}><Send className="w-3 h-3" /> Publish</button>
                  </>
                )}
              </div>
            </div>
            {c.last_publish_summary && (
              <div className="text-xs text-slate-500 mt-3 pt-3 border-t border-slate-100">
                Last send — sent: <b>{c.last_publish_summary.sent}</b>, failed: <b>{c.last_publish_summary.failed}</b>, opted-out: <b>{c.last_publish_summary.opted_out}</b>
              </div>
            )}
          </div>
        ))}
        {campaigns.length === 0 && <div className="card p-8 text-center text-slate-400">No campaigns yet. Click "New Campaign".</div>}
      </div>

      {showForm && <CampaignForm initial={editing} onClose={() => { setShowForm(false); setEditing(null); }} onSaved={() => load()} />}
      {openAppsCid && <ApplicationsPanel cid={openAppsCid} onClose={() => setOpenAppsCid(null)} />}
    </div>
  );
}
