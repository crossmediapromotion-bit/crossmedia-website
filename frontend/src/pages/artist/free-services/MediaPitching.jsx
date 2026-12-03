import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { CheckCircle2 } from "lucide-react";
import { FreeHeader, AlreadyOpenBanner, Field } from "./_shared";
import MediaPitchingOptions from "@/components/MediaPitchingOptions";
import { LeaveGuard } from "@/components/nav/LeaveGuard";

const TARGETS = ["TV", "Radio", "Print / Press", "Digital / Blogs", "Press Conference"];

export default function MediaPitching() {
  const [config, setConfig] = useState(null);
  const [mine, setMine] = useState([]);
  const [busy, setBusy] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const formRef = useRef(null);
  const [form, setForm] = useState({
    project_name: "", release_status: "already_released", release_date: "",
    song_link: "", language: "", genre: "",
    target_media: [], artist_bio: "", press_photos: "", notes: "",
  });

  const load = async () => {
    const [c, r] = await Promise.all([api.get("/free-services/config"), api.get("/free-services/requests")]);
    setConfig(c.data);
    setMine(r.data.filter(x => x.request_type === "media_pitching"));
  };
  useEffect(() => { load(); }, []);
  const openReq = mine.find(r => r.status === "new" || r.status === "in_progress");

  const toggle = (t) => setForm(f => ({
    ...f,
    target_media: f.target_media.includes(t) ? f.target_media.filter(x => x !== t) : [...f.target_media, t],
  }));

  const revealForm = () => {
    setShowForm(true);
    setTimeout(() => formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  };

  const submit = async () => {
    if (!form.project_name || !form.language || !form.genre) return toast.error("Song / project, language and genre are required");
    if (form.target_media.length === 0) return toast.error("Pick at least one target media");
    setBusy(true);
    try {
      const payload = { ...form, press_photos_list: form.press_photos.split("\n").map(s => s.trim()).filter(Boolean).slice(0, 5) };
      await api.post("/free-services/requests", { request_type: "media_pitching", payload });
      toast.success("Pitch request submitted.");
      setForm({ ...form, project_name: "", song_link: "", press_photos: "", notes: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const dirty = !!(form.project_name || form.song_link || form.language || form.genre || form.target_media.length || form.artist_bio || form.press_photos || form.notes || form.release_date);
  return (
    <div className="p-8 max-w-5xl">
      <LeaveGuard when={dirty} />
      <FreeHeader
        title="TV & Radio Pitching"
        subtitle="We take your song to television channels and radio stations across India."
      />
      <AlreadyOpenBanner show={!!openReq} />

      <MediaPitchingOptions onSubmitFree={revealForm} />

      {!openReq && showForm && (
        <div ref={formRef} className="card p-6 space-y-4 max-w-3xl" data-testid="pitch-form">
          <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Free Pitching submission</div>
          {config?.media_pitching_note && <div className="text-xs text-slate-500 border-b border-slate-100 pb-3">{config.media_pitching_note}</div>}
          <div className="grid md:grid-cols-2 gap-4">
            <Field label="Song / Project name" required>
              <input className="input-field" value={form.project_name} onChange={e => setForm({ ...form, project_name: e.target.value })} data-testid="pitch-project" />
            </Field>
            <Field label="Release status">
              <select className="input-field" value={form.release_status} onChange={e => setForm({ ...form, release_status: e.target.value })} data-testid="pitch-status">
                <option value="already_released">Already released</option>
                <option value="upcoming">Upcoming release</option>
              </select>
            </Field>
            {form.release_status === "upcoming" && (
              <Field label="Release date">
                <input type="date" className="input-field" value={form.release_date} onChange={e => setForm({ ...form, release_date: e.target.value })} data-testid="pitch-release-date" />
              </Field>
            )}
            <Field label="Song link" hint="Spotify, YouTube or a private link">
              <input className="input-field" value={form.song_link} onChange={e => setForm({ ...form, song_link: e.target.value })} data-testid="pitch-song-link" />
            </Field>
            <Field label="Language" required>
              <input className="input-field" value={form.language} onChange={e => setForm({ ...form, language: e.target.value })} data-testid="pitch-language" />
            </Field>
            <Field label="Genre" required>
              <input className="input-field" value={form.genre} onChange={e => setForm({ ...form, genre: e.target.value })} data-testid="pitch-genre" />
            </Field>
          </div>
          <Field label="Target media" required>
            <div className="flex flex-wrap gap-1">
              {TARGETS.map(t => (
                <button key={t} type="button" onClick={() => toggle(t)} className={`chip text-xs ${form.target_media.includes(t) ? "active" : ""}`} data-testid={`pitch-target-${t}`}>{t}</button>
              ))}
            </div>
          </Field>
          <Field label="Short artist bio">
            <textarea rows={3} className="input-field" value={form.artist_bio} onChange={e => setForm({ ...form, artist_bio: e.target.value })} data-testid="pitch-bio" />
          </Field>
          <Field label="Press photo URLs (up to 5, one per line)">
            <textarea rows={3} className="input-field" value={form.press_photos} onChange={e => setForm({ ...form, press_photos: e.target.value })} data-testid="pitch-photos" />
          </Field>
          <Field label="Notes">
            <textarea rows={2} className="input-field" value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} data-testid="pitch-notes" />
          </Field>
          <button onClick={submit} disabled={busy} className="btn-primary w-full md:w-auto disabled:opacity-50" data-testid="pitch-submit">
            {busy ? "Submitting…" : "Submit Pitch Request"}
          </button>
        </div>
      )}
    </div>
  );
}
