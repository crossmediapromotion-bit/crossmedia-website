export default function GoogleButton({ label = "Continue with Google", intentRole = null, className = "", testId = "google-signin" }) {
  const start = () => {
    if (intentRole) localStorage.setItem("cm_google_intent_role", intentRole);
    else localStorage.removeItem("cm_google_intent_role");
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirect = window.location.origin + "/auth/callback";
    window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirect)}`;
  };
  return (
    <button
      type="button"
      onClick={start}
      className={`w-full flex items-center justify-center gap-3 px-4 py-2.5 rounded-full bg-white text-slate-800 font-semibold border border-slate-300 hover:bg-slate-50 transition ${className}`}
      data-testid={testId}
    >
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
        <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.99.66-2.26 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
        <path fill="#FBBC05" d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1s.13-1.44.35-2.1V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.83z" />
        <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.83c.87-2.6 3.3-4.52 6.16-4.52z" />
      </svg>
      <span>{label}</span>
    </button>
  );
}

export function AuthDivider({ text = "or" }) {
  return (
    <div className="flex items-center gap-3 my-4" aria-hidden="true">
      <div className="h-px bg-slate-200 flex-1" />
      <span className="text-[11px] font-semibold uppercase tracking-widest text-slate-400">{text}</span>
      <div className="h-px bg-slate-200 flex-1" />
    </div>
  );
}
