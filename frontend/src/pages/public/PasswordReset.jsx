import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import PublicHeader from "@/components/layout/PublicHeader";

const HOME = { artist: "/artist", creator: "/creator", enterprise: "/enterprise", business: "/enterprise", admin: "/admin" };

function Shell({ title, children }) {
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-md mx-auto px-6 py-14">
        <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-6">{title}</h1>
        {children}
      </section>
    </div>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post("/auth/forgot-password", { email, origin_url: window.location.origin }); setSent(data.message); }
    catch (err) { setSent("If an account exists for that email, we have sent a reset link. Check your inbox and your spam folder."); }
    finally { setBusy(false); }
  };
  return (
    <Shell title="Forgot password">
      {sent ? (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-900" data-testid="forgot-sent">{sent}</div>
      ) : (
        <form onSubmit={go} className="space-y-3" data-testid="forgot-form">
          <p className="text-slate-600 text-sm">Enter the email you sign in with. We will send you a link to set a new password.</p>
          <input required type="email" placeholder="you@example.com" className="input-field" value={email} onChange={e => setEmail(e.target.value)} data-testid="forgot-email" />
          <button disabled={busy} className="btn-primary w-full justify-center" data-testid="forgot-submit">{busy ? "Sending…" : "Send reset link"}</button>
        </form>
      )}
      <Link to="/login" className="block mt-6 text-sm text-pink-600 font-semibold" data-testid="forgot-back-login">← Back to login</Link>
    </Shell>
  );
}

export function ResetPassword() {
  const [sp] = useSearchParams();
  const token = sp.get("token") || "";
  const [state, setState] = useState(null);
  const [pw, setPw] = useState("");
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const { loginWithToken } = useAuth();
  const nav = useNavigate();
  useEffect(() => { api.get(`/auth/reset-password/${encodeURIComponent(token)}`).then(r => setState(r.data)).catch(() => setState({ valid: false, reason: "This reset link is not valid." })); }, [token]);
  const go = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const { data } = await api.post("/auth/reset-password", { token, password: pw });
      if (data.two_factor_required) { nav("/login", { replace: true }); return; }
      await loginWithToken(data.access_token, data.user); nav(HOME[data.user.role] || "/", { replace: true });
    }
    catch (e2) { setErr(formatErr(e2.response?.data?.detail) || "Could not change the password"); }
    finally { setBusy(false); }
  };
  if (!state) return <Shell title="Set a new password"><div className="text-slate-400">Checking your link…</div></Shell>;
  if (!state.valid) return (
    <Shell title="This link no longer works">
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-amber-900 mb-4" data-testid="reset-invalid">{state.reason} Reset links work once and for 1 hour.</div>
      <Link to="/forgot-password" className="btn-primary w-full justify-center" data-testid="reset-request-new">Send me a new link</Link>
    </Shell>
  );
  return (
    <Shell title="Set a new password">
      <form onSubmit={go} className="space-y-3" data-testid="reset-form">
        <ul className="text-sm text-slate-600 list-disc pl-5" data-testid="reset-rules"><li>At least 8 characters</li><li>Not one of the common passwords</li></ul>
        <div className="relative">
          <input required autoFocus type={show ? "text" : "password"} className="input-field pr-11" placeholder="New password" value={pw} onChange={e => setPw(e.target.value)} autoComplete="new-password" data-testid="reset-password" />
          <button type="button" onClick={() => setShow(!show)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500" aria-label={show ? "Hide password" : "Show password"} data-testid="reset-toggle">{show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}</button>
        </div>
        {err && <div className="text-sm text-red-600" data-testid="reset-error">{err}</div>}
        <button disabled={busy || pw.length < 8} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="reset-submit">{busy ? "Saving…" : "Save and sign in"}</button>
      </form>
    </Shell>
  );
}
