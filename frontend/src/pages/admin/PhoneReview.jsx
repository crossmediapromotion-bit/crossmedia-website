import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, Save } from "lucide-react";
import api from "@/lib/api";
import { PhoneE164Input, isValidE164, PHONE_ERROR } from "@/components/phone/PhoneInput";

const keyOf = (r) => `${r.collection}:${r.id}:${r.field}`;

function ReviewRow({ r, onDone }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const body = { collection: r.collection, id: r.id, field: r.field };
  const run = async (url, payload, msg) => {
    setBusy(true);
    try { await api.post(url, payload); toast.success(msg); onDone(keyOf(r)); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); setBusy(false); }
  };
  const save = () => (isValidE164(value) ? run("/admin/phone-review/fix", { ...body, value }, "Number corrected") : toast.error(PHONE_ERROR));
  return (
    <div className="card p-5 grid lg:grid-cols-[1fr_1fr_auto] gap-4 items-center" data-testid={`phone-review-${r.id}-${r.field}`}>
      <div className="min-w-0">
        <div className="font-heading font-bold text-slate-900 truncate">{r.name || "—"}</div>
        <div className="text-xs text-slate-500 truncate">{r.email || "No email"}</div>
        <div className="text-[11px] text-slate-400 mt-1">{r.record}{r.role ? ` · ${r.role}` : ""} · field <code>{r.field}</code></div>
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">Stored value</div>
        <code className="inline-block bg-slate-50 border border-[#EDEDF0] rounded-lg px-2 py-1 text-sm mb-2" data-testid={`phone-review-original-${r.id}-${r.field}`}>{JSON.stringify(r.value)}</code>
        <PhoneE164Input compact value="" onChange={setValue} testid={`phone-review-input-${r.id}-${r.field}`} placeholder="Correct number" />
      </div>
      <div className="flex lg:flex-col gap-2">
        <button disabled={busy || !value} onClick={save} className="btn-primary text-xs justify-center disabled:opacity-40" data-testid={`phone-review-save-${r.id}-${r.field}`}><Save className="w-3 h-3" /> Save fix</button>
        <button disabled={busy} onClick={() => run("/admin/phone-review/mark-ok", body, "Marked as correct")} className="btn-outline text-xs justify-center" data-testid={`phone-review-ok-${r.id}-${r.field}`}><CheckCircle2 className="w-3 h-3" /> Mark as correct</button>
      </div>
    </div>
  );
}

export default function AdminPhoneReview() {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get("/admin/phone-review").then(r => setRows(r.data)).catch(() => setRows([])); }, []);
  const drop = (k) => setRows(list => list.filter(r => keyOf(r) !== k));
  return (
    <div className="p-4 md:p-8 max-w-5xl">
      <h1 className="text-3xl font-heading font-extrabold mb-2">Phone Review</h1>
      <p className="text-slate-500 text-sm mb-6">Numbers the migration could not convert safely. Correct each one with the country picker, or mark it as correct. Fixed or marked numbers drop off this list.</p>
      {rows === null ? <div className="text-sm text-slate-400">Loading…</div> : (
        <>
          <div className="text-sm font-semibold text-pink-600 mb-3" data-testid="phone-review-count">{rows.length} number{rows.length === 1 ? "" : "s"} left to review</div>
          <div className="space-y-3">
            {rows.map(r => <ReviewRow key={keyOf(r)} r={r} onDone={drop} />)}
            {rows.length === 0 && <div className="card p-10 text-center text-slate-500" data-testid="phone-review-empty">All phone numbers are reviewed.</div>}
          </div>
        </>
      )}
    </div>
  );
}
