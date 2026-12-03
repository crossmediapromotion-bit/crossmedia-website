import { useEffect, useState } from "react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { ShieldCheck, Clock, XCircle } from "lucide-react";

export default function Opportunities() {
  const { user } = useAuth();
  const [list, setList] = useState([]);
  useEffect(() => { api.get("/creator/opportunities").then(r => setList(r.data)).catch(() => {}); }, []);

  const status = user?.verification_status;
  if (status !== "verified") {
    return (
      <div className="p-8">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Open Opportunities</h1>
        <div className="card p-10 text-center" data-testid="creator-opps-gate">
          {status === "rejected" ? (
            <>
              <XCircle className="w-14 h-14 mx-auto text-red-500 mb-3" />
              <div className="text-xl font-heading font-bold text-slate-800 mb-1">Application not approved</div>
              <div className="text-sm text-slate-500 max-w-md mx-auto">Your creator application was reviewed but not approved at this time. Please contact <a href="mailto:info@crossmedianetworks.com" className="text-pink-600 hover:underline">info@crossmedianetworks.com</a> if you'd like to appeal.</div>
            </>
          ) : (
            <>
              <div className="w-14 h-14 mx-auto rounded-full bg-amber-100 flex items-center justify-center mb-3">
                <Clock className="w-7 h-7 text-amber-600" />
              </div>
              <div className="text-xl font-heading font-bold text-slate-800 mb-1">Waiting on verification</div>
              <div className="text-sm text-slate-500 max-w-md mx-auto">Our team reviews new creators within 24–48 hours. Once you're verified, opportunities from artists & labels will appear here — you'll also get notified.</div>
              <div className="mt-4 inline-flex items-center gap-2 text-xs font-bold text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-full">
                <ShieldCheck className="w-3.5 h-3.5" /> Verified creators get first access to briefs
              </div>
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Open Opportunities</h1>
      {list.length === 0 && <div className="card p-10 text-center text-slate-400">No active opportunities right now — check back soon.</div>}
      <div className="grid md:grid-cols-2 gap-4">
        {list.map(o => (
          <div key={o.id} className="card p-6" data-testid={`opp-card-${o.id}`}>
            <div className="font-heading font-bold">{o.title}</div>
            <div className="text-sm text-slate-500">{o.description}</div>
            <div className="mt-3 cm-gradient-text font-mono font-bold">₹{o.fee}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
