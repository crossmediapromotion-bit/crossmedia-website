import { useEffect, useState } from "react";
import { useRowOpen } from "@/components/admin/useRowOpen";
import api from "@/lib/api";
import { toast } from "sonner";
import { Save, Plus, DollarSign } from "lucide-react";
import { PhoneE164Input, PhoneDisplay, isValidE164, PHONE_ERROR } from "@/components/phone/PhoneInput";
import { PersonLink } from "@/components/admin/ContactActions";

const STATUSES = ["brief_submitted", "creative_in_progress", "awaiting_approval", "ads_live", "completed", "cancelled", "refunded"];

export default function AdminShowBookings() {
  const [tab, setTab] = useState("campaigns");
  const [camps, setCamps] = useState([]);
  const [pricing, setPricing] = useState({ packages: [], refund_policy: "" });
  const [pricingDraft, setPricingDraft] = useState({ packages: [], refund_policy: "" });
  const [selected, setSelected] = useState(null);
  const [newLead, setNewLead] = useState({ name: "", phone: "", city: "", event_type: "", event_date: "", budget_range: "" });
  const [leadKey, setLeadKey] = useState(0);
  const rowOpen = useRowOpen();
  const [refundForm, setRefundForm] = useState({ amount: 0, reason: "" });

  const load = async () => {
    const [c, p] = await Promise.all([api.get("/admin/show-bookings/campaigns"), api.get("/show-bookings/pricing")]);
    setCamps(c.data); setPricing(p.data);
    const want = new URLSearchParams(window.location.search).get("open");
    if (want) setSelected(s => s || c.data.find(x => x.id === want) || null);
    setPricingDraft({ packages: JSON.parse(JSON.stringify(p.data.packages || [])), refund_policy: p.data.refund_policy || "" });
  };
  useEffect(() => { load(); }, []);

  const setStatus = async (cid, status) => { await api.put(`/admin/show-bookings/campaigns/${cid}`, { status }); toast.success("Status updated"); load(); };
  const togglePageAccess = async (c) => { await api.put(`/admin/show-bookings/campaigns/${c.id}`, { page_access_pending: !c.page_access_pending }); load(); };
  const addLead = async () => {
    if (!newLead.phone) return toast.error("Phone required");
    if (!isValidE164(newLead.phone)) return toast.error(PHONE_ERROR);
    try { await api.post(`/admin/show-bookings/campaigns/${selected.id}/leads`, newLead); toast.success("Lead added"); setNewLead({ name: "", phone: "", city: "", event_type: "", event_date: "", budget_range: "" }); setLeadKey(k => k + 1); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const refund = async () => {
    if (!refundForm.amount || !refundForm.reason) return toast.error("Amount and reason required");
    try { await api.post(`/admin/show-bookings/campaigns/${selected.id}/refund`, refundForm); toast.success("Refunded"); setRefundForm({ amount: 0, reason: "" }); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const savePricing = async () => {
    try { const { data } = await api.put("/admin/show-bookings/pricing", pricingDraft); setPricing(data); toast.success("Pricing saved"); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold mb-6">Show Bookings</h1>
      <div className="flex gap-2 mb-6 border-b border-slate-200">
        <button onClick={() => setTab("campaigns")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "campaigns" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`}>Campaigns ({camps.length})</button>
        <button onClick={() => setTab("pricing")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "pricing" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`}>Pricing</button>
      </div>

      {tab === "campaigns" && (
        <div className="space-y-3">
          {camps.map(c => { const row = rowOpen(`/admin/show-bookings?open=${c.id}`, () => setSelected(c)); return (
            <div key={c.id} {...row} className={`card p-5 ${row.className}`} data-testid={`admin-show-camp-${c.id}`}>
              <div className="flex flex-wrap justify-between items-start gap-3 mb-3">
                <div>
                  <div className="font-heading font-bold text-lg">{c.artist_name} · {c.package_name}</div><PersonLink id={c.artist_id} label="Artist record →" testid={`sb-artist-${c.id}`} />
                  <div className="text-xs text-slate-500">{c.credits_paid.toLocaleString("en-IN")} credits · {c.days} days · {c.leads_count || 0} leads · {new Date(c.created_at).toLocaleDateString()}</div>
                </div>
                <div className="flex gap-2 items-center">
                  <select value={c.status} onChange={e => setStatus(c.id, e.target.value)} className="input-field w-auto text-xs">
                    {STATUSES.map(s => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
                  </select>
                  <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!c.page_access_pending} onChange={() => togglePageAccess(c)} />Page access pending</label>
                  <button onClick={() => setSelected(c)} className="text-pink-600 text-xs font-semibold hover:underline">Manage</button>
                </div>
              </div>
              <details className="text-xs">
                <summary className="cursor-pointer text-slate-500">Brief</summary>
                <pre className="mt-2 p-2 bg-slate-50 rounded font-mono whitespace-pre-wrap text-[11px]">{JSON.stringify(c.brief, null, 2)}</pre>
              </details>
            </div>
          ); })}
          {camps.length === 0 && <div className="card p-10 text-center text-slate-400">No campaigns yet</div>}
        </div>
      )}

      {tab === "pricing" && (
        <div className="card p-5 space-y-3">
          <h3 className="font-heading font-bold">Package Pricing</h3>
          {pricingDraft.packages.map((p, i) => (
            <div key={p.key} className="grid grid-cols-6 gap-2 items-center text-sm">
              <div className="font-bold">{p.name}</div>
              <label className="text-xs">Rupee cost (₹)<input type="number" value={p.cost_inr ?? ""} onChange={e => { const pkgs = [...pricingDraft.packages]; pkgs[i].cost_inr = e.target.value === "" ? null : +e.target.value; setPricingDraft({...pricingDraft, packages: pkgs}); }} className="input-field text-sm" data-testid={`admin-show-cost-${p.key}`} /><span className="text-[10px] text-slate-500" data-testid={`admin-show-credits-${p.key}`}>{p.credits != null ? `${p.credits} credits at the current rate` : "no price"} · recalculated on save</span></label>
              <label className="text-xs">Days<input type="number" value={p.days ?? ""} onChange={e => { const pkgs = [...pricingDraft.packages]; pkgs[i].days = e.target.value === "" ? null : +e.target.value; setPricingDraft({...pricingDraft, packages: pkgs}); }} className="input-field text-sm" /></label>
              <label className="text-xs col-span-2">Creatives<input value={p.creatives || ""} onChange={e => { const pkgs = [...pricingDraft.packages]; pkgs[i].creatives = e.target.value; setPricingDraft({...pricingDraft, packages: pkgs}); }} className="input-field text-sm" /></label>
              <label className="text-xs">Est leads<input placeholder="min-max" value={p.est_leads_min == null ? "" : `${p.est_leads_min}-${p.est_leads_max}`} onChange={e => { const [mn, mx] = e.target.value.split("-").map(x => +x); const pkgs = [...pricingDraft.packages]; pkgs[i].est_leads_min = mn || null; pkgs[i].est_leads_max = mx || null; setPricingDraft({...pricingDraft, packages: pkgs}); }} className="input-field text-sm" /></label>
            </div>
          ))}
          <label className="block"><span className="text-xs font-bold text-slate-500 uppercase">Refund policy</span><textarea rows={3} value={pricingDraft.refund_policy} onChange={e => setPricingDraft({...pricingDraft, refund_policy: e.target.value})} className="input-field text-sm" /></label>
          <button onClick={savePricing} className="btn-primary text-sm"><Save className="w-4 h-4" /> Save pricing</button>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={() => setSelected(null)}>
          <div className="bg-white rounded-2xl w-full max-w-2xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()}>
            <h3 className="text-2xl font-heading font-extrabold mb-1">{selected.artist_name} — {selected.package_name}</h3>
            <div className="space-y-4 mt-4">
              <div className="card p-4">
                <div className="text-xs font-bold text-slate-500 uppercase mb-2">Add lead manually</div>
                <div className="grid grid-cols-2 gap-2">
                  <input placeholder="Name" value={newLead.name} onChange={e => setNewLead({...newLead, name: e.target.value})} className="input-field text-sm" />
                  <PhoneE164Input key={leadKey} compact value={newLead.phone} onChange={v => setNewLead(p => ({...p, phone: v}))} testid="admin-lead-phone" placeholder="Phone *" />
                  <input placeholder="City" value={newLead.city} onChange={e => setNewLead({...newLead, city: e.target.value})} className="input-field text-sm" />
                  <input placeholder="Event type" value={newLead.event_type} onChange={e => setNewLead({...newLead, event_type: e.target.value})} className="input-field text-sm" />
                  <input placeholder="Event date" value={newLead.event_date} onChange={e => setNewLead({...newLead, event_date: e.target.value})} className="input-field text-sm" />
                  <input placeholder="Budget" value={newLead.budget_range} onChange={e => setNewLead({...newLead, budget_range: e.target.value})} className="input-field text-sm" />
                </div>
                <button onClick={addLead} className="btn-primary text-xs mt-2"><Plus className="w-3 h-3" /> Add lead</button>
              </div>
              <div className="card p-4">
                <div className="text-xs font-bold text-slate-500 uppercase mb-2">Refund credits</div>
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" placeholder={`Amount (max ${selected.credits_paid})`} value={refundForm.amount} onChange={e => setRefundForm({...refundForm, amount: +e.target.value})} className="input-field text-sm" />
                  <input placeholder="Reason *" value={refundForm.reason} onChange={e => setRefundForm({...refundForm, reason: e.target.value})} className="input-field text-sm" />
                </div>
                <button onClick={refund} className="btn-outline text-xs mt-2"><DollarSign className="w-3 h-3" /> Process refund</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
