import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Save } from "lucide-react";

const FIELDS = [
  { key: "hero_title_line1", label: "Hero Title — Line 1", hint: "One artist." },
  { key: "hero_title_line2", label: "Hero Title — Line 2", hint: "One platform." },
  { key: "hero_title_line3", label: "Hero Title — Line 3 (gradient)", hint: "A whole team." },
  { key: "hero_subtitle", label: "Hero Subtitle", type: "textarea" },
  { key: "stat_1_value", label: "Stat 1 — Value", hint: "1080+" },
  { key: "stat_1_label", label: "Stat 1 — Label", hint: "Artists" },
  { key: "stat_2_value", label: "Stat 2 — Value", hint: "5000+" },
  { key: "stat_2_label", label: "Stat 2 — Label", hint: "Creators" },
  { key: "stat_3_value", label: "Stat 3 — Value", hint: "4500+" },
  { key: "stat_3_label", label: "Stat 3 — Label", hint: "Campaigns" },
  { key: "featured_work_title", label: "Featured Work Section Title", hint: "From Release to Impact" },
  { key: "cta_headline", label: "Final CTA Headline" },
  { key: "cta_subline", label: "Final CTA Subline", type: "textarea" },
];

const ICON_OPTIONS = [
  ["headphones", "Headphones"], ["speaker", "Speaker"], ["play_sparkle", "Play + Sparkle"],
  ["shield_check", "Shield + Tick"], ["mic", "Microphone"], ["playlist", "Playlist"],
];

