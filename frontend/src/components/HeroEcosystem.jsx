import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { ArrowRight } from "lucide-react";

const ICONS = {
  headphones: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <path d="M3 14v-2a9 9 0 0 1 18 0v2" /><rect x="3" y="14" width="4" height="6" rx="1.5" /><rect x="17" y="14" width="4" height="6" rx="1.5" />
    </svg>
  ),
  speaker: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <path d="M11 5 6 9H3v6h3l5 4V5z" /><path d="M15.5 8.5a5 5 0 0 1 0 7" /><path d="M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  ),
  play_sparkle: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <circle cx="10.5" cy="12" r="7.5" /><path d="M8.5 9.2v5.6l4.8-2.8z" fill="currentColor" stroke="none" /><path d="M18.5 3.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z" fill="currentColor" stroke="none" />
    </svg>
  ),
  shield_check: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <path d="M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6z" /><path d="M9 11.5l2.2 2.2L15.5 9.5" />
    </svg>
  ),
  mic: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><path d="M12 18v3" />
    </svg>
  ),
  playlist: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
      <path d="M4 6h11M4 11h11M4 16h7" /><circle cx="17.5" cy="16.5" r="2.5" /><path d="M20 16.5V9l2-.5" />
    </svg>
  ),
};

// card anchor points (center of each card) within the 660x600 stage
const NODES = [
  { x: 100, y: 66 },   // upper-left
  { x: 560, y: 66 },   // upper-right
  { x: 88, y: 300 },   // mid-left
  { x: 572, y: 300 },  // mid-right
  { x: 120, y: 528 },  // lower-left
  { x: 540, y: 528 },  // lower-right
];
const CENTER = { x: 330, y: 300 };
const POS = [
  { left: 0, top: 10 }, { right: 0, top: 10 },
  { left: -8, top: 236 }, { right: -8, top: 236 },
  { left: 22, bottom: 8 }, { right: 22, bottom: 8 },
];

function EqBars() {
  return <span className="hero-eq" aria-hidden="true"><i /><i /><i /><i /></span>;
}

const FALLBACK_CHIPS = [{ label: "TOTAL", value: 0, unit: "campaigns delivered" }];

function LivePill({ live }) {
  const states = live?.states || [];
  const seconds = live?.rotate_seconds || 4;
  const [idx, setIdx] = useState(0);
  const [out, setOut] = useState(false);
  const pillRef = useRef(null);
  const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  useEffect(() => {
    if (reduced || states.length <= 1) return;
    const t = setInterval(() => {
      const el = pillRef.current;
      if (el) {
        el.style.transition = "width .3s ease";
        el.style.width = `${el.offsetWidth}px`;
      }
      setOut(true);
      setTimeout(() => {
        setIdx(i => (i + 1) % states.length);
        setOut(false);
        if (el) {
          requestAnimationFrame(() => {
            const frozen = el.offsetWidth;
            el.style.width = "auto";
            const natural = el.offsetWidth;
            el.style.width = `${frozen}px`;
            void el.offsetWidth;
            el.style.width = `${natural}px`;
            setTimeout(() => { el.style.width = ""; el.style.transition = ""; }, 320);
          });
        }
      }, 300);
    }, seconds * 1000);
    return () => clearInterval(t);
  }, [states.length, seconds, reduced]);

  // Never flash a zero, dash or skeleton — render only once real data is in
  if (!states.length) return null;
  const item = states[reduced ? 0 : idx % states.length];
  return (
    <div
      ref={pillRef}
      className="inline-flex items-center gap-2 rounded-full text-white font-bold"
      style={{ background: "#15151B", fontSize: 11, letterSpacing: ".5px", padding: "5px 6px 5px 12px", lineHeight: 1, height: 29, boxSizing: "border-box" }}
      data-testid="hero-pill-live"
    >
      <EqBars />
      <span className="whitespace-nowrap">{item.label}</span>
      <span
        className={`hero-chip-swap ${out ? "chip-out" : ""} whitespace-nowrap`}
        style={{ background: "rgba(255,255,255,.16)", fontSize: 10.5, fontWeight: 600, borderRadius: 999, padding: "3px 9px", lineHeight: 1.25 }}
        data-testid="hero-pill-chip"
      >
        {item.number.toLocaleString()}{item.unit ? ` ${item.unit}` : ""}
      </span>
    </div>
  );
}

