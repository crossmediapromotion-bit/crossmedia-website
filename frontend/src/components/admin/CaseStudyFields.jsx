import { useState } from "react";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { Link2, Upload, X } from "lucide-react";

const n = (arr, k, mk) => [...(arr || []), ...Array.from({ length: k }, mk)].slice(0, k);
const PLATFORMS = [["", "None"], ["youtube", "YouTube"], ["spotify", "Spotify"], ["instagram", "Instagram"], ["facebook", "Facebook"]];
const ICONS = [["mic", "Microphone"], ["shield", "Shield with tick"], ["speaker", "Speaker"], ["playlist", "Playlist"], ["trophy", "Trophy"], ["ticket", "Ticket"], ["trending", "Trending up"], ["star", "Star"], ["users", "People"]];

export const normalizeCs = (cs = {}) => ({
  hook: "", card_meta: "", video_style: "button", note_style: "box", eyebrow: "", headline_1: "", headline_2: "", lead: "", key_line_label: "", key_line: "", video_button: "",
  result_note: "", call_we_made: "", benefits_heading: "What this actually bought the artist", brief_heading: "The brief", call_heading: "The call we made", ...cs,
  credit_chips: cs.credit_chips || [],
  card_figures: n(cs.card_figures, 3, () => ({ number: "", label: "" })),
  result_tiles: n(cs.result_tiles, 4, () => ({ number: "", label: "", source: "", platform: "" })),
  weeks: n(cs.weeks, 4, () => ({ label: "", title: "", description: "", figure: "" })),
  moment: { label: "", headline: "", line: "", body: "", ...(cs.moment || {}) },
  hit_cards: n(cs.hit_cards, 3, () => ({ icon: "star", title: "", body: "" })),
});

const F = ({ label, children, className = "" }) => (
  <label className={`block ${className}`}><span className="text-xs font-bold uppercase tracking-wider text-slate-500">{label}</span>{children}</label>
);
const Box = ({ title, children }) => (
  <div className="rounded-2xl border border-slate-200 p-4 space-y-3"><div className="text-sm font-heading font-extrabold text-slate-800">{title}</div>{children}</div>
);

function Creative({ saved, setSaved }) {
  const [type, setType] = useState("reel");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  if (!saved?.id) return <p className="text-sm text-slate-500">Save the project once to add creative assets.</p>;
  const items = saved.cs?.creative || [];
  const run = async (fn) => { setBusy(true); try { setSaved((await fn()).data); toast.success("Updated"); } catch (e) { toast.error(formatErr(e?.response?.data?.detail)); } finally { setBusy(false); } };
  const upload = (file) => { if (!file) return; const fd = new FormData(); fd.append("file", file); run(() => api.post(`/admin/portfolio/${saved.id}/creative?type=${type}`, fd)); };
  const link = () => { if (!url.trim()) return; run(() => api.post(`/admin/portfolio/${saved.id}/creative-link`, { url, type })).then(() => setUrl("")); };
  return (
    <div className="space-y-3" data-testid="cs-creative-admin">
      <div className="flex flex-wrap gap-2 items-center">
        <select className="input-field !w-32" value={type} onChange={e => setType(e.target.value)} data-testid="cs-creative-type"><option value="reel">Reel (9:16)</option><option value="poster">Poster</option><option value="video">Video (16:9)</option></select>
        <label className="btn-outline cursor-pointer inline-flex items-center gap-2"><Upload className="w-4 h-4" />{busy ? "Working…" : "Upload"}
          <input type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime" className="hidden" onChange={e => upload(e.target.files[0])} data-testid="cs-creative-upload" /></label>
        <input className="input-field flex-1 min-w-[200px]" placeholder="…or paste a direct image/video link" value={url} onChange={e => setUrl(e.target.value)} data-testid="cs-creative-url" />
        <button type="button" className="btn-outline inline-flex items-center gap-2" onClick={link} data-testid="cs-creative-add-link"><Link2 className="w-4 h-4" />Add link</button>
      </div>
      <div className="flex flex-wrap gap-2">{items.map(c => (
        <span key={c.id} className="inline-flex items-center gap-2 text-xs bg-slate-100 rounded-full pl-3 pr-1 py-1"><b className="uppercase">{c.type}</b><span className="max-w-[180px] truncate">{c.uploaded ? "uploaded file" : c.url}</span>
          <button type="button" onClick={() => run(() => api.delete(`/admin/portfolio/${saved.id}/creative/${c.id}`))} className="w-5 h-5 rounded-full bg-white flex items-center justify-center" data-testid={`cs-creative-remove-${c.id}`}><X className="w-3 h-3" /></button></span>
      ))}</div>
    </div>
  );
}

