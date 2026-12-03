import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import api from "@/lib/api";
import { MyTalentBlock } from "@/pages/artist/MyTalentProfile";
import { PhotoCover, isOwnPhoto, ownPhotoUrl } from "@/components/creator/CreatorAvatar";
import { toast } from "sonner";
import { Search, Music, Play, Pause, X, Instagram, MapPin, Mic, PenLine, Sparkles, Heart, ExternalLink, MessageSquare } from "lucide-react";

const CATS = [
  { key: "model", label: "Models" },
  { key: "female_vocalist", label: "Female Vocalists" },
  { key: "male_vocalist", label: "Male Vocalists" },
  { key: "vocalist", label: "Vocalists" },
  { key: "lyricist", label: "Lyricists" },
  { key: "music_director", label: "Music Directors" },
];

const CATEGORY_LABEL = Object.fromEntries(CATS.map(c => [c.key, c.label]));
const VOCAL_CAT = new Set(["female_vocalist", "male_vocalist", "vocalist"]);
const HAS_AUDIO = new Set(["female_vocalist", "male_vocalist", "music_director", "vocalist"]);
const BACKEND = process.env.REACT_APP_BACKEND_URL;

// Streaming-only player — no download, no right-click "Save audio"
function StreamPlayer({ talentId, sampleIndex, title }) {
  const [playing, setPlaying] = useState(false);
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const audioRef = useRef(null);

  const play = async () => {
    if (audioRef.current && url) {
      audioRef.current.play();
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.post(`/talent/${talentId}/sample-link?sample_index=${sampleIndex}`);
      const backend = process.env.REACT_APP_BACKEND_URL;
      setUrl(`${backend}${data.url}`);
      // Kick play after src set
      setTimeout(() => audioRef.current && audioRef.current.play().catch(() => {}), 100);
    } catch (err) { toast.error("Could not load sample"); }
    finally { setLoading(false); }
  };

  return (
    <div className="flex items-center gap-2 p-2 bg-slate-50 rounded-lg" data-testid={`talent-sample-${sampleIndex}`}>
      <button
        onClick={() => playing ? audioRef.current?.pause() : play()}
        disabled={loading}
        className="w-9 h-9 rounded-full cm-gradient flex items-center justify-center text-white shrink-0"
      >
        {loading ? <span className="animate-spin">…</span> : playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
      </button>
      <div className="flex-1 min-w-0">
        <div className="text-sm font-semibold truncate">{title || `Sample ${sampleIndex + 1}`}</div>
        {url && (
          <audio
            ref={audioRef}
            src={url}
            controls
            controlsList="nodownload noplaybackrate noremoteplayback"
            onContextMenu={e => e.preventDefault()}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            className="w-full mt-1"
            style={{ height: 32 }}
          />
        )}
      </div>
    </div>
  );
}

function EnquiryModal({ talent, onClose, onSent }) {
  const [f, setF] = useState({ project_name: "", language: "", genre: "", requirement: "", recording_pref: "", deadline: "", reference_link: "", message: "", services_needed: [], project_type: "" });
  const [busy, setBusy] = useState(false);
  const cat = talent.category;

  const submit = async () => {
    setBusy(true);
    try {
      await api.post("/talent-enquiries", { talent_id: talent.id, ...f });
      toast.success("Enquiry sent — Cross Media will connect you shortly.");
      onSent?.();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-auto p-6" onClick={e => e.stopPropagation()} data-testid="talent-enquiry-modal">
        <div className="flex justify-between items-start mb-4">
          <div>
            <h3 className="text-xl font-heading font-extrabold">Enquire about {talent.name}</h3>
            <p className="text-xs text-slate-500 mt-1">Cross Media will connect you. Your details are already attached to this enquiry.</p>
          </div>
          <button onClick={onClose}><X className="w-5 h-5 text-slate-400" /></button>
        </div>
        <div className="space-y-3">
          <input placeholder="Song / project name" className="input-field" value={f.project_name} onChange={e => setF({...f, project_name: e.target.value})} data-testid="enq-project-name" />
          {cat === "music_director" && (
            <select className="input-field" value={f.project_type} onChange={e => setF({...f, project_type: e.target.value})} data-testid="enq-project-type">
              <option value="">Project type</option>
              <option>Single</option><option>EP / Album</option><option>Film</option><option>Ad / Jingle</option><option>Other</option>
            </select>
          )}
          {VOCAL_CAT.has(cat) && (
            <>
              <input placeholder="Language" className="input-field" value={f.language} onChange={e => setF({...f, language: e.target.value})} />
              <input placeholder="Genre" className="input-field" value={f.genre} onChange={e => setF({...f, genre: e.target.value})} />
              <select className="input-field" value={f.requirement} onChange={e => setF({...f, requirement: e.target.value})}>
                <option value="">Requirement</option><option>Duet</option><option>Feature</option><option>Chorus / Backing Vocals</option><option>Live Show</option>
              </select>
              <select className="input-field" value={f.recording_pref} onChange={e => setF({...f, recording_pref: e.target.value})}>
                <option value="">Recording preference</option><option>In-studio</option><option>Remote</option><option>Either</option>
              </select>
            </>
          )}
          {cat === "lyricist" && (
            <>
              <input placeholder="Language" className="input-field" value={f.language} onChange={e => setF({...f, language: e.target.value})} />
              <input placeholder="Genre / mood" className="input-field" value={f.genre} onChange={e => setF({...f, genre: e.target.value})} />
              <select className="input-field" value={f.requirement} onChange={e => setF({...f, requirement: e.target.value})}>
                <option value="">Requirement</option><option>Full Song</option><option>Hook Only</option><option>Rap Verse</option><option>Rewrite</option>
              </select>
            </>
          )}
          {cat === "music_director" && (
            <>
              <input placeholder="Genre" className="input-field" value={f.genre} onChange={e => setF({...f, genre: e.target.value})} />
              <input placeholder="Services needed (comma separated)" className="input-field" value={f.services_needed.join(", ")} onChange={e => setF({...f, services_needed: e.target.value.split(",").map(s => s.trim()).filter(Boolean)})} />
            </>
          )}
          {cat === "model" && (
            <input placeholder="Shoot type / requirement" className="input-field" value={f.requirement} onChange={e => setF({...f, requirement: e.target.value})} />
          )}
          <input placeholder="Deadline (or 'Flexible')" className="input-field" value={f.deadline} onChange={e => setF({...f, deadline: e.target.value})} />
          <input placeholder="Reference track link (optional)" className="input-field" value={f.reference_link} onChange={e => setF({...f, reference_link: e.target.value})} />
          <textarea rows={3} placeholder="Message (optional)" className="input-field" value={f.message} onChange={e => setF({...f, message: e.target.value})} />
          <button disabled={busy || !f.project_name} onClick={submit} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="enq-send">
            {busy ? "Sending…" : "Send Enquiry"}
          </button>
        </div>
      </div>
    </div>
  );
}

function TalentDetail({ talent, onClose, onEnquire }) {
  return (
    <div className="fixed inset-0 bg-black/60 z-40 flex items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-3xl max-h-[92vh] overflow-y-auto" onClick={e => e.stopPropagation()} data-testid="talent-detail">
        <div className="relative">
          <PhotoCover name={talent.name} src={talent.photo_url} size={96} className="w-full h-56" testid="talent-detail-photo" />
          <button onClick={onClose} className="absolute top-4 right-4 bg-white/90 w-9 h-9 rounded-full flex items-center justify-center"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-6 space-y-5">
          <div>
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 className="text-2xl font-heading font-extrabold">{talent.name}</h3>
                <div className="text-sm text-slate-500 mt-1 flex items-center gap-3 flex-wrap">
                  {talent.city && <span className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{talent.city}</span>}
                  {talent.instagram && <a href={talent.instagram.startsWith("http") ? talent.instagram : `https://instagram.com/${talent.instagram.replace(/^@/, "")}`} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-pink-600 hover:underline"><Instagram className="w-3.5 h-3.5" />{talent.instagram}</a>}
                </div>
              </div>
              <span className={`text-xs font-bold px-2 py-1 rounded-full ${talent.available ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{talent.available ? "Available" : "Busy"}</span>
            </div>
          </div>

          {talent.bio && <p className="text-sm text-slate-700 leading-relaxed">{talent.bio}</p>}

          <div className="grid md:grid-cols-2 gap-3 text-sm">
            {(talent.languages?.length > 0) && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">Languages</b><div>{talent.languages.join(", ")}</div></div>}
            {(talent.genres?.length > 0) && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">Genres</b><div className="flex flex-wrap gap-1 mt-1">{talent.genres.map(g => <span key={g} className="text-[11px] px-2 py-0.5 rounded-full bg-pink-50 text-pink-700 font-semibold">{g}</span>)}</div></div>}
            {(talent.services?.length > 0) && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">Services</b><div>{talent.services.join(" • ")}</div></div>}
            {talent.vocal_style && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">Vocal style</b><div>{talent.vocal_style}</div></div>}
            {talent.studio_city && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">In-studio</b><div>{talent.studio_city}</div></div>}
            {talent.remote_recording && <div><b className="text-slate-500 uppercase text-[10px] tracking-wide">Remote recording</b><div>Available</div></div>}
          </div>

          {(talent.audio_samples?.length > 0) && (
            <div>
              <h4 className="text-sm font-bold text-slate-500 uppercase mb-2">Voice Samples</h4>
              <div className="space-y-2">
                {talent.audio_samples.map((s, i) => (
                  <StreamPlayer key={i} talentId={talent.id} sampleIndex={i} title={s.title} />
                ))}
              </div>
            </div>
          )}

          {(talent.released_songs?.length > 0) && (
            <div>
              <h4 className="text-sm font-bold text-slate-500 uppercase mb-2">{talent.category === "lyricist" ? "Notable Released Songs" : "Past Work"}</h4>
              <ul className="space-y-1 text-sm">
                {talent.released_songs.map((s, i) => (
                  <li key={i} className="flex items-center gap-2">
                    <Music className="w-3.5 h-3.5 text-slate-400" />
                    <span><b>{s.name}</b>{s.artist && <span className="text-slate-500"> — {s.artist}</span>}</span>
                    {s.link && <a href={s.link} target="_blank" rel="noreferrer" className="text-pink-600 flex items-center gap-1 text-xs">Listen <ExternalLink className="w-3 h-3" /></a>}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {(talent.photos || []).filter(isOwnPhoto).length > 0 && (
            <div className="grid grid-cols-4 gap-2">
              {talent.photos.filter(isOwnPhoto).slice(0, 4).map((p, i) => <img key={i} src={ownPhotoUrl(p)} alt="" className="rounded-lg object-cover aspect-square" />)}
            </div>
          )}

          {talent.category !== "model" && (
            <div className="p-3 rounded-xl bg-pink-50 border border-pink-100 text-xs text-pink-800">
              Need a contract for credits and royalties? <a href="/artist/services" className="font-bold underline">Our Rights & Royalties team can help.</a>
            </div>
          )}

          <button onClick={onEnquire} className="btn-primary w-full justify-center" data-testid="talent-detail-enquire">
            <MessageSquare className="w-4 h-4" /> Send Enquiry
          </button>
        </div>
      </div>
    </div>
  );
}

function TalentCard({ t, onOpen }) {
  const releasedCount = (t.released_songs || []).length;
  const secondary =
    t.category === "lyricist" ? `${releasedCount} released song${releasedCount === 1 ? "" : "s"}` :
    t.category === "music_director" ? `${releasedCount} credit${releasedCount === 1 ? "" : "s"}` :
    (t.genres || []).slice(0, 2).join(" • ");
  return (
    <button onClick={onOpen} className="card overflow-hidden text-left hover:shadow-lg transition group" data-testid={`talent-card-${t.id}`}>
      <div className="relative">
        <PhotoCover name={t.name} src={t.photo_url} size={80} className="w-full h-44" testid={`talent-photo-${t.id}`} />
        <span className={`absolute top-2 right-2 text-[10px] font-bold px-2 py-0.5 rounded-full ${t.available ? "bg-emerald-500 text-white" : "bg-slate-800 text-white"}`}>{t.available ? "Available" : "Busy"}</span>
        {HAS_AUDIO.has(t.category) && (t.audio_samples?.length > 0) && (
          <span className="absolute bottom-2 left-2 text-[10px] font-bold px-2 py-0.5 rounded-full bg-black/60 text-white flex items-center gap-1"><Play className="w-3 h-3" /> {t.audio_samples.length}</span>
        )}
      </div>
      <div className="p-3">
        <div className="font-heading font-bold truncate">{t.name}</div>
        <div className="text-xs text-slate-500 flex items-center gap-1"><MapPin className="w-3 h-3" /> {t.city || "—"}</div>
        {secondary && <div className="text-xs text-slate-600 mt-1 truncate">{secondary}</div>}
      </div>
    </button>
  );
}

export default function FindTalent() {
  const [searchParams] = useSearchParams();
  const initialCat = searchParams.get("category");
  const deepTalent = searchParams.get("talent");
  const [tab, setTab] = useState(initialCat && CATS.some(c => c.key === initialCat) ? initialCat : "model");
  const [list, setList] = useState([]);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState({ q: "", city: "", language: "", genre: "", service: "", remote: false });
  const [selected, setSelected] = useState(null);
  const [enquiring, setEnquiring] = useState(null);
  const [enquiries, setEnquiries] = useState([]);

  const load = async () => {
    if (tab === "my_enquiries") {
      const r = await api.get("/talent-enquiries");
      setEnquiries(r.data);
      return;
    }
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("category", tab);
      Object.entries(filters).forEach(([k, v]) => { if (v) params.set(k, String(v)); });
      const r = await api.get(`/talent?${params}`);
      setList(r.data);
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, [tab, filters.q, filters.city, filters.language, filters.genre, filters.service, filters.remote]);

  // Deep-link a talent id → open its detail view once the list is ready
  useEffect(() => {
    if (!deepTalent || list.length === 0) return;
    const t = list.find(x => x.id === deepTalent);
    if (t) setSelected(t);
  }, [deepTalent, list]);

  const [enqCatFilter, setEnqCatFilter] = useState("all");
  const filteredEnquiries = useMemo(() => enquiries.filter(e => enqCatFilter === "all" || e.category === enqCatFilter), [enquiries, enqCatFilter]);

  return (
    <div className="p-8">
      <div className="flex flex-wrap items-start justify-between gap-4 mb-2">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-3xl font-heading font-extrabold text-slate-900">Find Talent</h1>
            <span className="text-xs font-bold px-2 py-1 rounded-full bg-emerald-100 text-emerald-700">Free for Artists</span>
          </div>
          <p className="text-sm text-slate-500 mt-1 max-w-2xl" data-testid="find-talent-intro">Models, singers, lyricists and music directors for your projects. Free for every artist.</p>
          <Link to="/artist/influencer-marketing" className="text-xs font-semibold text-pink-600 hover:underline mt-1 inline-block" data-testid="find-talent-crosslink">Looking for creators to post reels for your song? → Influencer Marketing</Link>
        </div>
      </div>

      <MyTalentBlock />

      {/* Tabs */}
      <div className="flex gap-2 mb-6 overflow-x-auto pb-1 border-b border-slate-200">
        {CATS.map(c => (
          <button
            key={c.key}
            onClick={() => setTab(c.key)}
            className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 transition ${tab === c.key ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500 hover:text-slate-800"}`}
            data-testid={`talent-tab-${c.key}`}
          >{c.label}</button>
        ))}
        <button
          onClick={() => setTab("my_enquiries")}
          className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 transition ${tab === "my_enquiries" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500 hover:text-slate-800"}`}
          data-testid="talent-tab-my_enquiries"
        >My Enquiries</button>
      </div>

      {tab !== "my_enquiries" && (
        <>
          {/* Filters */}
          <div className="card p-4 mb-4">
            <div className="grid md:grid-cols-6 gap-2 items-center">
              <div className="relative md:col-span-2">
                <Search className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
                <input placeholder="Search by name" className="input-field pl-9" value={filters.q} onChange={e => setFilters({...filters, q: e.target.value})} data-testid="talent-filter-q" />
              </div>
              <input placeholder="City" className="input-field" value={filters.city} onChange={e => setFilters({...filters, city: e.target.value})} data-testid="talent-filter-city" />
              {(VOCAL_CAT.has(tab) || tab === "lyricist") && (
                <input placeholder="Language" className="input-field" value={filters.language} onChange={e => setFilters({...filters, language: e.target.value})} data-testid="talent-filter-language" />
              )}
              {tab !== "model" && (
                <input placeholder="Genre" className="input-field" value={filters.genre} onChange={e => setFilters({...filters, genre: e.target.value})} data-testid="talent-filter-genre" />
              )}
              {(VOCAL_CAT.has(tab) || tab === "music_director") && (
                <input placeholder="Service" className="input-field" value={filters.service} onChange={e => setFilters({...filters, service: e.target.value})} data-testid="talent-filter-service" />
              )}
              {VOCAL_CAT.has(tab) && (
                <label className="text-xs text-slate-600 flex items-center gap-2">
                  <input type="checkbox" checked={filters.remote} onChange={e => setFilters({...filters, remote: e.target.checked})} data-testid="talent-filter-remote" /> Remote OK
                </label>
              )}
            </div>
          </div>

          {loading ? (
            <div className="card p-10 text-center text-slate-400">Loading…</div>
          ) : list.length === 0 ? (
            <div className="card p-10 text-center text-slate-400">No {CATEGORY_LABEL[tab]?.toLowerCase()} match your filters yet.</div>
          ) : (
            <div className="grid md:grid-cols-3 lg:grid-cols-4 gap-4">
              {list.map(t => <TalentCard key={t.id} t={t} onOpen={() => setSelected(t)} />)}
            </div>
          )}
        </>
      )}

      {tab === "my_enquiries" && (
        <>
          <div className="flex flex-wrap gap-2 mb-4">
            <select className="input-field w-auto text-sm" value={enqCatFilter} onChange={e => setEnqCatFilter(e.target.value)} data-testid="my-enq-cat-filter">
              <option value="all">All categories</option>
              {CATS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </div>
          {filteredEnquiries.length === 0 ? (
            <div className="card p-10 text-center text-slate-400">No enquiries yet.</div>
          ) : (
            <div className="space-y-2">
              {filteredEnquiries.map(e => (
                <div key={e.id} className="card p-4" data-testid={`my-enq-${e.id}`}>
                  <div className="flex items-center justify-between flex-wrap gap-3">
                    <div>
                      <div className="font-heading font-bold">{e.talent_name}</div>
                      <div className="text-xs text-slate-500 flex items-center gap-2 mt-0.5">
                        <span className="px-2 py-0.5 rounded-full bg-pink-50 text-pink-700 font-semibold">{CATEGORY_LABEL[e.category] || e.category}</span>
                        <span>· {new Date(e.created_at).toLocaleDateString()}</span>
                      </div>
                    </div>
                    <span className={`text-xs font-bold px-3 py-1 rounded-full ${
                      e.status === "new" ? "bg-blue-100 text-blue-700" :
                      e.status === "in_progress" ? "bg-amber-100 text-amber-700" :
                      e.status === "connected" ? "bg-emerald-100 text-emerald-700" :
                      "bg-slate-100 text-slate-500"
                    }`}>{e.status.replace(/_/g, " ")}</span>
                  </div>
                  {e.talent_contact && (
                    <div className="mt-2 pt-2 border-t border-slate-100 text-sm" data-testid={`my-enq-contact-${e.id}`}>
                      <span className="text-[10px] font-bold text-emerald-700 uppercase tracking-widest">Contact shared</span>
                      <div className="text-slate-700 mt-0.5">
                        {e.talent_contact.phone && <span className="mr-4">{e.talent_contact.phone}</span>}
                        {e.talent_contact.email && <span>{e.talent_contact.email}</span>}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {selected && <TalentDetail talent={selected} onClose={() => setSelected(null)} onEnquire={() => { setEnquiring(selected); }} />}
      {enquiring && <EnquiryModal talent={enquiring} onClose={() => setEnquiring(null)} onSent={() => { setEnquiring(null); setSelected(null); load(); }} />}
    </div>
  );
}
