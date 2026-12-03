import PublicHeader from "@/components/layout/PublicHeader";
import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { takeNext } from "@/lib/postLogin";
import SignupFields, { EMPTY_PROFILE, validateProfile, profilePayload } from "@/components/signup/SignupFields";

export default function CompleteSignup() {
  const { user, loading, loginWithToken } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState(null);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-400">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (!user.pending_completion && !user.profile_incomplete) return <Navigate to={`/${user.role}`} replace />;
  const intent = ["artist", "business", "creator"].includes(user.pending_intent_role) ? user.pending_intent_role : user.pending_intent_role === "enterprise" ? "business" : "";
  const form = f || { ...EMPTY_PROFILE, name: user.name || "", email: user.email, path: intent || ((user.pending_intent_role || user.role) === "creator" ? "creator" : ""), phone: user.phone || "" };

  const finish = async (data) => { await loginWithToken(data.access_token, data.user); nav(takeNext(data.user.role) || `/${data.user.role}`); };
  const submit = async (e) => {
    e.preventDefault();
    const errs = validateProfile(form, { withAuth: false });
    setErrors(errs);
    if (Object.keys(errs).length) return toast.error(Object.values(errs)[0]);
    setBusy(true);
    try { const { data } = await api.post("/auth/v2/complete", profilePayload(form)); toast.success("You're all set!"); await finish(data); }
    catch (err) { toast.error(formatErr(err.response?.data?.detail) || "Could not save"); }
    finally { setBusy(false); }
  };
  const skip = async () => {
    try { const { data } = await api.post("/auth/v2/skip-complete"); await finish(data); }
    catch (err) { toast.error(formatErr(err.response?.data?.detail) || "Could not skip"); }
  };

  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-2xl mx-auto px-6 py-14">
        <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-2">Complete your account</h1>
        <p className="text-slate-500 mb-6">A few details so we can set up the right dashboard for you.</p>
        <form onSubmit={submit} className="card p-6" data-testid="complete-form" noValidate>
          <SignupFields f={form} setF={upd => setF(typeof upd === "function" ? upd(form) : upd)} errors={errors} withAuth={false} emailLocked referral={!!user.pending_completion} fixedPath={!!intent && !!user.pending_completion} />
          <button disabled={busy} className="btn-primary w-full justify-center mt-5 disabled:opacity-60" data-testid="complete-submit">{busy ? "Saving…" : "Finish setup"}</button>
          {user.pending_completion && <button type="button" onClick={skip} className="w-full text-center text-sm text-slate-500 hover:text-pink-600 mt-3" data-testid="complete-skip">Skip for now</button>}
        </form>
      </section>
    </div>
  );
}
