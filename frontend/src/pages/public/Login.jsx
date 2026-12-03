import PublicHeader from "@/components/layout/PublicHeader";
import { useEffect, useState } from "react";
import { rememberNext, takeNext } from "@/lib/postLogin";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { formatErr } from "@/lib/api";
import GoogleButton, { AuthDivider } from "@/components/GoogleButton";

export default function Login() {
  const [form, setForm] = useState({ email: "", password: "" });
  const [loading, setLoading] = useState(false);
  const [challenge, setChallenge] = useState(null);
  const [code, setCode] = useState("");
  const { login, verify2fa } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next");
  useEffect(() => { if (next) rememberNext(next); }, [next]);

  const go = (u) => {
    toast.success("Welcome back!");
    if (next) { takeNext(); return nav(next); }
    if (u.role === "admin") nav("/admin");
    else if (u.role === "artist") nav("/artist");
    else if (u.role === "creator") nav("/creator");
    else if (u.role === "enterprise") nav("/enterprise");
  };

  const submitCode = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const d = await verify2fa(challenge, code);
      if (d.method === "recovery") toast.warning(`Recovery code used. ${d.recovery_codes_left} left — regenerate them in Security if you're running low.`);
      go(d.user);
    } catch (err) {
      const msg = formatErr(err.response?.data?.detail) || "Code not accepted";
      toast.error(msg);
      if (err.response?.status === 401) { setChallenge(null); setCode(""); }
    } finally { setLoading(false); }
  };

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const u = await login(form.email, form.password);
      if (u.twoFactor) { setChallenge(u.twoFactor); return; }
      go(u);
    } catch (err) {
      toast.error(formatErr(err.response?.data?.detail) || "Login failed");
    } finally { setLoading(false); }
  };

  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-md mx-auto px-6 py-14">
        <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-2">Welcome back.</h1>
        <p className="text-slate-500 mb-8">Log in to your Cross Media account.</p>
        <div className="card p-6">
          {challenge ? (
            <form onSubmit={submitCode} className="space-y-3" data-testid="login-2fa-form">
              <h2 className="font-heading font-bold text-slate-900">Two-factor check</h2>
              <p className="text-sm text-slate-500">Enter the 6-digit code from your authenticator app. Lost your phone? Enter one of your recovery codes instead.</p>
              <input autoFocus className="input-field font-mono tracking-widest" placeholder="123456 or XXXX-XXXX-XXXX" value={code} onChange={e => setCode(e.target.value)} autoComplete="one-time-code" data-testid="login-2fa-code" />
              <button disabled={loading || !code.trim()} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="login-2fa-submit">{loading ? "Checking…" : "Verify"}</button>
              <button type="button" onClick={() => { setChallenge(null); setCode(""); }} className="text-xs text-slate-500 underline" data-testid="login-2fa-back">Back</button>
            </form>
          ) : <>
          <GoogleButton testId="login-google" />
          <AuthDivider />
          <form onSubmit={submit} className="space-y-3" data-testid="login-form">
            <input required type="email" placeholder="you@example.com" className="input-field" value={form.email} onChange={e => setForm({...form, email: e.target.value})} data-testid="login-email" />
            <input required type="password" placeholder="Your password" className="input-field" value={form.password} onChange={e => setForm({...form, password: e.target.value})} data-testid="login-password" />
            <div className="text-right -mt-1"><Link to="/forgot-password" className="text-xs text-slate-500 hover:text-pink-600" data-testid="login-forgot">Forgot password?</Link></div>
            <button disabled={loading} className="btn-primary w-full justify-center" data-testid="login-submit">{loading ? "Signing in…" : "Log In"}</button>
          </form>
          </>}
        </div>
        <div className="text-center mt-6 text-sm text-slate-500">
          New to Cross Media? <Link to={next ? `/get-started?next=${encodeURIComponent(next)}` : "/get-started"} className="text-pink-600 font-semibold" data-testid="login-goto-signup">Get Started</Link>
        </div>
      </section>
    </div>
  );
}
