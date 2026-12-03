import { useEffect, useState } from "react";
import api from "@/lib/api";
export default function AdminRequests() {
  const [calls, setCalls] = useState([]);
  const [proposals, setProposals] = useState([]);
  useEffect(() => { api.get("/admin/call-requests").then(r => setCalls(Array.isArray(r.data) ? r.data : (r.data?.items || []))); api.get("/admin/proposals").then(r => setProposals(r.data)); }, []);
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Call Requests & Proposals</h1>
      <div className="grid md:grid-cols-2 gap-4">
        <div>
          <h3 className="font-heading font-bold mb-3">Call Requests ({calls.length})</h3>
          <div className="space-y-2">{calls.map(c => (<div key={c.id} className="card p-4"><div className="font-heading font-bold text-sm">{c.name} • {c.service_name}</div><div className="text-xs text-slate-500">{c.email} • {c.phone}</div>{c.message && <div className="text-xs text-slate-600 mt-1">{c.message}</div>}</div>))}</div>
        </div>
        <div>
          <h3 className="font-heading font-bold mb-3">Enterprise Proposals ({proposals.length})</h3>
          <div className="space-y-2">{proposals.map(p => (<div key={p.id} className="card p-4"><div className="font-heading font-bold text-sm">{p.company_name}</div><div className="text-xs text-slate-500">{p.contact_person} • {p.email}</div><div className="text-xs text-slate-600 mt-1 line-clamp-2">{p.requirement}</div><div className="text-xs mt-1 text-pink-600 font-semibold">Budget: {p.estimated_budget} • {p.timeline}</div></div>))}</div>
        </div>
      </div>
    </div>
  );
}
