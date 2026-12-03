import { useEffect, useState } from "react";
import { useParams, Link, Navigate, useNavigate } from "react-router-dom";
import PublicHeader from "@/components/layout/PublicHeader";
import api from "@/lib/api";
import RequestCallModal from "@/components/RequestCallModal";
import MediaPitchingOptions from "@/components/MediaPitchingOptions";
import { CheckCircle2, ArrowRight, Sparkles, Phone } from "lucide-react";

export default function ServiceDetail() {
  const { slug } = useParams();
  const [page, setPage] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [showCall, setShowCall] = useState(false);
  const [openFaq, setOpenFaq] = useState(-1);
  const nav = useNavigate();

  useEffect(() => {
    api.get(`/services/${slug}`).then(r => setPage(r.data)).catch(() => setNotFound(true));
  }, [slug]);

  if (notFound) return (
    <div className="bg-white min-h-screen"><PublicHeader /><div className="p-20 text-center text-slate-500">Service not found. <Link to="/services" className="text-pink-600 underline">Back to Services</Link></div></div>
  );
  if (!page) return <div className="bg-white min-h-screen"><PublicHeader /><div className="p-20 text-center text-slate-400">Loading…</div></div>;

  // Only services set to Learn More expose a public detail page — everything else returns to Our Services
  if (page.cta_mode && page.cta_mode !== "learn_more") return <Navigate to="/services" replace />;

  const cta = page.cta || { type: "request_call", label: "Request a Call", enabled: true };
  const isFree = page.is_free;
  const isPitching = slug === "media-pitching";

  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <div className={`relative ${isFree ? "bg-gradient-to-b from-pink-50 via-white to-white" : ""} py-14`}>
        <div className="max-w-4xl mx-auto px-6" data-testid={`svc-detail-${slug}`}>
          {/* Header */}
          <div className="mb-10">
            <div className="flex items-center gap-2 mb-3">
              {isFree ? (
                <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-3 py-1">FREE</span>
              ) : (
                <span className="text-[10px] font-bold uppercase tracking-widest bg-[#FDEBF1] text-[#E0245E] rounded-full px-3 py-1">{page.price_label}</span>
              )}
              <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{page.category}</span>
            </div>
            <h1 className="text-4xl md:text-5xl lg:text-6xl font-heading font-extrabold text-slate-900 mb-3">{page.name}</h1>
            <p className="text-lg text-slate-600 max-w-2xl">{page.one_liner}</p>
            {page.hero_note && <div className="inline-block mt-3 text-xs font-bold cm-gradient-text uppercase tracking-widest">{page.hero_note}</div>}
          </div>

          {/* What this is */}
          <section className="mb-10" data-testid="svc-what">
            <h2 className="text-2xl font-heading font-bold text-slate-900 mb-3">What this is</h2>
            <p className="text-slate-700 leading-relaxed text-lg">{page.what_this_is}</p>
          </section>

          {/* How it works */}
          {(page.how_it_works || []).length > 0 && (
            <section className="mb-10" data-testid="svc-how">
              <h2 className="text-2xl font-heading font-bold text-slate-900 mb-4">How it works</h2>
              <div className="grid md:grid-cols-2 gap-3">
                {page.how_it_works.map((s, i) => (
                  <div key={i} className="card p-5 hover:-translate-y-0.5 hover:shadow-lg transition" data-testid={`svc-step-${i}`}>
                    <div className="flex items-start gap-3">
                      <div className="w-9 h-9 rounded-full cm-gradient text-white font-bold flex items-center justify-center shrink-0">{i + 1}</div>
                      <div>
                        <div className="font-heading font-bold text-slate-900 mb-1">{s.title}</div>
                        <div className="text-sm text-slate-600">{s.desc}</div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* What you get */}
          {(page.what_you_get || []).length > 0 && (
            <section className="mb-10" data-testid="svc-benefits">
              <h2 className="text-2xl font-heading font-bold text-slate-900 mb-4">What you get</h2>
              <ul className="space-y-2">
                {page.what_you_get.map((b, i) => (
                  <li key={i} className="flex items-start gap-3 text-slate-700" data-testid={`svc-benefit-${i}`}>
                    <CheckCircle2 className="w-5 h-5 text-pink-600 shrink-0 mt-0.5" />
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Who this is for */}
          {page.who_this_is_for && (
            <section className="mb-10" data-testid="svc-who">
              <div className="rounded-2xl p-[2px] cm-gradient inline-block">
                <div className="rounded-2xl bg-white p-5">
                  <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-1">Who this is for</div>
                  <p className="text-slate-700">{page.who_this_is_for}</p>
                </div>
              </div>
            </section>
          )}

          {/* Good to know */}
          {page.good_to_know && (
            <section className="mb-10" data-testid="svc-goodtoknow">
              <div className="card p-5 bg-amber-50 border-amber-200">
                <div className="text-[10px] font-bold text-amber-700 uppercase tracking-widest mb-1">Good to know</div>
                <p className="text-slate-700 text-sm leading-relaxed">{page.good_to_know}</p>
              </div>
            </section>
          )}

          {/* FAQ */}
          {(page.faq || []).length > 0 && (
            <section className="mb-10" data-testid="svc-faq">
              <h2 className="text-2xl font-heading font-bold text-slate-900 mb-4">Frequently asked</h2>
              <div className="space-y-2">
                {page.faq.map((f, i) => (
                  <div key={i} className="card p-0 overflow-hidden">
                    <button onClick={() => setOpenFaq(openFaq === i ? -1 : i)} className="w-full text-left p-4 font-bold text-slate-900 flex items-center justify-between hover:bg-slate-50" data-testid={`svc-faq-${i}`}>
                      {f.q}
                      <span className={`transition-transform ${openFaq === i ? "rotate-90" : ""}`}><ArrowRight className="w-4 h-4" /></span>
                    </button>
                    {openFaq === i && <div className="px-4 pb-4 text-slate-600 text-sm leading-relaxed border-t border-slate-100">{f.a}</div>}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* TV & Radio Pitching — two option cards */}
          {isPitching && <MediaPitchingOptions onSubmitFree={() => nav(`/login?next=${encodeURIComponent("/artist/services/media-pitching")}`)} />}

          {/* Request a Call CTA */}
          {cta.enabled !== false && !isPitching && (
            <section className="mt-14" data-testid="svc-cta">
              <div className="rounded-3xl p-[2px] cm-gradient">
                <div className="rounded-3xl bg-white p-10 text-center" style={{ backgroundImage: "radial-gradient(120% 90% at 100% 0%, rgba(242,107,58,.07), transparent 58%)" }}>
                  <Sparkles className="w-8 h-8 mx-auto text-[#E0245E] mb-3" />
                  <h2 className="text-3xl md:text-4xl font-heading font-extrabold mb-2 text-[#111827]">Want to talk first?</h2>
                  <p className="text-[#6B7280] mb-6">Tell us when to call and our team will get in touch.</p>
                  <button onClick={() => setShowCall(true)} className="inline-flex items-center gap-2 px-6 py-3 rounded-full cm-gradient text-white font-bold hover:opacity-95 transition" data-testid="svc-request-call">
                    <Phone className="w-4 h-4" /> {cta.label || "Request a Call"}
                  </button>
                </div>
              </div>
            </section>
          )}
        </div>
      </div>

      <RequestCallModal
        open={showCall}
        onClose={() => setShowCall(false)}
        slug={slug}
        serviceName={page.name}
      />
    </div>
  );
}
