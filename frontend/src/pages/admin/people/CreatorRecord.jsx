import { useCallback, useEffect, useState } from "react";
import { CreatorDesk, NavBar, useCreatorNav } from "./CreatorDesk";
import { RecordHistory } from "@/components/admin/RecordHistory";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Pencil, Trash2, Archive } from "lucide-react";
import { fmtK } from "@/lib/counts";
import { CreatorRemoveDialog } from "@/components/admin/CreatorRemoveDialog";
import api, { formatErr } from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { AdvanceToggle } from "@/components/admin/AdvanceToggle";
import { STATE_STYLE, DuplicateActions } from "./Creators";
import { countryName } from "@/lib/countries";
const AV = { available: "Available", busy: "Busy", not_taking_work: "Not taking work" };
const stat = (n, at) => (n === null || n === undefined ? "—" : `${Number(n).toLocaleString("en-IN")} · updated ${fmtD(at)}`);
const statK = (n, at) => (n === null || n === undefined ? "—" : `${fmtK(n)} · updated ${fmtD(at)}`);

function RemoveButtons({ d, nav }) {
  const [m, setM] = useState(null);
  const done = () => { setM(null); if (nav.hasNext) nav.next(); else nav.back(); };
  return (
    <div className="flex gap-2">
      <button onClick={() => setM("archive")} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-full border border-amber-200 text-amber-700 text-xs font-bold" data-testid="record-archive"><Archive className="w-4 h-4" />Archive</button>
      <button onClick={() => setM("remove")} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-full border border-red-200 text-red-600 text-xs font-bold" data-testid="record-remove"><Trash2 className="w-4 h-4" />Remove</button>
      {m && <CreatorRemoveDialog keys={[d.key]} mode={m} onClose={() => setM(null)} onDone={done} />}
    </div>
  );
}
import { Section, KV, Empty, act, MessageBar, ReasonButton, History, SimpleList, fmtD } from "./RecordParts";
import { AssignCard, Delivery, Payments } from "./ManagedParts";
import { CataloguePanel } from "./CataloguePanel";

const OPEN = ["under_review"];
const money = (v, cur) => (v || v === 0 ? `${cur} ${Math.round(v).toLocaleString("en-IN")}` : "—");

function Channels({ c, u }) {
  const ig = c?.handle || u?.instagram;
  const links = [ig && ["Instagram", `https://instagram.com/${ig}`, `@${ig}`], (c?.youtube || u?.youtube) && ["YouTube", c?.youtube || u?.youtube],
    (c?.facebook || u?.facebook) && ["Facebook", c?.facebook || u?.facebook], (c?.snapchat || u?.snapchat) && ["Snapchat", `https://snapchat.com/add/${(c?.snapchat || u?.snapchat).replace(/^@/, "")}`, c?.snapchat || u?.snapchat]].filter(Boolean);
  if (!links.length) return <Empty>No channels.</Empty>;
  return <div className="flex flex-wrap gap-2">{links.map(([l, href, t]) => <a key={l} href={href.startsWith("http") ? href : `https://${href}`} target="_blank" rel="noreferrer" className="chip hover:border-pink-300" data-testid={`record-channel-${l.toLowerCase()}`}>{l}: {t || href}</a>)}</div>;
}

