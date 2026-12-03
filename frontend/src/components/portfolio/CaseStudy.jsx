import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, ListMusic, Mic, Play, ShieldCheck, Speaker, Star, Ticket, TrendingUp, Trophy, Users } from "lucide-react";
import api from "@/lib/api";
import { setPageMeta, usePromotionModal } from "@/components/portfolio/shared";
import { CtaBand } from "@/pages/public/Portfolio";
import "@/components/portfolio/pf.css";
import "@/components/portfolio/cs.css";

const ICONS = { mic: Mic, shield: ShieldCheck, speaker: Speaker, playlist: ListMusic, trophy: Trophy, ticket: Ticket, trending: TrendingUp, star: Star, users: Users };
const LOGOS = { youtube: "/brand/youtube.svg", spotify: "/brand/spotify.png", instagram: "/brand/instagram.png", facebook: "/brand/facebook.png" };
const G = "lt-grad-text";

function Hero({ p, cs }) {
  return (
    <section className="csp-hero" data-testid="cs-hero">
      <div className="csp-art">{p.thumbnail ? <img src={p.thumbnail} alt={p.client || p.title} /> : null}<span className="cs-pill">CASE STUDY</span></div>
      <div>
        {cs.eyebrow ? <div className="csp-eyebrow" data-testid="cs-eyebrow">{cs.eyebrow}</div> : null}
        <h1 className="csp-h1 font-heading" data-testid="cs-headline">{cs.headline_1 || p.title}{cs.headline_2 ? <><br /><span className={G}>{cs.headline_2}</span></> : null}</h1>
        {cs.lead ? <p className="csp-lead">{cs.lead}</p> : null}
        {cs.key_line ? (
          <div className="csp-line" data-testid="cs-key-line"><span className="csp-line-bar" /><div>
            {cs.key_line_label ? <div className="csp-line-label">{cs.key_line_label}</div> : null}
            <div className={`csp-line-text ${G}`}>"{cs.key_line}"</div>
          </div></div>
        ) : null}
        {cs.credit_chips?.length ? <div className="csp-chips">{cs.credit_chips.map(c => <span key={c} className="csp-chip">{c}</span>)}</div> : null}
        {p.video_url ? (cs.video_style === "link"
          ? <a href={p.video_url} target="_blank" rel="noopener noreferrer" className="pf-link" data-testid="cs-video-btn"><Play className="w-4 h-4 fill-current" />{cs.video_button || "Watch the official video"}</a>
          : <a href={p.video_url} target="_blank" rel="noopener noreferrer" className="csp-btn" data-testid="cs-video-btn"><Play className="w-4 h-4 fill-current" />{cs.video_button || "Watch the official video"}</a>) : null}
      </div>
    </section>
  );
}

const SecHead = ({ label, title }) => <>{label ? <div className={`csp-sec-label ${G}`}>{label}</div> : null}{title ? <h2 className="csp-sec-title font-heading">{title}</h2> : null}</>;

function Results({ cs }) {
  const tiles = (cs.result_tiles || []).filter(t => t.number);
  if (!tiles.length) return null;
  return (
    <section className="csp-sec" data-testid="cs-results">
      <SecHead label="THE RESULTS" title="Where it landed" />
      <div className="csp-tiles">{tiles.map((t, i) => (
        <div key={i} className="csp-tile" data-testid={`cs-tile-${i}`}>
          {LOGOS[t.platform] ? <img className="csp-tile-logo" src={LOGOS[t.platform]} alt={t.platform} /> : null}
          <div className={`csp-tile-n font-heading ${G}`}>{t.number}</div>
          <div className="csp-tile-l">{t.label}</div>
          {t.source ? <div className="csp-tile-s">{t.source}</div> : null}
        </div>
      ))}</div>
      {cs.result_note ? (cs.note_style === "plain"
        ? <p className="text-xs text-[#9CA3AF] mt-4" data-testid="cs-note">⚑ {cs.result_note}</p>
        : <div className="csp-note" data-testid="cs-note">{cs.result_note}</div>) : null}
    </section>
  );
}

