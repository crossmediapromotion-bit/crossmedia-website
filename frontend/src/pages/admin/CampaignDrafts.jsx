import { useEffect, useState } from "react";
import { useRowOpen } from "@/components/admin/useRowOpen";
import api from "@/lib/api";
import { fmtK } from "@/lib/counts";
import { ContactLine, PersonLink } from "@/components/admin/ContactActions";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { toast } from "sonner";
import { Upload, PlusCircle, Video, User, Send } from "lucide-react";
import { uploadDraftMedia } from "@/lib/draftUpload";

const STATUS_LABEL = {
  pending_review: "Pending Review",
  edit_requested: "Edit Requested",
  revised: "Revised Draft Submitted",
  approved: "Approved",
};

const STATUS_STYLES = {
  pending_review: "bg-amber-100 text-amber-800",
  edit_requested: "bg-rose-100 text-rose-800",
  revised: "bg-indigo-100 text-indigo-800",
  approved: "bg-emerald-100 text-emerald-800",
};

export default function AdminCampaignDrafts() {
  const rowOpen = useRowOpen();
  const [campaigns, setCampaigns] = useState([]);
  const [influencers, setInfluencers] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [form, setForm] = useState({ campaign_id: "", influencer_id: "", media_url: "", poster_url: "", content_type: "Instagram Reel", duration: "", note: "" });
  const [revising, setRevising] = useState(null);
  const [revisedForm, setRevisedForm] = useState({ media_url: "", poster_url: "", duration: "", note: "" });
  const [editCost, setEditCost] = useState(500);
  const [uploadingKey, setUploadingKey] = useState("");

  const load = async () => {
    const [c, i, d, ec] = await Promise.all([
      api.get("/admin/campaigns-list"),
      api.get("/admin/influencers"),
      api.get("/admin/campaign-drafts"),
      api.get("/settings/edit-credit-cost"),
    ]);
    setCampaigns(c.data); setInfluencers(i.data); setDrafts(d.data); setEditCost(ec.data.cost);
  };
  useEffect(() => { load(); }, []);

  const upload = async (file, key, setter) => {
    if (!file) return;
    setUploadingKey(key);
    try {
      const data = await uploadDraftMedia(file, "/admin/upload/video");
      setter(prev => ({ ...prev, media_url: data.url, poster_url: data.poster_url || "" }));
      toast.success("Uploaded");
    } catch (e) { toast.error(e.message); }
    finally { setUploadingKey(""); }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!form.campaign_id || !form.influencer_id || !form.media_url) { toast.error("Campaign, Influencer and Media are required"); return; }
    try {
      await api.post("/admin/campaign-drafts", form);
      toast.success("Draft assigned to artist");
      setForm({ campaign_id: "", influencer_id: "", media_url: "", poster_url: "", content_type: "Instagram Reel", duration: "", note: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const submitRevised = async (e) => {
    e.preventDefault();
    if (!revisedForm.media_url) { toast.error("Media URL required"); return; }
    try {
      await api.post(`/admin/campaign-drafts/${revising.id}/revised`, revisedForm);
      toast.success("Revised draft sent to artist");
      setRevising(null);
      setRevisedForm({ media_url: "", poster_url: "", duration: "", note: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const selectedInf = influencers.find(i => i.id === form.influencer_id);

  return (
    <div className="p-8">
      <div className="mb-8">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Campaign Drafts</h1>
        <p className="text-slate-500">Assign influencer drafts to artist campaigns. Edit credit cost: <b>{editCost}</b></p>
      </div>

      {/* Create draft */}
      <form onSubmit={submit} className="card p-6 mb-8 space-y-4" data-testid="admin-draft-create-form">
        <div className="flex items-center gap-2 font-heading font-bold text-slate-900"><PlusCircle className="w-5 h-5 text-pink-600" /> New Draft Submission</div>
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Campaign *</label>
            <select className="input-field w-full" value={form.campaign_id} onChange={e => setForm({ ...form, campaign_id: e.target.value })} data-testid="admin-draft-campaign">
              <option value="">Select a campaign…</option>
              {campaigns.map(c => (
                <option key={c.id} value={c.id}>{c.song_name || "(untitled)"} — {c.artist_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Influencer *</label>
            <select className="input-field w-full" value={form.influencer_id} onChange={e => setForm({ ...form, influencer_id: e.target.value })} data-testid="admin-draft-influencer">
              <option value="">Select an influencer…</option>
              {influencers.map(i => (
                <option key={i.id} value={i.id}>{i.name} · @{i.handle || i.instagram || ""} · {i.followers ? fmtK(i.followers) : ""}</option>
              ))}
            </select>
          </div>
        </div>

        {selectedInf && (
          <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100" data-testid="admin-draft-influencer-preview">
            <CreatorAvatar name={selectedInf.name} src={selectedInf.photo_url || selectedInf.profile_image} size={48} />
            <div className="flex-1 min-w-0">
              <div className="font-bold text-slate-900">{selectedInf.name}</div>
              <div className="text-xs text-slate-500">@{selectedInf.handle || selectedInf.instagram || ""} · {selectedInf.platform || "Instagram"} · {fmtK(selectedInf.followers)} followers</div>
            </div>
            <a href={selectedInf.profile_url || `https://instagram.com/${selectedInf.handle || selectedInf.instagram || ""}`} target="_blank" rel="noreferrer" className="text-xs text-pink-600 font-bold">View Profile ↗</a>
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Content Type</label>
            <select className="input-field w-full" value={form.content_type} onChange={e => setForm({ ...form, content_type: e.target.value })}>
              <option>Instagram Reel</option><option>Instagram Post</option><option>Instagram Story</option>
              <option>YouTube Video</option><option>YouTube Short</option><option>Other</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Duration (e.g. 0:30)</label>
            <input className="input-field w-full" value={form.duration} onChange={e => setForm({ ...form, duration: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-500 mb-1">Draft Media (video/image)</label>
          <label className="inline-flex items-center gap-2 btn-outline cursor-pointer text-xs" data-testid="admin-draft-upload">
            <Upload className="w-4 h-4" /> {uploadingKey === "create" ? "Uploading…" : (form.media_url ? "Change file" : "Upload file")}
            <input type="file" hidden accept="video/*,image/*" onChange={e => upload(e.target.files[0], "create", setForm)} />
          </label>
          {form.media_url && <a href={form.media_url} target="_blank" rel="noreferrer" className="ml-3 text-xs text-pink-600 underline">Preview media ↗</a>}
        </div>
        <textarea placeholder="Optional admin note for the artist" className="input-field w-full min-h-[80px]" value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} />
        <button className="btn-primary" data-testid="admin-draft-submit"><Send className="w-4 h-4" /> Assign Draft to Artist</button>
      </form>

      {/* Drafts list */}
      <div className="card p-6" data-testid="admin-drafts-list">
        <h2 className="font-heading font-bold text-lg text-slate-900 mb-4">All Drafts ({drafts.length})</h2>
        {drafts.length === 0 && <div className="text-sm text-slate-400 py-6 text-center">No drafts yet.</div>}
        <div className="space-y-3">
          {drafts.map(d => { const row = rowOpen(`/admin/campaigns/${d.campaign_id}`); return (
            <div key={d.id} {...row} className={`border border-slate-100 rounded-xl p-4 ${row.className}`} data-testid={`admin-draft-row-${d.id}`}>
              <div className="flex items-start gap-4">
                <CreatorAvatar name={d.influencer?.name} src={d.influencer?.photo_url || d.influencer?.profile_image} size={48} />
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-slate-900">{d.influencer?.name || "—"} <span className="text-xs text-slate-400 font-normal">@{d.influencer?.handle || d.influencer?.instagram || ""}</span></div>
                  <div className="text-xs text-slate-500">{d.campaign_name} · {d.content_type} · v{d.current_version}</div>
                  <ContactLine userId={d.creator_user_id} label="Creator" />
                  {!d.creator_user_id && <PersonLink id={d.influencer_id} label="Creator record →" testid={`draft-creator-${d.id}`} />}
                  <ContactLine userId={d.artist_id} label="Artist" />
                </div>
                <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${STATUS_STYLES[d.status]}`}>{STATUS_LABEL[d.status]}</span>
                {d.status === "edit_requested" && (
                  <button className="btn-outline text-xs" onClick={() => setRevising(d)} data-testid={`admin-revise-${d.id}`}>Upload Revised</button>
                )}
              </div>
              {d.feedback_thread?.length > 0 && (
                <div className="mt-3 pl-16 space-y-1">
                  {d.feedback_thread.map((f, i) => (
                    <div key={i} className="text-xs text-slate-600"><b>Artist (v{f.version}):</b> {f.message}</div>
                  ))}
                </div>
              )}
            </div>
          ); })}
        </div>
      </div>

      {/* Revised modal */}
      {revising && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4" onClick={() => setRevising(null)}>
          <form onClick={e => e.stopPropagation()} onSubmit={submitRevised} className="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4" data-testid="admin-revised-modal">
            <div className="font-heading font-bold text-lg">Upload Revised Draft</div>
            <div className="text-sm text-slate-500">For <b>{revising.influencer?.name}</b> · {revising.campaign_name}</div>
            <label className="inline-flex items-center gap-2 btn-outline cursor-pointer text-xs">
              <Upload className="w-4 h-4" /> {uploadingKey === "rev" ? "Uploading…" : (revisedForm.media_url ? "Change file" : "Upload file")}
              <input type="file" hidden accept="video/*,image/*" onChange={e => upload(e.target.files[0], "rev", setRevisedForm)} />
            </label>
            <input className="input-field w-full" placeholder="Duration (e.g. 0:30)" value={revisedForm.duration} onChange={e => setRevisedForm({ ...revisedForm, duration: e.target.value })} />
            <textarea className="input-field w-full min-h-[80px]" placeholder="Optional note" value={revisedForm.note} onChange={e => setRevisedForm({ ...revisedForm, note: e.target.value })} />
            <div className="flex gap-2 justify-end">
              <button type="button" onClick={() => setRevising(null)} className="btn-outline text-xs">Cancel</button>
              <button className="btn-primary text-xs">Send Revised Draft</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
