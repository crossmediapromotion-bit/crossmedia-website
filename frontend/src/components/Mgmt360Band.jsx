import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";

const CFG_DEFAULTS = {
  headline: "Or let us handle all of it",
  sub_line: "Your full team. Releases, content, promotion and opportunities, managed for you.",
  hero_note: "",
  button_label: "Apply for Management",
};

/**
 * Full-width highlighted band that renders below the paid grid on Our Services (public + artist).
 * Reads config from the backend; falls back to sensible defaults if the request fails.
 */
export default function Mgmt360Band({ ctaHref = "/artist/services/mgmt-360/apply" }) {
  const [cfg, setCfg] = useState(CFG_DEFAULTS);
  useEffect(() => { api.get("/mgmt-360/config").then(r => setCfg({ ...CFG_DEFAULTS, ...(r.data || {}) })).catch(() => {}); }, []);
  return (
    <div className="mt-14 mb-6" data-testid="mgmt-360-band">
      <div className="rounded-3xl p-[3px] cm-gradient">
        <div className="rounded-[22px] bg-white text-[#111827] p-10 md:p-14 relative overflow-hidden">
          <div className="absolute inset-0 pointer-events-none bg-[radial-gradient(900px_360px_at_10%_-30%,rgba(162,28,175,0.08),transparent),radial-gradient(600px_300px_at_100%_120%,rgba(242,107,58,0.10),transparent)]" />
          <div className="relative max-w-3xl">
            <div className="cm-gradient text-white text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full inline-block mb-4">360° Artist Management</div>
            <h2 className="text-4xl md:text-5xl font-heading font-extrabold mb-3 leading-tight">{cfg.headline}</h2>
            <p className="text-[#6B7280] text-lg mb-4">{cfg.sub_line}</p>
            <div className="cm-gradient-text text-2xl font-heading font-extrabold mb-6">{cfg.hero_note}</div>
            <Link to={ctaHref} className="btn-primary" data-testid="mgmt-360-apply">{cfg.button_label} →</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
