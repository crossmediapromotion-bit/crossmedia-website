import { useCallback, useEffect, useState } from "react";
import { RecordHistory } from "@/components/admin/RecordHistory";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { AccountBalances } from "@/components/admin/BalanceAdjust";
import { useAuth } from "@/context/AuthContext";
import { countryName } from "@/lib/countries";
import { Section, KV, MessageBar, History, SimpleList, fmtD, act } from "./RecordParts";

const D = (x) => fmtD(x.created_at || x.issued_at);

function Assign({ u, reload }) {
  const [team, setTeam] = useState([]);
  useEffect(() => { api.get("/admin/people/team").then(r => setTeam(r.data)).catch(() => {}); }, []);
  return (
    <select className="input-field !py-1 !text-xs !w-56" value={u.assigned_to_id || ""} onChange={e => act(() => api.post(`/admin/people/accounts/${u.id}/assign`, { admin_id: e.target.value }), "Assigned", reload)} data-testid="record-assign">
      <option value="">Nobody assigned</option>{team.map(t => <option key={t.id} value={t.id}>{t.name || t.email}</option>)}
    </select>
  );
}

export default function AccountRecord() {
  const { id } = useParams();
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get(`/admin/people/accounts/${id}`).then(r => setD(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail))), [id]);
  useEffect(() => { load(); }, [load]);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  const u = d.account, biz = u.kind === "business";
  const list = biz ? "/admin/businesses" : "/admin/artists";
  const w = d.wallet || {};
  return (
    <div className="p-4 md:p-8 space-y-4 max-w-6xl" data-testid="account-record">
      <BackLink to={list} label={biz ? "Businesses" : "Artists"} />
      <div className="card p-5">
        <h1 className="text-2xl font-heading font-extrabold text-slate-900" data-testid="account-name">{u.company_name || u.name}</h1>
        <div className="text-xs text-slate-500 mb-2">{biz ? "Business" : u.kind === "unclassified" ? "Unclassified account" : "Artist"} · joined {fmtD(u.created_at)}</div>
        <MessageBar phone={u.phone || u.whatsapp} email={u.email} />
      </div>
      <RecordHistory ids={[u.id]} title="Who did what on this account" />
      <div className="grid lg:grid-cols-2 gap-4">
        <Section title={biz ? "Company & contact" : "Profile & contact"} testid="account-profile">
          {biz && <><KV k="Company" v={u.company_name} /><KV k="Contact person" v={u.name} /><KV k="GST / Tax ID" v={u.tax_id || d.billing.find(b => b.gstin)?.gstin} testid="account-gst" /><KV k="Kind" v={u.business_kind} /><KV k="Website" v={u.website} /></>}
          {!biz && <><KV k="Stage name" v={u.stage_name} /><KV k="Music language" v={u.music_language} /></>}
          <KV k="Email" v={u.email} /><KV k="Phone" v={u.phone} /><KV k="Country" v={countryName(u.country)} /><KV k="City" v={u.city} /><KV k="Instagram" v={u.instagram} />
          {biz && <div className="mt-3 flex items-center gap-2 text-sm"><span className="text-slate-500">Assigned team member</span><Assign u={u} reload={load} /></div>}
        </Section>
        <Section title="Credits" testid="account-credits">
          <KV k="Purchased credits" v={w.purchased_credits ?? 0} testid="account-purchased" /><KV k="Bonus credits" v={w.bonus_credits ?? 0} />
          {(user?.admin_role || "owner") === "owner" && <div className="mt-2"><AccountBalances u={u} /></div>}
          <div className="mt-2"><SimpleList rows={d.transactions} empty="" testid="account-transactions" cols={[["Date", D], ["Type", x => x.type], ["Details", x => x.package_name || x.description || x.reason || ""], ["Amount", x => x.amount ?? x.purchased_credits_added ?? ""]]} /></div>
        </Section>
        <Section title="Campaigns" testid="account-campaigns"><SimpleList rows={d.campaigns} empty="No campaigns." cols={[["Campaign", x => <Link className="text-pink-600 font-semibold" to={`/admin/campaigns/${x.id}`}>{x.brief?.song_name || x.id.slice(0, 8)}</Link>], ["Status", x => x.status], ["Credits", x => x.total_credits], ["Date", D]]} /></Section>
        <Section title="Distribution releases" testid="account-distribution"><SimpleList rows={d.distribution} empty="No releases." cols={[["Release", x => x.title || x.song_title || x.id.slice(0, 8)], ["Status", x => x.status], ["Date", D], ["", () => <Link className="text-pink-600" to="/admin/distribution">Queue</Link>]]} /></Section>
        <Section title="Expert talks" testid="account-expert"><SimpleList rows={d.expert_talks} empty="No expert talks." cols={[["Status", x => x.status], ["Scheduled", x => x.scheduled_at || "—"], ["Date", D], ["", () => <Link className="text-pink-600" to="/admin/expert-talk">Queue</Link>]]} /></Section>
        <Section title="Legal consultations" testid="account-legal"><SimpleList rows={d.legal} empty="None." cols={[["Topic", x => x.topic], ["Status", x => x.status], ["Date", D], ["", () => <Link className="text-pink-600" to="/admin/legal-consults">Queue</Link>]]} /></Section>
        <Section title="Show bookings" testid="account-shows"><SimpleList rows={d.show_bookings} empty="None." cols={[["Show", x => x.show_name || x.name || x.id.slice(0, 8)], ["Status", x => x.status], ["Date", D]]} /></Section>
        <Section title="Queries" testid="account-queries"><SimpleList rows={d.queries} empty="No queries." cols={[["Topic", x => x.topic], ["Status", x => x.status], ["Date", D], ["", () => <Link className="text-pink-600" to="/admin/queries">Queue</Link>]]} /></Section>
        <Section title="Invoices" testid="account-invoices"><SimpleList rows={d.invoices} empty="No invoices." cols={[["Number", x => x.number || "—"], ["Amount", x => x.total_inr ?? x.amount_inr ?? ""], ["Date", D]]} /></Section>
        {(biz || d.business_enquiries.length || d.proposals.length || d.enquiries.length) ? (
          <Section title="Enquiries & proposals" testid="account-enquiries">
            <SimpleList rows={[...d.business_enquiries.map(x => ({ ...x, _k: x.is_proposal ? "Proposal" : "Business enquiry" })), ...d.proposals.map(x => ({ ...x, _k: "Proposal (earlier form)" })), ...d.enquiries.map(x => ({ ...x, _k: "Enquiry" }))]}
              empty="No enquiries." cols={[["Kind", x => x._k], ["Status", x => x.status], ["Notes", x => (typeof x.notes === "string" ? x.notes : (x.notes || []).map(n => n.text || n).join(" · ")) || x.details || x.message || ""], ["Date", D]]} />
          </Section>) : null}
      </div>
      <Section title="Change history" testid="account-history"><History rows={d.history} /></Section>
    </div>
  );
}
