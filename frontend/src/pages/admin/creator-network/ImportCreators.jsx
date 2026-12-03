import { useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

export async function downloadFile(path, name) {
  try {
    const { data } = await api.get(path, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(data); a.download = name; a.click(); URL.revokeObjectURL(a.href);
  } catch { toast.error("Download failed"); }
}

function Preview({ p, onConfirm, busy }) {
  return (
    <div className="space-y-3 text-sm" data-testid="import-preview">
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="rounded-xl border border-[#EDEDF0] p-3"><div className="text-2xl font-bold" data-testid="import-to-create">{p.to_create}</div><div className="text-xs text-slate-500">will be created ({p.no_photo} with no photo)</div></div>
        <div className="rounded-xl border border-[#EDEDF0] p-3"><div className="text-2xl font-bold" data-testid="import-dups">{p.duplicates.length}</div><div className="text-xs text-slate-500">duplicates — skipped</div></div>
        <div className="rounded-xl border border-[#EDEDF0] p-3"><div className="text-2xl font-bold text-red-600" data-testid="import-errors">{p.errors.length}</div><div className="text-xs text-slate-500">rows with errors</div></div>
      </div>
      {p.errors.length > 0 && <div><div className="font-bold text-red-600 mb-1">Errors</div><ul className="text-xs space-y-0.5 max-h-32 overflow-y-auto">{p.errors.map(e => <li key={e.row}>Row {e.row}{e.name ? ` (${e.name})` : ""}: {e.errors.join("; ")}</li>)}</ul></div>}
      {p.duplicates.length > 0 && <div><div className="font-bold text-slate-700 mb-1">Duplicates (skipped, not overwritten)</div><ul className="text-xs space-y-0.5 max-h-32 overflow-y-auto">{p.duplicates.map(d => <li key={d.row}>Row {d.row} {d.name} — {d.reason}</li>)}</ul></div>}
      {p.photo_errors.length > 0 && <div className="text-xs text-amber-700">Photos not used: {p.photo_errors.join("; ")}</div>}
      <div><div className="font-bold text-slate-700 mb-1">First {Math.min(10, p.sample.length)} rows as they will be saved</div>
        <div className="overflow-x-auto"><table className="w-full text-xs"><thead><tr className="text-left text-slate-500"><th className="pr-2">Row</th><th className="pr-2">Name</th><th className="pr-2">Phone</th><th className="pr-2">Instagram</th><th className="pr-2">Followers</th><th className="pr-2">Makes</th><th>Photo</th></tr></thead>
          <tbody>{p.sample.map(s => <tr key={s.row} className="border-t border-[#EDEDF0]"><td className="pr-2">{s.row}</td><td className="pr-2">{s.name}</td><td className="pr-2">{s.phone}</td><td className="pr-2">@{s.instagram}</td><td className="pr-2">{s.follower_count ?? s.follower_range}</td><td className="pr-2">{s.category}</td><td>{s.no_photo ? <span className="text-amber-700">No photo</span> : "✓"}</td></tr>)}</tbody></table></div>
      </div>
      <button type="button" disabled={busy || !p.to_create} onClick={onConfirm} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="import-confirm">{busy ? "Importing…" : `Confirm — create ${p.to_create} creators`}</button>
    </div>
  );
}

export function ImportCreators({ onDone }) {
  const [file, setFile] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [p, setP] = useState(null);
  const [busy, setBusy] = useState(false);
  const preview = async () => {
    if (!file) return toast.error("Choose a CSV or XLSX file");
    setBusy(true);
    try { const fd = new FormData(); fd.append("file", file); photos.forEach(ph => fd.append("photos", ph)); const { data } = await api.post("/admin/creators/import/preview", fd); setP(data); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not read the file"); } finally { setBusy(false); }
  };
  const confirm = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/admin/creators/import/${p.id}/confirm`); toast.success(`Created ${data.created} creators. Skipped ${data.skipped.length}.`); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Import failed"); } finally { setBusy(false); }
  };
  if (p) return <Preview p={p} onConfirm={confirm} busy={busy} />;
  return (
    <div className="space-y-4 text-sm" data-testid="import-step-files">
      <button type="button" onClick={() => downloadFile("/admin/creators/import/template.csv", "creator-import-template.csv")} className="text-pink-700 font-bold hover:underline text-xs" data-testid="import-template">Download template</button>
      <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">1. Spreadsheet (CSV or XLSX)</div><input type="file" accept=".csv,.xlsx" onChange={e => setFile(e.target.files?.[0] || null)} data-testid="import-file" /></label>
      <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">2. Photos (optional) — matched to rows by photo_filename</div><input type="file" multiple accept=".jpg,.jpeg,.png,.webp,.heic,.heif" onChange={e => setPhotos([...(e.target.files || [])])} data-testid="import-photos" />{photos.length > 0 && <span className="text-xs text-slate-500 ml-2">{photos.length} selected</span>}</label>
      <p className="text-xs text-slate-500">Nothing is saved until you check the preview and click Confirm.</p>
      <button type="button" disabled={busy} onClick={preview} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="import-preview-btn">{busy ? "Checking…" : "Preview import"}</button>
    </div>
  );
}