function VisitorPill({ live }) {
  const p2 = live?.pill2;
  if (!p2 || !p2.visible || !p2.number) return null;
  return (
    <div
      className="inline-flex items-center gap-2 rounded-full"
      style={{ background: "#F4F4F7", border: "1px solid #E8E8EE", color: "#4B5563", fontSize: 11.5, fontWeight: 600, padding: "9px 14px", lineHeight: 1, height: 29, boxSizing: "border-box", borderRadius: 999 }}
      data-testid="hero-pill-visitors"
    >
      <span className="hero-dot" aria-hidden="true" />
      <span>{p2.number.toLocaleString()} {p2.text}</span>
    </div>
  );
}

function CenterCard({ photoUrl }) {
  const inner = (
    <div
      className="relative overflow-hidden"
      style={{ width: 244, height: 250, borderRadius: 26, boxShadow: "0 24px 60px rgba(15,15,25,.22)" }}
      data-testid="hero-center-card"
    >
      {photoUrl ? (
        <img
          src={`${process.env.REACT_APP_BACKEND_URL}${photoUrl}`}
          alt=""
          className="absolute inset-0 w-full h-full object-cover"
          style={{ objectPosition: "50% 18%" }}
          loading="eager"
        />
      ) : (
        <div className="absolute inset-0" style={{ background: "linear-gradient(160deg,#2B1B2E 0%,#1A1020 52%,#0F0A14 100%)" }}>
          {/* warm spotlight beam from upper right */}
          <div className="absolute" style={{ top: "-30%", right: "-25%", width: "85%", height: "85%", background: "radial-gradient(ellipse at center, rgba(242,107,58,.42), transparent 62%)", filter: "blur(18px)", transform: "rotate(18deg)" }} />
          {/* magenta rim glow from lower left */}
          <div className="absolute" style={{ bottom: "-20%", left: "-18%", width: "75%", height: "70%", background: "radial-gradient(ellipse at center, rgba(224,36,94,.32), transparent 65%)", filter: "blur(16px)" }} />
          <svg viewBox="0 0 244 250" className="absolute inset-0 w-full h-full" aria-hidden="true">
            <defs>
              <linearGradient id="rimGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#F26B3A" stopOpacity=".85" /><stop offset="100%" stopColor="#E0245E" stopOpacity=".35" />
              </linearGradient>
              <filter id="soft"><feGaussianBlur stdDeviation="1.4" /></filter>
              <filter id="softer"><feGaussianBlur stdDeviation="3" /></filter>
            </defs>
            {/* bokeh crowd lights */}
            <g fill="#FFE9D6" filter="url(#softer)" opacity=".5">
              <circle cx="38" cy="150" r="4" opacity=".5" /><circle cx="66" cy="128" r="2.6" opacity=".4" /><circle cx="92" cy="158" r="3.4" opacity=".35" />
              <circle cx="180" cy="138" r="3" opacity=".45" /><circle cx="208" cy="160" r="4.4" opacity=".4" /><circle cx="226" cy="120" r="2.4" opacity=".35" />
              <circle cx="52" cy="180" r="2.2" opacity=".3" /><circle cx="196" cy="186" r="2.6" opacity=".3" /><circle cx="120" cy="120" r="2" opacity=".25" />
            </g>
            {/* singer silhouette, three-quarter from behind, holding mic */}
            <g filter="url(#soft)">
              <path d="M122 62c-9 0-15 7-15 15 0 6 3 10 7 13l-2 8c-16 3-28 14-32 30l-6 34c-1 6 3 11 9 11h78c6 0 10-5 9-11l-6-34c-4-16-16-27-32-30l-2-8c4-3 7-7 7-13 0-8-6-15-15-15z" fill="#0B070F" />
              {/* raised mic arm */}
              <path d="M152 100c10-8 20-10 26-8l4 6c-8 0-16 4-22 10z" fill="#0B070F" />
              <circle cx="184" cy="88" r="7" fill="#0B070F" />
              <rect x="178" y="90" width="7" height="20" rx="3.5" fill="#0B070F" transform="rotate(18 181 100)" />
              {/* rim light on shoulder + head edge */}
              <path d="M107 76c0-8 6-15 15-15 4 0 7 1 10 3-5 1-9 3-12 7-3 5-4 10-3 15-2-2-6-5-10-10z" fill="url(#rimGrad)" opacity=".8" />
              <path d="M112 92c-14 3-24 12-28 26l-3 16c6-10 14-16 24-19 4-8 5-15 7-23z" fill="url(#rimGrad)" opacity=".65" />
            </g>
            {/* faint equaliser along the bottom */}
            <g fill="url(#rimGrad)" opacity=".15">
              {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19].map(i => (
                <rect key={i} x={14 + i * 11.5} y={238 - (8 + ((i * 13) % 26))} width="4.5" height={8 + ((i * 13) % 26)} rx="2" />
              ))}
            </g>
          </svg>
        </div>
      )}
      <div className="absolute inset-0" style={{ background: "linear-gradient(to top, rgba(0,0,0,.6) 0%, rgba(0,0,0,.16) 48%, transparent 70%)" }} />
      <div className="absolute left-0 right-0 bottom-0 px-5" style={{ paddingBottom: 18 }}>
        <div className="text-white font-heading font-bold leading-tight" style={{ fontSize: 23 }}>
          You stay<br />at the centre
        </div>
      </div>
    </div>
  );
  return inner;
}

