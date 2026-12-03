import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { Clock, Package, Megaphone } from "lucide-react";
import { DraftCard } from "./CampaignDrafts";
import { useAuth } from "@/context/AuthContext";
import { isBusiness } from "@/lib/user";

function EmptyState() {
  const { user } = useAuth();
  if (!isBusiness(user)) {
    return <>Nothing here yet — <Link to="/artist/services" className="text-pink-600 font-semibold">start with a service</Link>.</>;
  }
  return (
    <div data-testid="business-empty-state">
      <div className="font-heading font-bold text-lg text-slate-900">No campaigns running yet</div>
      <div className="text-sm text-slate-500 mt-1 mb-4">Start with a ready-made service, or tell us about a larger plan and we will build it with you.</div>
      <div className="flex gap-2 justify-center flex-wrap">
        <Link to="/artist/services" className="btn-primary text-sm" data-testid="business-empty-browse">Browse services</Link>
        <Link to="/artist/talk-to-us" className="btn-outline text-sm" data-testid="business-empty-talk">Talk to us about a larger plan</Link>
      </div>
    </div>
  );
}

const TABS = [["all", "All"], ["drafts", "Drafts"], ["in_progress", "In progress"], ["completed", "Completed"]];
const DONE_CAMP = ["completed", "delivered", "closed", "cancelled", "rejected"];
const DONE_ORDER = ["delivered", "cancelled"];
const ORDER_STATUS = {
  paid_pending_brief: { label: "Awaiting brief", tone: "bg-amber-100 text-amber-800" },
  brief_submitted: { label: "Brief submitted", tone: "bg-blue-100 text-blue-800" },
  in_progress: { label: "In progress", tone: "bg-purple-100 text-purple-800" },
  delivered: { label: "Delivered", tone: "bg-emerald-100 text-emerald-800" },
  cancelled: { label: "Cancelled", tone: "bg-slate-100 text-slate-600" },
};

function CampaignRow({ c }) {
  return (
    <Link to={`/artist/campaigns/${c.id}`} className="card p-5 block hover:shadow-md transition-shadow" data-testid={`camp-${c.id}`}>
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex gap-3 items-start">
          <div className="w-9 h-9 rounded-xl bg-pink-50 flex items-center justify-center shrink-0"><Megaphone className="w-4 h-4 text-pink-600" /></div>
          <div><div className="font-heading font-bold text-lg">{c.brief?.song_name}</div><div className="text-xs text-slate-500">Influencer campaign · {new Date(c.created_at).toLocaleDateString()} · {c.brief?.genre}</div></div>
        </div>
        <span className={`status-badge ${c.status}`}>{c.status?.replace(/_/g, " ")}</span>
      </div>
      <div className="grid grid-cols-4 gap-4 py-3 border-t border-slate-100 text-sm">
        <div><div className="text-xs text-slate-500">Deliveries</div><div className="font-bold">{c.deliveries?.length}</div></div>
        <div><div className="text-xs text-slate-500">Drafts</div><div className="font-bold">{c.drafts?.length || 0}</div></div>
        <div><div className="text-xs text-slate-500">Add-ons</div><div className="font-bold">{c.addons?.length || 0}</div></div>
        <div><div className="text-xs text-slate-500">Credits</div><div className="cm-gradient-text font-mono font-extrabold">{c.total_credits}</div></div>
      </div>
      <div className="text-xs text-slate-400">View drafts, delivery status & live posts →</div>
    </Link>
  );
}

function OrderRow({ o }) {
  const s = ORDER_STATUS[o.status] || { label: o.status, tone: "bg-slate-100" };
  return (
    <div className="card p-5 flex items-center gap-4 flex-wrap" data-testid={`order-${o.id}`}>
      <div className="w-9 h-9 rounded-xl bg-orange-50 flex items-center justify-center shrink-0"><Package className="w-4 h-4 text-orange-500" /></div>
      <div className="flex-1 min-w-[200px]">
        <div className="font-heading font-bold text-slate-900">{o.package_snapshot?.name}</div>
        <div className="text-xs text-slate-500">Service order #{o.id.slice(0, 8).toUpperCase()} · {o.service_slug} · {new Date(o.created_at).toLocaleDateString()}</div>
      </div>
      <div className="text-xs text-slate-500 inline-flex items-center gap-1"><Clock className="w-3 h-3" /> {o.package_snapshot?.delivery_days}d</div>
      <div className="text-sm font-bold cm-gradient-text">{o.credits_charged?.toLocaleString()} cr</div>
      <span className={`text-[10px] font-bold uppercase tracking-widest px-2 py-1 rounded-full ${s.tone}`} data-testid={`order-${o.id}-status`}>{s.label}</span>
      {o.status === "paid_pending_brief" && (
        <Link to={`/artist/services/${o.service_slug}/order/${o.id}`} className="btn-primary text-xs" data-testid={`order-${o.id}-brief`}>Submit brief</Link>
      )}
    </div>
  );
}

