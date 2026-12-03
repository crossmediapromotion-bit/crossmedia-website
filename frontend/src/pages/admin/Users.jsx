import { Fragment, useEffect, useState } from "react";
import api from "@/lib/api";
import { PhoneDisplay, Flag } from "@/components/phone/PhoneInput";
import { CountrySelect, countryName } from "@/lib/countries";
import { useAuth } from "@/context/AuthContext";
import { AccountBalances } from "@/components/admin/BalanceAdjust";
import { FromDashboardBack } from "@/components/nav/BackLink";

const LABEL = { email: "Email", google: "Google", both: "Email + Google" };
const PATHS = [["", "All paths"], ["artist", "Artist"], ["business", "Label / Business"], ["creator", "Creator"], ["promote", "Promotion (earlier form)"]];
const DESCRIBES = [["", "Any kind"], ["Record label", "Record label"], ["Artist management", "Artist management"], ["Brand", "Brand"], ["Film production", "Film production"], ["Other", "Other"]];
const DETAIL_KEYS = ["business_kind", "stage_name", "music_language", "company_name", "job_role", "website", "releases_per_year", "tax_id", "instagram", "spotify", "youtube", "facebook", "snapchat", "whatsapp",
  "follower_range", "content_types", "content_languages", "audience_region", "other_platforms", "rate_amount", "rate_currency", "city"];

function Details({ u }) {
  const rows = DETAIL_KEYS.map(k => [k, u[k]]).filter(([, v]) => v && (!Array.isArray(v) || v.length));
  if (!rows.length) return <div className="text-xs text-slate-400">No extra details.</div>;
  return (
    <dl className="grid grid-cols-[160px_1fr] gap-x-3 gap-y-1 text-xs">
      {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-slate-500 capitalize">{k.replace(/_/g, " ")}</dt><dd className="break-words">{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>)}
    </dl>
  );
}

export default function AdminUsers() {
  const [list, setList] = useState([]);
  const [role, setRole] = useState(() => new URLSearchParams(window.location.search).get("role") || "");
  const [country, setCountry] = useState("");
  const [path, setPath] = useState("");
  const [describes, setDescribes] = useState("");
  const [open, setOpen] = useState(() => new URLSearchParams(window.location.search).get("open"));
  const { user } = useAuth();
  const isOwner = (user?.admin_role || "owner") === "owner";
  useEffect(() => {
    const p = new URLSearchParams(Object.entries({ role, country, path, describes }).filter(([, v]) => v));
    api.get(`/admin/users/filtered?${p}`).then(r => setList(r.data));
  }, [role, country, path, describes]);
  return (
    <div className="p-4 md:p-8">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">Users</h1>
      <div className="flex gap-2 mb-3 flex-wrap">
        {[["", "All"], ["artist", "Artists"], ["creator", "Creators"], ["enterprise", "Enterprises"], ["admin", "Admins"]].map(([v, l]) => <button key={v} onClick={() => setRole(v)} className={`chip ${role === v ? 'active' : ''}`} data-testid={`filter-role-${v || 'all'}`}>{l}</button>)}
      </div>
      <div className="flex gap-2 mb-4 flex-wrap items-center">
        <div className="w-64"><CountrySelect all value={country} onChange={setCountry} testid="filter-country" placeholder="Any country" /></div>
        {country && <button onClick={() => setCountry("")} className="text-xs text-slate-500" data-testid="filter-country-clear">Clear</button>}
        <select className="input-field w-auto" value={path} onChange={e => setPath(e.target.value)} data-testid="filter-path">{PATHS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <select className="input-field w-auto" value={describes} onChange={e => setDescribes(e.target.value)} data-testid="filter-describes">{DESCRIBES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left bg-slate-50 text-slate-500"><th className="px-4 py-3">Name</th><th>Email</th><th>Role</th><th>Path</th><th>Country</th><th>Signed up via</th><th>Phone</th><th>Created</th></tr></thead>
          <tbody>
            {list.map(u => (
              <Fragment key={u.id}>
                <tr onClick={() => setOpen(open === u.id ? null : u.id)} className="border-t border-slate-100 cursor-pointer hover:bg-slate-50" data-testid={`user-row-${u.id}`}>
                  <td className="px-4 py-3 flex items-center gap-2">
                    {u.profile_photo ? <img src={u.profile_photo} alt="" className="w-6 h-6 rounded-full" /> : <div className="w-6 h-6 rounded-full bg-slate-200" />}
                    {u.name}
                    {u.pending_completion && <span className="text-[9px] font-bold bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full uppercase tracking-widest">Pending</span>}
                    {u.email_verified === false && <span className="text-[9px] font-bold bg-slate-100 text-slate-500 px-2 py-0.5 rounded-full uppercase tracking-widest">Unverified</span>}
                  </td>
                  <td>{u.email}</td>
                  <td><span className="chip">{u.role}</span></td>
                  <td className="text-xs" data-testid={`user-path-${u.id}`}>{({ creator: "Creator", artist: "Artist", business: "Label / Business", promote: "Promotion" })[u.signup_path] || "—"}</td>
                  <td className="text-xs" data-testid={`user-country-${u.id}`}>{u.country ? <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><Flag iso={u.country} />{countryName(u.country)}</span> : "—"}</td>
                  <td><span className={`text-[10px] font-bold uppercase tracking-widest px-2 py-1 rounded-full ${u.auth_provider === "google" ? "bg-blue-50 text-blue-700" : u.auth_provider === "both" ? "bg-purple-50 text-purple-700" : "bg-slate-100 text-slate-600"}`} data-testid={`user-authprov-${u.id}`}>{LABEL[u.auth_provider] || "Email"}</span></td>
                  <td><PhoneDisplay value={u.phone} /></td>
                  <td className="text-xs text-slate-400 whitespace-nowrap">{u.created_at ? new Date(u.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—"}</td>
                </tr>
                {open === u.id && <tr className="bg-slate-50/60"><td colSpan={8} className="px-4 py-3" data-testid={`user-details-${u.id}`}><Details u={u} />{isOwner && ["artist", "enterprise", "creator"].includes(u.role) && <AccountBalances u={u} />}</td></tr>}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
