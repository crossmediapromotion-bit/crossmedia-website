import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { Gift, Radio, Mic, Newspaper, Scale, ArrowRight, CheckCircle2, Clock, XCircle } from "lucide-react";

const TYPE_META = {
  distribution: { label: "Free Distribution", icon: Radio, to: "/artist/services/free-distribution" },
  expert_talk: { label: "Expert Talk", icon: Mic, to: "/artist/services/expert-talk" },
  media_pitching: { label: "TV & Radio Pitching", icon: Newspaper, to: "/artist/services/media-pitching" },
  legal_help: { label: "Legal Help", icon: Scale, to: "/artist/services/legal-resources" },
};

const STATUS_META = {
  new: { label: "New", cls: "bg-slate-100 text-slate-700", Icon: Clock },
  in_progress: { label: "In Progress", cls: "bg-amber-100 text-amber-800", Icon: Clock },
  completed: { label: "Completed", cls: "bg-emerald-100 text-emerald-700", Icon: CheckCircle2 },
  closed: { label: "Closed", cls: "bg-slate-200 text-slate-500", Icon: XCircle },
};

export const FREE_SERVICE_CARDS = [
  {
    key: "distribution", icon: Radio, title: "Free Distribution",
    tagline: "Release your music. Keep 100% royalty and ownership.",
    to: "/artist/services/free-distribution", highlight: true,
  },
  {
    key: "expert_talk", icon: Mic, title: "Expert Talk",
    tagline: "Free consultation from our music experts.",
    to: "/artist/services/expert-talk",
  },
  {
    key: "media_pitching", icon: Newspaper, title: "TV & Radio Pitching",
    tagline: "Get your song on TV, radio and in the press.",
    to: "/artist/services/media-pitching",
  },
  {
    key: "legal_help", icon: Scale, title: "Legal Resources",
    tagline: "Ready-to-use contracts and NOCs.",
    to: "/artist/services/legal-resources",
  },
];

export function FreeServicesGrid({ compact = false }) {
  return (
    <div className={`grid gap-4 ${compact ? "md:grid-cols-3 lg:grid-cols-5" : "md:grid-cols-2 lg:grid-cols-3"}`} data-testid="free-services-grid">
      {FREE_SERVICE_CARDS.map(({ key, icon: Icon, title, tagline, to, highlight }) => (
        <Link
          key={key}
          to={to}
          data-testid={`free-service-card-${key}`}
          className={`relative card p-5 hover:shadow-lg hover:-translate-y-1 transition ${
            highlight ? "border-2 border-transparent bg-gradient-to-br from-pink-50 via-white to-orange-50 ring-1 ring-pink-200" : ""
          }`}
        >
          <div className="flex items-start justify-between mb-3">
            <div className="w-10 h-10 rounded-xl cm-gradient flex items-center justify-center shrink-0">
              <Icon className="w-5 h-5 text-white" />
            </div>
            <div className="flex flex-col items-end gap-1">
              <span className="text-[10px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">Free</span>
              {highlight && <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">Most Popular</span>}
            </div>
          </div>
          <div className="font-heading font-bold text-slate-900 text-lg mb-1">{title}</div>
          <div className="text-sm text-slate-500 mb-4">{tagline}</div>
          <div className="text-xs text-pink-600 font-bold flex items-center gap-1">
            Open <ArrowRight className="w-3 h-3" />
          </div>
        </Link>
      ))}
    </div>
  );
}

export default function FreeServices() {
  const [tab, setTab] = useState("hub");
  const [requests, setRequests] = useState([]);

  const load = async () => {
    try {
      const { data } = await api.get("/free-services/requests");
      setRequests(data);
    } catch {}
  };
  useEffect(() => { load(); }, []);

  return (
    <div className="p-8">
      <div className="mb-6 flex items-start gap-3">
        <div className="w-11 h-11 rounded-2xl cm-gradient flex items-center justify-center shrink-0">
          <Gift className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-3xl md:text-4xl font-heading font-extrabold text-slate-900">Free for Every Artist</h1>
            <span className="text-[10px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">100% Free</span>
          </div>
          <p className="text-slate-500 mt-1 text-sm max-w-2xl">Distribution, expert calls, media pitching and legal templates. No credits, no charge.</p>
        </div>
      </div>

      <div className="flex gap-2 mb-6 border-b border-slate-200">
        <button onClick={() => setTab("hub")} data-testid="free-tab-hub" className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "hub" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`}>Services</button>
        <button onClick={() => setTab("mine")} data-testid="free-tab-mine" className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "mine" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`}>My Requests ({requests.length})</button>
      </div>

      {tab === "hub" && <FreeServicesGrid />}

      {tab === "mine" && (
        <div className="space-y-3">
          {requests.length === 0 ? (
            <div className="card p-10 text-center text-slate-400">You haven't submitted any request yet. Pick a service above to get started.</div>
          ) : requests.map(r => {
            const meta = TYPE_META[r.request_type] || { label: r.request_type, icon: Gift, to: "/artist/free-services" };
            const smeta = STATUS_META[r.status] || STATUS_META.new;
            const Icon = meta.icon;
            const StatusIcon = smeta.Icon;
            return (
              <Link to={meta.to} key={r.id} data-testid={`my-req-${r.id}`} className="card p-4 flex items-center gap-4 hover:shadow-md transition">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-pink-500/10 to-orange-500/10 flex items-center justify-center shrink-0">
                  <Icon className="w-5 h-5 text-pink-600" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="font-heading font-bold text-slate-900">{meta.label}</div>
                  <div className="text-xs text-slate-500">Submitted {new Date(r.created_at).toLocaleDateString()}</div>
                </div>
                <span className={`text-xs font-bold px-2 py-1 rounded-full flex items-center gap-1 ${smeta.cls}`}>
                  <StatusIcon className="w-3 h-3" /> {smeta.label}
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
