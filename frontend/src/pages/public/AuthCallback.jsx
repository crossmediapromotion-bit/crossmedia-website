import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import api from "@/lib/api";
import { takeNext } from "@/lib/postLogin";

export default function AuthCallback() {
  const location = useLocation();
  const nav = useNavigate();
  const { loginWithToken } = useAuth();
  const hasProcessed = useRef(false);
  const [status, setStatus] = useState("Signing you in with Google…");

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;
    const hash = location.hash || "";
    const m = hash.match(/session_id=([^&]+)/);
    if (!m) {
      setStatus("No Google session found. Returning to login…");
      setTimeout(() => nav("/login", { replace: true }), 1500);
      return;
    }
    const session_id = decodeURIComponent(m[1]);
    const intent_role = localStorage.getItem("cm_google_intent_role") || null;
    (async () => {
      try {
        const { data } = await api.post("/auth/google/session", { session_id, intent_role });
        await loginWithToken(data.access_token, data.user);
        localStorage.removeItem("cm_google_intent_role");
        window.history.replaceState({}, "", "/auth/callback");
        if (data.needs_completion) nav("/complete-signup", { replace: true });
        else nav(takeNext(data.user.role) || `/${data.user.role}`, { replace: true });
      } catch (err) {
        setStatus("Google sign-in failed. Redirecting to login…");
        setTimeout(() => nav("/login", { replace: true }), 2000);
      }
    })();
    // eslint-disable-next-line
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center bg-white" data-testid="auth-callback">
      <div className="text-center">
        <div className="w-10 h-10 rounded-full border-4 border-pink-100 border-t-pink-500 animate-spin mx-auto mb-4" />
        <div className="text-slate-500 text-sm">{status}</div>
      </div>
    </div>
  );
}
