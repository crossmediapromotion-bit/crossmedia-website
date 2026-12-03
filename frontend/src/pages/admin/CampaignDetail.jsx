import { useEffect, useState } from "react";
import { RecordHistory } from "@/components/admin/RecordHistory";
import { useParams, Link } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";
import { BackLink } from "@/components/nav/BackLink";
import { ExternalLink, Check, X, FileEdit } from "lucide-react";

const STATUSES = ["Awaiting Brief", "Draft", "Scheduled", "Posted", "Verified", "Completed"];

export default function AdminCampaignDetail() {
  const { cid } = useParams();
  const [camp, setCamp] = useState(null);
  const [draftForm, setDraftForm] = useState({ open: null, file_url: "", poster_url: "", note: "", uploading: false, progress: 0 });

  const load = () => api.get(`/campaigns/${cid}`).then(r => setCamp(r.data)).catch(() => setCamp(false));
  useEffect(() => { load(); }, [cid]);

  const updateDelivery = async (did, patch) => {
    try { await api.post(`/admin/campaigns/${cid}/delivery/${did}/update`, patch); toast.success("Delivery updated"); load(); }
    catch { toast.error("Failed"); }
  };
  const uploadDraftFile = async (file) => {
    if (!file) return;
    if (file.size > 250 * 1024 * 1024) { toast.error("Max 250 MB"); return; }
    if (!/\.(mp4|webm|mov|m4v)$/i.test(file.name)) { toast.error("MP4/WEBM/MOV/M4V only"); return; }
    setDraftForm(v => ({ ...v, uploading: true, progress: 0 }));
    const fd = new FormData(); fd.append("file", file);
    const token = localStorage.getItem("cm_token");
    const backend = process.env.REACT_APP_BACKEND_URL;
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${backend}/api/admin/upload/video`);
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) setDraftForm(v => ({...v, progress: Math.round(100 * e.loaded / e.total)})); };
    xhr.onload = () => {
      setDraftForm(v => ({...v, uploading: false, progress: 0}));
      if (xhr.status < 300) {
        const d = JSON.parse(xhr.responseText);
        setDraftForm(v => ({...v, file_url: `${backend}${d.url}`, poster_url: d.poster_url ? `${backend}${d.poster_url}` : "" }));
        toast.success(d.poster_url ? "Uploaded + poster auto-generated" : "Uploaded");
      } else toast.error("Upload failed");
    };
    xhr.onerror = () => { setDraftForm(v => ({...v, uploading: false})); toast.error("Network error"); };
    xhr.send(fd);
  };
  const uploadDraft = async (did) => {
    if (!draftForm.file_url) return toast.error("Please upload or paste a file URL first");
    try {
      await api.post(`/admin/campaigns/${cid}/drafts`, { delivery_id: did, file_url: draftForm.file_url, poster_url: draftForm.poster_url || null, note: draftForm.note });
      toast.success("Draft uploaded"); setDraftForm({ open: null, file_url: "", poster_url: "", note: "", uploading: false, progress: 0 }); load();
    } catch { toast.error("Upload failed"); }
  };
  const setStatus = async (status) => {
    await api.post(`/admin/campaigns/${cid}/status`, { status }); toast.success("Status updated"); load();
  };

  if (camp === false) return <div className="p-8"><BackLink to="/admin/campaigns" label="Campaigns" /><div className="text-slate-500" data-testid="campaign-not-found">This campaign could not be found.</div></div>;
  if (!camp) return <div className="p-8 text-slate-400">Loading…</div>;

  const draftsByDelivery = (camp.drafts || []).reduce((a, d) => { (a[d.delivery_id] = a[d.delivery_id] || []).push(d); return a; }, {});

  return (
    <div className="p-8">
      <BackLink to="/admin/campaigns" label="Campaigns" />
      <div className="flex justify-between items-start mb-6">
        <div><h1 className="text-3xl font-heading font-extrabold">{camp.brief?.song_name}</h1><div className="text-slate-500">{camp.artist_name} • {camp.brief?.genre} • {camp.total_credits} credits</div></div>
        <select value={camp.status} onChange={e => setStatus(e.target.value)} className="input-field w-auto text-sm" data-testid="admin-camp-detail-status">
          {["pending_review","approved","in_progress","completed","cancelled"].map(s => <option key={s}>{s}</option>)}
        </select>
      </div>
      <div className="mb-6"><RecordHistory ids={[camp.id]} title="Who did what on this campaign" /></div>

      <div className="card p-5 mb-6">
        <h3 className="font-heading font-bold mb-3">Campaign Brief</h3>
        <div className="grid md:grid-cols-2 gap-3 text-sm">
          <div><span className="text-slate-500">Song: </span><b>{camp.brief?.song_name}</b></div>
          <div><span className="text-slate-500">Genre: </span><b>{camp.brief?.genre}</b></div>
          <div><span className="text-slate-500">Artist Handle: </span><b>{camp.brief?.artist_instagram}</b></div>
          <div><span className="text-slate-500">Content: </span><b>{camp.brief?.content_requirement}</b></div>
          <div><span className="text-slate-500">Released: </span><b>{camp.brief?.is_released ? "Yes" : "No (Confidential)"}</b></div>
          <div><span className="text-slate-500">Add-ons: </span><b>{(camp.addons || []).map(a => a.type).join(", ") || "None"}</b></div>
        </div>
        {(camp.brief?.song_parts || []).length > 0 && (
          <div className="mt-4 border-t border-slate-100 pt-3" data-testid="admin-brief-song-parts">
            <div className="text-xs font-bold text-slate-500 uppercase tracking-wide mb-2">Song Part for Reels</div>
            <div className="space-y-1 text-sm">
              {(camp.brief.song_parts).map((p, i) => (
                <div key={i} className="flex items-center gap-2">
                  <span className="text-xs px-2 py-0.5 rounded-full bg-pink-100 text-pink-700 font-bold">{p.label || `Option ${i + 1}`}</span>
                  <b className="font-mono">{p.start} → {p.end}</b>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <h3 className="font-heading font-bold text-lg mb-3">Deliveries ({camp.deliveries?.length})</h3>
      <div className="space-y-3">
        {(camp.deliveries || []).map(d => (
          <div key={d.id} className="card p-5" data-testid={`admin-delivery-${d.id}`}>
            <div className="flex items-start justify-between mb-3">
              <div><div className="font-heading font-bold">{d.name}</div><div className="text-xs text-slate-500">{d.type} {d.handle && `• ${d.handle}`}</div></div>
              <select value={d.status} onChange={e => updateDelivery(d.id, { status: e.target.value })} className="input-field w-auto text-xs py-1" data-testid={`delivery-status-${d.id}`}>
                {STATUSES.map(s => <option key={s}>{s}</option>)}
              </select>
            </div>
            <div className="grid md:grid-cols-2 gap-2 mb-3">
              <input placeholder="Live post link" defaultValue={d.live_link || ""} onBlur={e => e.target.value !== (d.live_link || "") && updateDelivery(d.id, { live_link: e.target.value })} className="input-field text-xs" data-testid={`delivery-link-${d.id}`} />
              <input type="date" defaultValue={d.date?.slice(0, 10) || ""} onBlur={e => e.target.value && updateDelivery(d.id, { date: e.target.value })} className="input-field text-xs" />
            </div>

            <div className="border-t border-slate-100 pt-3">
              <div className="flex items-center justify-between mb-2">
                <div className="text-xs font-bold text-slate-500 uppercase">Drafts ({(draftsByDelivery[d.id] || []).length})</div>
                <button onClick={() => setDraftForm({ open: draftForm.open === d.id ? null : d.id, file_url: "", poster_url: "", note: "", uploading: false, progress: 0 })} className="text-xs font-semibold text-pink-600" data-testid={`upload-draft-${d.id}`}>+ Upload Draft</button>
              </div>
              {draftForm.open === d.id && (
                <div className="p-3 bg-slate-50 rounded-lg space-y-2 mb-2">
                  <label className="flex flex-col gap-1">
                    <span className="text-[10px] font-bold text-slate-500 uppercase">Upload video file (poster auto-generated)</span>
                    <input type="file" accept="video/mp4,video/webm,video/quicktime,video/x-m4v"
                      onChange={e => uploadDraftFile(e.target.files?.[0])}
                      className="text-xs" data-testid={`draft-file-${d.id}`} />
                  </label>
                  {draftForm.uploading && (
                    <div className="w-full h-1.5 bg-slate-200 rounded-full overflow-hidden">
                      <div className="h-full cm-gradient" style={{ width: `${draftForm.progress}%` }} />
                    </div>
                  )}
                  <input placeholder="…or paste external URL" value={draftForm.file_url} onChange={e => setDraftForm({...draftForm, file_url: e.target.value})} className="input-field text-xs" data-testid={`draft-url-${d.id}`} />
                  {draftForm.poster_url && <div className="flex items-center gap-2 text-xs text-emerald-600 font-bold"><img src={draftForm.poster_url} alt="" className="w-10 h-6 object-cover rounded" />Poster ready</div>}
                  <textarea placeholder="Internal note (optional)" rows={2} value={draftForm.note} onChange={e => setDraftForm({...draftForm, note: e.target.value})} className="input-field text-xs" />
                  <button onClick={() => uploadDraft(d.id)} disabled={!draftForm.file_url || draftForm.uploading} className="btn-primary text-xs" data-testid={`submit-draft-${d.id}`}>Save Draft</button>
                </div>
              )}
              <div className="space-y-1">
                {(draftsByDelivery[d.id] || []).map(dr => (
                  <div key={dr.id} className="flex items-center justify-between text-xs py-1.5 px-2 bg-slate-50 rounded">
                    <div className="flex items-center gap-2"><FileEdit className="w-3 h-3 text-slate-400" /><b>V{dr.version}</b><a href={dr.file_url} target="_blank" rel="noreferrer" className="text-pink-600 flex items-center gap-1">Preview <ExternalLink className="w-3 h-3" /></a>{dr.admin_note && <span className="text-slate-500">— {dr.admin_note}</span>}</div>
                    <span className={`status-badge ${dr.status.replace(/_/g, "-")}`}>{dr.status.replace(/_/g, " ")}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
