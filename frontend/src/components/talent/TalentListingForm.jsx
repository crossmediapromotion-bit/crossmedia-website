import { useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { LeaveGuard } from "@/components/nav/LeaveGuard";

export const ROLE_LABELS = { model: "Model", female_vocalist: "Female Vocalist", male_vocalist: "Male Vocalist", vocalist: "Vocalist", lyricist: "Lyricist", music_director: "Music Director" };
const LANGS = ["Punjabi", "Hindi", "English", "Haryanvi", "Urdu"];
const CONTACT = [["ask_each_time", "Ask me each time an artist enquires"], ["share_directly", "Share my contact details directly"], ["never_share", "Never share — talk to me through Cross Media"]];
const toggle = (arr, v) => arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v];
const API = process.env.REACT_APP_BACKEND_URL;

function Chips({ options, value, onChange, testid }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map(([k, l]) => <button key={k} type="button" onClick={() => onChange(toggle(value, k))} className={`chip ${value.includes(k) ? "active" : ""}`} data-testid={`${testid}-${k}`}>{l}</button>)}
    </div>
  );
}

function Photo({ has, onUploaded }) {
  const [v, setV] = useState(Date.now());
  const up = async (file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { await api.post("/artist/my-talent-listing/photo", fd, { headers: { "Content-Type": "multipart/form-data" } }); setV(Date.now()); onUploaded(); toast.success("Photo uploaded"); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="flex items-center gap-4">
      {has ? <img src={`${API}/api/artist/my-talent-listing/photo?v=${v}`} alt="Your listing" className="w-20 h-20 rounded-2xl object-cover" data-testid="tl-photo-preview" /> : <div className="w-20 h-20 rounded-2xl bg-slate-100" />}
      <label className="btn-outline text-xs cursor-pointer">{has ? "Change photo" : "Upload photo"}<input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={e => up(e.target.files?.[0])} data-testid="tl-photo-input" /></label>
    </div>
  );
}

function Terms() {
  const [t, setT] = useState(null);
  const [open, setOpen] = useState(false);
  const toggleOpen = () => { setOpen(!open); if (!t) api.get("/talent-terms/current").then(r => setT(r.data)).catch(() => setT({})); };
  return (
    <div>
      <button type="button" onClick={toggleOpen} className="text-xs font-semibold text-pink-600 underline" data-testid="tl-terms-toggle">{open ? "Hide" : "Read"} the Talent Terms</button>
      {open && <pre className="whitespace-pre-wrap text-xs text-slate-600 bg-slate-50 rounded-lg p-3 mt-2 max-h-56 overflow-y-auto" data-testid="tl-terms">{t ? (t.body || t.text || t.content || "") : "Loading…"}</pre>}
    </div>
  );
}

const Field = ({ label, req, children }) => <div><div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1.5">{label}{req && <span className="text-pink-600"> *</span>}</div>{children}</div>;

export function TalentListingForm({ view, onSaved }) {
  const [f, setF] = useState({ ...view.form, links: view.form.links.length ? view.form.links : [""] });
  const [agree, setAgree] = useState(false);
  const [hasPhoto, setHasPhoto] = useState(view.has_photo);
  const [busy, setBusy] = useState(false);
  const [base, setBase] = useState(() => JSON.stringify({ ...view.form, links: view.form.links.length ? view.form.links : [""] }));
  const set = (k) => (v) => setF({ ...f, [k]: v });
  const submit = async () => {
    if (busy) return;
    setBusy(true);
    try { await api.put("/artist/my-talent-listing", { ...f, links: f.links.filter(Boolean), accept_terms: agree }); toast.success("Submitted for review"); setBase(JSON.stringify(f)); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    setBusy(false);
  };
  return (
    <div className="card p-6 space-y-5" data-testid="talent-listing-form">
      <LeaveGuard when={JSON.stringify(f) !== base} />
      <Field label="What do you do?" req><Chips options={Object.entries(ROLE_LABELS)} value={f.roles} onChange={set("roles")} testid="tl-role" /><div className="text-xs text-slate-500 mt-1">This decides which tab you appear under in Find Talent.</div></Field>
      <div className="grid md:grid-cols-2 gap-4">
        <Field label="Display name" req><input className="input-field" value={f.display_name} onChange={e => set("display_name")(e.target.value)} data-testid="tl-name" /></Field>
        <Field label="City" req><input className="input-field" value={f.city} onChange={e => set("city")(e.target.value)} data-testid="tl-city" /></Field>
      </div>
      <Field label="Languages you work in"><Chips options={LANGS.map(l => [l, l])} value={f.languages} onChange={set("languages")} testid="tl-lang" /></Field>
      <Field label="Photo"><Photo has={hasPhoto} onUploaded={() => setHasPhoto(true)} /></Field>
      <Field label="About you"><textarea rows={3} maxLength={600} className="input-field" value={f.about} onChange={e => set("about")(e.target.value)} data-testid="tl-about" /></Field>
      <Field label="Links to your work (up to 5)">
        <div className="space-y-2">{f.links.map((l, i) => <input key={i} className="input-field" placeholder="https://youtube.com/… or Instagram, Spotify" value={l} onChange={e => set("links")(f.links.map((x, j) => j === i ? e.target.value : x))} data-testid={`tl-link-${i}`} />)}</div>
        {f.links.length < 5 && <button type="button" onClick={() => set("links")([...f.links, ""])} className="text-xs font-semibold text-pink-600 mt-2" data-testid="tl-add-link">+ Add another link</button>}
      </Field>
      <Field label="How should artists reach you?" req>
        {CONTACT.map(([k, l]) => <label key={k} className="flex items-center gap-2 text-sm py-1"><input type="radio" checked={f.contact_preference === k} onChange={() => set("contact_preference")(k)} data-testid={`tl-contact-${k}`} />{l}</label>)}
      </Field>
      <Terms />
      <label className="flex items-start gap-2 text-sm text-slate-700"><input type="checkbox" checked={agree} onChange={e => setAgree(e.target.checked)} className="mt-1" data-testid="tl-agree" />I agree to be listed in the Talent Directory under the Talent Terms above and I am 18 or older.</label>
      <div className="text-sm text-slate-600" data-testid="tl-promise">Approved profiles go live within 24–48 hours.</div>
      <button onClick={submit} disabled={busy} className="btn-primary disabled:opacity-40" data-testid="tl-submit">{busy ? "Submitting…" : "Submit for review"}</button>
    </div>
  );
}