function RateBlock({ d, reload }) {
  const { rate } = d;
  const open = d.rate_requests.filter(r => OPEN.includes(r.status));
  const [counter, setCounter] = useState({});
  return (
    <Section title="Rate" testid="record-rate">
      <KV k={`Rate in ${rate.currency}`} v={rate.local ? money(rate.local, rate.currency) : "—"} testid="record-rate-local" />
      <KV k="INR equivalent" v={rate.inr ? `₹${Math.round(rate.inr).toLocaleString("en-IN")}` : "—"} testid="record-rate-inr" />
      <KV k="Artists see" v={rate.credits ? `${rate.credits} credits` : "Not bookable yet"} testid="record-rate-credits" />
      {open.map(r => (
        <div key={r.id} className="mt-3 rounded-xl bg-amber-50 border border-amber-200 p-3 text-sm" data-testid={`rate-req-${r.id}`}>
          <div><b>{r.kind === "signup" ? (r.is_update ? "Signup rate (existing card)" : "Signup asking rate") : "Rate change request"}</b>: {money(r.requested_local ?? r.requested_inr, r.requested_local ? r.currency : "INR")} {r.reason ? `— ${r.reason}` : ""}</div>
          <div className="flex flex-wrap gap-2 mt-2 items-center">
            <button className="text-xs font-bold px-3 py-1.5 rounded-full bg-emerald-600 text-white" onClick={() => act(() => api.post(`/admin/rate-requests/${r.id}/accept`), "Accepted", reload)} data-testid={`rate-accept-${r.id}`}>Accept</button>
            <input className="input-field !py-1 !text-xs !w-28" placeholder={`Counter in ${rate.currency}`} value={counter[r.id] || ""} onChange={e => setCounter({ ...counter, [r.id]: e.target.value })} data-testid={`rate-counter-${r.id}`} />
            <button className="text-xs font-bold px-3 py-1.5 rounded-full bg-sky-600 text-white" onClick={() => act(() => api.post(`/admin/rate-requests/${r.id}/negotiate`, { counter_local: Number(counter[r.id]) }), "Counter-offer sent", reload)} data-testid={`rate-negotiate-${r.id}`}>Negotiate</button>
            <ReasonButton label="Decline" testid={`rate-decline-${r.id}`} placeholder="Reason the creator will see" onSubmit={v => act(() => api.post(`/admin/rate-requests/${r.id}/decline`, { reason: v }), "Declined", reload)} />
          </div>
        </div>
      ))}
      {d.rate_requests.filter(r => !OPEN.includes(r.status)).length > 0 && <div className="text-xs text-slate-500 mt-2">Earlier requests: {d.rate_requests.filter(r => !OPEN.includes(r.status)).map(r => `${r.status} ${fmtD(r.created_at)}`).join(" · ")}</div>}
    </Section>
  );
}

function Approval({ d, reload }) {
  const u = d.account;
  if (!u || !d.has_login) return <Section title="Approval" testid="record-approval"><Empty>Managed creator — no login. Approve, decline or pause them in the catalogue panel above.</Empty></Section>;
  const signup = d.rate_requests.find(r => r.kind === "signup" && OPEN.includes(r.status));
  const approve = () => act(async () => { if (signup) { await api.post(`/admin/rate-requests/${signup.id}/accept`); } await api.post(`/admin/creators/${u.id}/verify`); }, "Approved", reload);
  const decline = (reason) => act(async () => { if (signup) { await api.post(`/admin/rate-requests/${signup.id}/decline`, { reason }); } await api.post(`/admin/creators/${u.id}/reject`, { reason }); }, "Declined", reload);
  return (
    <Section title="Approval" testid="record-approval">
      <KV k="Status" v={u.approval || u.verification_status || "—"} testid="record-approval-status" />
      {u.rejection_reason && <KV k="Decline reason" v={u.rejection_reason} />}
      <div className="flex gap-2 mt-3 flex-wrap">
        <button onClick={approve} className="text-xs font-bold px-3 py-1.5 rounded-full bg-emerald-600 text-white" data-testid="record-approve">Approve</button>
        <ReasonButton label="Decline with reason" testid="record-decline" placeholder="Reason the creator will see" onSubmit={decline} />
      </div>
    </Section>
  );
}