export default function MyCampaigns() {
  const [camps, setCamps] = useState([]);
  const [orders, setOrders] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [editCost, setEditCost] = useState(500);
  const [params, setParams] = useSearchParams();
  const tab = TABS.some(([k]) => k === params.get("tab")) ? params.get("tab") : "all";

  const loadDrafts = () => Promise.all([api.get("/artist/campaign-drafts"), api.get("/settings/edit-credit-cost")])
    .then(([d, ec]) => { setDrafts(d.data); setEditCost(ec.data.cost); }).catch(() => {});
  useEffect(() => {
    api.get("/campaigns").then(r => setCamps(r.data)).catch(() => {});
    api.get("/artist/paid-services/orders").then(r => setOrders(r.data)).catch(() => {});
    loadDrafts();
  }, []);

  const items = [
    ...camps.map(c => ({ kind: "camp", at: c.created_at, done: DONE_CAMP.includes(c.status), c })),
    ...orders.map(o => ({ kind: "order", at: o.created_at, done: DONE_ORDER.includes(o.status), o })),
  ].sort((a, b) => (b.at || "").localeCompare(a.at || ""));
  const shown = items.filter(i => tab === "all" || (tab === "completed" ? i.done : tab === "in_progress" ? !i.done : false));
  const pendingDrafts = drafts.filter(d => d.status !== "approved");
  const count = { all: items.length + drafts.length, drafts: drafts.length, in_progress: items.filter(i => !i.done).length, completed: items.filter(i => i.done).length };

  return (
    <div className="p-8 max-w-5xl">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">My Campaigns</h1>
      <p className="text-slate-500 mb-6">Your influencer campaigns, content drafts and service orders, all in one place.</p>
      <div className="flex gap-2 mb-6 border-b border-slate-200 overflow-x-auto" data-testid="my-campaigns-tabs">
        {TABS.map(([k, label]) => (
          <button key={k} onClick={() => setParams(k === "all" ? {} : { tab: k })} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 transition-colors ${tab === k ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500 hover:text-slate-900"}`} data-testid={`my-campaigns-tab-${k}`}>{label} ({count[k]})</button>
        ))}
      </div>

      {(tab === "drafts" || tab === "all") && drafts.length > 0 && (
        <div className="mb-8" data-testid="my-campaigns-drafts">
          <div className="text-sm text-pink-600 font-semibold mb-3" data-testid="drafts-pending-count">{pendingDrafts.length} draft{pendingDrafts.length !== 1 ? "s" : ""} awaiting your review</div>
          <div className="space-y-4">{drafts.map(d => <DraftCard key={d.id} draft={d} editCost={editCost} onChange={loadDrafts} />)}</div>
        </div>
      )}
      {tab === "drafts" && drafts.length === 0 && (
        <div className="card p-10 text-center" data-testid="drafts-empty">
          <div className="font-heading font-bold text-lg text-slate-900">No drafts waiting for review</div>
          <div className="text-sm text-slate-500 mt-1">When influencers submit content for your campaigns, their drafts will appear here.</div>
        </div>
      )}

      {tab !== "drafts" && (
        <div className="space-y-3">
          {shown.map(i => i.kind === "camp" ? <CampaignRow key={i.c.id} c={i.c} /> : <OrderRow key={i.o.id} o={i.o} />)}
          {shown.length === 0 && (tab !== "all" || drafts.length === 0) && (
            <div className="card p-10 text-center text-slate-500" data-testid="my-campaigns-empty">
              <EmptyState />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
