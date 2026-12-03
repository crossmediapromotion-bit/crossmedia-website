import { useEffect, useState } from "react";
import api from "@/lib/api";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { toast } from "sonner";
import { PhoneDisplay } from "@/components/phone/PhoneInput";
import { CheckCircle2, XCircle, ShieldCheck, Clock, Mail, Phone, Instagram, MapPin, Loader2 } from "lucide-react";

const rel = (iso) => {
  if (!iso) return "";
  const d = new Date(iso); if (isNaN(d)) return "";
  const s = Math.floor((Date.now() - d.getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 2592000) return `${Math.floor(s / 86400)}d ago`;
  return d.toLocaleDateString();
};

export default function CreatorVerification() {
  const [list, setList] = useState([]);
  const [counts, setCounts] = useState({ pending: 0, verified: 0, rejected: 0 });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(null);
  const [filter, setFilter] = useState("pending");

  const load = async () => {
    setLoading(true);
    try {
      const [a, b] = await Promise.all([
        api.get("/admin/creators/pending"),
        api.get("/admin/creators/counts"),
      ]);
      setList(a.data);
      setCounts(b.data);
    } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const verify = async (u) => {
    if (!confirm(`Verify ${u.name}? They'll immediately get access to opportunities.`)) return;
    setBusy(u.id);
    try {
      await api.post(`/admin/creators/${u.id}/verify`);
      toast.success(`${u.name} verified`);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Verify failed"); }
    finally { setBusy(null); }
  };

  const reject = async (u) => {
    const reason = prompt(`Reject ${u.name}? Optional reason:`, "");
    if (reason === null) return;
    setBusy(u.id);
    try {
      await api.post(`/admin/creators/${u.id}/reject`, { reason });
      toast.success(`${u.name} rejected`);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Reject failed"); }
    finally { setBusy(null); }
  };

  const visible = list.filter(u => filter === "all" ? true : u.verification_status === filter);

  return (
    <div className="p-8">
      <div className="flex items-start justify-between mb-6 flex-wrap gap-4">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900 flex items-center gap-2">
            <ShieldCheck className="w-7 h-7 text-pink-600" />
            Creator Verification
          </h1>
          <p className="text-slate-500 text-sm mt-1">Review new creator signups before they can see opportunities. Verified creators are auto-unlocked; rejected creators are hidden from the marketplace.</p>
        </div>
        <div className="flex gap-3">
          <div className="card px-4 py-3" data-testid="cv-count-pending">
            <div className="text-xs text-slate-500 font-bold uppercase tracking-widest">Pending</div>
            <div className="text-2xl font-heading font-extrabold text-amber-600 font-mono">{counts.pending}</div>
          </div>
          <div className="card px-4 py-3" data-testid="cv-count-verified">
            <div className="text-xs text-slate-500 font-bold uppercase tracking-widest">Verified</div>
            <div className="text-2xl font-heading font-extrabold text-emerald-600 font-mono">{counts.verified}</div>
          </div>
          <div className="card px-4 py-3" data-testid="cv-count-rejected">
            <div className="text-xs text-slate-500 font-bold uppercase tracking-widest">Rejected</div>
            <div className="text-2xl font-heading font-extrabold text-red-500 font-mono">{counts.rejected}</div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-4">
        {[
          ["pending", "Pending Review"],
          ["rejected", "Rejected"],
          ["all", "All (pending + rejected)"],
        ].map(([v, l]) => (
          <button key={v} onClick={() => setFilter(v)} className={`chip ${filter === v ? "active" : ""}`} data-testid={`cv-filter-${v}`}>{l}</button>
        ))}
      </div>

      {loading && <div className="card p-10 text-center text-slate-400"><Loader2 className="w-6 h-6 animate-spin inline" /></div>}

      {!loading && visible.length === 0 && (
        <div className="card p-16 text-center" data-testid="cv-empty">
          <CheckCircle2 className="w-12 h-12 mx-auto text-emerald-500 mb-3" />
          <div className="text-lg font-heading font-bold text-slate-700">Inbox zero</div>
          <div className="text-sm text-slate-400 mt-1">No creators to review right now.</div>
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        {visible.map(u => (
          <div key={u.id} className="card p-5" data-testid={`cv-card-${u.id}`}>
            <div className="flex items-start gap-3 mb-3">
              <CreatorAvatar name={u.name || u.email} src={u.profile_photo} size={48} />
              <div className="flex-1 min-w-0">
                <div className="font-heading font-bold text-slate-900 truncate">{u.name || "(no name)"}</div>
                <div className="text-xs text-slate-500">Signed up {rel(u.created_at)}</div>
              </div>
              {u.verification_status === "pending" && <span className="text-xs px-2 py-1 rounded-full bg-amber-100 text-amber-700 font-bold flex items-center gap-1"><Clock className="w-3 h-3" />Pending</span>}
              {u.verification_status === "rejected" && <span className="text-xs px-2 py-1 rounded-full bg-red-100 text-red-600 font-bold">Rejected</span>}
            </div>

            <div className="space-y-1.5 text-sm text-slate-600 mb-4">
              <div className="flex items-center gap-2 truncate"><Mail className="w-3.5 h-3.5 text-slate-400 shrink-0" />{u.email}</div>
              {u.phone && <div className="flex items-center gap-2"><Phone className="w-3.5 h-3.5 text-slate-400 shrink-0" /><PhoneDisplay value={u.phone} /></div>}
              {u.instagram && (
                <div className="flex items-center gap-2">
                  <Instagram className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  <a href={u.instagram.startsWith("http") ? u.instagram : `https://instagram.com/${String(u.instagram).replace(/^@/, "")}`} target="_blank" rel="noreferrer" className="text-pink-600 hover:underline truncate">
                    {u.instagram}
                  </a>
                </div>
              )}
              {u.location && <div className="flex items-center gap-2"><MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />{u.location}</div>}
              {u.category && <div className="flex items-center gap-2 text-xs"><span className="badge-accent">{u.category}</span></div>}
              {u.rejection_reason && <div className="text-xs text-red-600 mt-2 border-l-2 border-red-300 pl-2">Rejection: {u.rejection_reason}</div>}
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => verify(u)}
                disabled={busy === u.id}
                className="btn-primary text-xs flex-1"
                data-testid={`cv-verify-${u.id}`}
              >
                <CheckCircle2 className="w-4 h-4" /> Verify
              </button>
              {u.verification_status !== "rejected" && (
                <button
                  onClick={() => reject(u)}
                  disabled={busy === u.id}
                  className="btn-outline text-xs flex-1"
                  data-testid={`cv-reject-${u.id}`}
                >
                  <XCircle className="w-4 h-4" /> Reject
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
