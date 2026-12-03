import { useEffect, useState } from "react";
import api from "@/lib/api";
export default function Requests() {
  const [list, setList] = useState([]);
  useEffect(() => { api.get("/enterprise/requests").then(r => setList(r.data)); }, []);
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">My Proposal Requests</h1>
      <div className="space-y-3">
        {list.map(p => (
          <div key={p.id} className="card p-5"><div className="flex justify-between items-start"><div><div className="font-heading font-bold">{p.requirement.slice(0,80)}</div><div className="text-xs text-slate-500 mt-1">{p.services_required} • Budget: {p.estimated_budget}</div></div><span className={`status-badge ${p.status}`}>{p.status}</span></div></div>
        ))}
        {list.length === 0 && <div className="card p-10 text-center text-slate-400">No requests yet</div>}
      </div>
    </div>
  );
}
