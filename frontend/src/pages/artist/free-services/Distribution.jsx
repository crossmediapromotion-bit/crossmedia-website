import { useEffect, useMemo, useRef, useState } from "react";
import api from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { ReportRequest } from "@/components/distribution/ReportRequest";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import {
  Radio, CheckCircle2, Clock, XCircle, ExternalLink, Play, Upload, X, Plus,
  FileDown, Music, AlertTriangle, ShieldCheck, BarChart3, RefreshCw, ArrowLeft,
} from "lucide-react";
import { Link } from "react-router-dom";
import { minReleaseDate as minDate7, nextFriday, ReleaseCountdown, LiveLinks } from "@/components/dist/ReleaseParts";
import { ReleaseDate } from "@/components/dist/ReleaseDate";
import { fmtDate } from "@/lib/dates";

const RELEASE_TYPES = ["Single", "EP", "Album"];
const LANGUAGES = ["Punjabi", "Hindi", "Haryanvi", "English", "Bhojpuri", "Other"];
const GENRES = ["Pop", "Hip-Hop / Rap", "Romantic", "Sad", "Bhangra", "Folk", "Devotional", "EDM", "Rock", "Classical", "Lo-Fi", "Other"];
const DIST_STATUS_META = {
  submitted: { label: "Submitted", cls: "bg-slate-100 text-slate-700" },
  under_review: { label: "Under Review", cls: "bg-amber-100 text-amber-800" },
  approved: { label: "Approved", cls: "bg-blue-100 text-blue-700" },
  delivered: { label: "Delivered to Platforms", cls: "bg-indigo-100 text-indigo-700" },
  live: { label: "Live", cls: "bg-emerald-100 text-emerald-700" },
  needs_fixing: { label: "Needs Fixing", cls: "bg-red-100 text-red-700" },
};
const DIST_FLOW = ["submitted", "checks", "under_review", "approved", "delivered", "live"];
const FLOW_LABEL = { submitted: "Submitted", checks: "Checks passed", under_review: "Under review · usually within 24 hours", approved: "Approved", delivered: "Delivered", live: "Live" };
const FEAT_FIELDS = [["spotify_profile", "Spotify artist profile"], ["apple_profile", "Apple Music artist profile"], ["instagram", "Instagram profile"], ["youtube_channel", "YouTube channel"]];
const PLATFORM_META = {
  not_started: { label: "Not started", cls: "bg-slate-100 text-slate-500" },
  in_review: { label: "In review", cls: "bg-amber-100 text-amber-800" },
  delivered: { label: "Delivered", cls: "bg-blue-100 text-blue-700" },
  live: { label: "Live", cls: "bg-emerald-100 text-emerald-700" },
  rejected: { label: "Rejected", cls: "bg-red-100 text-red-700" },
};
const ARTWORK_RULES = [
  "No website addresses, social media handles or phone numbers on the artwork",
  "No platform logos or names, such as Spotify or Apple Music",
  "No blurry, stretched or low-quality images",
  "No text that is unreadable at thumbnail size",
  "Do not use images you do not own the rights to",
];

const EMPTY_FORM = {
  song_title: "", release_type: "Single", primary_artist: "", featured_artists: [], featured_profiles: [],
  language: "", primary_genre: "", secondary_genre: "", release_date: nextFriday(),
  explicit: "no", isrc: "", previously_released: "no", original_release_date: "",
  singers: [], lyricists: [], composers: [], music_directors: [],
  producer_engineer: "", label_name: "", independent_label: false,
  p_line: "", c_line: "",
  instagram: "", spotify_profile: "", apple_profile: "", youtube_channel: "",
  confirm_rights: false, artwork_rights: false,
};

const minReleaseDate = minDate7;

function FixDetails({ r, onDone }) {
  const p = r.payload || {};
  const [f, setF] = useState({ release_date: p.release_date || "", isrc: p.isrc || "", explicit: p.explicit ? "yes" : "no" });
  const save = async () => {
    try { await api.patch(`/artist/distribution/requests/${r.id}`, { release_date: f.release_date, isrc: f.isrc, explicit: f.explicit === "yes", explicit_answered: true }); toast.success("Details saved — now press Resubmit"); onDone(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };
  return (
    <div className="flex flex-wrap items-end gap-2 mt-2" data-testid={`dist-fix-details-${r.id}`}>
      <label className="text-[10px] font-bold uppercase">Release date<input type="date" className="input-field text-xs" value={f.release_date} onChange={e => setF({ ...f, release_date: e.target.value })} data-testid={`dist-fix-date-${r.id}`} /></label>
      <label className="text-[10px] font-bold uppercase">ISRC<input className="input-field text-xs" value={f.isrc} onChange={e => setF({ ...f, isrc: e.target.value })} data-testid={`dist-fix-isrc-${r.id}`} /></label>
      <label className="text-[10px] font-bold uppercase">Explicit<select className="input-field text-xs" value={f.explicit} onChange={e => setF({ ...f, explicit: e.target.value })} data-testid={`dist-fix-explicit-${r.id}`}><option value="no">No</option><option value="yes">Yes</option></select></label>
      <button type="button" onClick={save} className="btn-outline text-xs" data-testid={`dist-fix-save-${r.id}`}>Save details</button>
    </div>
  );
}

function RepeatableField({ label, values, onChange, required, hint, testid, field, pending }) {
  const [draft, setDraftRaw] = useState("");
  const setDraft = (v) => { setDraftRaw(v); if (pending && field) pending.current[field] = v; };
  const commit = (raw = draft) => {
    const names = raw.split(",").map(x => x.trim()).filter(Boolean).filter(x => !values.includes(x));
    if (names.length) onChange([...values, ...names], { type: "add" });
    setDraft("");
  };
  return (
    <div>
      <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">{label} {required && <span className="text-pink-600">*</span>}</label>
      <div className="input-field flex flex-wrap items-center gap-1 !py-1.5 min-h-[42px]" data-testid={`${testid}-box`}>
        {values.map((v, i) => (
          <span key={i} className="text-xs bg-pink-50 text-pink-800 font-semibold rounded-full pl-2.5 pr-1 py-1 flex items-center gap-1" data-testid={`${testid}-chip-${i}`}>{v}
            <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(values.filter((_, j) => j !== i), { type: "remove", index: i })} data-testid={`${testid}-remove-${i}`}><X className="w-3 h-3 text-pink-400 hover:text-red-500" /></button>
          </span>
        ))}
        <input className="flex-1 min-w-[140px] outline-none bg-transparent text-sm py-1" value={draft} placeholder={values.length ? "Add another name" : "Type a name, press Enter"}
          onChange={e => { const v = e.target.value; if (v.includes(",")) commit(v); else setDraft(v); }}
          onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); commit(); } else if (e.key === "Backspace" && !draft && values.length) onChange(values.slice(0, -1), { type: "remove", index: values.length - 1 }); }}
          onBlur={() => commit()} data-testid={testid} />
      </div>
      <div className="text-[11px] text-slate-400 mt-1">Press Enter or comma after each name.{hint ? ` ${hint}` : ""}</div>
    </div>
  );
}