const curveY = (x) => 186 - 170 * Math.pow(x / 800, 3.6);
const CURVE = Array.from({ length: 41 }, (_, i) => `${i * 20},${curveY(i * 20).toFixed(1)}`).join(" L");

function Month({ cs }) {
  const weeks = (cs.weeks || []).filter(w => w.title || w.description);
  if (!weeks.length) return null;
  return (
    <section className="csp-sec" data-testid="cs-month">
      <SecHead label="THE MONTH" title="How the month actually went" />
      <div className="csp-card csp-curve">
        <svg viewBox="0 0 800 200" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="csLine" x1="0" x2="1"><stop offset="0" stopColor="#A21CAF" /><stop offset=".55" stopColor="#E0245E" /><stop offset="1" stopColor="#F26B3A" /></linearGradient>
            <linearGradient id="csFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#E0245E" stopOpacity=".18" /><stop offset="1" stopColor="#E0245E" stopOpacity="0" /></linearGradient>
          </defs>
          <path d={`M${CURVE} L800,200 L0,200 Z`} fill="url(#csFill)" />
          <path d={`M${CURVE}`} fill="none" stroke="url(#csLine)" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
          {[200, 400, 600, 796].map(x => <circle key={x} cx={x} cy={curveY(x)} r="5" fill="#fff" stroke="#E0245E" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />)}
        </svg>
      </div>
      <div className="csp-weeks">{weeks.map((w, i) => (
        <div key={i} className="csp-week" data-testid={`cs-week-${i}`}>
          <div className="csp-week-l">{w.label}</div>
          <div className="csp-week-t">{w.title}</div>
          <div className="csp-week-d">{w.description}</div>
          {w.figure ? <span className="csp-week-f" data-testid={`cs-week-figure-${i}`}>{w.figure}</span> : null}
        </div>
      ))}</div>
    </section>
  );
}

const ytId = (u) => (u.match(/(?:youtu\.be\/|[?&]v=|\/(?:embed|shorts)\/)([\w-]{11})/) || [])[1];

function YouTubeClip({ id }) {
  const [on, setOn] = useState(false);
  if (on) return <iframe src={`https://www.youtube.com/embed/${id}?autoplay=1&rel=0`} title="Video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowFullScreen />;
  return (
    <button type="button" className="relative w-full h-full" onClick={() => setOn(true)} aria-label="Play video" data-testid="cs-creative-yt">
      <img src={`https://i.ytimg.com/vi/${id}/hqdefault.jpg`} alt="" loading="lazy" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      <span className="pf-play"><Play className="w-5 h-5 fill-current ml-0.5" /></span>
    </button>
  );
}

const Media = ({ c }) => {
  const yt = ytId(c.url);
  if (yt) return <YouTubeClip id={yt} />;
  return c.url.match(/\.(mp4|webm|mov)(\?|$)/i) || (c.uploaded && c.type !== "poster")
    ? <video src={c.url} controls preload="none" playsInline />
    : <img src={c.url} alt="" loading="lazy" />;
};

function Moment({ cs }) {
  const m = cs.moment || {};
  if (!m.headline && !m.body) return null;
  const reels = (cs.creative || []).filter(c => c.type === "reel").slice(0, 3);
  return (
    <section className="csp-sec">
      <div className={`csp-moment ${reels.length ? "" : "no-reels"}`} data-testid="cs-moment">
        <div>
          {m.label ? <div className={`csp-sec-label ${G}`}>{m.label}</div> : null}
          {m.headline ? <h2 className="csp-moment-h font-heading">{m.headline}</h2> : null}
          {m.line ? <div className={`csp-moment-line ${G}`}>"{m.line}"</div> : null}
          {m.body ? <p>{m.body}</p> : null}
        </div>
        {reels.length ? <div className="csp-fan">{reels.map(r => <div key={r.id}><Media c={r} /></div>)}</div> : null}
      </div>
    </section>
  );
}

