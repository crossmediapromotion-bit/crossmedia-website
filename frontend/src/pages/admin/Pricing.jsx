import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { FileEdit, Zap, Save, Clock } from "lucide-react";
import { CreditRatesCard } from "@/components/credits/CreditRatesCard";
import { CreditsInline } from "@/components/credits/CreditsInline";
import { DraftReviewCard } from "@/components/admin/DraftReviewCard";

const rel = (iso) => {
  if (!iso) return "";
  const d = new Date(iso); if (isNaN(d)) return "";
  const s = Math.floor((Date.now() - d.getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return d.toLocaleDateString();
};

function MinInfluencersCard() {
  const [val, setVal] = useState("");
  const [saved, setSaved] = useState(null);
  useEffect(() => { api.get("/settings/campaign-rules").then(r => { setSaved(r.data.min_influencers); setVal(String(r.data.min_influencers)); }); }, []);
  const save = async () => {
    const n = parseInt(val, 10);
    if (Number.isNaN(n) || n < 1) return toast.error("Enter a number of 1 or more");
    try { const { data } = await api.put("/admin/settings/campaign-rules", { min_influencers: n }); setSaved(data.min_influencers); toast.success("Minimum saved"); }
    catch (err) { toast.error(err.response?.data?.detail || "Save failed"); }
  };
  return (
    <div className="card p-5 mb-10 max-w-xl" data-testid="min-influencers-card">
      <b className="font-heading">Minimum influencers per campaign</b>
      <div className="text-xs text-slate-500 mb-3">A campaign with any influencers needs at least this many before it can run. Page bundles and other services are not affected.</div>
      <div className="flex items-center gap-2">
        <input type="number" min="1" className="input-field w-28" value={val} onChange={e => setVal(e.target.value)} data-testid="min-influencers-input" />
        <button onClick={save} disabled={String(saved) === val} className="btn-primary text-xs disabled:opacity-40" data-testid="min-influencers-save"><Save className="w-3 h-3" /> Save</button>
      </div>
    </div>
  );
}

export default function AdminPricing() {
  const [services, setServices] = useState([]);
  const [addonPrices, setAddonPrices] = useState({});
  const [rushInput, setRushInput] = useState("");
  const [legalInput, setLegalInput] = useState("");
  const [legalInc, setLegalInc] = useState({ legal_consult_duration: "", legal_consult_call_type: "", legal_consult_follow_up: "" });
  const [history, setHistory] = useState([]);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    const [s, a, h] = await Promise.all([
      api.get("/admin/services"),
      api.get("/admin/addon-pricing"),
      api.get("/admin/addon-pricing/history"),
    ]);
    setServices(s.data);
    setAddonPrices(a.data);
    setRushInput(a.data.rush_addon_cost_inr ?? "");
    setLegalInput(a.data.legal_consult_cost_inr ?? "");
    setLegalInc({ legal_consult_duration: a.data.legal_consult_duration ?? "", legal_consult_call_type: a.data.legal_consult_call_type ?? "", legal_consult_follow_up: a.data.legal_consult_follow_up ?? "" });
    setHistory(h.data);
  };
  useEffect(() => { load(); }, []);

  const saveSvc = async (s) => { await api.put(`/admin/services/${s.id}`, s); toast.success("Service updated"); load(); };

  const saveAddons = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/admin/addon-pricing", { rush_addon_cost_inr: rushInput === "" ? null : +rushInput, legal_consult_cost_inr: legalInput === "" ? null : +legalInput, ...legalInc });
      setAddonPrices(data);
      toast.success("Add-on pricing saved");
      load();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Save failed");
    } finally { setSaving(false); }
  };

  const fieldLabel = (f) => f === "draft_review_enabled" ? "Draft review switch" : f === "draft_review_bands" ? "Draft review prices" : f.startsWith("rush") ? "Rush Release" : f.startsWith("legal_consult_cost") || f.startsWith("legal_consult_credits") ? "Legal Consultation" : f.startsWith("legal_consult_") ? `Lawyer: ${f.replace("legal_consult_", "").replace("_", " ")}` : f.startsWith("legal") ? "Legal Consultation" : f;
  const dirty = String(addonPrices.rush_addon_cost_inr ?? "") !== String(rushInput) || String(addonPrices.legal_consult_cost_inr ?? "") !== String(legalInput) || Object.keys(legalInc).some(k => (addonPrices[k] ?? "") !== legalInc[k]);
  const NotSet = ({ id }) => <span className="text-xs font-bold px-2 py-1 rounded-full bg-amber-50 text-amber-700" data-testid={id}>Price not set — service hidden</span>;

  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Credit & Pricing Engine</h1>

      <CreditRatesCard />
      <MinInfluencersCard />
      <DraftReviewCard onSaved={() => load()} />

      <div className="mb-10">
        <h2 className="text-xl font-heading font-bold mb-4">Add-on Pricing</h2>
        <div className="grid md:grid-cols-2 gap-4">
          <div className="card p-5" data-testid="addon-pricing-rush-card">
            <div className="flex items-center gap-2 mb-2"><Zap className="w-4 h-4 text-orange-500" /><b className="font-heading">Rush Release</b>{addonPrices.rush_addon_cost_inr == null && <NotSet id="rush-not-set" />}</div>
            <div className="text-xs text-slate-500 mb-3">Rupee cost added to a campaign when the artist ticks rush delivery. Leave empty to hide the option.</div>
            <div className="flex items-center gap-2">₹<input type="number" min="0" value={rushInput} onChange={e => setRushInput(e.target.value)} className="input-field font-mono" data-testid="addon-pricing-rush-input" /><CreditsInline inr={rushInput} testid="rush-credits" /></div>
          </div>
          <div className="card p-5" data-testid="addon-pricing-legal-card">
            <div className="flex items-center gap-2 mb-2"><FileEdit className="w-4 h-4 text-pink-600" /><b className="font-heading">Legal Consultation</b>{addonPrices.legal_consult_cost_inr == null && <NotSet id="legal-not-set" />}</div>
            <div className="text-xs text-slate-500 mb-3">"Connect to a Lawyer" on Legal Resources and Our Services. Templates stay free. Leave empty to hide it.</div>
            <div className="flex items-center gap-2">₹<input type="number" min="0" value={legalInput} onChange={e => setLegalInput(e.target.value)} className="input-field font-mono" data-testid="addon-pricing-legal-input" /><span className="text-xs font-bold text-slate-600 whitespace-nowrap" data-testid="legal-credits">{String(addonPrices.legal_consult_cost_inr ?? "") === String(legalInput) && addonPrices.legal_consult_credits ? `= ${addonPrices.legal_consult_credits} credits to artists` : "Save to see artist credits"}</span></div>
            <div className="text-xs font-bold text-slate-500 uppercase mt-3">What's included — booking stays closed until all three are filled</div>
            {[["legal_consult_duration", "How long (e.g. 30 minutes)"], ["legal_consult_call_type", "Phone call or video call"], ["legal_consult_follow_up", "Follow-up (e.g. One follow-up included)"]].map(([k, ph]) => (
              <input key={k} className="input-field text-sm mt-1" placeholder={ph} value={legalInc[k]} onChange={e => setLegalInc({ ...legalInc, [k]: e.target.value })} data-testid={`addon-pricing-${k}`} />
            ))}
          </div>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <button
            onClick={saveAddons}
            disabled={!dirty || saving}
            className="btn-primary text-sm disabled:opacity-40"
            data-testid="addon-pricing-save-btn"
          >
            <Save className="w-4 h-4" /> {saving ? "Saving…" : "Save add-on prices"}
          </button>
          {dirty && <span className="text-xs text-amber-600 font-semibold">Unsaved changes</span>}
        </div>

        {/* Change history */}
        {history.length > 0 && (
          <div className="mt-6 card p-4">
            <div className="flex items-center gap-2 mb-3">
              <Clock className="w-4 h-4 text-slate-500" />
              <b className="font-heading text-sm">Change log</b>
              <span className="text-xs text-slate-400">Last {history.length} update{history.length === 1 ? "" : "s"}</span>
            </div>
            <ul className="space-y-1 text-xs text-slate-600 max-h-56 overflow-y-auto" data-testid="addon-pricing-history">
              {history.map(h => (
                <li key={h.id} className="flex flex-wrap items-center gap-2 py-1 border-b border-slate-50 last:border-0">
                  <span className="font-mono text-slate-400">{rel(h.changed_at)}</span>
                  <b>{fieldLabel(h.field)}</b>
                  <span className="text-slate-400">changed from</span>
                  <code className="px-1.5 py-0.5 rounded bg-slate-100 font-mono">{h.old_value ?? "—"}</code>
                  <span className="text-slate-400">to</span>
                  <code className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 font-mono">{h.new_value}</code>
                  <span className="text-slate-400">by</span>
                  <span className="font-semibold">{h.changed_by_name || h.changed_by_email}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div>
        <h2 className="text-xl font-heading font-bold mb-4">Services (Checkout Mode & Bonus Rules)</h2>
        <div className="space-y-2">
          {services.map(s => (
            <div key={s.id} className="card p-4 flex items-center justify-between gap-4">
              <div className="flex-1"><div className="font-heading font-bold">{s.name}</div><div className="text-xs text-slate-500">{s.category}</div></div>
              <select defaultValue={s.checkout_mode} onChange={e => saveSvc({...s, checkout_mode: e.target.value})} className="input-field w-40 text-xs py-1"><option value="direct_credit">Direct Credit</option><option value="request_call">Request Call</option></select>
              <label className="flex items-center gap-1 text-xs"><input type="checkbox" defaultChecked={s.bonus_allowed} onChange={e => saveSvc({...s, bonus_allowed: e.target.checked})} />Bonus OK</label>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