function ReleasePreview({ form, artworkUrl }) {
  const [view, setView] = useState("spotify");
  const title = form.song_title || "Your Song Title";
  const artist = form.primary_artist || "Artist Name";
  return (
    <div className="lg:sticky lg:top-8" data-testid="dist-preview">
      <div className="flex gap-1 mb-3 justify-center">
        {[["spotify", "Spotify view"], ["jiosaavn", "JioSaavn view"]].map(([k, l]) => (
          <button key={k} onClick={() => setView(k)} className={`text-xs px-4 py-1.5 rounded-full font-bold ${view === k ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`preview-tab-${k}`}>{l}</button>
        ))}
      </div>
      <div className={`rounded-3xl p-5 shadow-2xl border ${view === "spotify" ? "bg-slate-950 text-white border-white/10" : "bg-white text-slate-900 border-slate-200"}`} data-testid="preview-card">
        {view === "spotify" ? (
          <div className="text-center">
            <div className="w-full aspect-square rounded-2xl bg-slate-800 overflow-hidden flex items-center justify-center mb-4">
              {artworkUrl ? <img src={artworkUrl} alt="artwork" className="w-full h-full object-cover" /> : <Music className="w-14 h-14 text-slate-600" />}
            </div>
            <div className="font-heading font-bold text-xl truncate" data-testid="preview-title">{title}</div>
            <div className={`text-sm truncate ${"text-slate-400"}`} data-testid="preview-artist">{artist}</div>
            <div className="mt-4 flex items-center justify-center gap-4">
              <div className="w-12 h-12 rounded-full bg-white text-slate-950 flex items-center justify-center"><Play className="w-5 h-5 ml-0.5" /></div>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-4">
            <div className="w-24 h-24 rounded-xl bg-slate-100 overflow-hidden flex items-center justify-center shrink-0">
              {artworkUrl ? <img src={artworkUrl} alt="artwork" className="w-full h-full object-cover" /> : <Music className="w-8 h-8 text-slate-400" />}
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-heading font-bold truncate" data-testid="preview-title-js">{title}</div>
              <div className="text-xs text-slate-500 truncate" data-testid="preview-artist-js">{artist}</div>
              <div className="mt-3 w-9 h-9 rounded-full cm-gradient text-white flex items-center justify-center"><Play className="w-4 h-4 ml-0.5" /></div>
            </div>
          </div>
        )}
      </div>
      <div className="text-center text-[11px] text-slate-400 mt-2">Live preview — updates as you fill the form</div>
    </div>
  );
}

export default function Distribution() {
  const { user } = useAuth();
  const [tab, setTab] = useState(new URLSearchParams(window.location.search).get("tab") === "mine" ? "mine" : "submit");
  const pending = useRef({});
  const [cfg, setCfg] = useState(null);
  const [mine, setMine] = useState([]);
  const opened = useRef(false);
  const [reportStates, setReportStates] = useState({});
  const [reportMonths, setReportMonths] = useState(3);
  const [form, setForm] = useState(EMPTY_FORM);
  const [section, setSection] = useState(1);
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState(null);
  const [showPlatformModal, setShowPlatformModal] = useState(false);
  const [errors, setErrors] = useState({});
  const [audioFile, setAudioFile] = useState(null);
  const [audioMeta, setAudioMeta] = useState(null);
  const [audioErr, setAudioErr] = useState("");
  const [audioProgress, setAudioProgress] = useState(0);
  const [artFile, setArtFile] = useState(null);
  const [artUrl, setArtUrl] = useState("");
  const [artErr, setArtErr] = useState("");
  const [artDims, setArtDims] = useState(null);
  const [artProgress, setArtProgress] = useState(0);
  const [draftSaved, setDraftSaved] = useState(false);
  const draftKey = `cm_dist_draft_${user?.id || "anon"}`;
  const audioInputRef = useRef(null);
  const artInputRef = useRef(null);

  const load = async () => {
    const [c, r] = await Promise.all([
      api.get("/artist/distribution/config"),
      api.get("/artist/distribution/requests"),
    ]);
    setCfg(c.data); setMine(r.data);
    if (r.data.length && !new URLSearchParams(window.location.search).get("tab")) setTab(t => (t === "submit" && !opened.current ? "mine" : t));
    opened.current = true;
    api.get("/artist/distribution/report-states").then(x => { setReportStates(x.data.states); setReportMonths(x.data.rules.lock_months); }).catch(() => {});
  };
  useEffect(() => {
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, []);

  // draft restore + autosave
  useEffect(() => {
    try {
      const d = localStorage.getItem(draftKey);
      if (d) setForm({ ...EMPTY_FORM, ...JSON.parse(d) });
    } catch {}
    // eslint-disable-next-line
  }, [draftKey]);
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        const { confirm_rights, artwork_rights, ...rest } = form;
        if (rest.song_title || rest.primary_artist) {
          localStorage.setItem(draftKey, JSON.stringify(rest));
          setDraftSaved(true);
          setTimeout(() => setDraftSaved(false), 1500);
        }
      } catch {}
    }, 800);
    return () => clearTimeout(t);
  }, [form, draftKey]);

  const openReq = mine.find(r => ["submitted", "under_review", "approved", "needs_fixing"].includes(r.dist_status));
  const hasOpen = !!openReq && !["needs_fixing"].includes(openReq.dist_status);

  // label auto-fill helpers
  useEffect(() => {
    const label = form.independent_label ? (form.primary_artist || "") : form.label_name;
    if (form.independent_label && form.label_name !== form.primary_artist) {
      setForm(f => ({ ...f, label_name: f.primary_artist }));
    }
    // eslint-disable-next-line
  }, [form.independent_label, form.primary_artist]);
  useEffect(() => {
    const label = form.label_name || form.primary_artist || "Label";
    const year = new Date().getFullYear();
    if (!form.p_line || form.p_line.startsWith("℗ ")) setForm(f => ({ ...f, p_line: `℗ ${year} ${label}` }));
    if (!form.c_line || form.c_line.startsWith("© ")) setForm(f => ({ ...f, c_line: `© ${year} ${label}` }));
    // eslint-disable-next-line
  }, [form.label_name, form.primary_artist]);

  const validateAudio = async (file) => {
    setAudioErr(""); setAudioMeta(null);
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!["wav", "mp3"].includes(ext)) { setAudioErr("Only WAV or MP3 files are accepted."); return false; }
    if (file.size > 100 * 1024 * 1024) { setAudioErr(`File is ${(file.size / 1024 / 1024).toFixed(0)} MB — maximum is 100 MB.`); return false; }
    const url = URL.createObjectURL(file);
    const meta = await new Promise(res => {
      const a = new Audio();
      a.onloadedmetadata = () => res({ duration: a.duration });
      a.onerror = () => res({});
      a.src = url;
    });
    setAudioMeta({ name: file.name, size: file.size, url, duration: meta.duration });
    return true;
  };

  const validateArt = (file) => {
    setArtErr(""); setArtDims(null);
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!["jpg", "jpeg", "png"].includes(ext)) { setArtErr("Artwork must be a JPG or PNG image."); return; }
    if (file.size > 10 * 1024 * 1024) { setArtErr(`Artwork is ${(file.size / 1024 / 1024).toFixed(1)} MB — maximum is 10 MB.`); return; }
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      setArtDims({ w: img.width, h: img.height });
      if (img.width < 3000 || img.height < 3000) { setArtErr(`Your cover is ${img.width} × ${img.height}. Music stores need at least 3000 × 3000. Please upload a larger version.`); }
      else if (img.width !== img.height) { setArtErr(`Your cover is ${img.width} × ${img.height}. It must be perfectly square, for example 3000 × 3000.`); }
      else {
        const fd = new FormData(); fd.append("file", file);
        api.post("/artist/distribution/artwork-check", fd, { headers: { "Content-Type": "multipart/form-data" } })
          .then(() => { setArtFile(file); setArtUrl(url); })
          .catch(e => setArtErr(e.response?.data?.detail || "We could not check this image. Try another file."));
      }
    };
    img.onerror = () => setArtErr("Could not read this image file.");
    img.src = url;
  };

  const curForm = form;
  const sectionValid = (s, form = curForm) => {
    switch (s) {
      case 1: return !!(form.song_title && form.release_type && form.primary_artist && form.language && form.primary_genre && form.release_date);
      case 2: return !!audioFile || !!(openReq?.payload?.audio);
      case 3: return !!artFile && form.artwork_rights;
      case 4: return form.singers.length > 0 && form.lyricists.length > 0 && form.composers.length > 0 && form.music_directors.length > 0 && !!form.label_name && !!form.p_line && !!form.c_line;
      case 5: return !!form.instagram;
      case 6: return form.confirm_rights;
      default: return true;
    }
  };

  const goNext = () => {
    if (!sectionValid(section)) {
      const msgs = {
        1: "Fill all required release details (title, type, artist, language, genre, date).",
        2: "Upload your audio file (WAV or MP3, max 100 MB).",
        3: "Upload valid 3000×3000 artwork and confirm you own it.",
        4: "Credits are required: at least one singer, lyricist, composer and music director, plus label and ℗/© lines.",
        5: "Instagram profile is required.",
        6: "Please confirm the rights statement.",
      };
      toast.error(msgs[section] || "Complete this section first");
      return;
    }
    setSection(Math.min(6, section + 1));
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const submit = async () => {
    const merged = { ...form };
    Object.entries(pending.current).forEach(([k, raw]) => {
      const names = String(raw || "").split(",").map(x => x.trim()).filter(x => x && !(merged[k] || []).includes(x));
      if (names.length) merged[k] = [...(merged[k] || []), ...names];
    });
    pending.current = {};
    if (JSON.stringify(merged) !== JSON.stringify(form)) setForm(merged);
    for (let s = 1; s <= 6; s++) if (!sectionValid(s, merged)) { setSection(s); return toast.error("Some sections are incomplete."); }
    setBusy(true);
    try {
      const r = await api.post("/artist/distribution/requests", {
        ...merged,
        explicit: merged.explicit === "yes",
        explicit_answered: ["yes", "no"].includes(merged.explicit),
        previously_released: merged.previously_released === "yes",
        confirm_rights: form.confirm_rights,
      });
      const rid = r.data.id;
      if (audioFile) {
        const fd = new FormData(); fd.append("file", audioFile);
        if (audioMeta?.duration) fd.append("duration", String(audioMeta.duration));
        await api.post(`/artist/distribution/requests/${rid}/audio`, fd, {
          headers: { "Content-Type": "multipart/form-data" },
          onUploadProgress: e => setAudioProgress(Math.round((e.loaded * 100) / (e.total || 1))),
        });
      }
      if (artFile) {
        const fd = new FormData(); fd.append("file", artFile);
        if (artDims) { fd.append("width", artDims.w); fd.append("height", artDims.h); }
        await api.post(`/artist/distribution/requests/${rid}/artwork`, fd, {
          headers: { "Content-Type": "multipart/form-data" },
          onUploadProgress: e => setArtProgress(Math.round((e.loaded * 100) / (e.total || 1))),
        });
      }
      await api.post(`/artist/distribution/requests/${rid}/run-checks`).catch(() => {});
      [8000, 25000, 60000, 120000].forEach(ms => setTimeout(load, ms));
      localStorage.removeItem(draftKey);
      setSubmitted(rid);
      setForm(EMPTY_FORM); setAudioFile(null); setAudioMeta(null); setArtFile(null); setArtUrl("");
      setSection(1);
      load();
      toast.success("Submitted for distribution.");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Submit failed");
    } finally { setBusy(false); }
  };

  const reupload = async (rid, kind) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = kind === "audio" ? ".wav,.mp3" : ".jpg,.jpeg,.png";
    input.onchange = async () => {
      const f = input.files?.[0]; if (!f) return;
      if (kind === "artwork") {
        const url = URL.createObjectURL(f);
        const ok = await new Promise(res => {
          const img = new Image();
          img.onload = () => res(img.width === img.height && img.width >= 3000);
          img.onerror = () => res(false);
          img.src = url;
        });
        if (!ok) return toast.error("Artwork must be square and at least 3000×3000 px.");
      }
      const fd = new FormData(); fd.append("file", f);
      if (kind === "artwork") { fd.append("width", "3000"); fd.append("height", "3000"); }
      try {
        await api.post(`/artist/distribution/requests/${rid}/${kind}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
        toast.success(`${kind === "audio" ? "Audio" : "Artwork"} replaced`);
        load();
      } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
    };
    input.click();
  };

  const resubmit = async (rid) => {
    try { await api.post(`/artist/distribution/requests/${rid}/resubmit`); toast.success("Resubmitted — automated checks are running"); load(); [8000, 25000, 60000].forEach(ms => setTimeout(load, ms)); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const downloadReport = async (rid, idx, name) => {
    try {
      const res = await api.get(`/artist/distribution/requests/${rid}/reports/${idx}`, { responseType: "blob" });
      const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = name || "royalty-report"; a.click();
    } catch { toast.error("Download failed"); }
  };

  const majors = cfg?.platforms_major || [];
  const allPlats = cfg?.platforms_all || [];
  const extraCount = Math.max(0, 150 - majors.length);

  const sectionProgress = [1, 2, 3, 4, 5, 6].filter(s => sectionValid(s)).length;

  return (
    <div className="p-8 max-w-6xl">
      <div className="mb-6">
        <BackLink to="/artist/services" label="More Services" />
        <div className="flex items-center gap-2 flex-wrap mb-1">
          <h1 className="text-2xl md:text-4xl font-heading font-extrabold text-slate-900" data-testid="dist-page-title">Distribution</h1>
          <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">100% Free</span>
        </div>
        <p className="text-slate-500 text-sm max-w-2xl">Free with your account. 100% royalty, 100% ownership. Submit your release here. We deliver it to every major platform. You keep every rupee.</p>
      </div>

      <div className="flex gap-2 mb-6 border-b border-slate-200 overflow-x-auto">
        {[["submit", "New Release"], ["mine", `My Releases (${mine.length})`], ["reports", "Royalty Reports"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === k ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid={`dist-tab-${k}`}>{l}</button>
        ))}
      </div>

      {tab === "submit" && (
        <>
          {/* HERO with live preview */}
          <div className="grid lg:grid-cols-[minmax(0,6fr)_minmax(0,4fr)] gap-6 mb-10">
            <div>
              {submitted && (
                <div className="card p-5 mb-4 border-2 border-emerald-200 bg-emerald-50" data-testid="dist-confirmation">
                  <div className="flex items-start gap-3">
                    <CheckCircle2 className="w-6 h-6 text-emerald-600 shrink-0" />
                    <div>
                      <div className="font-heading font-bold text-slate-900 mb-1">Submitted for distribution</div>
                      <div className="text-sm text-slate-600">Submit in minutes. Automated checks run straight away, our team reviews within 24 hours, and platforms take 7 to 10 days to go live. Track progress under "My Releases".</div>
                    </div>
                  </div>
                </div>
              )}
              {openReq && openReq.dist_status === "needs_fixing" && (
                <div className="card p-5 mb-4 border-2 border-red-200 bg-red-50" data-testid="dist-needs-fixing">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="w-6 h-6 text-red-600 shrink-0" />
                    <div className="flex-1">
                      <div className="font-heading font-bold text-slate-900 mb-1">Action needed — {openReq.payload?.song_title}</div>
                      <div className="text-sm text-red-800 mb-3"><b>Reason from our team:</b> {openReq.fix_reason}</div>
                      <div className="flex gap-2 flex-wrap">
                        <button onClick={() => reupload(openReq.id, "audio")} className="btn-outline text-xs" data-testid="dist-fix-audio"><Upload className="w-3 h-3" /> Re-upload audio</button>
                        <button onClick={() => reupload(openReq.id, "artwork")} className="btn-outline text-xs" data-testid="dist-fix-artwork"><Upload className="w-3 h-3" /> Re-upload artwork</button>
                        <button onClick={() => resubmit(openReq.id)} className="btn-primary text-xs" data-testid="dist-resubmit"><RefreshCw className="w-3 h-3" /> Resubmit</button>
                      </div>
                    </div>
                  </div>
                </div>
              )}
              {hasOpen && (
                <div className="card p-4 mb-4 bg-amber-50 border-amber-200 text-sm text-amber-900" data-testid="dist-open-banner">
                  <b>Your request is already in progress</b> — track it under "My Releases".
                </div>
              )}

              {/* Platforms */}
              <div className="card p-6 mb-6" data-testid="dist-platforms">
                <h2 className="text-2xl font-heading font-extrabold text-slate-900 mb-1">Your music on 150+ platforms worldwide</h2>
                <p className="text-sm text-slate-500 mb-4">One submission. Everywhere your listeners are.</p>
                <div className="flex flex-wrap gap-2 mb-3">
                  {majors.map(p => (
                    <span key={p} className="text-xs font-bold px-3 py-1.5 rounded-full bg-slate-900 text-white" data-testid={`plat-chip-${p.replace(/[^a-z0-9]/gi, "")}`}>{p}</span>
                  ))}
                </div>
                <div className="text-sm text-slate-500">
                  …and {extraCount}+ more stores and streaming services across India and worldwide.
                  <button onClick={() => setShowPlatformModal(true)} className="ml-2 text-pink-600 font-bold underline underline-offset-2" data-testid="plat-see-all">See the full list</button>
                </div>
              </div>

              {/* Transparent royalties */}
              <div className="grid md:grid-cols-3 gap-3 mb-8" data-testid="dist-royalties">
                {[
                  { Icon: ShieldCheck, t: "You keep 100%", d: "Cross Media takes no cut. Every rupee your music earns is yours." },
                  { Icon: Music, t: "You own your master", d: "Distribution does not transfer any rights. Your song stays yours." },
                  { Icon: BarChart3, t: "Full revenue reports", d: "See platform-wise streams and earnings in your dashboard, updated every reporting cycle." },
                ].map((c, i) => (
                  <div key={i} className="card p-5">
                    <div className="w-10 h-10 rounded-xl cm-gradient flex items-center justify-center mb-3"><c.Icon className="w-5 h-5 text-white" /></div>
                    <div className="font-heading font-bold text-slate-900 mb-1">{c.t}</div>
                    <div className="text-sm text-slate-600">{c.d}</div>
                  </div>
                ))}
              </div>
            </div>
            <ReleasePreview form={form} artworkUrl={artUrl} />
          </div>

          {/* FORM */}
          <div className="card p-6" data-testid="dist-form">
            <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
              <div className="font-heading font-bold text-xl text-slate-900">Request Distribution</div>
              <div className="flex items-center gap-3">
                {draftSaved && <span className="text-[11px] text-emerald-600 font-bold" data-testid="draft-saved">Draft saved</span>}
                <span className="text-xs font-bold text-slate-500">Section {section} of 6 · {sectionProgress}/6 complete</span>
              </div>
            </div>
            <div className="flex gap-1 mb-6">
              {[1, 2, 3, 4, 5, 6].map(s => (
                <button key={s} onClick={() => setSection(s)} className={`h-1.5 flex-1 rounded-full ${sectionValid(s) ? "cm-gradient" : section === s ? "bg-pink-300" : "bg-slate-200"}`} data-testid={`dist-progress-${s}`} title={`Section ${s}`} />
              ))}
            </div>

            {section === 1 && (
              <div className="space-y-4" data-testid="dist-sec-1">
                <h3 className="font-heading font-bold text-slate-900">Release Details</h3>
                <div className="grid md:grid-cols-2 gap-4">
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Song / project title <span className="text-pink-600">*</span></label>
                    <input className="input-field" value={form.song_title} onChange={e => setForm({ ...form, song_title: e.target.value })} data-testid="dist-title" /></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Release type <span className="text-pink-600">*</span></label>
                    <select className="input-field" value={form.release_type} onChange={e => setForm({ ...form, release_type: e.target.value })} data-testid="dist-type">{RELEASE_TYPES.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Primary artist name <span className="text-pink-600">*</span></label>
                    <input className="input-field" placeholder="As it should appear on platforms" value={form.primary_artist} onChange={e => setForm({ ...form, primary_artist: e.target.value })} data-testid="dist-artist" /></div>
                  <RepeatableField label="Featured artist(s)" values={form.featured_artists} onChange={(v, op) => setForm(f => {
                    let fp = [...(f.featured_profiles || [])];
                    if (op?.type === "remove") fp.splice(op.index, 1); else if (op?.type === "add") fp.push({});
                    return { ...f, featured_artists: v, featured_profiles: fp };
                  })} testid="dist-featured" />
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Language <span className="text-pink-600">*</span></label>
                    <select className="input-field" value={form.language} onChange={e => setForm({ ...form, language: e.target.value })} data-testid="dist-language"><option value="">Select…</option>{LANGUAGES.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Primary genre <span className="text-pink-600">*</span></label>
                    <select className="input-field" value={form.primary_genre} onChange={e => setForm({ ...form, primary_genre: e.target.value })} data-testid="dist-genre"><option value="">Select…</option>{GENRES.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Secondary genre</label>
                    <select className="input-field" value={form.secondary_genre} onChange={e => setForm({ ...form, secondary_genre: e.target.value })} data-testid="dist-genre2"><option value="">None</option>{GENRES.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">When should this release go live? <span className="text-pink-600">*</span></label>
                    <input type="date" min={minReleaseDate()} className="input-field" value={form.release_date} onChange={e => setForm({ ...form, release_date: e.target.value < minReleaseDate() ? minReleaseDate() : e.target.value })} data-testid="dist-date" />
                    {form.release_date && <div className="text-sm font-semibold text-slate-800 mt-1" data-testid="dist-date-written">Goes live on {fmtDate(form.release_date)}</div>}
                    <div className="text-[11px] text-slate-500 mt-1" data-testid="dist-date-reco">Pick at least 2 weeks ahead if you want your song considered for Spotify editorial playlists. Earliest possible: 7 days from today. We suggest a Friday — that is when playlists refresh.</div>
                    <div className="text-[11px] font-semibold text-slate-700 mt-1" data-testid="dist-date-approval-note">We approve your release within minutes. Your song goes live on the date you choose here.</div></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Explicit content? <span className="text-pink-600">*</span></label>
                    <div className="flex gap-2">{["no", "yes"].map(v => <button key={v} type="button" onClick={() => setForm({ ...form, explicit: v })} className={`text-xs px-4 py-2 rounded-full font-bold border ${form.explicit === v ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200"}`} data-testid={`dist-explicit-${v}`}>{v === "yes" ? "Yes" : "No"}</button>)}</div>
                    <div className="text-[11px] text-slate-400 mt-1">Mark Yes if the lyrics contain abusive or adult language. Getting this wrong can cause a takedown.</div></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">ISRC code</label>
                    <input className="input-field" value={form.isrc} onChange={e => setForm({ ...form, isrc: e.target.value })} data-testid="dist-isrc" />
                    <div className="text-[11px] text-slate-400 mt-1">Leave blank and we will allot one for you.</div></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Previously released?</label>
                    <div className="flex gap-2">{["no", "yes"].map(v => <button key={v} type="button" onClick={() => setForm({ ...form, previously_released: v })} className={`text-xs px-4 py-2 rounded-full font-bold border ${form.previously_released === v ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200"}`} data-testid={`dist-prev-${v}`}>{v === "yes" ? "Yes" : "No"}</button>)}</div>
                    {form.previously_released === "yes" && (
                      <input type="date" className="input-field mt-2" value={form.original_release_date} onChange={e => setForm({ ...form, original_release_date: e.target.value })} data-testid="dist-orig-date" />
                    )}
                    <div className="text-[11px] text-slate-400 mt-1">A re-release needs the original release date.</div></div>
                </div>
              </div>
            )}

            {section === 2 && (
              <div className="space-y-4" data-testid="dist-sec-2">
                <h3 className="font-heading font-bold text-slate-900">Audio File</h3>
                <div className="text-xs bg-slate-50 border border-slate-200 rounded-xl p-3 text-slate-600">
                  <b>Requirements:</b> WAV, 16-bit or 24-bit, 44.1 kHz or higher. Maximum 100 MB. Stereo, not mono. MP3 also accepted.
                </div>
                <div className="text-xs bg-amber-50 border border-amber-200 rounded-xl p-3 text-amber-800 flex gap-2"><AlertTriangle className="w-4 h-4 shrink-0" /> Upload the final mastered version. Once a release is live, changing the audio means a takedown and a fresh release.</div>
                <div>
                  <input ref={audioInputRef} type="file" accept=".wav,.mp3" className="hidden" onChange={async e => { const f = e.target.files?.[0]; if (f && await validateAudio(f)) setAudioFile(f); e.target.value = ""; }} data-testid="dist-audio-input" />
                  <button type="button" onClick={() => audioInputRef.current?.click()} className="btn-outline" data-testid="dist-audio-btn"><Upload className="w-4 h-4" /> {audioFile ? "Replace audio" : "Choose audio file"}</button>
                </div>
                {audioErr && <div className="text-xs text-red-600 font-semibold" data-testid="dist-audio-error">{audioErr}</div>}
                {audioMeta && (
                  <div className="card p-4 bg-slate-50" data-testid="dist-audio-preview">
                    <div className="flex items-center justify-between mb-2">
                      <div>
                        <div className="font-bold text-sm text-slate-900">{audioMeta.name}</div>
                        <div className="text-xs text-slate-500">{(audioMeta.size / 1024 / 1024).toFixed(1)} MB{audioMeta.duration ? ` · ${Math.floor(audioMeta.duration / 60)}:${String(Math.floor(audioMeta.duration % 60)).padStart(2, "0")}` : ""}</div>
                      </div>
                      <button type="button" onClick={() => { setAudioFile(null); setAudioMeta(null); }}><X className="w-4 h-4 text-slate-400" /></button>
                    </div>
                    {audioMeta.url && <audio controls src={audioMeta.url} className="w-full h-10" data-testid="dist-audio-player" />}
                  </div>
                )}
              </div>
            )}

            {section === 3 && (
              <div className="space-y-4" data-testid="dist-sec-3">
                <h3 className="font-heading font-bold text-slate-900">Artwork</h3>
                <div className="text-xs bg-slate-50 border border-slate-200 rounded-xl p-3 text-slate-600">
                  <b>Requirements:</b> 3000 × 3000 pixels, square, JPG or PNG, RGB colour, under 10 MB.
                </div>
                <div className="text-xs bg-pink-50 border border-pink-100 rounded-xl p-3 text-slate-700">
                  <div className="font-bold mb-1">Artwork rules — platforms reject art that breaks these:</div>
                  <ul className="list-disc pl-4 space-y-0.5">{ARTWORK_RULES.map(r => <li key={r}>{r}</li>)}</ul>
                </div>
                <div className="flex items-start gap-4 flex-wrap">
                  <div>
                    <input ref={artInputRef} type="file" accept=".jpg,.jpeg,.png" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) validateArt(f); e.target.value = ""; }} data-testid="dist-art-input" />
                    <button type="button" onClick={() => artInputRef.current?.click()} className="btn-outline" data-testid="dist-art-btn"><Upload className="w-4 h-4" /> {artFile ? "Replace artwork" : "Choose artwork"}</button>
                    {artDims && <div className="text-[11px] text-slate-500 mt-1">{artDims.w}×{artDims.h}px</div>}
                  </div>
                  {artUrl && <img src={artUrl} alt="artwork preview" className="w-32 h-32 rounded-xl object-cover border border-slate-200 shadow" data-testid="dist-art-preview" />}
                </div>
                {artErr && <div className="text-xs text-red-600 font-semibold" data-testid="dist-art-error">{artErr}</div>}
                <label className="flex items-start gap-2 text-sm p-3 bg-pink-50/50 rounded-xl border border-pink-100 cursor-pointer" data-testid="dist-art-rights">
                  <input type="checkbox" className="mt-1" checked={form.artwork_rights} onChange={e => setForm({ ...form, artwork_rights: e.target.checked })} />
                  <span>I own or have permission to use this artwork.</span>
                </label>
              </div>
            )}

            {section === 4 && (
              <div className="space-y-4" data-testid="dist-sec-4">
                <h3 className="font-heading font-bold text-slate-900">Credits</h3>
                <p className="text-xs text-slate-500">These feed the metadata and royalty registration. Enter them exactly as they should appear.</p>
                <div className="grid md:grid-cols-2 gap-4">
                  <RepeatableField label="Singer(s)" values={form.singers} onChange={v => setForm(f => ({ ...f, singers: v }))} required testid="dist-singers" field="singers" pending={pending} />
                  <RepeatableField label="Lyricist" values={form.lyricists} onChange={v => setForm(f => ({ ...f, lyricists: v }))} required testid="dist-lyricists" field="lyricists" pending={pending} hint="The lyricist has a royalty right under Indian law that cannot be signed away. Enter the correct name." />
                  <RepeatableField label="Composer" values={form.composers} onChange={v => setForm(f => ({ ...f, composers: v }))} required testid="dist-composers" field="composers" pending={pending} hint="The composer has a royalty right under Indian law that cannot be signed away. Enter the correct name." />
                  <RepeatableField label="Music director" values={form.music_directors} onChange={v => setForm(f => ({ ...f, music_directors: v }))} required testid="dist-directors" field="music_directors" pending={pending} />
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Producer / mix & master engineer</label>
                    <input className="input-field" value={form.producer_engineer} onChange={e => setForm({ ...form, producer_engineer: e.target.value })} data-testid="dist-producer" /></div>
                  <div>
                    <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Label name <span className="text-pink-600">*</span></label>
                    <input className="input-field" value={form.label_name} onChange={e => setForm({ ...form, label_name: e.target.value, independent_label: false })} disabled={form.independent_label} data-testid="dist-label" />
                    <label className="flex items-center gap-2 text-xs mt-2 cursor-pointer" data-testid="dist-independent">
                      <input type="checkbox" checked={form.independent_label} onChange={e => setForm({ ...form, independent_label: e.target.checked })} />
                      Releasing independently (uses your artist name)
                    </label>
                  </div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Copyright line (℗) <span className="text-pink-600">*</span></label>
                    <input className="input-field" value={form.p_line} onChange={e => setForm({ ...form, p_line: e.target.value })} data-testid="dist-pline" /></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Publishing line (©) <span className="text-pink-600">*</span></label>
                    <input className="input-field" value={form.c_line} onChange={e => setForm({ ...form, c_line: e.target.value })} data-testid="dist-cline" /></div>
                </div>
              </div>
            )}

            {section === 5 && (
              <div className="space-y-4" data-testid="dist-sec-5">
                <h3 className="font-heading font-bold text-slate-900">Artist Profiles</h3>
                <div className="grid md:grid-cols-2 gap-4">
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Instagram profile <span className="text-pink-600">*</span></label>
                    <input className="input-field" placeholder="@handle or URL" value={form.instagram} onChange={e => setForm({ ...form, instagram: e.target.value })} data-testid="dist-instagram" /></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Spotify artist profile</label>
                    <input className="input-field" value={form.spotify_profile} onChange={e => setForm({ ...form, spotify_profile: e.target.value })} data-testid="dist-spotify" />
                    <div className="text-[11px] text-slate-400 mt-1">Released before? Paste your Spotify artist link so this goes on the same profile. First release? Leave blank and we'll create one.</div></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Apple Music artist profile</label>
                    <input className="input-field" value={form.apple_profile} onChange={e => setForm({ ...form, apple_profile: e.target.value })} data-testid="dist-apple" /></div>
                  <div><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">YouTube channel</label>
                    <input className="input-field" value={form.youtube_channel} onChange={e => setForm({ ...form, youtube_channel: e.target.value })} data-testid="dist-youtube" /></div>
                </div>
                {form.featured_artists.length > 0 && (
                  <div className="space-y-4 pt-4 border-t border-slate-100" data-testid="dist-featured-profiles">
                    <h4 className="font-heading font-bold text-slate-900">Featured artists</h4>
                    <p className="text-sm text-slate-600">Add each featured artist's profile links so the release appears on their artist page too. Leave blank if they have not released before.</p>
                    {form.featured_artists.map((name, i) => {
                      const fp = (form.featured_profiles || [])[i] || {};
                      const setFp = (k, val) => setForm(f => { const arr = [...(f.featured_profiles || [])]; arr[i] = { ...(arr[i] || {}), [k]: val }; return { ...f, featured_profiles: arr }; });
                      return (
                        <div key={i} className="rounded-2xl border border-slate-200 p-4" data-testid={`dist-feat-block-${i}`}>
                          <div className="font-bold text-slate-900 mb-3" data-testid={`dist-feat-name-${i}`}>{name}</div>
                          <div className="grid md:grid-cols-2 gap-4">
                            {FEAT_FIELDS.map(([k, l]) => (
                              <div key={k}><label className="text-xs font-bold text-slate-500 uppercase mb-1 block">{l}</label>
                                <input className="input-field" value={fp[k] || ""} onChange={e => setFp(k, e.target.value)} data-testid={`dist-feat-${i}-${k}`} />
                                {k === "spotify_profile" && <div className="text-[11px] text-slate-400 mt-1">Released before? Paste their Spotify artist link so this goes on the same profile. First release? Leave blank and we'll create one.</div>}</div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {section === 6 && (
              <div className="space-y-4" data-testid="dist-sec-6">
                <h3 className="font-heading font-bold text-slate-900">Terms & Submit</h3>
                <div className="text-xs bg-slate-50 border border-slate-200 rounded-xl p-3 text-slate-600 whitespace-pre-line" data-testid="dist-terms">{cfg?.terms || ""}</div>
                <label className="flex items-start gap-2 text-sm p-3 bg-pink-50/50 rounded-xl border border-pink-100 cursor-pointer" data-testid="dist-confirm-rights">
                  <input type="checkbox" className="mt-1" checked={form.confirm_rights} onChange={e => setForm({ ...form, confirm_rights: e.target.checked })} />
                  <span>I confirm that I hold all rights to this recording, that every sample is cleared, and that all contributors have been paid or have signed releases.</span>
                </label>
                {busy && (audioProgress > 0 || artProgress > 0) && (
                  <div className="text-xs text-slate-500">Uploading files… audio {audioProgress}% · artwork {artProgress}%</div>
                )}
                <button onClick={submit} disabled={busy} className="btn-primary w-full md:w-auto disabled:opacity-50" data-testid="dist-submit">
                  {busy ? "Submitting…" : "Submit for Distribution"}
                </button>
              </div>
            )}

            <div className="flex justify-between mt-6 pt-4 border-t border-slate-100">
              <button onClick={() => setSection(Math.max(1, section - 1))} disabled={section === 1} className="btn-outline text-xs disabled:opacity-40" data-testid="dist-prev-section">Back</button>
              {section < 6 && <button onClick={goNext} className="btn-primary text-xs" data-testid="dist-next-section">Continue</button>}
            </div>
          </div>
        </>
      )}

      {tab === "mine" && (
        <div className="space-y-4" data-testid="dist-mine">
          {mine.length === 0 && <div className="card p-10 text-center text-slate-400">No releases yet. Submit your first one.</div>}
          {mine.map(r => {
            const p = r.payload || {};
            const smeta = DIST_STATUS_META[r.dist_status] || DIST_STATUS_META.submitted;
            const livePlatforms = (p.platforms || []).filter(x => x.status === "live" && !x.excluded);
            return (
              <div key={r.id} className="card p-5" data-testid={`dist-req-${r.id}`}>
                <div className="flex items-start justify-between flex-wrap gap-3 mb-3">
                  <div className="flex items-center gap-3">
                    <ReleaseDate date={p.release_date} status={r.dist_status} info={r.release_info} testid={`dist-rd-${r.id}`} />
                    {(p.artwork?.key) && (
                      <ArtworkThumb rid={r.id} />
                    )}
                    <div>
                      <div className="font-heading font-bold text-slate-900">{p.song_title}</div>
                      <div className="text-xs text-slate-500">{p.release_type} · {p.primary_artist} · {p.language}</div>
                    </div>
                  </div>
                  <span className={`text-xs font-bold px-2 py-1 rounded-full ${smeta.cls}`}>{smeta.label}</span>
                </div>
                <LiveLinks r={r} />
                <ReleaseCountdown r={r} onDone={load} />

                {/* status stepper */}
                <div className="flex items-center gap-1 mb-3">
                  {DIST_FLOW.map((s, i) => {
                    const cur = r.dist_status === "submitted" ? 0 : DIST_FLOW.indexOf(r.dist_status);
                    const reached = r.dist_status === "needs_fixing" ? i === 0 : i <= cur;
                    return (
                      <div key={s} className="flex-1" data-testid={`dist-stage-${s}-${r.id}`}>
                        <div className={`h-1.5 rounded-full ${reached ? (s === "checks" ? "bg-emerald-500" : "cm-gradient") : "bg-slate-200"}`} />
                        <div className={`text-[9px] mt-1 font-bold uppercase tracking-wide ${reached ? (s === "checks" ? "text-emerald-700" : "text-slate-700") : "text-slate-400"}`}>{s === "checks" && reached ? "✓ " : ""}{FLOW_LABEL[s]}</div>
                        {s === "checks" && reached && r.checks?.finished_at && <div className="text-[9px] text-slate-400">{new Date(r.checks.finished_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</div>}
                        {s === "checks" && r.dist_status === "submitted" && <div className="text-[9px] text-slate-500" data-testid={`dist-checks-running-${r.id}`}>Running checks…</div>}
                      </div>
                    );
                  })}
                </div>

                {r.dist_status === "needs_fixing" && (
                  <div className="text-xs bg-red-50 border border-red-200 rounded-xl p-3 text-red-800 mb-3">
                    <b>Needs fixing:</b> {r.fix_reason}
                    <FixDetails r={r} onDone={load} />
                    <div className="flex gap-2 mt-2">
                      <button onClick={() => reupload(r.id, "audio")} className="btn-outline text-xs">Re-upload audio</button>
                      <button onClick={() => reupload(r.id, "artwork")} className="btn-outline text-xs">Re-upload artwork</button>
                      <button onClick={() => resubmit(r.id)} className="btn-primary text-xs" data-testid={`dist-resubmit-${r.id}`}>Resubmit</button>
                    </div>
                  </div>
                )}

                {(p.platforms || []).length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Platforms · {livePlatforms.length}/{p.platforms.filter(x => !x.excluded).length} live</div>
                    {p.platforms.filter(x => !x.excluded).map(pl => (
                      <div key={pl.key} className="flex items-center justify-between gap-2 px-3 py-1.5 rounded-lg border border-slate-100" data-testid={`dist-plat-${r.id}-${pl.key}`}>
                        <span className="text-xs font-bold text-slate-800">{pl.name}</span>
                        <span className="flex items-center gap-2">
                          {pl.live_url && pl.status === "live" && <a href={pl.live_url} target="_blank" rel="noreferrer" className="text-[11px] text-pink-600 font-bold flex items-center gap-1"><ExternalLink className="w-3 h-3" /> Open</a>}
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${(PLATFORM_META[pl.status] || PLATFORM_META.not_started).cls}`}>{(PLATFORM_META[pl.status] || PLATFORM_META.not_started).label}</span>
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {(["delivered", "live"].includes(r.dist_status) || r.live_date) && <ReportRequest rid={r.id} st={reportStates[r.id]} months={reportMonths} onChange={load} />}
              </div>
            );
          })}
        </div>
      )}

      {tab === "reports" && (
        <div className="space-y-4" data-testid="dist-reports">
          {mine.every(r => !(r.payload?.reports || []).length) && (
            <div className="card p-8 text-center text-slate-500" data-testid="dist-reports-empty">
              {cfg?.royalty_empty_message || "Your first report will appear after your release completes a full reporting cycle."}
            </div>
          )}
          {mine.filter(r => (r.payload?.reports || []).length > 0).map(r => (
            <div key={r.id} className="card p-5">
              <div className="font-heading font-bold text-slate-900 mb-3">{r.payload?.song_title}</div>
              <div className="space-y-2">
                {(r.payload.reports || []).map((rep, i) => (
                  <div key={rep.id} className="flex items-center justify-between gap-3 p-3 rounded-xl bg-slate-50 flex-wrap" data-testid={`dist-report-${rep.id}`}>
                    <div>
                      <div className="font-bold text-sm text-slate-900">{rep.period || "Report"}</div>
                      <div className="text-xs text-slate-500">
                        {rep.total_streams != null && <>{Number(rep.total_streams).toLocaleString("en-IN")} streams · </>}
                        {rep.total_earnings != null && <>₹{Number(rep.total_earnings).toLocaleString("en-IN")} earned</>}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] font-bold px-2 py-1 rounded-full ${rep.payout_status === "paid" ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"}`}>
                        {rep.payout_status === "paid" ? `Paid${rep.payout_amount != null ? ` ₹${Number(rep.payout_amount).toLocaleString("en-IN")}` : ""}${rep.payout_date ? ` · ${fmtDate(rep.payout_date)}` : ""}` : "Payout pending"}
                      </span>
                      <button onClick={() => downloadReport(r.id, i, rep.name)} className="btn-outline text-xs" data-testid={`dist-report-dl-${rep.id}`}><FileDown className="w-3 h-3" /> Download</button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {showPlatformModal && (
        <div className="fixed inset-0 z-[9999] bg-black/60 flex items-center justify-center p-4" onClick={() => setShowPlatformModal(false)}>
          <div className="bg-white rounded-3xl w-full max-w-2xl p-6 max-h-[80vh] overflow-y-auto" onClick={e => e.stopPropagation()} data-testid="platform-modal">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-xl font-heading font-extrabold text-slate-900">All 150+ platforms</h3>
              <button onClick={() => setShowPlatformModal(false)}><X className="w-5 h-5 text-slate-400" /></button>
            </div>
            <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-2">
              {allPlats.map(p => (
                <div key={p} className="flex items-center gap-2 text-sm text-slate-700"><CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" /> {p}</div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ArtworkThumb({ rid }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let alive = true;
    api.get(`/artist/distribution/requests/${rid}/artwork`, { responseType: "blob" })
      .then(res => { if (alive) setUrl(URL.createObjectURL(res.data)); })
      .catch(() => {});
    return () => { alive = false; };
  }, [rid]);
  if (!url) return <div className="w-12 h-12 rounded-lg bg-slate-100 flex items-center justify-center"><Music className="w-5 h-5 text-slate-300" /></div>;
  return <img src={url} alt="artwork" className="w-12 h-12 rounded-lg object-cover border border-slate-200" />;
}
