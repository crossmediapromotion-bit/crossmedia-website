import { useEffect, useState } from "react";
import api from "@/lib/api";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { PhotoUploadButton, PhotoListField } from "@/components/creator/PhotoUploadButton";
import { toast } from "sonner";
import { Plus, Trash2, Save, Upload, Music, Instagram, MapPin, X, FileDown } from "lucide-react";
import BulkTalentImport from "./BulkTalentImport";
import { PhoneE164Input } from "@/components/phone/PhoneInput";

const CATS = [
  { key: "model", label: "Model" },
  { key: "female_vocalist", label: "Female Vocalist" },
  { key: "male_vocalist", label: "Male Vocalist" },
  { key: "vocalist", label: "Vocalist" },
  { key: "lyricist", label: "Lyricist" },
  { key: "music_director", label: "Music Director" },
];

const empty = (category = "model") => ({
  category, name: "", city: "", instagram: "", photo_url: "", photos: [],
  bio: "", languages: [], genres: [], services: [], vocal_style: "",
  studio_city: "", remote_recording: false, released_songs: [],
  audio_samples: [],
  phone: "", whatsapp: "", admin_email: "",
  consent_listed: false, consent_18plus: false,
  available: true, active: true, status: "live",
});

export default function AdminTalent() {
  const [list, setList] = useState([]);
  const [category, setCategory] = useState("all");
  const [showForm, setShowForm] = useState(false);
  const [showBulk, setShowBulk] = useState(false);
  const [editing, setEditing] = useState(null);
  const [f, setF] = useState(empty());

  const load = async () => {
    const url = category === "all" ? "/admin/talent" : `/admin/talent?category=${category}`;
    const r = await api.get(url);
    setList(r.data);
  };
  useEffect(() => { load(); }, [category]);

  const openNew = () => { setEditing(null); setF(empty(category === "all" ? "model" : category)); setShowForm(true); };
  const openEdit = (t) => { setEditing(t); setF({ ...empty(t.category), ...t }); setShowForm(true); };

  const save = async () => {
    // Cannot go Live without consents
    if (f.status === "live" && (!f.consent_listed || !f.consent_18plus)) {
      toast.error("To set Live, tick both 'Consent to be listed' and '18+ confirmation'.");
      return;
    }
    try {
      if (editing) await api.put(`/admin/talent/${editing.id}`, f);
      else await api.post("/admin/talent", f);
      toast.success(editing ? "Updated" : "Added");
      setShowForm(false); setEditing(null); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const del = async (id) => {
    if (!confirm("Delete this talent?")) return;
    await api.delete(`/admin/talent/${id}`);
    toast.success("Deleted"); load();
  };

  const uploadAudio = async (file) => {
    if (!editing) return toast.error("Save the talent first, then upload audio");
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) return toast.error("Max 10MB per sample");
    if (!/\.(mp3|wav)$/i.test(file.name)) return toast.error("MP3 or WAV only");
    const fd = new FormData(); fd.append("file", file);
    try {
      await api.post(`/admin/talent/${editing.id}/audio?title=${encodeURIComponent(file.name)}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Uploaded");
      const r = await api.get(`/admin/talent?category=${editing.category}`);
      const fresh = r.data.find(x => x.id === editing.id);
      if (fresh) { setEditing(fresh); setF({ ...empty(fresh.category), ...fresh }); }
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  const removeAudio = async (idx) => {
    if (!editing) return;
    if (!confirm("Delete this sample?")) return;
    try {
      await api.delete(`/admin/talent/${editing.id}/audio/${idx}`);
      const samples = [...(f.audio_samples || [])];
      samples.splice(idx, 1);
      setF({ ...f, audio_samples: samples });
      toast.success("Removed"); load();
    } catch { toast.error("Failed"); }
  };

  const listMulti = (label, key, placeholder) => (
    <label className="block">
      <span className="text-[10px] font-bold text-slate-500 uppercase">{label}</span>
      <input className="input-field text-sm" placeholder={placeholder} value={(f[key] || []).join(", ")} onChange={e => setF({...f, [key]: e.target.value.split(",").map(s => s.trim()).filter(Boolean)})} />
    </label>
  );

  return (
    <div className="p-8">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Talent ({list.length})</h1>
        <div className="flex gap-2 items-center">
          <select value={category} onChange={e => setCategory(e.target.value)} className="input-field w-auto text-sm" data-testid="admin-talent-cat-filter">
            <option value="all">All categories</option>
            {CATS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
          <button onClick={() => setShowBulk(true)} className="btn-outline text-sm" data-testid="admin-bulk-talent"><FileDown className="w-4 h-4" /> Bulk Import</button>
          <button onClick={openNew} className="btn-primary text-sm" data-testid="admin-add-talent"><Plus className="w-4 h-4" /> Add Talent</button>
        </div>
      </div>

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left bg-slate-50 text-slate-500">
              <th className="px-4 py-3">Name</th>
              <th>Category</th>
              <th>City</th>
              <th>Status</th>
              <th>Available</th>
              <th>Samples</th>
              <th>Consents</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {list.map(t => (
              <tr key={t.id} className="border-t border-slate-100" data-testid={`admin-talent-row-${t.id}`}>
                <td className="px-4 py-2 flex items-center gap-2">
                  <CreatorAvatar name={t.name} src={t.photo_url} size={32} />
                  <b>{t.name || "(unnamed)"}</b>
                </td>
                <td>{CATS.find(c => c.key === t.category)?.label || t.category}</td>
                <td>{t.city || "—"}</td>
                <td><span className={`text-xs font-bold px-2 py-0.5 rounded-full ${t.status === "live" ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{t.status || "draft"}</span></td>
                <td>{t.available ? "✓" : "—"}</td>
                <td>{(t.audio_samples || []).length}</td>
                <td className="text-xs">{t.consent_listed && t.consent_18plus ? "✓ Both" : <span className="text-red-500">Missing</span>}</td>
                <td className="pr-4 flex gap-2">
                  {(t.status === "pending_review" || t.status === "draft") && (
                    <button onClick={async () => { if (confirm("Approve and set Live?")) { try { await api.post(`/admin/talent/${t.id}/approve`); toast.success("Approved"); load(); } catch (err) { toast.error(err.response?.data?.detail || "Failed"); } } }} className="text-emerald-600 text-xs font-semibold hover:underline" data-testid={`admin-talent-approve-${t.id}`}>Approve</button>
                  )}
                  {(t.status === "pending_review" || t.status === "draft") && (
                    <button onClick={async () => { const r = prompt("Rejection reason:"); if (r) { try { await api.post(`/admin/talent/${t.id}/reject`, { reason: r }); toast.success("Rejected"); load(); } catch (err) { toast.error(err.response?.data?.detail || "Failed"); } } }} className="text-red-600 text-xs font-semibold hover:underline" data-testid={`admin-talent-reject-${t.id}`}>Reject</button>
                  )}
                  <button onClick={() => openEdit(t)} className="text-pink-600 text-xs font-semibold hover:underline" data-testid={`admin-talent-edit-${t.id}`}>Edit</button>
                  <button onClick={() => del(t.id)}><Trash2 className="w-4 h-4 text-slate-400 hover:text-red-500" /></button>
                </td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan={8} className="text-center py-10 text-slate-400">No talent yet — click Add Talent</td></tr>}
          </tbody>
        </table>
      </div>

      {showForm && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={() => setShowForm(false)}>
          <div className="bg-white rounded-2xl w-full max-w-3xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="admin-talent-form">
            <div className="flex justify-between items-start mb-4">
              <h3 className="text-xl font-heading font-extrabold">{editing ? "Edit Talent" : "Add Talent"}</h3>
              <button onClick={() => setShowForm(false)}><X className="w-5 h-5 text-slate-400" /></button>
            </div>
            <div className="grid md:grid-cols-2 gap-3">
              <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Category *</span>
                <select className="input-field text-sm" value={f.category} onChange={e => setF({...f, category: e.target.value})} data-testid="admin-talent-form-category">
                  {CATS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select>
              </label>
              <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Full Name *</span><input className="input-field text-sm" value={f.name} onChange={e => setF({...f, name: e.target.value})} /></label>
              <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">City</span><input className="input-field text-sm" value={f.city} onChange={e => setF({...f, city: e.target.value})} /></label>
              <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Instagram</span><input className="input-field text-sm" value={f.instagram} onChange={e => setF({...f, instagram: e.target.value})} /></label>
              <div className="md:col-span-2" data-testid="admin-talent-photo"><span className="text-[10px] font-bold text-slate-500 uppercase">Main photo</span>
                <div className="flex items-center gap-3 mt-1"><PhotoUploadButton name={f.name} src={f.photo_url} size={56} uploadPath="/admin/influencer-photo" onUploaded={url => setF(s => ({ ...s, photo_url: url }))} testid="admin-talent-photo-btn" />
                  <p className="text-xs text-slate-500">Upload only a photo we have the right to use: a still from work we produced, or one the artist's team sent us. Otherwise leave it; initials are shown.</p></div></div>
              <label className="block md:col-span-2"><span className="text-[10px] font-bold text-slate-500 uppercase">Bio</span><textarea rows={2} className="input-field text-sm" value={f.bio} onChange={e => setF({...f, bio: e.target.value})} /></label>
              {listMulti("Languages", "languages", "Punjabi, Hindi, English")}
              {listMulti("Genres", "genres", "Pop, Folk, Sufi")}
              {listMulti("Services", "services", "Playback, Live Shows, Duet")}
              <PhotoListField label="More photos" value={f.photos} onChange={v => setF(s => ({ ...s, photos: v }))} uploadPath="/admin/influencer-photo" testid="admin-talent-photos" />
              {(f.category === "female_vocalist" || f.category === "male_vocalist") && (
                <>
                  <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Vocal style (optional)</span><input className="input-field text-sm" value={f.vocal_style} onChange={e => setF({...f, vocal_style: e.target.value})} /></label>
                  <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">In-studio city</span><input className="input-field text-sm" value={f.studio_city} onChange={e => setF({...f, studio_city: e.target.value})} /></label>
                  <label className="flex items-center gap-2 text-xs md:col-span-2 mt-1"><input type="checkbox" checked={!!f.remote_recording} onChange={e => setF({...f, remote_recording: e.target.checked})} /> Remote recording available</label>
                </>
              )}

              <div className="md:col-span-2 border-t border-slate-100 pt-3">
                <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Released songs / credits (name / artist / link, one per line)</div>
                <textarea rows={4} placeholder="Waalian | Harnoor | https://youtube.com/…" className="input-field text-sm font-mono"
                  value={(f.released_songs || []).map(s => `${s.name || ""} | ${s.artist || ""} | ${s.link || ""}`).join("\n")}
                  onChange={e => setF({...f, released_songs: e.target.value.split("\n").map(line => {
                    const [name, artist, link] = line.split("|").map(s => (s || "").trim());
                    return name || artist || link ? { name, artist, link } : null;
                  }).filter(Boolean)})}
                />
              </div>

              {editing && (
                <div className="md:col-span-2 border-t border-slate-100 pt-3">
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-2">Audio Samples ({(f.audio_samples || []).length}/5)</div>
                  <div className="space-y-2 mb-2">
                    {(f.audio_samples || []).map((s, i) => (
                      <div key={i} className="flex items-center justify-between text-xs px-3 py-2 bg-slate-50 rounded-lg">
                        <span className="flex items-center gap-2"><Music className="w-3.5 h-3.5 text-slate-400" /> {s.title || `Sample ${i+1}`} <span className="text-slate-400">· {Math.round((s.size || 0) / 1024)}KB</span></span>
                        <button onClick={() => removeAudio(i)}><Trash2 className="w-3.5 h-3.5 text-slate-400 hover:text-red-500" /></button>
                      </div>
                    ))}
                  </div>
                  {(f.audio_samples || []).length < 5 && (
                    <label className="inline-flex items-center gap-2 btn-outline text-xs cursor-pointer">
                      <Upload className="w-4 h-4" /> Upload sample (.mp3/.wav ≤ 10MB)
                      <input type="file" hidden accept=".mp3,.wav" onChange={e => uploadAudio(e.target.files?.[0])} />
                    </label>
                  )}
                </div>
              )}

              <div className="md:col-span-2 border-t border-slate-100 pt-3 grid md:grid-cols-3 gap-3">
                <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Phone (admin-only)</span><PhoneE164Input key={`p-${f.id || "new"}`} compact value={f.phone} onChange={v => setF(p => ({...p, phone: v}))} testid="admin-talent-phone" /></label>
                <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">WhatsApp (admin-only)</span><PhoneE164Input key={`w-${f.id || "new"}`} compact value={f.whatsapp} onChange={v => setF(p => ({...p, whatsapp: v}))} testid="admin-talent-whatsapp" /></label>
                <label className="block"><span className="text-[10px] font-bold text-slate-500 uppercase">Email (admin-only)</span><input className="input-field text-sm" value={f.admin_email} onChange={e => setF({...f, admin_email: e.target.value})} /></label>
              </div>

              <div className="md:col-span-2 border-t border-slate-100 pt-3 space-y-2">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={!!f.consent_listed} onChange={e => setF({...f, consent_listed: e.target.checked})} data-testid="admin-talent-consent" />
                  <span>Consent to be listed <span className="text-red-500">*</span></span>
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={!!f.consent_18plus} onChange={e => setF({...f, consent_18plus: e.target.checked})} data-testid="admin-talent-18plus" />
                  <span>I confirm this talent is 18 years or older <span className="text-red-500">*</span></span>
                </label>
              </div>

              <div className="md:col-span-2 border-t border-slate-100 pt-3 grid md:grid-cols-3 gap-3">
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.available} onChange={e => setF({...f, available: e.target.checked})} /> Available now</label>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.active} onChange={e => setF({...f, active: e.target.checked})} /> Active (visible)</label>
                <select className="input-field text-sm" value={f.status} onChange={e => setF({...f, status: e.target.value})}>
                  <option value="draft">Draft</option>
                  <option value="pending_review">Pending Review</option>
                  <option value="live">Live</option>
                  <option value="rejected">Rejected</option>
                </select>
              </div>
            </div>
            <div className="flex gap-2 pt-5">
              <button onClick={() => setShowForm(false)} className="btn-outline flex-1">Cancel</button>
              <button onClick={save} className="btn-primary flex-1" data-testid="admin-talent-save"><Save className="w-4 h-4" /> {editing ? "Save changes" : "Create talent"}</button>
            </div>
          </div>
        </div>
      )}
      {showBulk && (
        <BulkTalentImport
          initialCategory={category}
          onClose={() => setShowBulk(false)}
          onDone={load}
        />
      )}
    </div>
  );
}