export default function CaseStudyFields({ cs, setCs, saved, setSaved }) {
  const up = (patch) => setCs({ ...cs, ...patch });
  const setRow = (key, i, patch) => up({ [key]: cs[key].map((x, j) => j === i ? { ...x, ...patch } : x) });
  const inp = (key, testid, props = {}) => <input className="input-field" value={cs[key]} onChange={e => up({ [key]: e.target.value })} data-testid={testid} {...props} />;
  const area = (key, testid, rows = 3) => <textarea rows={rows} className="input-field" value={cs[key]} onChange={e => up({ [key]: e.target.value })} data-testid={testid} />;
  return (
    <div className="space-y-4 rounded-2xl bg-pink-50/40 border border-pink-100 p-4" data-testid="cs-fields">
      <Box title="Card">
        <F label="Hook line">{inp("hook", "cs-hook-input")}</F>
        <F label="Card artist line (optional — replaces 'Artist · Year')">{inp("card_meta", "cs-card-meta-input")}</F>
        <p className="text-xs font-bold text-amber-700">Only enter figures you can show in a report.</p>
        {cs.card_figures.map((f, i) => (
          <div key={i} className="grid grid-cols-[130px_1fr] gap-2">
            <input className="input-field" placeholder="Number" value={f.number} onChange={e => setRow("card_figures", i, { number: e.target.value })} data-testid={`cs-card-fig-number-${i}`} />
            <input className="input-field" placeholder="Label" value={f.label} onChange={e => setRow("card_figures", i, { label: e.target.value })} data-testid={`cs-card-fig-label-${i}`} />
          </div>
        ))}
      </Box>
      <Box title="Page hero">
        <F label="Eyebrow">{inp("eyebrow", "cs-eyebrow-input")}</F>
        <div className="grid md:grid-cols-2 gap-3">
          <F label="Headline line 1">{inp("headline_1", "cs-h1-input")}</F>
          <F label="Headline line 2 (gradient)">{inp("headline_2", "cs-h2-input")}</F>
        </div>
        <F label="Lead paragraph">{area("lead", "cs-lead-input")}</F>
        <div className="grid md:grid-cols-[200px_1fr] gap-3">
          <F label="Key line label">{inp("key_line_label", "cs-keyline-label-input")}</F>
          <F label="Key line">{inp("key_line", "cs-keyline-input")}</F>
        </div>
        <F label="Credit chips (comma separated)"><input className="input-field" value={cs.credit_chips.join(", ")} onChange={e => up({ credit_chips: e.target.value.split(",").map(s => s.trimStart()) })} data-testid="cs-chips-input" /></F>
        <div className="grid md:grid-cols-[1fr_200px] gap-3">
          <F label="Video button text (links to the project's Video URL)">{inp("video_button", "cs-video-btn-input", { placeholder: "Watch the official video" })}</F>
          <F label="Video link style"><select className="input-field" value={cs.video_style || "button"} onChange={e => up({ video_style: e.target.value })} data-testid="cs-video-style"><option value="button">Gradient button</option><option value="link">Text link</option></select></F>
        </div>
      </Box>
      <Box title="Result tiles (up to 4)">
        <p className="text-xs font-bold text-amber-700">Only enter figures you can show in a report.</p>
        {cs.result_tiles.map((t, i) => (
          <div key={i} className="grid md:grid-cols-[110px_1fr_1fr_130px] gap-2">
            <input className="input-field" placeholder="Number" value={t.number} onChange={e => setRow("result_tiles", i, { number: e.target.value })} data-testid={`cs-tile-number-${i}`} />
            <input className="input-field" placeholder="Label" value={t.label} onChange={e => setRow("result_tiles", i, { label: e.target.value })} data-testid={`cs-tile-label-${i}`} />
            <input className="input-field" placeholder="Source line" value={t.source} onChange={e => setRow("result_tiles", i, { source: e.target.value })} data-testid={`cs-tile-source-${i}`} />
            <select className="input-field" value={t.platform} onChange={e => setRow("result_tiles", i, { platform: e.target.value })} data-testid={`cs-tile-platform-${i}`}>{PLATFORMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </div>
        ))}
        <F label="Note strip">{area("result_note", "cs-note-input", 2)}</F>
        <F label="Note style"><select className="input-field" value={cs.note_style || "box"} onChange={e => up({ note_style: e.target.value })} data-testid="cs-note-style"><option value="box">Boxed strip</option><option value="plain">Plain text with flag</option></select></F>
      </Box>
      <Box title="The month — 4 weeks">
        {cs.weeks.map((w, i) => (
          <div key={i} className="grid md:grid-cols-[170px_1fr] gap-2 border-b border-slate-100 pb-3 last:border-0">
            <input className="input-field" placeholder="WEEK 01 · SEED" value={w.label} onChange={e => setRow("weeks", i, { label: e.target.value })} data-testid={`cs-week-label-${i}`} />
            <input className="input-field" placeholder="Title" value={w.title} onChange={e => setRow("weeks", i, { title: e.target.value })} data-testid={`cs-week-title-${i}`} />
            <textarea rows={2} className="input-field md:col-span-2" placeholder="Description" value={w.description} onChange={e => setRow("weeks", i, { description: e.target.value })} data-testid={`cs-week-desc-${i}`} />
            <input className="input-field md:col-span-2" placeholder="Figure chip (optional)" value={w.figure} onChange={e => setRow("weeks", i, { figure: e.target.value })} data-testid={`cs-week-figure-${i}`} />
          </div>
        ))}
      </Box>
      <Box title="The moment it turned">
        <div className="grid md:grid-cols-2 gap-3">
          {["label", "headline", "line"].map(k => <F key={k} label={k}><input className="input-field" value={cs.moment[k]} onChange={e => up({ moment: { ...cs.moment, [k]: e.target.value } })} data-testid={`cs-moment-${k}`} /></F>)}
        </div>
        <F label="Body"><textarea rows={4} className="input-field" value={cs.moment.body} onChange={e => up({ moment: { ...cs.moment, body: e.target.value } })} data-testid="cs-moment-body" /></F>
      </Box>
      <Box title="The brief / the call we made">
        <p className="text-xs text-slate-500">The brief text uses the main Brief field above.</p>
        <div className="grid md:grid-cols-2 gap-3">
          <F label="Brief section heading">{inp("brief_heading", "cs-brief-heading-input")}</F>
          <F label="Call section heading">{inp("call_heading", "cs-call-heading-input")}</F>
        </div>
        <F label="The call we made">{area("call_we_made", "cs-call-input", 4)}</F>
      </Box>
      <Box title="Benefits — 3 cards">
        <F label="Benefits section heading">{inp("benefits_heading", "cs-benefits-heading-input")}</F>
        {cs.hit_cards.map((h, i) => (
          <div key={i} className="grid md:grid-cols-[170px_1fr] gap-2">
            <select className="input-field" value={h.icon} onChange={e => setRow("hit_cards", i, { icon: e.target.value })} data-testid={`cs-hit-icon-${i}`}>{ICONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            <input className="input-field" placeholder="Title" value={h.title} onChange={e => setRow("hit_cards", i, { title: e.target.value })} data-testid={`cs-hit-title-${i}`} />
            <textarea rows={2} className="input-field md:col-span-2" placeholder="Body" value={h.body} onChange={e => setRow("hit_cards", i, { body: e.target.value })} data-testid={`cs-hit-body-${i}`} />
          </div>
        ))}
      </Box>
      <Box title="The creative — reels, posters, video"><Creative saved={saved} setSaved={setSaved} /></Box>
    </div>
  );
}