function Bonus({ d, reload }) {
  const u = d.account;
  const [amt, setAmt] = useState("");
  const [note, setNote] = useState("");
  if (!u || !d.has_login) return <Section title="Bonus" testid="record-bonus"><Empty>Managed creators have no wallet, so no bonus.</Empty></Section>;
  const give = (rule) => act(() => api.post(`/admin/creator-wallets/${u.id}/bonus`, { rule_key: rule, amount_inr: Number(amt), note }), rule === "other_award" ? "Bonus added" : "Deduction recorded", () => { setAmt(""); setNote(""); reload(); });
  return (
    <Section title="Bonus" testid="record-bonus">
      <SimpleList rows={d.bonuses} empty="No bonuses yet." testid="record-bonus-list" cols={[["When", b => fmtD(b.created_at)], ["Amount", b => b.amount_local ? `${b.currency || ""} ${b.amount_local}` : `₹${b.amount_inr || 0}`], ["Status", b => b.status],
        ["", b => <span className="space-x-2">{b.status === "pending_review" && <button className="font-bold text-emerald-700" onClick={() => act(() => api.post(`/admin/creator-bonuses/${b.id}/approve`), "Approved", reload)} data-testid={`bonus-approve-${b.id}`}>Approve</button>}
          {["credited", "pending_review"].includes(b.status) && <button className="font-bold text-red-600" onClick={() => act(() => api.post(`/admin/creator-bonuses/${b.id}/revoke`, { reason: "Declined from record" }), "Declined", reload)} data-testid={`bonus-revoke-${b.id}`}>Decline</button>}</span>]]} />
      <div className="flex flex-wrap gap-2 mt-3 items-center">
        <input className="input-field !w-28 !py-1 !text-xs" placeholder="Amount ₹" value={amt} onChange={e => setAmt(e.target.value)} data-testid="bonus-amount" />
        <input className="input-field !w-56 !py-1 !text-xs" placeholder="Reason" value={note} onChange={e => setNote(e.target.value)} data-testid="bonus-reason" />
        <button className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white" onClick={() => give("other_award")} data-testid="bonus-add">Add bonus</button>
        <button className="text-xs font-bold px-3 py-1.5 rounded-full bg-slate-100" onClick={() => give("other_deduct")} data-testid="bonus-deduct">Deduct</button>
      </div>
    </Section>
  );
}

function Availability({ d, reload }) {
  const cur = (d.has_login && d.account?.availability?.status) || d.card?.availability || "available";
  const [st, setSt] = useState(cur);
  const save = (reason) => act(() => (d.has_login ? api.post(`/admin/creators/${d.account.id}/availability`, { status: st, reason }) : api.post(`/admin/people/creators/card/${d.card.id}/availability`, { status: st, reason })), "Availability saved", reload);
  return (
    <Section title="Availability" testid="record-availability">
      <KV k="Now" v={AV[cur] || cur} testid="record-availability-now" />
      <div className="flex gap-2 mt-2 items-center flex-wrap">
        <select className="input-field !w-44 !py-1 !text-xs" value={st} onChange={e => setSt(e.target.value)} data-testid="record-availability-select">{["available", "busy", "not_taking_work"].map(v => <option key={v} value={v}>{AV[v]}</option>)}</select>
        <ReasonButton label="Change" testid="record-availability-save" placeholder="Why" onSubmit={save} />
      </div>
    </Section>
  );
}

function Pending({ d, reload }) {
  const p = d.pending;
  const none = !p.avg_views && !p.followers.length;
  return (
    <Section title="Pending changes" testid="record-pending">
      {none && <Empty>Nothing waiting for review.</Empty>}
      {p.avg_views > 0 && <div className="flex items-center gap-2 text-sm flex-wrap">Average views {fmtK(d.card.avg_views)} → <b>{fmtK(p.avg_views)}</b>
        <button className="text-xs font-bold text-emerald-700" onClick={() => act(() => api.post(`/admin/avg-views-reviews/${d.card.id}`, { approve: true }), "Approved", reload)} data-testid="pending-views-approve">Approve</button>
        <button className="text-xs font-bold text-red-600" onClick={() => act(() => api.post(`/admin/avg-views-reviews/${d.card.id}`, { approve: false }), "Rejected", reload)} data-testid="pending-views-reject">Reject</button></div>}
      {p.followers.map(f => <div key={f.channel_id} className="flex items-center gap-2 text-sm flex-wrap mt-1">{f.platform} followers {fmtK(f.current)} → <b>{fmtK(f.requested)}</b>
        <button className="text-xs font-bold text-emerald-700" onClick={() => act(() => api.post(`/admin/follower-reviews/${d.account.id}/${f.channel_id}`, { approve: true }), "Approved", reload)} data-testid={`pending-f-approve-${f.channel_id}`}>Approve</button>
        <button className="text-xs font-bold text-red-600" onClick={() => act(() => api.post(`/admin/follower-reviews/${d.account.id}/${f.channel_id}`, { approve: false }), "Rejected", reload)} data-testid={`pending-f-reject-${f.channel_id}`}>Reject</button></div>)}
    </Section>
  );
}

