import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/dates";

export async function downloadFile(url, name) {
  const r = await api.get(url, { responseType: "blob" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

export function BundleSheet({ bundle, canEdit, onSaved }) {
  const [res, setRes] = useState(null);
  const [hist, setHist] = useState([]);
  const inp = useRef(null);
  const loadHist = () => api.get(`/admin/pages-packages/${bundle.id}/sheets`).then(r => setHist(r.data)).catch(() => {});
  useEffect(() => { loadHist(); }, [bundle.id]); // eslint-disable-line
  const upload = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    try { const { data } = await api.post(`/admin/pages-packages/${bundle.id}/sheet`, fd); setRes(data); toast.success(`${data.rows_read} rows read`); loadHist(); onSaved?.(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Upload failed"); }
    if (inp.current) inp.current.value = "";
  };
  const cur = hist.find(h => h.status === "active");
  return (
    <div className="space-y-2" data-testid="bundle-sheet">
      <div className="text-sm font-bold text-slate-700">Pages sheet <span className="font-normal text-slate-400">— artists see it only after they buy this bundle</span></div>
      <div className="flex flex-wrap items-center gap-3">
        {canEdit && <label className="btn-outline text-xs cursor-pointer" data-testid="sheet-upload-label"><Upload className="w-3.5 h-3.5" />{cur ? "Replace Excel sheet" : "Upload Excel sheet"}<input ref={inp} type="file" accept=".xlsx" className="hidden" onChange={e => e.target.files[0] && upload(e.target.files[0])} data-testid="sheet-upload-input" /></label>}
        <button type="button" onClick={() => downloadFile("/admin/pages-packages/sample-sheet", "pages-bundle-sample.xlsx")} className="text-xs font-semibold text-pink-600 inline-flex items-center gap-1" data-testid="sheet-sample-download"><Download className="w-3.5 h-3.5" />Sample sheet</button>
        <span className="text-xs text-slate-500" data-testid="sheet-current-count">{cur ? `Current sheet: ${cur.rows.length} rows · ${cur.filename}` : "No sheet yet"}</span>
      </div>
      {res && (
        <div className="rounded-xl border border-[#EDEDF0] p-3 text-sm" data-testid="sheet-result">
          <div className="font-bold text-slate-800" data-testid="sheet-result-summary">{res.rows_read} row{res.rows_read === 1 ? "" : "s"} read · columns: {res.headers.join(", ")}</div>
          {res.issues.length > 0 ? (
            <ul className="mt-1 text-xs text-amber-800 space-y-0.5" data-testid="sheet-issues">{res.issues.map((x, i) => <li key={i}>Row {x.row}: {x.reason}</li>)}</ul>
          ) : <div className="text-xs text-emerald-700 mt-1">Everything was read.</div>}
        </div>
      )}
      {hist.length > 0 && (
        <div className="text-xs text-slate-500 space-y-1" data-testid="sheet-history">
          {hist.map(h => <div key={h.id} className="flex items-center gap-2"><FileSpreadsheet className="w-3.5 h-3.5" /><button type="button" className="underline" onClick={() => downloadFile(`/admin/pages-packages/${bundle.id}/sheets/${h.id}/file`, h.filename)} data-testid={`sheet-history-${h.id}`}>{h.filename}</button> · {h.rows.length} rows · {fmtDate(h.committed_at || h.uploaded_at)} · {h.status === "active" ? "current" : "replaced"}</div>)}
        </div>
      )}
    </div>
  );
}
