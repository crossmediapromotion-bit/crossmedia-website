import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUpRight, Play } from "lucide-react";
import api from "@/lib/api";
import PublicHeader from "@/components/layout/PublicHeader";
import { setPageMeta, usePromotionModal } from "@/components/portfolio/shared";
import { usePageTitle } from "@/lib/pageTitle";
import "@/components/portfolio/pf.css";
import "@/components/portfolio/cs.css";

const PAGE = 9;

function SectionHead({ kicker, title, line, testid }) {
  return (
    <div className="pf-sec-head" data-testid={testid}>
      <div>
        <div className="pf-sec-kicker pf-grad">{kicker}</div>
        <h2 className="pf-sec-title font-heading">{title}</h2>
        <p className="pf-sec-line">{line}</p>
      </div>
      <span className="pf-sec-rule" />
    </div>
  );
}

function CaseCard({ p }) {
  const figs = p.cs?.card_figures || [];
  return (
    <Link to={`/portfolio/${p.slug}`} className="cs-card" data-testid={`case-card-${p.slug}`}>
      <div className="cs-art">{p.thumbnail ? <img src={p.thumbnail} alt={p.client || p.title} loading="lazy" /> : null}<span className="cs-pill">CASE STUDY</span></div>
      <div className="cs-body">
        <div className="cs-meta">{p.cs?.card_meta || [p.client, p.year].filter(Boolean).join(" · ")}</div>
        <div className="cs-title font-heading">{p.title}</div>
        {p.cs?.hook ? <div className="cs-hook">{p.cs.hook}</div> : null}
        {figs.length ? <div className="cs-figs">{figs.map((f, i) => <div key={i}><div className="cs-fig-n pf-grad font-heading">{f.number}</div><div className="cs-fig-l">{f.label}</div></div>)}</div> : null}
        <span className="cs-read">Read the breakdown <ArrowRight className="w-3.5 h-3.5" /></span>
      </div>
    </Link>
  );
}

function Preview({ id }) {
  const ref = useRef(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const onMsg = (e) => {
      if (!/youtube\.com$/.test(new URL(e.origin).hostname) || e.source !== ref.current?.contentWindow) return;
      let d; try { d = JSON.parse(e.data); } catch { return; }
      const state = d.event === "onStateChange" ? d.info : d.info?.playerState;
      if (state === 1) setShown(true);
    };
    window.addEventListener("message", onMsg);
    return () => window.removeEventListener("message", onMsg);
  }, []);
  const listen = () => ref.current?.contentWindow?.postMessage(JSON.stringify({ event: "listening", id: 1, channel: "widget" }), "*");
  return (
    <iframe
      ref={ref}
      className={`ai-preview ${shown ? "is-on" : ""}`}
      src={`https://www.youtube.com/embed/${id}?autoplay=1&mute=1&controls=0&playsinline=1&loop=1&playlist=${id}&rel=0&modestbranding=1&disablekb=1&iv_load_policy=3&start=15&enablejsapi=1&origin=${encodeURIComponent(window.location.origin)}`}
      title="Preview" allow="autoplay; encrypted-media" tabIndex={-1} aria-hidden="true"
      onLoad={listen} data-testid="ai-preview-iframe"
    />
  );
}

function usePreview(ref, id) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || !id || !window.matchMedia("(hover: none)").matches) return;
    const io = new IntersectionObserver(([e]) => setOn(e.intersectionRatio >= 0.6), { threshold: [0, 0.6] });
    io.observe(el);
    return () => io.disconnect();
  }, [ref, id]);
  const hover = (v) => { if (id && window.matchMedia("(hover: hover)").matches) setOn(v); };
  return [on, hover];
}

