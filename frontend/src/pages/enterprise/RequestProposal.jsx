import { useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import api from "@/lib/api";
import { toast } from "sonner";
import { LeaveGuard } from "@/components/nav/LeaveGuard";
import { PhoneE164Input, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";

const blank = (user) => ({ company_name: user?.company_name || user?.artist_label_name || "", contact_person: user?.name || "", phone: user?.phone || "", whatsapp: "", email: user?.email || "", requirement: "", num_artists: "", estimated_budget: "", timeline: "", services_required: "", additional_details: "" });

export function MyProposals({ reloadKey = 0 }) {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/proposals/mine").then(r => setRows(r.data)).catch(() => {}); }, [reloadKey]);
  return (
    <div data-testid="my-proposals">
      <h2 className="text-xl font-heading font-bold text-slate-900 mb-3">My Proposals</h2>
      <div className="space-y-2">
        {rows.map(p => (
          <div key={p.id} className="card p-4 flex items-center justify-between gap-3 flex-wrap" data-testid={`proposal-${p.id}`}>
            <div className="min-w-0"><div className="font-heading font-bold truncate">{p.company_name}</div><div className="text-xs text-slate-500 line-clamp-1">{p.requirement}</div></div>
            <div className="text-xs text-slate-500">{new Date(p.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</div>
            <span className={`status-badge ${p.status}`}>{p.status}</span>
          </div>
        ))}
        {rows.length === 0 && <div className="card p-8 text-center text-sm text-slate-400">No proposals yet.</div>}
      </div>
    </div>
  );
}

export default function RequestProposal({ embedded = false, onSent }) {
  const { user } = useAuth();
  const [f, setF] = useState(() => blank(user));
  const [k, setK] = useState(0);
  const submit = async (e) => {
    e.preventDefault();
    if (!isValidE164(f.phone)) return toast.error(phoneErrorFor(f.phone));
    try {
      await api.post(embedded ? "/proposals/mine" : "/proposals", f);
      toast.success("Proposal request submitted! Our team will reach out.");
      setF(blank(user)); setK(x => x + 1); onSent?.();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const set = (key, v) => setF(p => ({ ...p, [key]: v }));
  return (
    <div className={embedded ? "max-w-2xl" : "p-8 max-w-2xl"}>
      <LeaveGuard when={!!(f.requirement || f.whatsapp || f.num_artists || f.estimated_budget || f.timeline || f.services_required || f.additional_details)} />
      <h1 className={`${embedded ? "text-2xl" : "text-3xl"} font-heading font-extrabold text-slate-900 mb-4`}>Request a Proposal</h1>
      <form onSubmit={submit} className="card p-6 space-y-3" data-testid="proposal-form">
        <input required placeholder="Company Name" className="input-field" value={f.company_name} onChange={e => set("company_name", e.target.value)} data-testid="proposal-company" />
        <input required placeholder="Contact Person" className="input-field" value={f.contact_person} onChange={e => set("contact_person", e.target.value)} />
        <PhoneE164Input key={`p${k}`} required value={f.phone} onChange={v => set("phone", v)} testid="proposal-phone" placeholder="Phone" />
        <input required type="email" placeholder="Email" className="input-field" value={f.email} onChange={e => set("email", e.target.value)} />
        <textarea required placeholder="Requirement" rows={3} className="input-field" value={f.requirement} onChange={e => set("requirement", e.target.value)} data-testid="proposal-requirement" />
        <div className="grid grid-cols-2 gap-2">
          <input placeholder="Number of Artists / Projects" className="input-field" value={f.num_artists} onChange={e => set("num_artists", e.target.value)} />
          <input placeholder="Estimated Budget" className="input-field" value={f.estimated_budget} onChange={e => set("estimated_budget", e.target.value)} />
        </div>
        <input placeholder="Timeline" className="input-field" value={f.timeline} onChange={e => set("timeline", e.target.value)} />
        <input placeholder="Services Required" className="input-field" value={f.services_required} onChange={e => set("services_required", e.target.value)} />
        <textarea placeholder="Additional Details" rows={3} className="input-field" value={f.additional_details} onChange={e => set("additional_details", e.target.value)} />
        <button type="submit" className="btn-primary w-full justify-center" data-testid="proposal-submit">Submit Proposal Request</button>
      </form>
    </div>
  );
}
