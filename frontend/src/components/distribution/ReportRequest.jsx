import { useState } from "react";
import { toast } from "sonner";
import { Download } from "lucide-react";
import api from "@/lib/api";

const fmt = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

async function download(r) {
  try {
    const res = await api.get(`/artist/distribution/report-requests/${r.id}/file`, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = r.file_name || "report"; a.click(); URL.revokeObjectURL(a.href);
  } catch { toast.error("Could not download the report"); }
}

export function ReportRequest({ rid, st, months = 3, onChange }) {
  const [busy, setBusy] = useState(false);
  if (!st) return null;
  const request = async () => {
    if (busy) return;
    setBusy(true);
    try { await api.post(`/artist/distribution/requests/${rid}/report-request`); toast.success("Report requested — our team will prepare it"); onChange(); }
    catch (e) { toast.error(e.response?.data?.detail || "Could not request a report"); }
    setBusy(false);
  };
  const label = st.state === "available" ? "Request report"
    : st.state === "requested" ? "Report requested"
    : st.state === "locked" ? `Request report — available from ${fmt(st.available_from)}`
    : `Request report — available ${months} months after your song goes live`;
  return (
    <div className="mt-4 pt-4 border-t border-slate-100" data-testid={`dist-report-${rid}`}>
      <button onClick={request} disabled={st.state !== "available" || busy} className="btn-outline text-xs disabled:opacity-50 disabled:cursor-not-allowed" data-testid={`dist-report-btn-${rid}`}>{label}</button>
      <p className="text-xs text-slate-500 mt-2" data-testid={`dist-report-note-${rid}`}>Streaming platforms report data with a delay. Reports for distributed songs are generated {months} months after release.</p>
      {st.reports.length > 0 && (
        <div className="mt-3 space-y-1">
          {st.reports.map(r => (
            <button key={r.id} onClick={() => download(r)} className="flex items-center gap-2 text-sm text-pink-600 font-semibold" data-testid={`dist-report-file-${r.id}`}>
              <Download className="w-4 h-4" /> Report delivered {new Date(r.delivered_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
