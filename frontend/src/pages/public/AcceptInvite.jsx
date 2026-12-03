import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { formatErr } from "@/lib/api";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get(`/team-invite/${encodeURIComponent(token)}`).then(r => setInfo(r.data)).catch(e => setErr(formatErr(e.response?.data?.detail)));
  }, [token]);

  const submit = async (e) => {
    e.preventDefault();
    if (pw !== pw2) return setErr("The two passwords don't match");
    setBusy(true); setErr("");
    try { await api.post("/team-invite/accept", { token, password: pw }); setDone(true); }
    catch (e2) { setErr(formatErr(e2.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen bg-[#FAFAFB] flex items-center justify-center p-6">
      <div className="card p-8 w-full max-w-md" data-testid="accept-invite-page">
        <h1 className="text-2xl font-heading font-extrabold text-slate-900 mb-1">Set your admin password</h1>
        {info && <p className="text-sm text-slate-500 mb-6" data-testid="accept-invite-email">{info.email} · {info.admin_role.replace(/_/g, " ")}</p>}
        {done ? (
          <div className="space-y-4" data-testid="accept-invite-done">
            <p className="text-sm text-emerald-700">Your password is set. You can now log in with your email and password.</p>
            <Link to="/login" className="btn-primary justify-center w-full" data-testid="accept-invite-login">Go to login</Link>
          </div>
        ) : info ? (
          <form onSubmit={submit} className="space-y-3">
            <input type="password" className="input-field" placeholder="New password" value={pw} onChange={e => setPw(e.target.value)} autoComplete="new-password" data-testid="accept-invite-password" />
            <input type="password" className="input-field" placeholder="Repeat password" value={pw2} onChange={e => setPw2(e.target.value)} autoComplete="new-password" data-testid="accept-invite-password2" />
            <p className="text-xs text-slate-500">At least 10 characters, with letters and numbers.</p>
            {err && <p className="text-sm text-red-600" data-testid="accept-invite-error">{err}</p>}
            <button disabled={busy || !pw} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="accept-invite-submit">Set password</button>
          </form>
        ) : err ? <p className="text-sm text-red-600" data-testid="accept-invite-error">{err}</p> : <p className="text-sm text-slate-400">Checking your invite…</p>}
      </div>
    </div>
  );
}
