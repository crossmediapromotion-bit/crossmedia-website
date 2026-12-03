import { useState } from "react";
import { Link } from "react-router-dom";
import { MailWarning, UserCog } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export default function AccountBanner() {
  const { user, refresh } = useAuth();
  const [editing, setEditing] = useState(false);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  if (!user || user.role === "admin") return null;
  const run = async (fn, ok) => {
    setBusy(true);
    try { await fn(); toast.success(ok); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } finally { setBusy(false); }
  };
  if (user.email_verified === false) {
    return (
      <div className="mx-4 md:mx-8 mt-4 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 flex flex-wrap items-center gap-3 text-sm" data-testid="verify-banner">
        <MailWarning className="w-4 h-4 text-amber-700 shrink-0" />
        {editing ? (
          <>
            <input type="email" className="input-field h-9 flex-1 min-w-[200px]" value={email} onChange={e => setEmail(e.target.value)} placeholder="Correct email" data-testid="verify-banner-email-input" />
            <button disabled={busy} onClick={() => run(async () => { await api.post("/auth/change-email", { email }); await refresh?.(); setEditing(false); }, "Email updated — link sent")} className="btn-primary text-xs" data-testid="verify-banner-email-save">Save & send</button>
            <button onClick={() => setEditing(false)} className="text-xs text-slate-500">Cancel</button>
          </>
        ) : (
          <>
            <span className="flex-1 text-amber-900">Verify your email — we sent a link to <b data-testid="verify-banner-email">{user.email}</b>.</span>
            <button disabled={busy} onClick={() => run(() => api.post("/auth/resend-verification"), "Verification link sent")} className="btn-outline text-xs" data-testid="verify-banner-resend">Resend link</button>
            <button onClick={() => { setEmail(user.email); setEditing(true); }} className="text-xs font-semibold text-amber-800 underline" data-testid="verify-banner-change">Wrong email?</button>
          </>
        )}
      </div>
    );
  }
  if (user.profile_incomplete) {
    return (
      <div className="mx-4 md:mx-8 mt-4 rounded-2xl border border-pink-200 bg-pink-50 px-4 py-3 flex flex-wrap items-center gap-3 text-sm" data-testid="complete-banner">
        <UserCog className="w-4 h-4 text-pink-700 shrink-0" />
        <span className="flex-1 text-pink-900">Complete your account to run a campaign.</span>
        <Link to="/complete-signup" className="btn-primary text-xs" data-testid="complete-banner-link">Complete account</Link>
      </div>
    );
  }
  return null;
}
