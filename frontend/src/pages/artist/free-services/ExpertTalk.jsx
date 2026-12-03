import { useEffect, useState } from "react";
import api from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { LeaveGuard } from "@/components/nav/LeaveGuard";
import { toast } from "sonner";
import { Mic, X, CheckCircle2, ChevronDown, ChevronUp, MessageCircle, CalendarClock, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

const CONTACTS = ["Call", "WhatsApp", "Google Meet"];
const ET_META = {
  new: { label: "Requested", cls: "bg-slate-100 text-slate-700" },
  scheduled: { label: "Scheduled", cls: "bg-blue-100 text-blue-700" },
  closed: { label: "Closed", cls: "bg-slate-200 text-slate-500" },
};
const STAGES = [{ v: "unreleased", l: "Unreleased" }, { v: "already_released", l: "Already released" }, { v: "not_decided", l: "Not decided" }];

export default function ExpertTalk() {
  const [cfg, setCfg] = useState(null);
  const [mine, setMine] = useState([]);
  const [form, setForm] = useState({
    topic: "", extra_topics: [], project_name: "", project_link: "", release_stage: "",
    days: [], slots: [], contact_method: "Call", message: "",
  });
  const [showCtx, setShowCtx] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirmation, setConfirmation] = useState(null);
  const [siteSettings, setSiteSettings] = useState(null);

  const load = async () => {
    const [c, r, s] = await Promise.all([
      api.get("/artist/expert-talk/config"),
      api.get("/artist/expert-talk/requests"),
      api.get("/public/site-settings").catch(() => ({ data: null })),
    ]);
    setCfg(c.data); setMine(r.data); setSiteSettings(s.data);
  };
  useEffect(() => { load(); }, []);

  const openReq = mine.find(r => ["new", "scheduled"].includes(r.et_status || "new"));
  const lastClosed = !openReq && mine[0]?.et_status === "closed" ? mine[0] : null;
  const topics = cfg?.topics || [];
  const flatTopics = topics.flatMap(g => g.items);

  const toggleExtra = (t) => {
    setForm(f => {
      if (f.extra_topics.includes(t)) return { ...f, extra_topics: f.extra_topics.filter(x => x !== t) };
      if (f.extra_topics.length >= 2) { toast.error("Pick up to 2 extra topics"); return f; }
      return { ...f, extra_topics: [...f.extra_topics, t] };
    });
  };
  const toggleArr = (key, v, max) => setForm(f => f[key].includes(v) ? { ...f, [key]: f[key].filter(x => x !== v) } : { ...f, [key]: [...f[key], v].slice(0, max || 6) });

  const submit = async () => {
    if (!form.topic) return toast.error("Please pick a topic");
    if (!form.days.length) return toast.error("Pick at least one day");
    if (!form.slots.length) return toast.error("Pick at least one time slot");
    if (!form.message.trim()) return toast.error("Tell us briefly what you need help with");
    setBusy(true);
    try {
      await api.post("/artist/expert-talk/requests", form);
      setConfirmation({ ...form });
      setForm({ topic: "", extra_topics: [], project_name: "", project_link: "", release_stage: "", days: [], slots: [], contact_method: "Call", message: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed to submit"); }
    finally { setBusy(false); }
  };

  const cancelOpen = async () => {
    if (!openReq) return;
    try { await api.post(`/artist/expert-talk/requests/${openReq.id}/cancel`); toast.success("Cancelled — submit a new request below"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };


  const dirty = !!(form.topic || form.extra_topics.length || form.project_name || form.project_link || form.release_stage || form.days.length || form.slots.length || form.message);
  const wa = siteSettings?.whatsapp?.number;
  const waHref = wa ? `https://wa.me/${wa}?text=${encodeURIComponent("Hi Cross Media, I just booked an Expert Talk and wanted to follow up.")}` : null;

  return (
    <div className="p-8 max-w-4xl">
      <div className="mb-6">
        <LeaveGuard when={dirty} />
        <BackLink to="/artist/services" label="More Services" />
        <div className="flex items-center gap-2 flex-wrap mb-1">
          <h1 className="text-2xl md:text-4xl font-heading font-extrabold text-slate-900">Expert Talk</h1>
          <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">100% Free</span>
        </div>
        <p className="text-slate-500 text-sm max-w-2xl">A free one-to-one conversation with our team about your music, branding, career or rights.</p>
      </div>

      <div className="card p-3 mb-6 text-xs text-slate-600 bg-pink-50/50 border border-pink-100" data-testid="et-response-banner">
        <Mic className="w-3.5 h-3.5 inline mr-1 text-pink-600" /> {cfg?.response_time_text || "Our team usually calls back within 1 working day."}
      </div>

      {lastClosed && (
        <div className="card p-4 mb-4 text-sm text-slate-600 flex items-center justify-between flex-wrap gap-2" data-testid="et-last-closed">
          <span>Your last Expert Talk: <b>{lastClosed.payload?.topic}</b>{lastClosed.scheduled_at ? ` · ${lastClosed.scheduled_at}` : ""}</span>
          <span className={`text-xs font-bold px-2 py-1 rounded-full ${ET_META.closed.cls}`}>Closed</span>
        </div>
      )}

      {openReq ? (
        <div className="card p-6" data-testid="et-open-request">
          <div className="flex items-start justify-between flex-wrap gap-3">
            <div>
              <div className="font-heading font-bold text-slate-900 text-lg">{openReq.payload?.topic}</div>
              <div className="text-xs text-slate-500 mt-1">
                {(openReq.payload?.days || []).join(", ") || "Any day"} · {(openReq.payload?.slots || []).join(", ") || "Any time"} · {openReq.payload?.contact_method}
              </div>
              {openReq.scheduled_at && (
                <div className="mt-2 inline-flex items-center gap-2 text-sm font-bold text-emerald-700 bg-emerald-50 rounded-full px-3 py-1" data-testid="et-scheduled">
                  <CalendarClock className="w-4 h-4" /> Scheduled: {openReq.scheduled_at}
                </div>
              )}
              {(openReq.payload?.extra_topics || []).length > 0 && (
                <div className="text-xs text-slate-500 mt-1">Also covering: {openReq.payload.extra_topics.join(" · ")}</div>
              )}
            </div>
            <span className={`text-xs font-bold px-2 py-1 rounded-full ${(ET_META[openReq.et_status] || ET_META.new).cls}`}>{(ET_META[openReq.et_status] || ET_META.new).label}</span>
          </div>
          <button onClick={cancelOpen} className="mt-4 text-xs text-red-500 hover:text-red-700 font-semibold" data-testid="et-cancel"><RefreshCw className="w-3 h-3 inline mr-1" /> Cancel and submit a new request</button>
        </div>
      ) : confirmation ? (
        <div className="card p-8 text-center" data-testid="et-confirmation">
          <div className="w-14 h-14 mx-auto rounded-full cm-gradient flex items-center justify-center mb-4"><CheckCircle2 className="w-7 h-7 text-white" /></div>
          <h2 className="text-2xl font-heading font-extrabold text-slate-900 mb-2">Request received</h2>
          <div className="text-sm text-slate-600 space-y-1 mb-5 max-w-md mx-auto text-left bg-slate-50 rounded-xl p-4">
            <div><b>Topic:</b> {confirmation.topic}</div>
            {confirmation.extra_topics.length > 0 && <div><b>Also:</b> {confirmation.extra_topics.join(" · ")}</div>}
            <div><b>Days:</b> {confirmation.days.join(", ")}</div>
            <div><b>Times:</b> {confirmation.slots.join(", ")}</div>
            <div><b>Contact:</b> {confirmation.contact_method}</div>
          </div>
          <p className="text-sm text-slate-500 mb-4">{cfg?.response_time_text}</p>
          {waHref && <a href={waHref} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-[#25D366] text-white font-semibold hover:bg-[#1eb057] transition" data-testid="et-whatsapp"><MessageCircle className="w-5 h-5" /> Message us on WhatsApp</a>}
        </div>
      ) : (
        <div className="card p-6 space-y-5" data-testid="et-form">
          {/* Topic */}
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">What do you want to discuss? <span className="text-pink-600">*</span></label>
            <select className="input-field" value={form.topic} onChange={e => setForm({ ...form, topic: e.target.value, extra_topics: form.extra_topics.filter(t => t !== e.target.value) })} data-testid="et-topic">
              <option value="">Pick a topic…</option>
              {topics.map(g => (
                <optgroup key={g.group} label={g.group}>
                  {g.items.map(t => <option key={t} value={t}>{t}</option>)}
                </optgroup>
              ))}
            </select>
          </div>

          {/* Extra topics */}
          {form.topic && (
            <div data-testid="et-extra">
              <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Anything else you want to cover? <span className="text-slate-400 font-normal normal-case">(optional, up to 2)</span></label>
              <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto">
                {flatTopics.filter(t => t !== form.topic).map(t => (
                  <button key={t} type="button" onClick={() => toggleExtra(t)}
                    className={`text-[11px] px-2.5 py-1 rounded-full font-semibold border transition ${form.extra_topics.includes(t) ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`}
                    data-testid={`et-extra-${t.replace(/[^a-z0-9]/gi, "").slice(0, 20)}`}>{t}</button>
                ))}
              </div>
            </div>
          )}

          {/* Project context */}
          <div>
            <button type="button" onClick={() => setShowCtx(!showCtx)} className="text-xs font-bold text-pink-600 flex items-center gap-1" data-testid="et-ctx-toggle">
              {showCtx ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />} Add project details (optional)
            </button>
            {showCtx && (
              <div className="grid md:grid-cols-2 gap-3 mt-3 p-4 rounded-xl bg-slate-50 border border-slate-100" data-testid="et-ctx">
                <input className="input-field" placeholder="Song or project name" value={form.project_name} onChange={e => setForm({ ...form, project_name: e.target.value })} data-testid="et-project-name" />
                <input className="input-field" placeholder="Song or profile link (Instagram, YouTube, Spotify…)" value={form.project_link} onChange={e => setForm({ ...form, project_link: e.target.value })} data-testid="et-project-link" />
                <div className="md:col-span-2">
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Release date</div>
                  <div className="flex gap-2 flex-wrap items-center">
                    {STAGES.map(s => (
                      <button key={s.v} type="button" onClick={() => setForm({ ...form, release_stage: form.release_stage === s.v ? "" : s.v })}
                        className={`text-xs px-3 py-1.5 rounded-full font-semibold border ${form.release_stage === s.v ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200"}`} data-testid={`et-stage-${s.v}`}>{s.l}</button>
                    ))}
                    {form.release_stage === "unreleased" && (
                      <input type="date" className="input-field w-auto text-xs" onChange={e => setForm({ ...form, release_stage: `date:${e.target.value}` })} data-testid="et-release-date" />
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Days */}
          <div data-testid="et-days">
            <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Preferred days <span className="text-pink-600">*</span></label>
            <div className="flex flex-wrap gap-1.5">
              {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map(d => {
                const closed = (cfg?.closed_days || []).includes(d);
                const avail = (cfg?.days || []).includes(d);
                return (
                  <button key={d} type="button" disabled={closed || !avail}
                    onClick={() => toggleArr("days", d)}
                    className={`text-xs px-3 py-1.5 rounded-full font-semibold border transition ${closed || !avail ? "bg-slate-50 text-slate-300 border-slate-100 cursor-not-allowed" : form.days.includes(d) ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`}
                    data-testid={`et-day-${d}`}>{d.slice(0, 3)}{closed ? " · Closed" : ""}</button>
                );
              })}
            </div>
          </div>

          {/* Slots */}
          <div data-testid="et-slots">
            <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Preferred time <span className="text-pink-600">*</span></label>
            <div className="flex flex-wrap gap-1.5">
              {(cfg?.time_slots || []).map(s => (
                <button key={s} type="button" onClick={() => toggleArr("slots", s)}
                  className={`text-xs px-3 py-1.5 rounded-full font-semibold border transition ${form.slots.includes(s) ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`}
                  data-testid={`et-slot-${s.replace(/[^a-z0-9]/gi, "").slice(0, 12)}`}>{s}</button>
              ))}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">All times are IST</div>
          </div>

          {/* Contact */}
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">Preferred contact</label>
            <div className="flex gap-1.5">
              {CONTACTS.map(c => (
                <button key={c} type="button" onClick={() => setForm({ ...form, contact_method: c })}
                  className={`text-xs px-4 py-1.5 rounded-full font-semibold border ${form.contact_method === c ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`}
                  data-testid={`et-contact-${c.replace(/\s/g, "")}`}>{c}</button>
              ))}
            </div>
          </div>

          {/* Message */}
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">What do you need help with? <span className="text-pink-600">*</span></label>
            <textarea rows={4} className="input-field" value={form.message} onChange={e => setForm({ ...form, message: e.target.value })}
              placeholder={cfg?.message_placeholder || "Tell us your situation in a few lines."} data-testid="et-message" />
          </div>

          <button onClick={submit} disabled={busy} className="btn-primary disabled:opacity-50" data-testid="et-submit">{busy ? "Submitting…" : "Request a call"}</button>
        </div>
      )}
    </div>
  );
}
