import { useMemo, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { X, Upload, FileDown, ArrowRight, CheckCircle2, AlertTriangle, RefreshCw } from "lucide-react";

const CATS = [
  { key: "model", label: "Model" },
  { key: "female_vocalist", label: "Female Vocalist" },
  { key: "male_vocalist", label: "Male Vocalist" },
  { key: "lyricist", label: "Lyricist" },
  { key: "music_director", label: "Music Director" },
];

const ACTION_META = {
  create: { label: "Create", cls: "bg-emerald-100 text-emerald-700" },
  update: { label: "Update", cls: "bg-blue-100 text-blue-700" },
  skip: { label: "Skip", cls: "bg-red-100 text-red-700" },
};

export default function BulkTalentImport({ onClose, onDone, initialCategory }) {
  const [category, setCategory] = useState(initialCategory && initialCategory !== "all" ? initialCategory : "model");
  const [step, setStep] = useState(1);   // 1: pick+upload, 2: preview, 3: done
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dedupe, setDedupe] = useState("skip");
  const [busy, setBusy] = useState(false);
  const [commitResult, setCommitResult] = useState(null);
  const fileRef = useRef(null);

  const summary = preview?.summary;
  const rows = preview?.rows || [];
  const invalidRows = useMemo(() => rows.filter(r => (r.errors || []).length), [rows]);

  const downloadTemplate = async () => {
    try {
      const res = await api.get(`/admin/talent/import-template?category=${category}`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = url; a.download = `talent-import-${category}.xlsx`; a.click();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed to download template"); }
  };

  const runPreview = async (newDedupe = dedupe) => {
    if (!file) return toast.error("Choose an Excel file first");
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const res = await api.post(`/admin/talent/import?category=${category}&dedupe_action=${newDedupe}&dry_run=true`,
        fd, { headers: { "Content-Type": "multipart/form-data" } });
      setPreview(res.data);
      setStep(2);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Preview failed");
    } finally { setBusy(false); }
  };

  const commit = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const res = await api.post(`/admin/talent/import?category=${category}&dedupe_action=${dedupe}&dry_run=false`,
        fd, { headers: { "Content-Type": "multipart/form-data" } });
      setCommitResult(res.data);
      setStep(3);
      onDone?.();
    } catch (err) { toast.error(err.response?.data?.detail || "Import failed"); }
    finally { setBusy(false); }
  };

  const downloadErrorReport = () => {
    const header = ["row_number", "name", "instagram", "action", "reason", "errors"];
    const lines = [header.join(",")];
    (preview?.rows || []).filter(r => r.action === "skip" || (r.errors || []).length).forEach(r => {
      const cells = [
        r.row_num,
        `"${(r.data?.name || "").replace(/"/g, '""')}"`,
        `"${(r.data?.instagram || "").replace(/"/g, '""')}"`,
        r.action,
        `"${(r.reason || "").replace(/"/g, '""')}"`,
        `"${(r.errors || []).join("; ").replace(/"/g, '""')}"`,
      ];
      lines.push(cells.join(","));
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `talent-import-errors-${category}.csv`; a.click();
  };

  const changeDedupe = async (v) => { setDedupe(v); if (file) await runPreview(v); };

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-5xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="bulk-talent-modal">
        <div className="flex justify-between items-start mb-4">
          <div>
            <div className="text-2xl font-heading font-extrabold">Bulk Import Talent</div>
            <div className="text-xs text-slate-500 mt-0.5">Upload an Excel file, review the preview, and commit. Photos & audio are added per profile after import.</div>
          </div>
          <button onClick={onClose} data-testid="bulk-close"><X className="w-5 h-5 text-slate-400 hover:text-slate-700" /></button>
        </div>

        {/* Stepper */}
        <div className="flex gap-2 items-center mb-6 text-xs">
          {["Pick file", "Preview & fix", "Commit"].map((label, i) => (
            <div key={i} className={`flex items-center gap-1 ${step > i + 1 ? "text-emerald-600" : step === i + 1 ? "text-pink-600" : "text-slate-400"}`}>
              <span className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${step > i + 1 ? "bg-emerald-100" : step === i + 1 ? "cm-gradient text-white" : "bg-slate-100"}`}>{step > i + 1 ? "✓" : i + 1}</span>
              <span className="font-semibold">{label}</span>
              {i < 2 && <ArrowRight className="w-3 h-3 mx-1 text-slate-300" />}
            </div>
          ))}
        </div>

        {step === 1 && (
          <div className="space-y-4" data-testid="bulk-step-1">
            <div>
              <div className="text-[11px] font-bold text-slate-500 uppercase mb-1">Category</div>
              <select value={category} onChange={e => setCategory(e.target.value)} className="input-field text-sm max-w-xs" data-testid="bulk-cat">
                {CATS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
              </select>
            </div>
            <div className="card p-4 flex flex-wrap items-center justify-between gap-3 bg-pink-50/30 border border-pink-100">
              <div className="text-sm">
                <div className="font-heading font-bold text-slate-900">1. Download the template</div>
                <div className="text-xs text-slate-500">Excel with the right columns for <b>{CATS.find(c => c.key === category)?.label}</b>. Delete the example row before uploading.</div>
              </div>
              <button onClick={downloadTemplate} className="btn-outline text-xs" data-testid="bulk-template"><FileDown className="w-3 h-3" /> Download template</button>
            </div>
            <div className="card p-4">
              <div className="font-heading font-bold text-slate-900 text-sm mb-1">2. Upload your filled Excel</div>
              <div className="text-xs text-slate-500 mb-3">.xlsx only, up to 5 MB. We'll show a preview before writing anything.</div>
              <input ref={fileRef} type="file" accept=".xlsx" onChange={e => setFile(e.target.files?.[0] || null)} className="text-sm" data-testid="bulk-file" />
              {file && <div className="text-xs text-slate-500 mt-2">Selected: <b>{file.name}</b> ({Math.round(file.size / 1024)} KB)</div>}
            </div>
            <div className="flex gap-2 pt-2">
              <button onClick={onClose} className="btn-outline flex-1">Cancel</button>
              <button onClick={() => runPreview()} disabled={!file || busy} className="btn-primary flex-1 disabled:opacity-40" data-testid="bulk-preview-btn">
                {busy ? "Parsing…" : "Preview import"} <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          </div>
        )}

        {step === 2 && preview && (
          <div className="space-y-4" data-testid="bulk-step-2">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2" data-testid="bulk-summary">
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Total rows</div><div className="text-2xl font-mono font-extrabold">{summary.total}</div></div>
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Create</div><div className="text-2xl font-mono font-extrabold text-emerald-600">{summary.will_create}</div></div>
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Update</div><div className="text-2xl font-mono font-extrabold text-blue-600">{summary.will_update}</div></div>
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Skip</div><div className="text-2xl font-mono font-extrabold text-red-500">{summary.will_skip}</div></div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-slate-500 space-x-3">
                <span>Invalid rows: <b>{summary.invalid}</b></span>
                <span>Duplicates in file: <b>{summary.duplicates_in_file}</b></span>
                <span>Duplicates in DB: <b>{summary.duplicates_in_db}</b></span>
                <span>Will be Inactive (no consent): <b>{summary.inactive_no_consent}</b></span>
              </div>
              <div className="flex items-center gap-2">
                {invalidRows.length > 0 && (
                  <button onClick={downloadErrorReport} className="btn-outline text-xs" data-testid="bulk-err-report"><FileDown className="w-3 h-3" /> Error report CSV</button>
                )}
              </div>
            </div>

            <div className="card p-3">
              <div className="text-[11px] font-bold text-slate-500 uppercase mb-1">On duplicate Instagram handle within {CATS.find(c => c.key === category)?.label}</div>
              <div className="flex flex-wrap gap-2">
                <button onClick={() => changeDedupe("skip")} className={`chip text-xs ${dedupe === "skip" ? "active" : ""}`} data-testid="bulk-dedupe-skip">Skip duplicates</button>
                <button onClick={() => changeDedupe("update")} className={`chip text-xs ${dedupe === "update" ? "active" : ""}`} data-testid="bulk-dedupe-update">Update existing</button>
              </div>
            </div>

            <div className="card overflow-x-auto max-h-[42vh]" data-testid="bulk-rows">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-slate-50 text-slate-500 z-10">
                  <tr><th className="px-3 py-2 text-left">#</th><th className="text-left">Name</th><th className="text-left">Instagram</th><th className="text-left">City</th><th className="text-left">Consent</th><th className="text-left">18+</th><th className="text-left">Action</th><th className="text-left">Note</th></tr>
                </thead>
                <tbody>
                  {rows.map(r => (
                    <tr key={r.row_num} className="border-t border-slate-100" data-testid={`bulk-row-${r.row_num}`}>
                      <td className="px-3 py-2 font-mono text-slate-400">{r.row_num}</td>
                      <td>{r.data?.name || <span className="text-red-500">—</span>}</td>
                      <td className="font-mono">{r.data?.instagram || <span className="text-red-500">—</span>}</td>
                      <td>{r.data?.city || "—"}</td>
                      <td>{r.data?.consent_listed ? "✓" : <span className="text-red-500">✗</span>}</td>
                      <td>{r.data?.consent_18plus ? "✓" : <span className="text-red-500">✗</span>}</td>
                      <td><span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${ACTION_META[r.action]?.cls}`}>{ACTION_META[r.action]?.label || r.action}{r.will_be_inactive && r.action !== "skip" ? " · Inactive" : ""}</span></td>
                      <td className="text-slate-500">{r.reason || ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {summary.inactive_no_consent > 0 && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span><b>{summary.inactive_no_consent}</b> row(s) missing consent or 18+ will be imported as <b>Inactive</b> — they won't go live until an admin ticks both consents on the profile.</span>
              </div>
            )}

            <div className="flex gap-2 pt-2">
              <button onClick={() => { setStep(1); setPreview(null); }} className="btn-outline flex-1"><RefreshCw className="w-3 h-3" /> Back</button>
              <button onClick={commit} disabled={busy || (summary.will_create + summary.will_update) === 0} className="btn-primary flex-1 disabled:opacity-40" data-testid="bulk-commit">
                {busy ? "Importing…" : `Commit — import ${summary.will_create + summary.will_update} row(s)`}
              </button>
            </div>
          </div>
        )}

        {step === 3 && commitResult && (
          <div className="space-y-4 text-center" data-testid="bulk-step-3">
            <div className="w-16 h-16 mx-auto rounded-full bg-emerald-100 flex items-center justify-center">
              <CheckCircle2 className="w-8 h-8 text-emerald-600" />
            </div>
            <div className="text-2xl font-heading font-extrabold">Import complete</div>
            <div className="grid grid-cols-3 gap-3 max-w-md mx-auto text-left">
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Created</div><div className="text-2xl font-mono font-extrabold text-emerald-600">{commitResult.created}</div></div>
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Updated</div><div className="text-2xl font-mono font-extrabold text-blue-600">{commitResult.updated}</div></div>
              <div className="card p-3"><div className="text-[10px] text-slate-500 uppercase tracking-widest">Skipped</div><div className="text-2xl font-mono font-extrabold text-slate-500">{commitResult.summary.will_skip}</div></div>
            </div>
            {commitResult.summary.inactive_no_consent > 0 && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 max-w-md mx-auto">
                {commitResult.summary.inactive_no_consent} profile(s) imported as Inactive because consent / 18+ was missing. Tick both on each profile to go live.
              </div>
            )}
            <button onClick={onClose} className="btn-primary" data-testid="bulk-done">Done</button>
          </div>
        )}
      </div>
    </div>
  );
}
