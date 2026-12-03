import PublicHeader from "@/components/layout/PublicHeader";
import { useEffect, useState } from "react";
import { Mic, Building2 } from "lucide-react";
import { setPageMeta } from "@/components/portfolio/shared";
import { Link, Navigate, useParams, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import GoogleButton, { AuthDivider } from "@/components/GoogleButton";
import SignupFields, { EMPTY_PROFILE, OPTIONS, validateProfile, profilePayload } from "@/components/signup/SignupFields";
import { CreatorSignupBonus } from "@/components/creator/WelcomeBonus";

const PAGES = {
  artist: { title: "Create your artist account", submit: "Create artist account" },
  business: { title: "Create your label or business account", submit: "Create business account" },
  creator: { title: "Join as a creator", submit: "Join as creator" },
};
const ALIAS = { enterprise: "business", label: "business" };

const PhonePlay = (props) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="6" y="2" width="12" height="20" rx="2.5" /><path d="M10.5 9.5v5l4-2.5z" /><path d="M11 18.5h2" />
  </svg>
);
const ICONS = { artist: Mic, business: Building2, creator: PhonePlay };

function Chooser({ query }) {
  useEffect(() => {
    setPageMeta({ title: "Create your account — Cross Media", description: "Music doesn't travel on its own. That's the part we do." });
  }, []);
  return (
    <section className="max-w-4xl mx-auto px-6 pt-20 pb-16 sm:pt-28 text-center" data-testid="signup-chooser">
      <h1 className="text-4xl sm:text-5xl lg:text-6xl font-heading font-extrabold tracking-tight leading-[1.08]" data-testid="signup-chooser-headline">
        <span className="block text-[#111827]">Music doesn't travel on its own.</span>
        <span className="block bg-gradient-to-r from-[#A21CAF] via-[#E0245E] to-[#F26B3A] bg-clip-text text-transparent pb-1">That's the part we do.</span>
      </h1>
      <p className="mt-6 mb-12 text-lg md:text-xl text-[#6B7280]" data-testid="signup-chooser-subline">Which one describes you?</p>
      <div className="grid md:grid-cols-3 gap-4 text-left items-stretch">
        {OPTIONS.map(([k, l, sub]) => {
          const Icon = ICONS[k];
          return (
            <Link key={k} to={`/signup/${k}${query}`} className="group h-full flex flex-col rounded-2xl bg-white border border-[#EDEDF0] p-6 outline-none hover:-translate-y-1 hover:border-[#E0245E] hover:shadow-lg hover:shadow-pink-100 focus-visible:border-[#E0245E] transition-[transform,border-color,box-shadow] duration-200" data-testid={`signup-choose-${k}`}>
              <span className="w-12 h-12 rounded-[12px] bg-[#FDEBF1] group-focus-visible:bg-[#F9CFDD] group-active:bg-[#F9CFDD] flex items-center justify-center transition-colors" data-testid={`signup-choose-${k}-icon`}>
                <Icon className="w-6 h-6 text-[#E0245E]" strokeWidth={1.6} />
              </span>
              <span className="mt-4 font-heading font-bold text-lg text-[#111827]">{l}</span>
              <span className="text-sm text-[#6B7280] mt-1">{sub}</span>
            </Link>
          );
        })}
      </div>
      <p className="mt-10 text-sm text-slate-600">Already have an account? <Link to={`/login${query}`} className="text-pink-600 font-semibold" data-testid="signup-goto-login">Log in</Link></p>
    </section>
  );
}

function SignupForm({ path, next }) {
  const [f, setF] = useState({ ...EMPTY_PROFILE, path });
  const [hp, setHp] = useState("");
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const { loginWithToken } = useAuth();
  const nav = useNavigate();
  const page = PAGES[path];

  const submit = async (e) => {
    e.preventDefault();
    const errs = validateProfile(f, { withAuth: true });
    setErrors(errs);
    if (Object.keys(errs).length) return toast.error(Object.values(errs)[0]);
    setLoading(true);
    try {
      const { data } = await api.post("/auth/v2/register", { ...profilePayload(f), email: f.email, password: f.password, hp });
      await loginWithToken(data.access_token, data.user);
      toast.success("Welcome to Cross Media! Check your inbox to verify your email.");
      nav(next || `/${data.user.role}`);
    } catch (err) {
      toast.error(formatErr(err.response?.data?.detail) || "Signup failed");
    } finally { setLoading(false); }
  };

  return (
    <section className="max-w-2xl mx-auto px-6 py-14" data-testid={`signup-page-${path}`}>
      <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-6" data-testid="signup-heading">{page.title}</h1>
      {path === "creator" && <CreatorSignupBonus country={f.na_country || f.phone_iso} />}
      <div className="card p-6">
        <GoogleButton testId="signup-google" intentRole={path} />
        <AuthDivider />
        <form onSubmit={submit} data-testid="signup-form" noValidate>
          <input type="text" tabIndex={-1} autoComplete="off" value={hp} onChange={e => setHp(e.target.value)}
            style={{ position: "absolute", left: "-10000px", width: 1, height: 1, opacity: 0 }} aria-hidden="true" data-testid="signup-honeypot" />
          <SignupFields f={f} setF={setF} errors={errors} withAuth fixedPath referral={path !== "creator"} />
          <button disabled={loading} className="btn-primary w-full justify-center mt-5 disabled:opacity-60" data-testid="signup-submit">{loading ? "Creating…" : page.submit}</button>
        </form>
        <p className="mt-5 text-center text-xs text-slate-400">Signing up as something else? <Link to="/signup" className="underline hover:text-slate-600" data-testid="signup-start-over">Start over</Link></p>
      </div>
    </section>
  );
}

export default function Signup() {
  const { role } = useParams();
  const [params] = useSearchParams();
  const next = params.get("next");
  const query = params.toString() ? `?${params.toString()}` : "";
  const path = ALIAS[role] || role;
  if (role && !PAGES[path]) return <Navigate to={`/signup${query}`} replace />;
  if (role && path !== role) return <Navigate to={`/signup/${path}${query}`} replace />;
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      {path ? <SignupForm key={path} path={path} next={next} /> : <Chooser query={query} />}
    </div>
  );
}
