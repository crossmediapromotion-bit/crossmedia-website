import { useEffect, useMemo, useRef, useState } from "react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { X, Mic, PenLine, Music, Disc3, Upload, CheckCircle2, AlertCircle } from "lucide-react";

const ROLES = [
  { key: "singer", label: "Singer", icon: Mic },
  { key: "lyricist", label: "Lyricist", icon: PenLine },
  { key: "composer", label: "Composer / Music Director", icon: Music },
  { key: "producer", label: "Producer", icon: Disc3 },
];
const LANGUAGES = ["Punjabi", "Hindi", "English", "Tamil", "Telugu", "Marathi", "Bengali", "Urdu", "Gujarati", "Kannada", "Malayalam"];
const GENRES = ["Pop", "Hip-Hop", "Sufi", "Folk", "Rock", "Classical", "Bollywood", "Indie", "Devotional", "Electronic", "R&B", "Rap"];

const PREF_OPTIONS = [
  { key: "share_directly", label: "Share my phone and email directly, so they can contact me straight away" },
  { key: "ask_each_time", label: "Ask me each time before sharing" },
  { key: "never_share", label: "Never share. Route everything through the Cross Media team" },
];

export default function TalentDirectoryPopup({ open, onSkip, onDone }) {
  const { user } = useAuth();
  const [terms, setTerms] = useState(null);
  const [f, setF] = useState({
    roles: [], gender: "", stage_name: "", city: "", languages: [], genres: [],
    bio: "", instagram: "", spotify_link: "", available: true,
    work_lines: "", contact_preference: "", accept_terms: false, accept_18plus: false,
  });
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null); // profile_ids after submit
  const [sampleFiles, setSampleFiles] = useState({}); // profileId -> File[]
  const [photoFiles, setPhotoFiles] = useState({}); // profileId -> File
  const fileRefs = useRef({});

  useEffect(() => {
    if (!open) return;
    api.get("/talent-terms/current").then(r => setTerms(r.data)).catch(() => setTerms({ text: "Terms unavailable — please try later.", version: "v1" }));
    if (user) {
      setF(v => ({
        ...v,
        stage_name: user.artist_label_name || user.name || "",
        city: user.location || "",
        instagram: user.instagram || "",
      }));
    }
  }, [open, user]);

  const toggle = (key, val) => setF(prev => {
    const arr = prev[key];
    const next = arr.includes(val) ? arr.filter(x => x !== val) : [...arr, val];
    const patch = { [key]: next };
    if (key === "roles" && !next.includes("singer")) patch.gender = "";
    return { ...prev, ...patch };
  });

  const hasSinger = f.roles.includes("singer");
  const needsAudio = f.roles.some(r => ["singer", "composer", "producer"].includes(r));
  const needsLinks = f.roles.includes("lyricist") || needsAudio;

  const submit = async () => {
    if (f.roles.length === 0) return toast.error("Select at least one role");
    if (hasSinger && !f.gender) return toast.error("Please pick a gender for Singer");
    if (!f.stage_name.trim() || !f.city.trim() || !f.instagram.trim()) return toast.error("Stage name, city and Instagram are required");
    if (f.languages.length === 0 || f.genres.length === 0) return toast.error("Pick at least one language and one genre");
    const workLines = f.work_lines.split("\n").map(s => s.trim()).filter(Boolean).slice(0, 3);
    if (needsLinks && workLines.length === 0 && !needsAudio) return toast.error("Add at least one released song link");
    if (f.bio.length > 300) return toast.error("Bio must be 300 characters or fewer");
    if (!f.accept_terms) return toast.error("Please accept the Talent Directory terms");
    if (!f.accept_18plus) return toast.error("Please confirm you are 18 or older");
    if (!f.contact_preference) return toast.error("Please choose how we should share your contact details");

    setBusy(true);
    try {
      const released_songs = workLines.map(line => {
        const [name, artist, link] = line.split("|").map(s => (s || "").trim());
        return { name: name || "", artist: artist || "", link: link || (line.startsWith("http") ? line : "") };
      });
      const { data } = await api.post("/artist/talent-directory/listing", {
        roles: f.roles, gender: f.gender || null,
        stage_name: f.stage_name, city: f.city,
        languages: f.languages, genres: f.genres,
        bio: f.bio, instagram: f.instagram, spotify_link: f.spotify_link,
        available: f.available, released_songs,
        contact_preference: f.contact_preference,
        accept_terms: true, accept_18plus: true,
      });
      setCreated(data.profile_ids || []);
      toast.success("Submitted — we'll review it shortly");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Could not submit");
    } finally { setBusy(false); }
  };

  const uploadSample = async (pid, file) => {
    if (!file) return;
    if (!/\.(mp3|wav)$/i.test(file.name)) return toast.error("MP3 / WAV only");
    if (file.size > 10 * 1024 * 1024) return toast.error("Max 10 MB per sample");
    const fd = new FormData(); fd.append("file", file);
    try {
      await api.post(`/artist/talent-profile/${pid}/audio?title=${encodeURIComponent(file.name)}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Sample uploaded");
      setSampleFiles(s => ({ ...s, [pid]: [...(s[pid] || []), file.name] }));
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  const uploadPhoto = async (pid, file) => {
    if (!file) return;
    if (!/\.(jpe?g|png|webp)$/i.test(file.name)) return toast.error("JPG / PNG / WEBP only");
    if (file.size > 5 * 1024 * 1024) return toast.error("Max 5 MB");
    const fd = new FormData(); fd.append("file", file);
    try {
      await api.post(`/artist/talent-profile/${pid}/photo`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Photo updated");
      setPhotoFiles(s => ({ ...s, [pid]: file.name }));
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  if (!open) return null;

  // ── Post-submit: uploads step ──
  if (created) {
    return (
      <div className="fixed inset-0 bg-black/60 z-[70] flex items-center justify-center p-4" data-testid="talent-popup-uploads">
        <div className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-6">
          <div className="text-center mb-5">
            <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto mb-2" />
            <h2 className="text-2xl font-heading font-extrabold text-slate-900">Profile submitted</h2>
            <p className="text-sm text-slate-500 mt-1">We'll review it and let you know once it's live, usually within 2 working days.</p>
          </div>
          {created.map(pid => (
            <div key={pid} className="card p-4 mb-3 space-y-3" data-testid={`talent-upload-${pid}`}>
              <div className="text-xs font-bold text-slate-500 uppercase">Profile #{pid.slice(0, 6)}</div>
              <div>
                <div className="text-xs font-semibold text-slate-700 mb-1">Work samples (MP3/WAV, ≤ 10 MB, up to 3)</div>
                {(sampleFiles[pid] || []).map((n, i) => <div key={i} className="text-xs text-emerald-700 flex items-center gap-1"><CheckCircle2 className="w-3 h-3" /> {n}</div>)}
                {(sampleFiles[pid] || []).length < 3 && (
                  <label className="inline-flex items-center gap-2 btn-outline text-xs cursor-pointer mt-1" data-testid={`talent-sample-upload-${pid}`}>
                    <Upload className="w-3.5 h-3.5" /> Upload sample
                    <input type="file" hidden accept=".mp3,.wav" onChange={e => { uploadSample(pid, e.target.files?.[0]); e.target.value = ""; }} />
                  </label>
                )}
              </div>
              <div>
                <div className="text-xs font-semibold text-slate-700 mb-1">Profile photo {user?.profile_photo && !photoFiles[pid] && <span className="text-slate-400 font-normal">(using your Google photo)</span>}</div>
                {photoFiles[pid] && <div className="text-xs text-emerald-700 flex items-center gap-1 mb-1"><CheckCircle2 className="w-3 h-3" /> {photoFiles[pid]}</div>}
                <label className="inline-flex items-center gap-2 btn-outline text-xs cursor-pointer" data-testid={`talent-photo-upload-${pid}`}>
                  <Upload className="w-3.5 h-3.5" /> {photoFiles[pid] ? "Replace photo" : "Upload a better photo"}
                  <input type="file" hidden accept=".jpg,.jpeg,.png,.webp" onChange={e => { uploadPhoto(pid, e.target.files?.[0]); e.target.value = ""; }} />
                </label>
              </div>
            </div>
          ))}
          <button onClick={onDone} className="btn-primary w-full justify-center" data-testid="talent-popup-finish">Done — take me to my dashboard</button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 bg-black/60 z-[70] flex items-center justify-center p-4" data-testid="talent-directory-popup">
      <div className="bg-white rounded-2xl w-full max-w-2xl max-h-[92vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="sticky top-0 bg-white border-b border-slate-100 p-5 flex justify-between items-start z-10">
          <div>
            <h2 className="text-2xl font-heading font-extrabold text-slate-900">Get discovered by other artists</h2>
            <p className="text-sm text-slate-500 mt-1 max-w-md">List yourself in the Cross Media Talent Directory and let artists find you for duets, features, songwriting and production work. Free, and you can remove your listing anytime.</p>
          </div>
          <button onClick={onSkip} aria-label="Close" data-testid="talent-popup-close"><X className="w-5 h-5 text-slate-400 hover:text-slate-700" /></button>
        </div>

        <div className="p-5 space-y-6">
          {/* Prefilled identity */}
          <div className="rounded-xl bg-slate-50 p-3 flex items-center gap-3 text-sm" data-testid="talent-popup-identity">
            {user?.profile_photo
              ? <img src={user.profile_photo} alt="" className="w-10 h-10 rounded-full" />
              : <div className="w-10 h-10 rounded-full cm-gradient text-white flex items-center justify-center font-bold">{(user?.name || "?")[0]}</div>}
            <div>
              <div className="font-semibold text-slate-800">{user?.name}</div>
              <div className="text-xs text-slate-500">{user?.email}{user?.phone ? ` · ${user.phone}` : ""}</div>
            </div>
          </div>

          {/* SECTION 1 */}
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Section 1 — What you do <span className="text-red-500">*</span></div>
            <div className="grid grid-cols-2 gap-2">
              {ROLES.map(r => {
                const Icon = r.icon;
                const on = f.roles.includes(r.key);
                return (
                  <button key={r.key} type="button" onClick={() => toggle("roles", r.key)}
                    className={`flex items-center gap-2 p-3 rounded-xl border text-sm font-semibold text-left transition ${on ? "border-pink-500 bg-pink-50 text-pink-800" : "border-slate-200 text-slate-600 hover:border-slate-300"}`}
                    data-testid={`tdrole-${r.key}`}>
                    <Icon className="w-4 h-4 shrink-0" /> {r.label}
                  </button>
                );
              })}
            </div>
            {hasSinger && (
              <div className="mt-3">
                <div className="text-xs font-bold text-slate-700 mb-1.5">Gender <span className="text-red-500">*</span></div>
                <div className="flex gap-2 flex-wrap">
                  {["Female", "Male", "Prefer not to say"].map(g => (
                    <button key={g} type="button" onClick={() => setF({ ...f, gender: g })}
                      className={`text-xs px-3 py-1.5 rounded-full border font-semibold ${f.gender === g ? "cm-gradient text-white border-transparent" : "border-slate-200 text-slate-600"}`}
                      data-testid={`tdgender-${g.replace(/\s+/g, "-").toLowerCase()}`}>{g}</button>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* SECTION 2 */}
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Section 2 — Your details</div>
            <div className="grid md:grid-cols-2 gap-3">
              <input required placeholder="Stage name *" className="input-field" value={f.stage_name} onChange={e => setF({ ...f, stage_name: e.target.value })} data-testid="td-stage-name" />
              <input required placeholder="City *" className="input-field" value={f.city} onChange={e => setF({ ...f, city: e.target.value })} data-testid="td-city" />
              <input required placeholder="Instagram handle *" className="input-field" value={f.instagram} onChange={e => setF({ ...f, instagram: e.target.value })} data-testid="td-instagram" />
              <input placeholder="Spotify / YouTube link (optional)" className="input-field" value={f.spotify_link} onChange={e => setF({ ...f, spotify_link: e.target.value })} data-testid="td-spotify" />
            </div>
            <div className="mt-3">
              <div className="text-xs font-bold text-slate-700 mb-1.5">Languages you work in <span className="text-red-500">*</span></div>
              <div className="flex flex-wrap gap-1.5">
                {LANGUAGES.map(l => (
                  <button key={l} type="button" onClick={() => toggle("languages", l)}
                    className={`text-xs px-3 py-1.5 rounded-full border ${f.languages.includes(l) ? "border-pink-500 bg-pink-50 text-pink-800 font-semibold" : "border-slate-200 text-slate-600"}`}
                    data-testid={`tdlang-${l.toLowerCase()}`}>{l}</button>
                ))}
              </div>
            </div>
            <div className="mt-3">
              <div className="text-xs font-bold text-slate-700 mb-1.5">Genres <span className="text-red-500">*</span></div>
              <div className="flex flex-wrap gap-1.5">
                {GENRES.map(g => (
                  <button key={g} type="button" onClick={() => toggle("genres", g)}
                    className={`text-xs px-3 py-1.5 rounded-full border ${f.genres.includes(g) ? "border-pink-500 bg-pink-50 text-pink-800 font-semibold" : "border-slate-200 text-slate-600"}`}
                    data-testid={`tdgenre-${g.toLowerCase()}`}>{g}</button>
                ))}
              </div>
            </div>
            <div className="mt-3">
              <div className="text-xs font-bold text-slate-700 mb-1.5">Short bio <span className="text-slate-400 font-normal">(optional, {f.bio.length}/300)</span></div>
              <textarea rows={2} maxLength={300} className="input-field" value={f.bio} onChange={e => setF({ ...f, bio: e.target.value })} data-testid="td-bio" />
            </div>
          </div>

          {/* SECTION 3 */}
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Section 3 — Your work <span className="text-red-500">*</span></div>
            <div className="text-xs text-slate-500 mb-2">
              {hasSinger && "Singers: you'll add up to 3 voice samples (MP3, ≤ 10 MB) right after submitting. "}
              {f.roles.includes("lyricist") && "Lyricists: add up to 3 released song links below. "}
              {(f.roles.includes("composer") || f.roles.includes("producer")) && "Composers / Producers: add credits (song | artist | link) below, and samples after submitting."}
            </div>
            <textarea rows={3} className="input-field font-mono text-xs"
              placeholder={"One per line, up to 3:\nSong Name | Artist | https://link\nor just paste a link"}
              value={f.work_lines} onChange={e => setF({ ...f, work_lines: e.target.value })} data-testid="td-work" />
            <div className="mt-2 rounded-xl bg-slate-50 p-3 flex items-center gap-3">
              {user?.profile_photo
                ? <img src={user.profile_photo} alt="" className="w-12 h-12 rounded-full object-cover" />
                : <div className="w-12 h-12 rounded-full bg-slate-200" />}
              <div className="text-xs text-slate-600">Photo: we'll use your Google profile photo by default — you can upload a better one on the next step.</div>
            </div>
          </div>

          {/* SECTION 4 */}
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Section 4 — Availability</div>
            <div className="flex gap-2">
              {[[true, "Available"], [false, "Busy"]].map(([v, l]) => (
                <button key={l} type="button" onClick={() => setF({ ...f, available: v })}
                  className={`text-xs px-4 py-2 rounded-full font-semibold border ${f.available === v ? "cm-gradient text-white border-transparent" : "border-slate-200 text-slate-600"}`}
                  data-testid={`tdavail-${l.toLowerCase()}`}>{l}</button>
              ))}
            </div>
          </div>

          {/* TERMS */}
          <div>
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Terms and Consent</div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 max-h-48 overflow-y-auto text-xs text-slate-700 whitespace-pre-wrap leading-relaxed" data-testid="td-terms-box">
              {terms?.text || "Loading terms…"}
            </div>
            <div className="mt-3 space-y-2">
              <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid="td-accept-terms">
                <input type="checkbox" className="mt-1" checked={f.accept_terms} onChange={e => setF({ ...f, accept_terms: e.target.checked })} />
                <span>I have read and accept the Talent Directory terms above. <span className="text-red-500">*</span></span>
              </label>
              <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid="td-accept-18">
                <input type="checkbox" className="mt-1" checked={f.accept_18plus} onChange={e => setF({ ...f, accept_18plus: e.target.checked })} />
                <span>I confirm I am 18 years or older. <span className="text-red-500">*</span></span>
              </label>
            </div>
            <div className="mt-4 rounded-xl border border-slate-200 p-3">
              <div className="text-xs font-bold text-slate-800 mb-2 flex items-center gap-1.5"><AlertCircle className="w-3.5 h-3.5 text-pink-600" /> When someone sends an enquiry for you, how should we share your contact details? <span className="text-red-500">*</span></div>
              <div className="space-y-2">
                {PREF_OPTIONS.map(o => (
                  <label key={o.key} className={`flex items-start gap-2 text-sm cursor-pointer p-2 rounded-lg border ${f.contact_preference === o.key ? "border-pink-500 bg-pink-50" : "border-slate-100"}`} data-testid={`tdpref-${o.key}`}>
                    <input type="radio" name="td-pref" className="mt-1" checked={f.contact_preference === o.key} onChange={() => setF({ ...f, contact_preference: o.key })} />
                    <span>{o.label}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="sticky bottom-0 bg-white border-t border-slate-100 p-5 flex items-center justify-between gap-3">
          <button onClick={onSkip} className="text-sm text-slate-500 hover:text-slate-800" data-testid="talent-popup-skip">Skip for now</button>
          <button onClick={submit} disabled={busy} className="btn-primary disabled:opacity-50" data-testid="talent-popup-submit">
            {busy ? "Submitting…" : "List Me"}
          </button>
        </div>
      </div>
    </div>
  );
}