function Header({ d, reload, nav }) {
  const c = d.card, u = d.account, r = d.row;
  return (
    <div className="card p-5 flex flex-col sm:flex-row gap-4 sm:items-center" data-testid="record-header">
      <CreatorAvatar name={r.name} src={r.photo} size={72} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap"><h1 className="text-2xl font-heading font-extrabold text-slate-900" data-testid="record-name">{r.name}</h1>
          <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded-full ${STATE_STYLE[r.state]}`} data-testid="record-state">{r.state_label}{r.update ? " · update" : ""}</span>
          {c?.rate_review && <span className="inline-flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded-full bg-amber-100 text-amber-800" data-testid="record-rate-review">Rate to review — declined {c.rate_decline_count || 2}× for "rate too low"
            <button className="underline normal-case" onClick={() => act(() => api.post(`/admin/people/creators/card/${c.id}/rate-review/checked`), "Checked — rate confirmed as correct today", reload)} data-testid="record-rate-review-checked">Checked, rate is correct</button>
            <span className="normal-case font-normal">or edit the rate to clear it</span></span>}</div>
        <div className="text-xs text-slate-500 mt-0.5">{d.has_login ? "Platform creator — has a login" : "Managed creator — no login, coordinated by the team"} · {c ? "has catalogue card" : "no catalogue card yet"}</div>
        <div className="mt-2"><MessageBar phone={r.phone} email={r.email} /></div>
        {c && <AssignCard card={c} reload={reload} />}
        {(r.duplicates || []).map(x => <DuplicateActions key={x.key} me={d.key} d={x} onDone={reload} />)}
      </div>
      {c && <Link to={`/admin/creators/card/${c.id}/edit`} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full border border-slate-200 text-sm font-bold" data-testid="record-edit"><Pencil className="w-4 h-4" />Edit details</Link>}
      {!c && u && <Link to={`/admin/creators?tab=invites`} className="text-xs font-bold text-pink-600" data-testid="record-edit-account">Edit account details →</Link>}
      <RemoveButtons d={d} nav={nav} />
    </div>
  );
}

export default function CreatorRecord() {
  const [sp] = useSearchParams();
  const loc = useLocation();
  const nav = useCreatorNav(loc.pathname + loc.search);
  const [d, setD] = useState(null);
  const params = { card: sp.get("card") || "", acct: sp.get("acct") || "" };
  const load = useCallback(() => api.get("/admin/people/creators/record", { params }).then(r => setD(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail))), [params.card, params.acct]); // eslint-disable-line
  useEffect(() => { load(); }, [load]);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  const c = d.card || {}, u = d.account || {};
  return (
    <div className="p-4 md:p-8 space-y-4 max-w-6xl" data-testid="creator-record">
      <NavBar nav={nav} />
      <CreatorDesk d={d} reload={load} nav={nav} onBonus={() => document.querySelector('[data-testid="record-bonus"]')?.scrollIntoView({ behavior: "smooth" })} />
      <Header d={d} reload={load} nav={nav} />
      <CataloguePanel d={d} reload={load} />
      <RecordHistory ids={[c.id, u.id]} title="Who did what on this creator" />
      <div className="grid lg:grid-cols-2 gap-4">
        <Section title="Profile & contact" testid="record-profile">
          <KV k="Phone" v={d.row.phone} testid="record-phone" /><KV k="Email" v={d.row.email} testid="record-email-v" />
          <KV k="Country" v={countryName(d.row.country)} /><KV k="City" v={d.row.city || c.imported_location} />
          <KV k="Content" v={(c.content_types?.length ? c.content_types : u.content_types?.length ? u.content_types : [c.primary_category || c.imported_primary_category].filter(Boolean)).join(", ")} /><KV k="Languages" v={(c.content_languages || u.content_languages || []).join(", ")} />
          <KV k="Bio" v={c.bio || u.bio} />{c.internal_notes && <KV k="Internal notes" v={c.internal_notes} />}
          <div className="mt-3"><Channels c={d.card} u={d.account} /></div>
        </Section>
        <Section title="Reach" testid="record-reach">
          <KV k="Followers" v={c.followers != null ? statK(c.followers, c.followers_updated_at || c.created_at) : c.imported_followers != null ? `${fmtK(c.imported_followers)} (imported, unconfirmed)` : u.follower_range} testid="record-followers" />
          <KV k="Average views" v={statK(c.avg_views, c.avg_views_updated_at)} testid="record-views" />
          <KV k="Posts" v={c.posts != null ? stat(c.posts, c.posts_updated_at) : c.imported_posts != null ? `${c.imported_posts} (imported)` : null} testid="record-posts" />
        </Section>
        <RateBlock d={d} reload={load} />
        <Approval d={d} reload={load} />
        <Bonus d={d} reload={load} />
        <Section title="Advance" testid="record-advance">{d.has_login ? <AdvanceToggle creatorId={u.id} /> : <Empty>Managed creators are paid manually — no advances.</Empty>}</Section>
        <Availability d={d} reload={load} />
        <Pending d={d} reload={load} />
        <Section title="Campaigns" testid="record-campaigns">
          <div className="text-sm mb-2">Promos completed: <b data-testid="record-promos-done">{d.promos_completed}</b> · Missed deliveries: <b data-testid="record-missed">{d.missed_deliveries}</b></div>
          <SimpleList rows={d.campaigns} empty="No campaigns yet." testid="record-campaign-list" cols={[["Campaign", x => <Link className="text-pink-600 font-semibold" to={`/admin/campaigns/${x.id}`}>{x.brief?.song_name || x.id.slice(0, 8)}</Link>], ["Artist", x => x.artist_name], ["Status", x => x.status], ["Date", x => fmtD(x.created_at)]]} />
          {d.drafts.length > 0 && <div className="text-xs text-slate-500 mt-2">Drafts: {d.drafts.map(x => `${x.status}${x.live?.status ? ` (live ${x.live.status})` : ""}`).join(" · ")} · <Link className="text-pink-600 font-semibold" to="/admin/campaign-drafts">Open drafts queue</Link></div>}
        </Section>
        <Section title="Earnings & payouts" testid="record-earnings">
          {!d.has_login ? <Empty>Managed creator — no wallet or withdrawals.</Empty> : <>
            <KV k="Available" v={d.wallet?.available ?? 0} testid="record-wallet-available" /><KV k="Pending" v={d.wallet?.pending ?? 0} /><KV k="Total earned" v={d.wallet?.total_earned ?? 0} />
            <div className="mt-2"><SimpleList rows={d.payouts} empty="No payouts yet." cols={[["Requested", x => fmtD(x.created_at)], ["Amount", x => `${x.currency} ${x.amount_local}`], ["Status", x => x.status], ["", () => <Link className="text-pink-600" to="/admin/withdrawals">Queue</Link>]]} /></div>
          </>}
        </Section>
      </div>
      <Delivery d={d} reload={load} />
      {d.card && !d.has_login && <Payments card={d.card} />}
      <Section title="Change history" testid="record-history"><History rows={d.history} /></Section>
    </div>
  );
}
