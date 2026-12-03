import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { FileText, Plus } from "lucide-react";

export default function AdminTalentTerms() {
  const [versions, setVersions] = useState([]);
  const [draft, setDraft] = useState("");
  const [showNew, setShowNew] = useState(false);
  const load = () => api.get("/admin/talent-terms").then(r => setVersions(r.data));
  useEffect(() => { load(); }, []);

  const create = async () => {
    if (draft.trim().length < 100) return toast.error("Terms text too short");
    try {
      await api.post("/admin/talent-terms", { text: draft });
      toast.success("New version is now active");
      setDraft(""); setShowNew(false); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  return (
    <div className="p-8 max-w-4xl">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">Talent Directory Terms</h1>
      <p className="text-slate-500 mb-6">Every version of the consent text, dated. The active version is what artists see and accept.</p>

      <button onClick={() => setShowNew(v => !v)} className="btn-outline text-sm mb-6" data-testid="terms-new-btn"><Plus className="w-4 h-4" /> New version</button>
      {showNew && (
        <div className="card p-5 mb-6">
          <textarea rows={14} className="input-field font-mono text-xs" value={draft} onChange={e => setDraft(e.target.value)} placeholder="Paste the new terms text…" data-testid="terms-new-text" />
          <button onClick={create} className="btn-primary text-sm mt-3" data-testid="terms-new-save">Publish as new active version</button>
          <p className="text-[11px] text-slate-400 mt-2">Publishing a new version deactivates the previous one. Past acceptances keep pointing at their original version.</p>
        </div>
      )}

      <div className="space-y-4">
        {versions.map(v => (
          <div key={v.id} className="card p-5" data-testid={`terms-version-${v.version}`}>
            <div className="flex items-center gap-3 mb-2">
              <FileText className="w-4 h-4 text-slate-400" />
              <span className="font-heading font-bold text-slate-900">{v.version}</span>
              {v.active && <span className="text-[10px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">Active</span>}
              <span className="text-xs text-slate-400">{v.created_at ? new Date(v.created_at).toLocaleString() : ""}</span>
            </div>
            <pre className="whitespace-pre-wrap text-xs text-slate-600 bg-slate-50 rounded-lg p-3 max-h-64 overflow-y-auto">{v.text}</pre>
          </div>
        ))}
      </div>
    </div>
  );
}
