import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { ArrowRight } from "lucide-react";
import PromotionEnquiryModal from "./PromotionEnquiryModal";
import AIVideoEnquiryModal from "./AIVideoEnquiryModal";

const ICONS = {
  speaker: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className="w-7 h-7">
      <path d="M11 5 6 9H3v6h3l5 4V5z" /><path d="M15.5 8.5a5 5 0 0 1 0 7" /><path d="M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  ),
  play_sparkle: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className="w-7 h-7">
      <circle cx="10.5" cy="12" r="7.5" /><path d="M8.5 9.2v5.6l4.8-2.8z" fill="currentColor" stroke="none" />
      <path d="M18.5 3.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z" fill="currentColor" stroke="none" />
    </svg>
  ),
  headphones: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className="w-7 h-7">
      <path d="M3 14v-2a9 9 0 0 1 18 0v2" /><rect x="3" y="14" width="4" height="6" rx="1.5" /><rect x="17" y="14" width="4" height="6" rx="1.5" />
    </svg>
  ),
  mic: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className="w-7 h-7">
      <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><path d="M12 18v3" />
    </svg>
  ),
};

function Card({ cardCfg, onOpen, idPrefix, buttonRef }) {
  const Icon = ICONS[cardCfg.icon] || ICONS.speaker;
  return (
    <div className="hlc-card" data-testid={`${idPrefix}-card`}>
      <div className="hlc-card-inner">
        <div className="hlc-icon-tile">{Icon}</div>
        <h3 className="hlc-card-title" data-testid={`${idPrefix}-title`}>{cardCfg.title}</h3>
        <p className="hlc-card-body" data-testid={`${idPrefix}-body`}>{cardCfg.body}</p>
        <div className="hlc-pills">
          {(cardCfg.pills || []).map((p, i) => (
            <span key={i} className="hlc-pill">{p}</span>
          ))}
        </div>
        <button
          ref={buttonRef}
          type="button"
          onClick={onOpen}
          className="hlc-cta-btn"
          data-testid={`${idPrefix}-btn`}
        >
          {cardCfg.button} <ArrowRight className="w-4 h-4 hlc-cta-arrow" />
        </button>
      </div>
    </div>
  );
}

export default function HomeLeadSection() {
  const [cfg, setCfg] = useState(null);
  const [openForm, setOpenForm] = useState(null); // "promotion" | "ai_video" | null
  const promoBtnRef = useRef(null);
  const videoBtnRef = useRef(null);

  useEffect(() => {
    api.get("/public/home-lead-config").then(r => setCfg(r.data)).catch(() => setCfg(null));
    window.__cmOpenHomeEnquiry = (k) => setOpenForm(k);
    return () => { delete window.__cmOpenHomeEnquiry; };
  }, []);

  if (!cfg) return null;
  const promo = cfg.cards?.promotion;
  const video = cfg.cards?.ai_video;
  if (!promo?.enabled && !video?.enabled) return null;
  const bothOn = promo?.enabled && video?.enabled;

  return (
    <section className="hlc-section" data-testid="home-lead-section">
      <div className="hlc-aurora" aria-hidden="true">
        <div className="hlc-cloud hlc-cloud-a" />
        <div className="hlc-cloud hlc-cloud-b" />
        <div className="hlc-cloud hlc-cloud-c" />
      </div>
      <div className="hlc-wrap">
        <div className="hlc-header">
          <div className="hlc-kicker" data-testid="hlc-kicker">{cfg.section?.kicker}</div>
          <h2 className="hlc-headline" data-testid="hlc-headline">
            <span>{cfg.section?.headline} </span>
            <span className="cm-gradient-text">{cfg.section?.headline_gradient}</span>
          </h2>
          {cfg.section?.subline ? <p className="hlc-subline" data-testid="hlc-subline">{cfg.section.subline}</p> : null}
        </div>

        <div className={`hlc-grid ${bothOn ? "" : "hlc-grid-single"}`}>
          {promo?.enabled ? (
            <Card
              cardCfg={promo}
              onOpen={() => setOpenForm("promotion")}
              idPrefix="hlc-promotion"
              buttonRef={promoBtnRef}
            />
          ) : null}
          {video?.enabled ? (
            <Card
              cardCfg={video}
              onOpen={() => setOpenForm("ai_video")}
              idPrefix="hlc-aivideo"
              buttonRef={videoBtnRef}
            />
          ) : null}
        </div>
      </div>

      {openForm === "promotion" ? (
        <PromotionEnquiryModal
          cfg={cfg}
          onClose={() => { setOpenForm(null); setTimeout(() => promoBtnRef.current?.focus(), 50); }}
        />
      ) : null}
      {openForm === "ai_video" ? (
        <AIVideoEnquiryModal
          cfg={cfg}
          onClose={() => { setOpenForm(null); setTimeout(() => videoBtnRef.current?.focus(), 50); }}
        />
      ) : null}
    </section>
  );
}