function Card({ p }) {
  const ref = useRef(null);
  const id = p.video?.youtube_id;
  const [on, hover] = usePreview(ref, id);
  return (
    <a ref={ref} href={p.video_url} target="_blank" rel="noopener noreferrer" className="ai-card" onMouseEnter={() => hover(true)} onMouseLeave={() => hover(false)} data-testid={`portfolio-card-${p.slug}`}>
      <div className="ai-poster">
        {p.thumbnail ? <img src={p.thumbnail} alt={`${p.title} — ${p.client}`} loading="lazy" /> : null}
        {on ? <Preview id={id} /> : null}
        <span className="ai-play" aria-hidden="true"><Play className="w-6 h-6 fill-current ml-0.5" /></span>
      </div>
      <div className="ai-title font-heading">{p.title}</div>
      {p.client ? <div className="ai-artist">{p.client}</div> : null}
      <div className="ai-watch">Watch on YouTube <ArrowUpRight className="w-4 h-4" /></div>
    </a>
  );
}

export function CtaBand({ onStart }) {
  return (
    <div className="pf-cta" data-testid="portfolio-cta">
      <h2>Want your release to sit on this page?</h2>
      <p>Tell us what you're putting out and what you want it to do. We'll come back with a plan and what it can realistically achieve.</p>
      <button type="button" className="pf-grad-btn" onClick={onStart} data-testid="portfolio-start-campaign-btn">Start Your Campaign <ArrowRight className="w-4 h-4" /></button>
    </div>
  );
}

export function Clouds() {
  return <div className="pf-aurora" aria-hidden="true"><div className="pf-cloud pf-cloud-a" /><div className="pf-cloud pf-cloud-b" /><div className="pf-cloud pf-cloud-c" /></div>;
}

export default function PortfolioPublic() {
  const [data, setData] = useState(null);
  const [shown, setShown] = useState(PAGE);
  const [openModal, modal] = usePromotionModal();
  usePageTitle("portfolio");
  useEffect(() => {
    setPageMeta({ title: "Our Portfolio — Cross Media Networks", description: "Song rollouts, film campaigns and AI music videos — planned, made and run in-house by Cross Media Networks." });
    api.get("/portfolio").then(r => setData(r.data)).catch(() => setData({ case_studies: [], featured: null, items: [] }));
  }, []);
  const cases = data?.case_studies || [];
  const hasProjects = !!(data?.featured || data?.items.length);
  const empty = data && !cases.length && !hasProjects;
  return (
    <div className="bg-white">
      <PublicHeader />
      <main className="pf-page" data-testid="portfolio-page">
        <Clouds />
        <div className="pf-wrap">
          <section className="pf-hero">
            <span className="pf-badge" data-testid="portfolio-badge">✦ PROOF, NOT PROMISES</span>
            <h1 className="pf-h1">The work we've<br /><span className="pf-grad">actually shipped.</span></h1>
            <p className="pf-sub pf-sub-one" data-testid="portfolio-subline">Song rollouts, film campaigns and AI music videos — all planned, made and run in-house.</p>
          </section>
          {empty ? <div className="pf-empty" data-testid="portfolio-empty">Portfolio coming soon</div> : null}
          {cases.length ? (
            <section className="pf-sec" data-testid="case-studies-section">
              <SectionHead testid="case-studies-head" kicker="THE FULL STORY" title="Case studies" line="Campaigns broken down week by week — what we planned, what actually worked, and what it did for the artist." />
              <div className="cs-grid">{cases.map(p => <CaseCard key={p.id} p={p} />)}</div>
            </section>
          ) : null}
          {hasProjects ? (
            <section className="pf-sec" data-testid="projects-section">
              <SectionHead testid="projects-head" kicker="THE WORK" title="Recent realistic AI music videos" line="Full music videos made in-house — no shoot, no crew, no location." />
              {data.items.length ? (
                <div className={`ai-grid ${data.items.length >= 3 ? "ai-grid-3" : ""}`} data-testid="portfolio-grid">{data.items.slice(0, shown).map(p => <Card key={p.id} p={p} />)}</div>
              ) : null}
              {data.items.length > shown ? (
                <div className="pf-more"><button className="pf-btn-outline" onClick={() => setShown(shown + PAGE)} data-testid="portfolio-load-more">Load more</button></div>
              ) : null}
            </section>
          ) : null}
          <CtaBand onStart={openModal} />
        </div>
      </main>
      {modal}
    </div>
  );
}
