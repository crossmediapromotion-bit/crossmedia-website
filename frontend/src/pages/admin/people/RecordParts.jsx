import { useState } from "react";
import { toast } from "sonner";
import { Mail } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { CallIcons } from "@/components/admin/ContactActions";

export const fmtD = (s) => (s ? new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");
export const Section = ({ title, children, testid, right }) => (
  <section className="card p-5" data-testid={testid}>
    <div className="flex items-center justify-between mb-3"><h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">{title}</h2>{right}</div>
    {children}
  </section>
);
export const KV = ({ k, v, testid }) => <div className="flex justify-between gap-3 text-sm py-1 border-b border-slate-50 last:border-0"><span className="text-slate-500">{k}</span><span className="text-right font-medium text-slate-800 break-all" data-testid={testid}>{v === null || v === undefined || v === "" ? "—" : v}</span></div>;
const LABELS = { cost_inr: "Rate (INR)", rate_local: "Rate (own currency)", avg_views: "Average views", content_types: "Content type", content_languages: "Languages", photo_url: "Photo", contact_phone: "Phone", contact_email: "Email", internal_notes: "Internal notes", not_duplicate: "Not the same person", account_type: "Account type", assigned_to: "Assigned to",
  city: "City", created: "Created", followers: "Followers", name: "Name", bio: "Bio", availability: "Availability", posts: "Posts", handle: "Instagram", country: "Country", youtube: "YouTube", facebook: "Facebook", snapchat: "Snapchat", link: "Linked records", gender: "Gender" };
const ENUM = { available: "Available", busy: "Busy", not_taking_work: "Not taking work" };
const val = (v) => (v === null || v === undefined || v === "" ? "—" : Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : ENUM[v] || String(v));
export const Empty = ({ children }) => <div className="text-sm text-slate-400">{children}</div>;

export async function act(fn, ok, reload) {
  try { await fn(); toast.success(ok); reload(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
}

export function MessageBar({ phone, email }) {
  if (!phone && !email) return <Empty>No phone or email on file.</Empty>;
  return (
    <div className="flex items-center gap-2" data-testid="record-message">
      <span className="text-xs font-bold text-slate-500">Message</span>
      <CallIcons phone={phone} testid="record" />
      {email && <a href={`mailto:${email}`} className="w-8 h-8 rounded-full bg-pink-50 text-pink-600 hover:bg-pink-100 flex items-center justify-center" title="Email" data-testid="record-email"><Mail className="w-3.5 h-3.5" /></a>}
    </div>
  );
}

export function ReasonButton({ label, onSubmit, testid, cls = "bg-slate-100 text-slate-700", placeholder = "Reason" }) {
  const [open, setOpen] = useState(false);
  const [v, setV] = useState("");
  if (!open) return <button onClick={() => setOpen(true)} className={`text-xs font-bold px-3 py-1.5 rounded-full ${cls}`} data-testid={testid}>{label}</button>;
  return (
    <span className="inline-flex gap-1 items-center">
      <input className="input-field !py-1 !text-xs !w-56" placeholder={placeholder} value={v} onChange={e => setV(e.target.value)} data-testid={`${testid}-input`} />
      <button onClick={() => { onSubmit(v); setOpen(false); setV(""); }} className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white" data-testid={`${testid}-submit`}>OK</button>
      <button onClick={() => setOpen(false)} className="text-xs text-slate-500">Cancel</button>
    </span>
  );
}

export function History({ rows }) {
  if (!rows?.length) return <Empty>No changes recorded yet.</Empty>;
  return (
    <div className="max-h-80 overflow-y-auto">
      <table className="w-full text-xs">
        <thead><tr className="text-left text-slate-400"><th className="py-1">When</th><th>Who</th><th>What</th><th>From → To</th><th>Why</th></tr></thead>
        <tbody>{rows.map((h, i) => (
          <tr key={h.id || i} className="border-t border-slate-50 align-top" data-testid={`history-row-${i}`}>
            <td className="py-1 whitespace-nowrap">{fmtD(h.at)}</td><td>{h.by || "—"}</td><td>{LABELS[h.field] || String(h.field || "").replace(/_/g, " ")}</td>
            <td className="break-all">{h.old !== null && h.old !== undefined ? `${val(h.old)} → ` : ""}{val(h.new)}</td><td>{h.reason || ""}</td>
          </tr>))}</tbody>
      </table>
    </div>
  );
}

export function SimpleList({ rows, cols, empty, testid }) {
  if (!rows?.length) return <Empty>{empty}</Empty>;
  return (
    <div className="overflow-x-auto"><table className="w-full text-xs" data-testid={testid}>
      <thead><tr className="text-left text-slate-400">{cols.map(([l]) => <th key={l} className="py-1 pr-3">{l}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={r.id || i} className="border-t border-slate-50">{cols.map(([l, f]) => <td key={l} className="py-1.5 pr-3">{f(r)}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

export const post = (url, body) => api.post(url, body);
