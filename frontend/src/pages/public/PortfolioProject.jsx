import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, X } from "lucide-react";
import PublicHeader from "@/components/layout/PublicHeader";
import { Thumb, metaLine } from "@/components/portfolio/shared";
import { CaseStudyBody, useProjectLoader } from "@/components/portfolio/CaseStudy";
import { CtaBand, Clouds } from "./Portfolio";
import "@/components/portfolio/pf.css";

function Video({ p }) {
  const [playing, setPlaying] = useState(false);
  const v = p.video || {};
  if (!playing) {
    return (
      <div className="pf-video">
        <Thumb p={{ ...p, label: "" }} large />
        <button type="button" className="pf-video-btn" onClick={() => setPlaying(true)} aria-label="Play video" data-testid="project-play-btn" />
      </div>
    );
  }
  return (
    <div className="pf-video" data-testid="project-video-player">
      {v.youtube_id ? <iframe src={`https://www.youtube.com/embed/${v.youtube_id}?autoplay=1&rel=0`} title={p.title} allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowFullScreen /> : null}
      {!v.youtube_id && v.vimeo_id ? <iframe src={`https://player.vimeo.com/video/${v.vimeo_id}?autoplay=1`} title={p.title} allow="autoplay; fullscreen; picture-in-picture" allowFullScreen /> : null}
      {!v.youtube_id && !v.vimeo_id && v.file ? <video src={v.file} poster={p.thumbnail || undefined} controls autoPlay playsInline /> : null}
    </div>
  );
}

const Section = ({ title, text, children, testid }) => (text || children) ? (
  <section className="pf-section" data-testid={testid}>
    <h2>{title}</h2>
    {children}
    {text ? <p>{text}</p> : null}
  </section>
) : null;

function Lightbox({ images, index, setIndex }) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") setIndex(null);
      if (e.key === "ArrowRight") setIndex((index + 1) % images.length);
      if (e.key === "ArrowLeft") setIndex((index - 1 + images.length) % images.length);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, images.length, setIndex]);
  return (
    <div className="pf-lightbox" onClick={() => setIndex(null)} data-testid="gallery-lightbox">
      <img src={images[index].url} alt="" onClick={(e) => e.stopPropagation()} />
      <button className="pf-lb-btn" style={{ top: 20, right: 20 }} onClick={() => setIndex(null)} aria-label="Close" data-testid="lightbox-close"><X className="w-6 h-6" /></button>
      {images.length > 1 ? <>
        <button className="pf-lb-btn" style={{ left: 20 }} onClick={(e) => { e.stopPropagation(); setIndex((index - 1 + images.length) % images.length); }} aria-label="Previous" data-testid="lightbox-prev"><ChevronLeft className="w-6 h-6" /></button>
        <button className="pf-lb-btn" style={{ right: 20 }} onClick={(e) => { e.stopPropagation(); setIndex((index + 1) % images.length); }} aria-label="Next" data-testid="lightbox-next"><ChevronRight className="w-6 h-6" /></button>
      </> : null}
    </div>
  );
}

function Body({ p }) {
  const [lb, setLb] = useState(null);
  return (
    <>
      <span className="pf-d-label" data-testid="project-label">{p.label}</span>
      <h1 className="pf-d-title" data-testid="project-title">{p.title}</h1>
      <div className="pf-meta" data-testid="project-meta">{metaLine(p, true)}</div>
      <Section title="The brief" text={p.brief} testid="project-brief" />
      <Section title="What we did" text={p.what_we_did} testid="project-what-we-did" />
      <Section title="The result" text={p.result_text} testid="project-result">
        {p.results?.length ? (
          <div className="pf-results">{p.results.map((f, i) => <div key={i} className="pf-result"><div className="pf-fig-n">{f.number}</div><div className="pf-fig-l">{f.label}</div></div>)}</div>
        ) : null}
      </Section>
      {p.gallery?.length ? (
        <section className="pf-section" data-testid="project-gallery">
          <h2>Gallery</h2>
          <div className="pf-gallery">{p.gallery.map((g, i) => <button key={g.id} onClick={() => setLb(i)} data-testid={`gallery-img-${i}`}><img src={g.url} alt="" loading="lazy" /></button>)}</div>
        </section>
      ) : null}
      {p.credits ? <div className="pf-credits" data-testid="project-credits"><b>Credits:</b> {p.credits}</div> : null}
      {lb !== null ? <Lightbox images={p.gallery} index={lb} setIndex={setLb} /> : null}
    </>
  );
}

export default function PortfolioProject() {
  const { p, missing, openModal, modal, preview } = useProjectLoader();
  return (
    <div className="bg-white">
      <PublicHeader />
      <main className="pf-page" data-testid="project-page">
        <Clouds />
        {preview && p && !p.published ? <div className="relative z-10 bg-amber-50 border-b border-amber-200 text-amber-800 text-sm font-semibold text-center py-2" data-testid="preview-banner">Draft preview — only admins can see this page</div> : null}
        {p?.is_case_study ? <CaseStudyBody p={p} openModal={openModal} /> : (
        <div className="pf-detail">
          {missing ? <div className="pf-empty" data-testid="project-not-found">This project isn't available. <Link to="/portfolio" className="pf-link">Back to portfolio</Link></div> : null}
          {p ? <><Video p={p} /><Body p={p} /></> : null}
          {p ? (
            <div className="pf-d-nav">
              <Link to="/portfolio" className="inline-flex items-center gap-2 text-slate-600 hover:text-slate-900" data-testid="project-back-link"><ArrowLeft className="w-4 h-4" /> All projects</Link>
              {p.next ? <Link to={`/portfolio/${p.next.slug}`} className="pf-link !mt-0" data-testid="project-next-link">Next project <ArrowRight className="w-4 h-4" /></Link> : null}
            </div>
          ) : null}
          {p ? <CtaBand onStart={openModal} /> : null}
        </div>
        )}
      </main>
      {modal}
    </div>
  );
}
