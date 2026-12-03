import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { GatewayMode } from "@/components/admin/PaymentsAdmin";
import { AdjustmentSummary } from "@/components/admin/BalanceAdjust";
import { useAuth } from "@/context/AuthContext";
import { ReleaseDate } from "@/components/dist/ReleaseDate";

function UpcomingReleases() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/admin/distribution/deadlines").then(r => setD(r.data)).catch(() => {}); }, []);
  if (!d?.rows?.length) return null;
  return (
    <div className="card p-5 mb-6" data-testid="admin-upcoming-releases">
      <Link to="/admin/distribution" className="font-heading font-bold text-slate-900 hover:text-pink-600">Upcoming releases</Link>
      <div className="mt-3 space-y-2">
        {d.rows.slice(0, 6).map(x => (
          <Link key={x.id} to="/admin/distribution" className="flex items-center gap-3 flex-wrap" data-testid={`admin-upcoming-${x.id}`}>
            <ReleaseDate date={x.release_date} status={x.status} info={x.release_info} testid={`admin-upcoming-rd-${x.id}`} />
            <span className="font-semibold text-slate-900">{x.song}</span><span className="text-sm text-slate-500">{x.artist} · {x.not_started} of {x.total_platforms} stores not started</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

const go = (path, q = "") => `${path}?${q ? `${q}&` : ""}from=dashboard`;
const MONTH = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 7);

export default function AdminHome() {
  const { user } = useAuth();
  const isOwner = (user?.admin_role || "owner") === "owner";
  const [s, setS] = useState({});
  useEffect(() => { api.get("/admin/stats").then(r => setS(r.data)); }, []);
  const cards = [
    { label: "Pending Campaigns", value: s.pending_campaigns, hi: true, to: go("/admin/campaigns", "status=pending_review"), id: "pending-campaigns" },
    { label: "Total Campaigns", value: s.total_campaigns, to: go("/admin/campaigns"), id: "total-campaigns" },
    { label: "Total Influencers", value: s.total_influencers, to: go("/admin/influencers"), id: "total-influencers" },
    { label: "Active Influencers", value: s.active_influencers, to: go("/admin/influencers", "status=active"), id: "active-influencers" },
    { label: "Total Pages", value: s.total_pages, to: go("/admin/bundles"), id: "total-pages" },
    { label: "Open Queries", value: s.open_queries, to: go("/admin/queries", "status=open"), id: "open-queries" },
    { label: "Withdrawal Requests", value: s.withdrawal_requests, hi: true, to: go("/admin/withdrawals", "status=pending"), id: "withdrawal-requests" },
    { label: "Artists", value: s.total_artists, to: go("/admin/users", "role=artist"), id: "artists" },
    { label: "Creators", value: s.total_creators, to: go("/admin/users", "role=creator"), id: "creators" },
    { label: "Enterprises", value: s.total_enterprises, to: go("/admin/users", "role=enterprise"), id: "enterprises" },
    { label: "Call Requests", value: s.call_requests, to: go("/admin/call-requests", "status=New"), id: "call-requests" },
    { label: "Proposals", value: s.proposals, to: go("/admin/business-enquiries", "kind=proposal&status=New"), id: "proposals" },
    { label: "Creators need rechecking", value: s.creators_need_recheck, hi: s.creators_need_recheck > 0, to: go("/admin/influencers", "recheck=1"), id: "need-recheck" },
    { label: "Creators pending approval", value: s.creators_pending_approval, hi: s.creators_pending_approval > 0, to: go("/admin/rate-requests", "kind=signup"), id: "pending-approval" },
  ];
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Admin Dashboard</h1>
      <Link to={go("/admin/finance", "tab=payments")} className="block rounded-xl transition-opacity hover:opacity-90" data-testid="stat-link-gateway"><GatewayMode /></Link>
      {isOwner && <Link to={go("/admin/audit-log", `action=balance_adjustment&direction=add&month=${MONTH()}`)} className="block rounded-2xl transition-shadow hover:shadow-md" data-testid="stat-link-adjustments"><AdjustmentSummary /></Link>}
      <UpcomingReleases />
      <div className="grid md:grid-cols-3 lg:grid-cols-4 gap-4">
        {cards.map(c => (
          <Link key={c.label} to={c.to} data-testid={`stat-${c.id}`}
            className={`block cursor-pointer transition-[transform,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-lg focus-visible:ring-2 focus-visible:ring-pink-400 ${c.hi ? "cm-gradient rounded-2xl p-5 text-white" : "card p-5 hover:border-pink-200"}`}>
            <div className={`text-xs uppercase tracking-widest mb-2 ${c.hi ? "text-white/80" : "text-slate-500"}`}>{c.label}</div>
            <div className={`text-4xl font-heading font-extrabold font-mono ${c.hi ? "text-white" : "text-slate-900"}`} data-testid={`stat-${c.id}-value`}>{c.value ?? 0}</div>
          </Link>
        ))}
      </div>
    </div>
  );
}
