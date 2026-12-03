import {
  Users, LayoutGrid, MonitorPlay, Settings2, TrendingUp, KeyRound, Youtube, Megaphone, Ticket, Clapperboard, Wand2, Film,
  Send, ListMusic, Disc3, Scissors, PenTool, Palette, FileText, Smartphone, Image, ImagePlus, PanelTop, Popcorn, ShieldCheck,
  Briefcase, Globe, MessageCircle, Radio, ClipboardCheck, Scale, Sparkles,
} from "lucide-react";

// One icon per service; same outline style everywhere (1.6px stroke, no fill).
const ICONS = {
  influencer_marketing: Users, pages_marketing: LayoutGrid,
  yt_channel_setup: MonitorPlay, yt_channel_management: Settings2, yt_growth: TrendingUp, yt_channel_purchase: KeyRound,
  youtube_ads: Youtube, meta_ads: Megaphone, "show-bookings": Ticket,
  ai_music_video: Clapperboard, ai_vfx: Wand2, ai_vfx_movies: Film,
  spotify_pitch: Send, spotify_ugc: ListMusic,
  creative_visualiser: Disc3, music_video_editing: Scissors, logo_design: PenTool, brand_identity: Palette, artist_press_kit: FileText,
  reels_editing: Smartphone, creative_posters: Image, thumbnail_design: ImagePlus, youtube_cover_art: PanelTop,
  movie_marketing: Popcorn, rights_iprs: ShieldCheck, mgmt_360: Briefcase,
  "free-distribution": Globe, "expert-talk": MessageCircle, "media-pitching": Radio, "legal-resources": Scale,
};

export function ServiceIcon({ slug, className = "w-5 h-5" }) {
  const I = ICONS[slug] || Sparkles;
  return <I className={className} strokeWidth={1.6} fill="none" data-testid={`svc-icon-${slug}`} />;
}

// Splits a section's cards into its light sub-labels (e.g. YOUR CHANNEL / PAID REACH), keeping order.
export const bySubgroup = (list) => list.reduce((a, s) => {
  const k = s.subgroup || "";
  const last = a[a.length - 1];
  if (last && last.label === k) last.items.push(s); else a.push({ label: k, items: [s] });
  return a;
}, []);

export function ServiceOffers({ s }) {
  if (!s.offers?.length) return null;
  return (
    <ul className="space-y-1.5 mb-4" data-testid={`svc-offers-${s.slug}`}>
      {s.offers.map(o => <li key={o.title} className="text-sm"><b className="text-slate-800">{o.title}</b> <span className="text-slate-500">— {o.line}</span></li>)}
    </ul>
  );
}