export default function AdminHomepage() {
  const [content, setContent] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/homepage-content").then(r => setContent(r.data));
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      // Coerce numeric baseline fields
      const payload = {...content};
      for (const k of ["baseline_campaigns_count","baseline_artists_count","hero_rotate_seconds"]) {
        if (payload[k] !== undefined && payload[k] !== "" && payload[k] !== null) payload[k] = Number(payload[k]);
      }
      // Strip computed fields that shouldn't be sent back
      for (const k of ["stat_campaigns","stat_artists","stat_reach","stat_campaigns_live_count","stat_artists_live_count","hero_photo_url"]) delete payload[k];
      await api.put("/admin/homepage-content", payload); toast.success("Homepage content saved. Refresh site to preview.");
    } catch { toast.error("Save failed"); } finally { setSaving(false); }
  };

  return (
    <div className="p-8 max-w-4xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Homepage Studio</h1>
        <button onClick={save} disabled={saving} className="btn-primary" data-testid="save-homepage"><Save className="w-4 h-4" />{saving ? "Saving…" : "Save Changes"}</button>
      </div>

      <div className="card p-6 mb-6">
        <h3 className="font-heading font-bold text-lg mb-4">Copy & Numbers</h3>
        <div className="space-y-3">
          {FIELDS.map(f => (
            <div key={f.key}>
              <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">{f.label}</label>
              {f.type === "textarea" ? (
                <textarea rows={2} placeholder={f.hint} className="input-field mt-1" value={content[f.key] || ""} onChange={e => setContent({...content, [f.key]: e.target.value})} data-testid={`homepage-${f.key}`} />
              ) : (
                <input placeholder={f.hint} className="input-field mt-1" value={content[f.key] || ""} onChange={e => setContent({...content, [f.key]: e.target.value})} data-testid={`homepage-${f.key}`} />
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="card p-6 mb-6">
        <h3 className="font-heading font-bold text-lg mb-2">Visitor Pill</h3>
        <p className="text-xs text-slate-500 mb-4">The light badge next to the live-stats pill. Numbers always come from real site analytics.</p>
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">Metric</label>
            <select className="input-field mt-1" value={content.visitor_metric_mode || "weekly"} onChange={e => setContent({...content, visitor_metric_mode: e.target.value})} data-testid="homepage-visitor-mode">
              <option value="weekly">Artists visited this week</option>
              <option value="monthly">Artists visited this month</option>
              <option value="live">Live concurrent sessions</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">Hide pill below (live mode)</label>
            <input type="number" className="input-field mt-1" value={content.visitor_live_threshold ?? 3} onChange={e => setContent({...content, visitor_live_threshold: e.target.value})} data-testid="homepage-visitor-threshold" />
          </div>
        </div>
      </div>

      <div className="card p-6 mb-6">
        <h3 className="font-heading font-bold text-lg mb-2">Hero Pills</h3>
        <p className="text-xs text-slate-500 mb-4">Every figure is typed here and displays exactly as entered — nothing is auto-generated. Empty or hidden states drop out of the rotation; numbers get comma separators automatically (type 4528, page shows 4,528).</p>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wide mb-2">Pill 1 — dark rotating ticker</div>
        <div className="space-y-2 mb-4">
          {(content.hero_pill1_states || []).map((s, i) => (
            <div key={i} className="grid md:grid-cols-[140px_110px_1fr_auto] gap-2 items-center" data-testid={`pill-state-${i}`}>
              <input className="input-field text-sm" placeholder="Label (caps)" value={s.label} onChange={e => {
                const arr = [...(content.hero_pill1_states || [])]; arr[i] = { ...s, label: e.target.value }; setContent({ ...content, hero_pill1_states: arr });
              }} data-testid={`pill-state-label-${i}`} />
              <input type="number" min="0" className="input-field text-sm" placeholder="Number" value={s.number} onChange={e => {
                const arr = [...(content.hero_pill1_states || [])]; arr[i] = { ...s, number: e.target.value === "" ? "" : +e.target.value }; setContent({ ...content, hero_pill1_states: arr });
              }} data-testid={`pill-state-number-${i}`} />
              <input className="input-field text-sm" placeholder="Unit text (e.g. campaigns)" value={s.unit} onChange={e => {
                const arr = [...(content.hero_pill1_states || [])]; arr[i] = { ...s, unit: e.target.value }; setContent({ ...content, hero_pill1_states: arr });
              }} data-testid={`pill-state-unit-${i}`} />
              <label className="text-xs inline-flex items-center gap-2 font-semibold text-slate-600">
                <input type="checkbox" checked={s.visible !== false} onChange={e => {
                  const arr = [...(content.hero_pill1_states || [])]; arr[i] = { ...s, visible: e.target.checked }; setContent({ ...content, hero_pill1_states: arr });
                }} data-testid={`pill-state-visible-${i}`} />
                Show
              </label>
            </div>
          ))}
        </div>
        <div className="grid md:grid-cols-2 gap-4 mb-5">
          <div>
            <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">Rotation interval (seconds)</label>
            <input type="number" min="1" className="input-field mt-1" value={content.hero_rotate_seconds ?? 4} onChange={e => setContent({ ...content, hero_rotate_seconds: e.target.value })} data-testid="homepage-hero_rotate_seconds" />
          </div>
        </div>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wide mb-2">Pill 2 — green-dot visitor pill (never rotates)</div>
        <div className="grid md:grid-cols-[140px_1fr_auto] gap-2 items-center">
          <input type="number" min="0" className="input-field text-sm" placeholder="1426" value={content.hero_pill2_number ?? ""} onChange={e => setContent({ ...content, hero_pill2_number: e.target.value === "" ? "" : +e.target.value })} data-testid="homepage-hero_pill2_number" />
          <input className="input-field text-sm" placeholder="artists visited this week" value={content.hero_pill2_text || ""} onChange={e => setContent({ ...content, hero_pill2_text: e.target.value })} data-testid="homepage-hero_pill2_text" />
          <label className="text-xs inline-flex items-center gap-2 font-semibold text-slate-600">
            <input type="checkbox" checked={content.hero_pill2_visible !== false} onChange={e => setContent({ ...content, hero_pill2_visible: e.target.checked })} data-testid="homepage-hero_pill2_visible" />
            Show pill
          </label>
        </div>
      </div>

      <div className="card p-6 mb-6">
        <h3 className="font-heading font-bold text-lg mb-2">Hero Centre Photo</h3>
        <p className="text-xs text-slate-500 mb-4">Shown in the middle of the ecosystem. Falls back to a dark gradient if none is set.</p>
        {content.hero_photo_url && (
          <img src={`${process.env.REACT_APP_BACKEND_URL}${content.hero_photo_url}?t=${Date.now()}`} alt="" className="w-40 rounded-2xl mb-3 border border-slate-200" data-testid="homepage-hero-photo-preview" />
        )}
        <label className="btn-outline text-sm cursor-pointer inline-flex items-center gap-2" data-testid="homepage-hero-photo-upload">
          Upload new photo
          <input type="file" hidden accept=".jpg,.jpeg,.png,.webp" onChange={async e => {
            const file = e.target.files?.[0]; e.target.value = "";
            if (!file) return;
            const fd = new FormData(); fd.append("file", file);
            try {
              await api.post("/admin/homepage-content/hero-photo", fd, { headers: { "Content-Type": "multipart/form-data" } });
              toast.success("Hero photo updated");
              const r = await api.get("/homepage-content"); setContent(r.data);
            } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
          }} />
        </label>
      </div>

      <div className="card p-6 mb-6">
        <h3 className="font-heading font-bold text-lg mb-2">Hero Ecosystem Cards</h3>
        <p className="text-xs text-slate-500 mb-4">The six cards around the artist. Order: upper-left, upper-right, mid-left, mid-right, lower-left, lower-right.</p>
        <div className="space-y-3">
          {(content.hero_cards || []).map((card, i) => (
            <div key={i} className="grid md:grid-cols-[1fr_1fr_150px_1fr] gap-2 items-center" data-testid={`hero-card-edit-${i}`}>
              <input className="input-field text-sm" placeholder="Title" value={card.title} onChange={e => {
                const cards = [...(content.hero_cards || [])]; cards[i] = { ...card, title: e.target.value }; setContent({...content, hero_cards: cards});
              }} data-testid={`hero-card-title-${i}`} />
              <input className="input-field text-sm" placeholder="Detail line" value={card.desc} onChange={e => {
                const cards = [...(content.hero_cards || [])]; cards[i] = { ...card, desc: e.target.value }; setContent({...content, hero_cards: cards});
              }} data-testid={`hero-card-desc-${i}`} />
              <select className="input-field text-sm" value={card.icon} onChange={e => {
                const cards = [...(content.hero_cards || [])]; cards[i] = { ...card, icon: e.target.value }; setContent({...content, hero_cards: cards});
              }} data-testid={`hero-card-icon-${i}`}>
                {ICON_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
              <input className="input-field text-sm" placeholder="Link (e.g. /services/free-distribution)" value={card.link} onChange={e => {
                const cards = [...(content.hero_cards || [])]; cards[i] = { ...card, link: e.target.value }; setContent({...content, hero_cards: cards});
              }} data-testid={`hero-card-link-${i}`} />
            </div>
          ))}
        </div>
      </div>

    </div>
  );
}