function Story({ p, cs }) {
  const hits = (cs.hit_cards || []).filter(h => h.title);
  const creative = cs.creative || [];
  return (
    <>
      {p.brief || cs.call_we_made ? (
        <section className="csp-sec csp-two" data-testid="cs-brief">
          {p.brief ? <div><SecHead label={cs.brief_heading || "The brief"} /><p>{p.brief}</p></div> : null}
          {cs.call_we_made ? <div><SecHead label={cs.call_heading || "The call we made"} /><p>{cs.call_we_made}</p></div> : null}
        </section>
      ) : null}
      {hits.length ? (
        <section className="csp-sec" data-testid="cs-hits">
          <SecHead label="WHY IT MATTERS" title={cs.benefits_heading || "What this actually bought the artist"} />
          <div className="csp-hits">{hits.map((h, i) => { const I = ICONS[h.icon] || Star; return (
            <div key={i} className="csp-card csp-hit"><div className="csp-hit-ic"><I className="w-5 h-5" /></div><div className="csp-hit-t">{h.title}</div><div className="csp-hit-b">{h.body}</div></div>
          ); })}</div>
        </section>
      ) : null}
      {creative.length ? (
        <section className="csp-sec" data-testid="cs-creative">
          <SecHead label="THE CREATIVE" title="The work itself" />
          <div className="csp-creative">{creative.map(c => <div key={c.id} className={`t-${c.type}`}><Media c={c} /></div>)}</div>
        </section>
      ) : null}
    </>
  );
}

export function useProjectLoader() {
  const { slug } = useParams();
  const { search } = useLocation();
  const preview = new URLSearchParams(search).get("preview") === "1";
  const [p, setP] = useState(null);
  const [missing, setMissing] = useState(false);
  const [openModal, modal] = usePromotionModal();
  const navigate = useNavigate();
  useEffect(() => {
    setP(null); setMissing(false); window.scrollTo(0, 0);
    api.get(preview ? `/admin/portfolio/preview/${slug}` : `/portfolio/${slug}`).then(r => {
      if (r.data.redirect) { navigate(`/portfolio/${r.data.redirect}`, { replace: true }); return; }
      const d = r.data; const cs = d.cs || {};
      setP(d);
      setPageMeta(d.is_case_study
        ? { title: `Case study: ${d.client ? `${d.client} — ` : ""}${d.title} | Cross Media Networks`, description: cs.hook || cs.lead || d.title, image: d.thumbnail }
        : { title: `${d.title}${d.client ? ` — ${d.client}` : ""} | Cross Media Networks`, description: d.short_description || `${d.title} — a Cross Media Networks project.`, image: d.thumbnail });
    }).catch(() => setMissing(true));
  }, [slug, preview, navigate]);
  return { p, missing, openModal, modal, preview };
}

export function CaseStudyBody({ p, openModal }) {
  const cs = p.cs || {};
  return (
    <div className="csp" data-testid="case-study-page">
      <Hero p={p} cs={cs} />
      <Results cs={cs} />
      <Month cs={cs} />
      <Moment cs={cs} />
      <Story p={p} cs={cs} />
      <div className="pf-d-nav">
        <Link to="/portfolio" className="inline-flex items-center gap-2 text-slate-600 hover:text-slate-900" data-testid="cs-back-link"><ArrowLeft className="w-4 h-4" /> Back to portfolio</Link>
        {p.next ? <Link to={`/portfolio/${p.next.slug}`} className="pf-link !mt-0" data-testid="cs-next-link">Next case study <ArrowRight className="w-4 h-4" /></Link> : null}
      </div>
      <CtaBand onStart={openModal} />
    </div>
  );
}