function AuroraBloom() {
  return (
    <div className="absolute inset-0" style={{ zIndex: 0 }} aria-hidden="true" data-testid="hero-aurora">
      {[1, 2, 3, 4, 5].map(n => <div key={n} className={`hero-cloud hero-cloud-${n}`} />)}
    </div>
  );
}

// signal waves: gentle quadratic curve from each card's inner edge to the centre card
function wavePath(n, i) {
  const dx = CENTER.x - n.x, dy = CENTER.y - n.y;
  const len = Math.hypot(dx, dy);
  const ux = dx / len, uy = dy / len;
  const sx = n.x + ux * 88, sy = n.y + uy * 88;
  const ex = CENTER.x - ux * 138, ey = CENTER.y - uy * 138;
  const mx = (sx + ex) / 2, my = (sy + ey) / 2;
  const off = (i % 2 === 0 ? 1 : -1) * 36;
  return `M ${sx} ${sy} Q ${mx - uy * off} ${my + ux * off} ${ex} ${ey}`;
}
const WAVES = NODES.map((n, i) => wavePath(n, i));

export default function HeroEcosystem({ content }) {
  const c = content || {};
  const [live, setLive] = useState(null);
  const [hot, setHot] = useState(-1);
  const stageRef = useRef(null);

  useEffect(() => {
    api.get("/public/hero-live").then(r => setLive(r.data)).catch(() => {});
  }, []);

  const cards = (c.hero_cards && c.hero_cards.length === 6) ? c.hero_cards : [
    { title: "Distribution", desc: "150+ platforms, free", icon: "headphones", link: "/services/free-distribution" },
    { title: "Promotion", desc: "5000+ creators", icon: "speaker", link: "/artist/services?section=influencers" },
    { title: "AI Music Videos", desc: "Videos, VFX, visualisers", icon: "play_sparkle", link: "/artist/services/ai_music_video/packages" },
    { title: "Legal & Rights", desc: "Contracts, royalties", icon: "shield_check", link: "/services/legal-resources" },
    { title: "Live Shows", desc: "Bookings & leads", icon: "mic", link: "/artist/show-bookings" },
    { title: "Editorial & UGC Playlisting", desc: "", icon: "playlist", link: "/services" },
  ];

  const CardBody = ({ card, i, compact = false }) => (
    <>
      <div className="flex items-center justify-center rounded-[10px]" style={{ width: 34, height: 34, background: "#FDEBF1", color: "#E0245E" }}>
        {ICONS[card.icon] || ICONS.headphones}
      </div>
      <div className={`font-heading font-bold text-slate-900 ${compact ? "text-[13px] mt-2" : "text-[15px] mt-2.5"}`}>{card.title}</div>
      {card.desc ? <div className="text-slate-500" style={{ fontSize: compact ? 11 : 12 }}>{card.desc}</div> : null}
    </>
  );

  return (
    <section className="relative overflow-hidden" data-testid="hero-section">
      <div className="max-w-7xl mx-auto px-6 pt-14 pb-16 lg:pt-20 lg:pb-24 grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-10 lg:gap-8 items-center">
        {/* LEFT — text column */}
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-7" data-testid="hero-badge-row">
            <LivePill live={live} />
            <VisitorPill live={live} />
          </div>
          <h1 className="text-5xl md:text-6xl xl:text-7xl font-extrabold tracking-tight leading-[1.05] text-slate-900 mb-6 font-heading" data-testid="hero-headline">
            {c.hero_title_line1 || "One artist."}<br />
            {c.hero_title_line2 || "One platform."}<br />
            <span className="cm-gradient-text">{c.hero_title_line3 || "A whole team."}</span>
          </h1>
          <p className="text-lg text-slate-600 leading-relaxed max-w-lg mb-8" data-testid="hero-subline">
            {c.hero_subtitle || "Everything your music needs, under one roof — from your first release to your next show. Distribution, promotion, creative, legal and live bookings, all in one place."}
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/get-started" className="btn-primary" data-testid="hero-get-started-btn">Get Started <ArrowRight className="w-4 h-4" /></Link>
            <Link to="/services" className="btn-outline" data-testid="hero-explore-btn">Explore Services</Link>
          </div>
          <div className="mt-10 flex gap-8 text-sm flex-wrap" data-testid="hero-stats">
            {[[c.stat_1_value || "1080+", c.stat_1_label || "Artists"], [c.stat_2_value || "5000+", c.stat_2_label || "Creators"], [c.stat_3_value || "4500+", c.stat_3_label || "Campaigns"]].map(([v, l], i) => (
              <div key={i}><div className="text-2xl font-heading font-bold text-slate-900">{v}</div><div className="text-slate-500">{l}</div></div>
            ))}
          </div>
        </div>

        {/* RIGHT — desktop orbit */}
        <div className="relative hidden xl:block" style={{ width: 660, height: 600, maxWidth: "100%" }} ref={stageRef} data-testid="hero-orbit">
          <AuroraBloom />
          <svg viewBox="0 0 660 600" className="absolute inset-0 w-full h-full" style={{ zIndex: 1 }} aria-hidden="true" data-testid="hero-waves">
            <defs>
              <linearGradient id="waveGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#A21CAF" /><stop offset="50%" stopColor="#E0245E" /><stop offset="100%" stopColor="#F26B3A" />
              </linearGradient>
            </defs>
            {WAVES.map((d, i) => (
              <g key={i} className={`hero-drift hero-drift-${i + 1} ${hot === i ? "drift-paused" : ""}`}>
                <path className={`hero-wave ${hot === i ? "hot" : ""}`} d={d} />
              </g>
            ))}
          </svg>
          {cards.map((card, i) => (
            <Link
              key={i}
              to={card.link || "/services"}
              className="hero-svc-link absolute block"
              style={{ ...POS[i], maxWidth: 196, zIndex: 2 }}
              onMouseEnter={() => setHot(i)}
              onMouseLeave={() => setHot(-1)}
              data-testid={`hero-card-${i}`}
            >
              <div className={`hero-svc-card hero-drift hero-drift-${i + 1} p-4`}>
                <CardBody card={card} i={i} />
              </div>
            </Link>
          ))}
          <div className="absolute" style={{ left: "50%", top: "50%", transform: "translate(-50%,-50%)", zIndex: 3 }}>
            <div className="hero-halo" aria-hidden="true" data-testid="hero-halo" />
            <CenterCard photoUrl={c.hero_photo_url} />
          </div>
        </div>

        {/* TABLET + MOBILE — stacked layout */}
        <div className="xl:hidden" data-testid="hero-orbit-stacked">
          <div className="flex justify-center mb-6 relative">
            <div className="hidden sm:block absolute" style={{ inset: "-18% -8%" }} aria-hidden="true"><AuroraBloom /></div>
            <CenterCard photoUrl={c.hero_photo_url} />
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {cards.map((card, i) => (
              <Link key={i} to={card.link || "/services"} className="block bg-white border border-[#EDEDF0] rounded-2xl p-3.5 shadow-[0_6px_18px_rgba(15,15,25,.06)]" data-testid={`hero-card-m-${i}`}>
                <CardBody card={card} i={i} compact />
              </Link>
            ))}
          </div>
        </div>
      </div>
      <div className="wave-divider" />
    </section>
  );
}
