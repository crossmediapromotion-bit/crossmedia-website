import { useEffect, useState } from "react";
import { useParams, Navigate } from "react-router-dom";
import api from "@/lib/api";
import RequestCallModal from "@/components/RequestCallModal";
import { CheckCircle2, Phone, ShoppingCart } from "lucide-react";
import { Link } from "react-router-dom";
import { BackLink } from "@/components/nav/BackLink";

import FreeDistribution from "@/pages/artist/free-services/Distribution";
import FreeExpertTalk from "@/pages/artist/free-services/ExpertTalk";
import FreeMediaPitching from "@/pages/artist/free-services/MediaPitching";
import FreeLegalResources from "@/pages/artist/free-services/LegalResources";

const FREE_PAGES = {
  "free-distribution": FreeDistribution,
  "expert-talk": FreeExpertTalk,
  "media-pitching": FreeMediaPitching,
  "legal-resources": FreeLegalResources,
};

export default function ArtistServiceDetail() {
  const { slug } = useParams();
  const [page, setPage] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [showCall, setShowCall] = useState(false);

  const FreePage = FREE_PAGES[slug];

  useEffect(() => {
    if (FreePage) return;
    api.get(`/services/${slug}`).then(r => setPage(r.data)).catch(() => setNotFound(true));
    // eslint-disable-next-line
  }, [slug]);

  if (FreePage) return <FreePage />;
  if (notFound) return <div className="p-8 text-slate-500">Service not found. <Link to="/artist/services" className="text-pink-600 underline">Back</Link></div>;
  if (!page) return <div className="p-8 text-slate-400">Loading…</div>;

  // Paid services with any non-learn_more CTA no longer have detail pages —
  // send the artist straight to their configured target or back to Our Services
  if (page.cta_mode === "direct_link" && page.cta_target) return <Navigate to={page.cta_target} replace />;
  if (page.cta_mode === "packages" && page.button_action === "order_now") return <Navigate to={`/artist/services/${slug}/packages`} replace />;
  if (page.cta_mode === "packages") return <Navigate to="/artist/services" replace />;
  if (page.cta_mode === "mgmt_360") return <Navigate to="/artist/services/mgmt-360/apply" replace />;
  if (page.cta_mode && page.cta_mode !== "learn_more") return <Navigate to="/artist/services" replace />;

  const cta = page.cta || { type: "request_call", label: "Request a Call", enabled: true };

  return (
    <div className="p-8 max-w-4xl" data-testid={`artist-svc-${slug}`}>
      <BackLink to="/artist/services" label="More Services" />
      <div className="flex items-center gap-2 mb-2 flex-wrap">
        <h1 className="text-3xl md:text-4xl font-heading font-extrabold text-slate-900">{page.name}</h1>
        {page.is_free ? (
          <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-3 py-1">FREE</span>
        ) : (
          <span className="text-[10px] font-bold uppercase tracking-widest bg-slate-900 text-white rounded-full px-3 py-1">{page.price_label}</span>
        )}
      </div>
      <p className="text-slate-600 mb-8">{page.one_liner}</p>

      {page.what_this_is && (
        <section className="mb-8"><h2 className="text-xl font-heading font-bold text-slate-900 mb-2">What this is</h2><p className="text-slate-700 leading-relaxed">{page.what_this_is}</p></section>
      )}
      {(page.how_it_works || []).length > 0 && (
        <section className="mb-8">
          <h2 className="text-xl font-heading font-bold text-slate-900 mb-3">How it works</h2>
          <div className="grid md:grid-cols-2 gap-3">
            {page.how_it_works.map((s, i) => (
              <div key={i} className="card p-4 flex gap-3">
                <div className="w-8 h-8 rounded-full cm-gradient text-white font-bold flex items-center justify-center shrink-0 text-sm">{i + 1}</div>
                <div><div className="font-heading font-bold text-slate-900 text-sm">{s.title}</div><div className="text-xs text-slate-600">{s.desc}</div></div>
              </div>
            ))}
          </div>
        </section>
      )}
      {(page.what_you_get || []).length > 0 && (
        <section className="mb-8">
          <h2 className="text-xl font-heading font-bold text-slate-900 mb-3">What you get</h2>
          <ul className="space-y-2">{page.what_you_get.map((b, i) => <li key={i} className="flex gap-2 text-sm text-slate-700"><CheckCircle2 className="w-4 h-4 text-pink-600 shrink-0 mt-0.5" />{b}</li>)}</ul>
        </section>
      )}
      {page.who_this_is_for && <div className="card p-4 mb-6"><div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-1">Who this is for</div><p className="text-sm text-slate-700">{page.who_this_is_for}</p></div>}
      {page.good_to_know && <div className="card p-4 mb-6 bg-amber-50 border-amber-200"><div className="text-[10px] font-bold text-amber-700 uppercase tracking-widest mb-1">Good to know</div><p className="text-sm text-slate-700">{page.good_to_know}</p></div>}

      {(page.faq || []).length > 0 && (
        <section className="mb-8">
          <h2 className="text-xl font-heading font-bold text-slate-900 mb-3">Frequently asked</h2>
          <div className="space-y-2">{page.faq.map((f, i) => (
            <details key={i} className="card p-4">
              <summary className="font-bold text-slate-900 text-sm cursor-pointer">{f.q}</summary>
              <p className="text-sm text-slate-600 mt-2">{f.a}</p>
            </details>
          ))}</div>
        </section>
      )}

      <div className="flex flex-wrap gap-3 mt-8">
        {!page.is_free && (
          <Link to="/artist/cart" className="btn-primary" data-testid="artist-svc-order"><ShoppingCart className="w-4 h-4" /> Order Now</Link>
        )}
        {cta.enabled !== false && (
          <button onClick={() => setShowCall(true)} className="btn-outline" data-testid="artist-svc-call"><Phone className="w-4 h-4" /> {cta.label || "Request a Call"}</button>
        )}
      </div>

      <RequestCallModal open={showCall} onClose={() => setShowCall(false)} slug={slug} serviceName={page.name} />
    </div>
  );
}
