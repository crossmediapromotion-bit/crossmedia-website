import PublicHeader from "@/components/layout/PublicHeader";
import { usePageTitle } from "@/lib/pageTitle";
import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Gift, Phone, ShoppingCart } from "lucide-react";
import { ServiceIcon, bySubgroup, ServiceOffers } from "@/components/services/serviceIcons";
import { useAuth } from "@/context/AuthContext";
import RequestCallModal from "@/components/RequestCallModal";
import Mgmt360Band from "@/components/Mgmt360Band";

export default function Services() {
  usePageTitle("services");
  const [pages, setPages] = useState([]);
  const [groups, setGroups] = useState([]);
  const [filter, setFilter] = useState("all");
  const [callSvc, setCallSvc] = useState(null);
  const [q, setQ] = useState("");
  const { user } = useAuth();
  const navigate = useNavigate();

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

  const goDirect = (s) => {
    const target = s.cta_target || "/get-started";
    if (!user) return navigate(`/login?next=${encodeURIComponent(target)}`);
    if (user.role === "artist") return navigate(target);
    return navigate(target);
  };

  const renderPaidCta = (s) => {
    // Order Now only when the service is switched to it (and has a published credit price); otherwise Request a Call.
    const mode = s.button_action === "order_now" ? "packages" : (s.cta_mode === "packages" ? "request_call" : (s.cta_mode || "request_call"));
    if (mode === "learn_more") {
      return <Link to={`/services/${s.slug}`} className="btn-primary text-xs w-fit" data-testid={`svc-${s.slug}-learn`}>Learn More <ArrowRight className="w-3 h-3" /></Link>;
    }
    if (mode === "direct_link") {
      return <button onClick={() => goDirect(s)} className="btn-primary text-xs" data-testid={`svc-${s.slug}-direct`}>{s.cta_label || "Open"} <ArrowRight className="w-3 h-3" /></button>;
    }
    if (mode === "packages") {
      const target = `/artist/services/${s.slug}/packages`;
      const go = () => user ? navigate(target) : navigate(`/login?next=${encodeURIComponent(target)}`);
      return <button onClick={go} className="btn-primary text-xs" data-testid={`svc-${s.slug}-order`}><ShoppingCart className="w-3 h-3" /> Order Now</button>;
    }
    if (mode === "show_bookings") {
      const go = () => user?.role === "artist" ? navigate("/artist/show-bookings") : setCallSvc(s);
      return <button onClick={go} className="btn-primary text-xs" data-testid={`svc-${s.slug}-get-started`}>Get Started <ArrowRight className="w-3 h-3" /></button>;
    }
    // request_call (default)
    return <button onClick={() => setCallSvc(s)} className="btn-primary text-xs" data-testid={`svc-${s.slug}-call`}><Phone className="w-3 h-3" /> Request a Call</button>;
  };

  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-7xl mx-auto px-6 py-14">
        <div className="text-center mb-8">
          <div className="badge-accent mb-3">Artist Services</div>
          <h1 className="text-5xl md:text-6xl font-heading font-extrabold text-slate-900 mb-4">Everything you need, under one roof</h1>
          <p className="text-slate-600 max-w-2xl mx-auto">Four services free with every account. Paid campaigns run on credits.</p>
        </div>

        <div className="flex justify-center gap-1 mb-5" data-testid="services-filter">
          {[["all", "All"], ["free", "Free"], ["paid", "Paid"]].map(([k, label]) => (
            <button key={k} onClick={() => setFilter(k)} className={`text-xs px-4 py-2 rounded-full font-bold ${filter === k ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`services-filter-${k}`}>{label}</button>
          ))}
        </div>
        <div className="max-w-md mx-auto mb-10">
          <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search services by name" className="input-field" data-testid="services-search" aria-label="Search services" />
          {q.trim() && free.length + paid.length === 0 && <p className="text-sm text-slate-500 text-center mt-3" data-testid="services-search-empty">No service matches “{q}”.</p>}
        </div>

        {showFree && free.length > 0 && (
          <div className="mb-14" id="free-with-every-account" data-testid="services-free-section">
            <div className="text-center mb-6">
              <div className="inline-flex items-center gap-2 mb-2"><Gift className="w-5 h-5 text-pink-600" /><h2 className="text-3xl font-heading font-extrabold text-slate-900">Free with Every Account</h2></div>
              <p className="text-sm text-slate-500">Included with every Cross Media artist account. No credits needed.</p>
            </div>
            <div className="grid md:grid-cols-3 lg:grid-cols-5 gap-4">
              {free.map(s => {
                const hero = s.slug === "free-distribution";
                return (
                  <Link key={s.slug} to={`/services/${s.slug}`} className={`relative card p-5 hover:shadow-lg hover:-translate-y-1 transition flex flex-col ${hero ? "border-2 border-transparent bg-gradient-to-br from-pink-50 via-white to-orange-50 ring-2 ring-pink-300 md:col-span-3 lg:col-span-2" : ""}`} data-testid={`svc-free-${s.slug}`}>
                    <span className="absolute top-0 right-0 cm-gradient text-white text-[9px] font-bold uppercase tracking-widest px-3 py-1 rounded-bl-lg rounded-tr-2xl">FREE</span>
                    <div className={`w-11 h-11 rounded-xl flex items-center justify-center mb-3 ${hero ? "cm-gradient" : "bg-pink-50 text-pink-600"}`}>
                      <ServiceIcon slug={s.slug} className={`w-5 h-5 ${hero ? "text-white" : ""}`} />
                    </div>
                    <div className="font-heading font-bold text-slate-900 mb-1">{s.name}</div>
                    <div className="text-xs text-slate-500 mb-3 flex-1">{s.one_liner}</div>
                    {s.hero_note && <div className="text-[10px] font-bold cm-gradient-text uppercase tracking-widest mb-2">{s.hero_note}</div>}
                    <span className="btn-outline text-xs w-fit" data-testid={`svc-free-${s.slug}-learn`}>Learn More <ArrowRight className="w-3 h-3" /></span>
                  </Link>
                );
              })}
            </div>
          </div>
        )}

        {showPaid && catList.map(([cat, list]) => (
          <div key={cat} className="mb-14">
            <div className="flex items-center gap-3 mb-6">
              <div className="h-px bg-slate-200 flex-1" />
              <h2 className="text-2xl font-heading font-bold text-slate-900">{cat}</h2>
              <div className="h-px bg-slate-200 flex-1" />
            </div>
            {bySubgroup(list).map(g => (
            <div key={g.label || "all"} className="mb-5">
            {g.label && <div className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3" data-testid={`svc-subgroup-${g.label.toLowerCase().replace(/\s+/g, "-")}`}>{g.label}</div>}
            <div className="grid md:grid-cols-3 gap-5">
              {g.items.map(s => (
                <div key={s.slug} className="card p-6 hover:-translate-y-0.5 hover:shadow-lg transition flex flex-col" data-testid={`svc-${s.slug}`}>
                  <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-pink-500/10 to-orange-500/10 flex items-center justify-center mb-4">
                    <ServiceIcon slug={s.slug} className="w-5 h-5 text-pink-600" />
                  </div>
                  <div className="font-heading font-bold text-lg text-slate-900 mb-1">{s.name}</div>
                  <div className="text-sm text-slate-500 mb-5 flex-1">{s.one_liner}</div>
                  <ServiceOffers s={s} />
                  <div className="flex gap-2 flex-wrap">{renderPaidCta(s)}</div>
                </div>
              ))}
            </div>
            </div>
            ))}
          </div>
        ))}

        {has360 && !q.trim() && <Mgmt360Band ctaHref={user ? "/artist/services/mgmt-360/apply" : "/login?next=%2Fartist%2Fservices%2Fmgmt-360%2Fapply"} />}
      </section>

      <RequestCallModal open={!!callSvc} onClose={() => setCallSvc(null)} slug={callSvc?.slug || ""} serviceName={callSvc?.name || ""} />
    </div>
  );
}
