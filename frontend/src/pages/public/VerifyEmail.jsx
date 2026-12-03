import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import PublicHeader from "@/components/layout/PublicHeader";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [state, setState] = useState("loading");
  const { refresh, user } = useAuth();
  useEffect(() => {
    api.post("/auth/verify-email", { token })
      .then(() => { setState("ok"); refresh?.(); })
      .catch(e => setState(e.response?.status === 410 ? "expired" : "invalid"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  const resend = async () => {
    try { await api.post("/auth/resend-verification-by-token", { token }); setState("sent"); }
    catch (e) { toast.error(e.response?.data?.detail || "Could not send"); }
  };
  const msg = {
    loading: ["Verifying…", ""],
    ok: ["Email verified", "You can now buy credits, run campaigns and get listed."],
    expired: ["This link has expired", "Verification links last 24 hours. We can send you a fresh one."],
    invalid: ["This link isn't valid", "It may have been used already. You can request a new link from your dashboard."],
    sent: ["New link sent", "Check your inbox — the new link is valid for 24 hours."],
  }[state];
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-md mx-auto px-6 py-20 text-center" data-testid={`verify-${state}`}>
        <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">{msg[0]}</h1>
        <p className="text-slate-500 mb-6">{msg[1]}</p>
        {state === "expired" && <button onClick={resend} className="btn-primary" data-testid="verify-resend">Send me a new one</button>}
        {(state === "ok" || state === "invalid" || state === "sent") && <Link to={user ? `/${user.role}` : "/login"} className="btn-primary" data-testid="verify-continue">Continue</Link>}
      </section>
    </div>
  );
}
