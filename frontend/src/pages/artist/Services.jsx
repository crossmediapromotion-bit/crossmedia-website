import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ServiceIcon, bySubgroup, ServiceOffers } from "@/components/services/serviceIcons";
import { ArrowRight, Gift, Phone, ShoppingCart, Megaphone } from "lucide-react";
import RequestCallModal from "@/components/RequestCallModal";
import Mgmt360Band from "@/components/Mgmt360Band";
import { LegalConsultCard } from "@/components/lawyer/LegalConsultCard";
import { CartButton } from "@/components/CartButton";
import Influencers from "./Influencers";
import PagesMarket from "./PagesMarket";
import RequestProposal, { MyProposals } from "@/pages/enterprise/RequestProposal";

const SECTIONS = [["all", "All Services"], ["influencers", "Influencer Marketing"], ["pages", "Pages Network"], ["proposal", "Custom Proposal"]];

function ProposalSection() {
  const [k, setK] = useState(0);
  return <div className="grid lg:grid-cols-2 gap-8 items-start"><RequestProposal embedded onSent={() => setK(x => x + 1)} /><MyProposals reloadKey={k} /></div>;
}

export default function Services() {
  const [pages, setPages] = useState([]);
  const [groups, setGroups] = useState([]);
  const [filter, setFilter] = useState("all");
  const [callSvc, setCallSvc] = useState(null);
  const [q, setQ] = useState("");
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const section = SECTIONS.some(([k]) => k === params.get("section")) ? params.get("section") : "all";
  const go = (k) => { setParams(k === "all" ? {} : { section: k }); window.scrollTo({ top: 0 }); };

  useEffect(() => {
    api.get("/service-pages").then(r => setPages(r.data));
    api.get("/service-groups").then(r => setGroups(r.data.groups || [])).catch(() => {});
  }, []);

  const match = (p) => !q.trim() || (p.name || "").toLowerCase().includes(q.trim().toLowerCase());
  const free = useMemo(() => pages.filter(p => p.is_free && match(p)).sort((a, b) => (a.order || 100) - (b.order || 100)), [pages, q]); // eslint-disable-line
  const paid = useMemo(() => pages.filter(p => !p.is_free && p.slug !== "mgmt_360" && match(p)), [pages, q]); // eslint-disable-line
  const has360 = useMemo(() => pages.some(p => p.slug === "mgmt_360"), [pages]);
  const byCat = useMemo(() => paid.reduce((a, s) => { (a[s.category || "Other"] = a[s.category || "Other"] || []).push(s); return a; }, {}), [paid]);
  const catList = useMemo(() => {
    const known = groups.filter(g => byCat[g]);
    const extra = Object.keys(byCat).filter(c => !groups.includes(c)).sort();
    return [...known, ...extra].map(c => [c, byCat[c]]);
  }, [byCat, groups]);
  const showFree = filter === "all" || filter === "free";
  const showPaid = filter === "all" || filter === "paid";

  const renderPaidCta = (s) => {
    const mode = s.button_action === "order_now" ? "packages" : (s.cta_mode === "packages" ? "request_call" : (s.cta_mode || "request_call"));
    if (mode === "learn_more") {
      return <Link to={`/artist/services/${s.slug}`} className="btn-primary text-xs w-fit" data-testid={`artist-service-${s.slug}-learn`}>Learn More <ArrowRight className="w-3 h-3" /></Link>;
    }
    if (mode === "direct_link") {
      return <button onClick={() => navigate(s.cta_target || "/artist")} className="btn-primary text-xs" data-testid={`artist-service-${s.slug}-direct`}>{s.cta_label || "Open"} <ArrowRight className="w-3 h-3" /></button>;
    }
    if (mode === "show_bookings") {
      return <button onClick={() => navigate("/artist/show-bookings")} className="btn-primary text-xs" data-testid={`artist-service-${s.slug}-get-started`}>Get Started <ArrowRight className="w-3 h-3" /></button>;
    }
    if (mode === "packages") {
      return <button onClick={() => navigate(`/artist/services/${s.slug}/packages`)} className="btn-primary text-xs" data-testid={`artist-service-${s.slug}-order`}><ShoppingCart className="w-3 h-3" /> Order Now</button>;
    }
    return <button onClick={() => setCallSvc(s)} className="btn-primary text-xs" data-testid={`artist-service-${s.slug}-call`}><Phone className="w-3 h-3" /> Request a Call</button>;
  };

  return (
    <div className="p-8">
      <div className="flex items-start justify-between gap-4 flex-wrap mb-2">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">More Services</h1>
          <p className="text-slate-500 mb-4">Every service, one wallet. Four free with every account.</p>
        </div>
        <CartButton />
      </div>

      <div className="flex gap-2 mb-8 border-b border-slate-200 overflow-x-auto" data-testid="artist-services-sections">
        {SECTIONS.map(([k, label]) => (
          <button key={k} onClick={() => go(k)} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 transition-colors ${section === k ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500 hover:text-slate-900"}`} data-testid={`artist-services-section-${k}`}>{label}</button>
        ))}
      </div>

      {section === "influencers" && <Influencers embedded />}
      {section === "pages" && <PagesMarket embedded />}
      {section === "proposal" && <ProposalSection />}
      {section === "all" && <>
      <div className="flex flex-wrap items-center gap-3 mb-8" data-testid="artist-services-filter">
        {[["all", "All"], ["free", "Free"], ["paid", "Paid"]].map(([k, label]) => (
          <button key={k} onClick={() => setFilter(k)} className={`text-xs px-4 py-2 rounded-full font-bold ${filter === k ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`artist-services-filter-${k}`}>{label}</button>
        ))}
        <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search services by name" className="input-field !w-72" data-testid="artist-services-search" aria-label="Search services" />
        {q.trim() && free.length + paid.length === 0 && <span className="text-sm text-slate-500" data-testid="artist-services-search-empty">No service matches “{q}”.</span>}
      </div>

      {showPaid && (!q.trim() || "influencer marketing".includes(q.trim().toLowerCase())) && (
        <Link to="/artist/influencer-marketing" className="card p-5 mb-10 flex items-center gap-4 hover:shadow-lg transition-shadow" data-testid="artist-svc-influencer-marketing">
          <div className="w-11 h-11 rounded-xl cm-gradient flex items-center justify-center"><Megaphone className="w-5 h-5 text-white" /></div>
          <div className="flex-1"><div className="font-heading font-bold text-slate-900">Influencer Marketing</div><div className="text-xs text-slate-500">Pick creators, brief them once, pay in credits.</div></div>
          <span className="btn-outline text-xs">Open <ArrowRight className="w-3 h-3" /></span>
        </Link>
      )}

      {showFree && free.length > 0 && (
        <div className="mb-10" id="free-with-every-account" data-testid="artist-services-free">
          <div className="flex items-center gap-3 mb-1">
            <Gift className="w-5 h-5 text-pink-600" />
            <h2 className="text-2xl font-heading font-extrabold text-slate-900">Free with Every Account</h2>
          </div>
          <p className="text-sm text-slate-500 mb-4">Included with every Cross Media account. No credits needed.</p>
          <div className="grid md:grid-cols-3 lg:grid-cols-5 gap-4">
            {free.map(s => {
              const hero = s.slug === "free-distribution";
              return (
                <Link key={s.slug} to={`/artist/services/${s.slug}`} className={`relative card p-5 hover:shadow-lg hover:-translate-y-1 transition flex flex-col ${hero ? "border-2 border-transparent bg-gradient-to-br from-pink-50 via-white to-orange-50 ring-2 ring-pink-300 md:col-span-3 lg:col-span-2" : ""}`} data-testid={`artist-svc-free-${s.slug}`}>
                  <span className="absolute top-0 right-0 cm-gradient text-white text-[9px] font-bold uppercase tracking-widest px-3 py-1 rounded-bl-lg rounded-tr-2xl">FREE</span>
                  <div className={`w-11 h-11 rounded-xl flex items-center justify-center mb-3 ${hero ? "cm-gradient" : "bg-pink-50 text-pink-600"}`}>
                    <ServiceIcon slug={s.slug} className={`w-5 h-5 ${hero ? "text-white" : ""}`} />
                  </div>
                  <div className="font-heading font-bold text-slate-900 mb-1">{hero ? "Distribution" : s.name}</div>
                  <div className="text-xs text-slate-500 mb-3 flex-1">{s.one_liner}</div>
                  {s.hero_note && <div className="text-[10px] font-bold cm-gradient-text uppercase tracking-widest mb-2">{s.hero_note}</div>}
                  <span className="btn-outline text-xs w-fit" data-testid={`artist-svc-free-${s.slug}-learn`}>Learn More <ArrowRight className="w-3 h-3" /></span>
                </Link>
              );
            })}
          </div>
        </div>
      )}

      {showPaid && (!q.trim() || "connect to a lawyer legal".includes(q.trim().toLowerCase())) && (
        <div className="mb-10" id="legal-help" data-testid="artist-services-legal">
          <h2 className="text-xl font-heading font-bold text-slate-900 mb-4">Legal Help</h2>
          <LegalConsultCard testid="services-lawyer-card" onBooked={() => navigate("/artist")} />
        </div>
      )}

      {showPaid && catList.map(([cat, list]) => (
        <div key={cat} className="mb-10">
          <h2 className="text-xl font-heading font-bold text-slate-900 mb-4">{cat}</h2>
          {bySubgroup(list).map(g => (
          <div key={g.label || "all"} className="mb-4">
          {g.label && <div className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-2" data-testid={`artist-svc-subgroup-${g.label.toLowerCase().replace(/\s+/g, "-")}`}>{g.label}</div>}
          <div className="grid md:grid-cols-3 gap-4">
            {g.items.map(s => (
              <div key={s.slug} className="card p-5 hover:-translate-y-0.5 hover:shadow-lg transition flex flex-col" data-testid={`artist-service-${s.slug}`}>
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-pink-500/10 to-orange-500/10 flex items-center justify-center mb-3"><ServiceIcon slug={s.slug} className="w-5 h-5 text-pink-600" /></div>
                <div className="font-heading font-bold text-slate-900">{s.name}</div>
                <div className="text-xs text-slate-500 mb-4 flex-1">{s.one_liner}</div>
                <ServiceOffers s={s} />
                <div className="flex gap-2 flex-wrap">{renderPaidCta(s)}</div>
              </div>
            ))}
          </div>
          </div>
          ))}
        </div>
      ))}

      {has360 && !q.trim() && <Mgmt360Band />}
      </>}

      <RequestCallModal open={!!callSvc} onClose={() => setCallSvc(null)} slug={callSvc?.slug || ""} serviceName={callSvc?.name || ""} />
    </div>
  );
}
