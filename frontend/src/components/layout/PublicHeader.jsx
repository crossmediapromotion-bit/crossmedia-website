import { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import WhatsOnBand from "@/components/WhatsOnStrip";

export const Logo = ({ className = "", imgClassName = "w-11 h-11" }) => (
  <Link to="/" className={`flex items-center ${className}`} data-testid="logo-link" aria-label="Cross Media">
    <img src="/logo-icon.png" alt="Cross Media" className={`${imgClassName} object-contain shrink-0`} />
  </Link>
);

const NAV_LINKS = [
  { to: "/services", label: "Our Services", testid: "nav-services" },
  { to: "/pricing", label: "Pricing", testid: "nav-pricing" },
  { to: "/portfolio", label: "Our Portfolio", testid: "nav-portfolio" },
  { to: "/about", label: "About Us", testid: "nav-about" },
  { to: "/contact", label: "Contact Us", testid: "nav-contact" },
];

export default function PublicHeader() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);

  const goDash = () => {
    setOpen(false);
    if (!user) return nav("/login");
    if (user.role === "admin") nav("/admin");
    else if (user.role === "artist") nav("/artist");
    else if (user.role === "creator") nav("/creator");
    else if (user.role === "enterprise") nav("/enterprise");
  };

  // Lock body scroll while drawer is open
  useEffect(() => {
    if (open) {
      const prev = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => { document.body.style.overflow = prev; };
    }
  }, [open]);

  // Close on Escape
  useEffect(() => {
    if (!open) return;
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      <header className="sticky top-0 z-50 bg-white border-b border-slate-100" data-testid="public-header">
        <div className="max-w-7xl mx-auto pl-4 pr-6 md:pl-6 md:pr-6 py-3 flex items-center justify-between">
          <Logo imgClassName="h-11 w-auto" />
          <nav className="hidden md:flex self-stretch -my-3 items-stretch gap-8 text-sm font-medium text-slate-600">
            {NAV_LINKS.map((l) => (
              <NavLink key={l.to} to={l.to} className={({ isActive }) => `relative inline-flex items-center gap-1 transition-colors ${isActive ? "text-[#E0245E] font-semibold" : "hover:text-slate-900"}`} data-testid={l.testid}>
                {({ isActive }) => (
                  <>
                    {l.label}
                    {isActive && <span className="absolute left-0 right-0 -bottom-px h-[2.5px] rounded-full" style={{ background: "linear-gradient(90deg,#A21CAF,#E0245E,#F26B3A)" }} data-testid={`${l.testid}-active`} />}
                  </>
                )}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-3">
            {user ? (
              <>
                <button onClick={goDash} className="hidden md:inline-flex btn-outline" data-testid="header-dashboard-btn">Dashboard</button>
                <button
                  onClick={async () => { await logout(); nav("/"); }}
                  className="hidden md:inline-flex text-sm text-slate-500 hover:text-slate-900"
                  data-testid="header-logout-btn"
                >
                  Logout
                </button>
              </>
            ) : (
              <>
                <Link to="/login" className="hidden md:inline-flex text-sm font-medium text-slate-700 hover:text-slate-900" data-testid="header-login-btn">Login</Link>
                <Link to="/signup" className="hidden sm:inline-flex btn-primary" data-testid="header-get-started-btn">Get Started</Link>
              </>
            )}
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="md:hidden inline-flex items-center justify-center w-10 h-10 rounded-lg text-slate-700 hover:bg-slate-100 transition"
              aria-label="Open menu"
              aria-expanded={open}
              data-testid="mobile-menu-open-btn"
            >
              <Menu className="w-6 h-6" />
            </button>
          </div>
        </div>
      </header>
      <WhatsOnBand />

      {/* Mobile Drawer */}
      <div
        className={`md:hidden fixed inset-0 z-50 transition-opacity duration-200 ${open ? "opacity-100 pointer-events-auto" : "opacity-0 pointer-events-none"}`}
        aria-hidden={!open}
      >
        {/* Backdrop */}
        <div
          className="absolute inset-0 bg-slate-900/60 backdrop-blur-sm"
          onClick={() => setOpen(false)}
          data-testid="mobile-menu-backdrop"
        />
        {/* Drawer panel */}
        <aside
          className={`absolute right-0 top-0 h-full w-[85%] max-w-sm bg-white text-[#111827] shadow-2xl flex flex-col transform transition-transform duration-300 ease-out ${open ? "translate-x-0" : "translate-x-full"}`}
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
          data-testid="mobile-menu-drawer"
        >
          <div className="flex items-center justify-between px-5 py-4 border-b border-[#EDEDF0]">
            <div className="flex items-center gap-3">
              <img src="/logo-icon.png" alt="Cross Media" className="w-9 h-9 object-contain" />
              <span className="text-sm font-semibold tracking-wide text-[#111827]">Cross Media</span>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="inline-flex items-center justify-center w-10 h-10 rounded-lg text-[#6B7280] hover:bg-[#FDEBF1] transition"
              aria-label="Close menu"
              data-testid="mobile-menu-close-btn"
            >
              <X className="w-6 h-6" />
            </button>
          </div>

          <nav className="flex-1 overflow-y-auto px-3 py-4">
            <ul className="flex flex-col gap-1">
              {NAV_LINKS.map((l) => (
                <li key={l.to}>
                  <Link
                    to={l.to}
                    onClick={() => setOpen(false)}
                    className="block px-4 py-3 rounded-lg text-base font-medium text-[#111827] hover:bg-[#FDEBF1] hover:text-[#E0245E] transition"
                    data-testid={`mobile-${l.testid}`}
                  >
                    {l.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <div className="px-5 py-5 border-t border-[#EDEDF0] space-y-3">
            {user ? (
              <>
                <button
                  onClick={goDash}
                  className="w-full inline-flex items-center justify-center px-4 py-3 rounded-lg bg-gradient-to-r from-pink-500 to-orange-500 text-white font-semibold hover:opacity-95 transition"
                  data-testid="mobile-header-dashboard-btn"
                >
                  Dashboard
                </button>
                <button
                  onClick={async () => { setOpen(false); await logout(); nav("/"); }}
                  className="w-full inline-flex items-center justify-center px-4 py-3 rounded-lg border border-[#EDEDF0] text-[#111827] hover:bg-[#FDEBF1] transition"
                  data-testid="mobile-header-logout-btn"
                >
                  Logout
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  onClick={() => setOpen(false)}
                  className="w-full inline-flex items-center justify-center px-4 py-3 rounded-lg border border-[#EDEDF0] text-[#111827] hover:bg-[#FDEBF1] transition"
                  data-testid="mobile-header-login-btn"
                >
                  Login
                </Link>
                <Link
                  to="/signup"
                  onClick={() => setOpen(false)}
                  className="w-full inline-flex items-center justify-center px-4 py-3 rounded-lg bg-gradient-to-r from-pink-500 to-orange-500 text-white font-semibold hover:opacity-95 transition"
                  data-testid="mobile-header-get-started-btn"
                >
                  Get Started
                </Link>
              </>
            )}
          </div>
        </aside>
      </div>
    </>
  );
}
