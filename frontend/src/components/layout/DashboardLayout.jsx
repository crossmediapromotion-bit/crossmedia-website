import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { LegalUpdateBanner } from "@/components/LegalUpdateBanner";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Logo } from "./PublicHeader";
import { LogOut, Lock, Menu } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { displayName } from "@/lib/user";
import AccountBanner from "./AccountBanner";
import { LegalLinks } from "./LegalLinks";

const SoonItem = ({ item }) => (
  <TooltipProvider delayDuration={100}>
    <Tooltip>
      <TooltipTrigger asChild>
        <div aria-disabled="true" className="flex items-center gap-2 px-3 py-2.5 rounded-lg text-sm font-medium text-slate-400 cursor-not-allowed select-none whitespace-nowrap" data-testid={`sidebar-${item.to.replaceAll("/", "-")}-locked`}>
          <Lock className="w-4 h-4 shrink-0" /><span className="flex-1">{item.label}</span>
          <span className="text-[8px] font-bold uppercase tracking-wide bg-slate-100 text-slate-500 rounded-full px-1.5 py-0.5 shrink-0">Coming soon</span>
        </div>
      </TooltipTrigger>
      <TooltipContent side="right">Coming soon</TooltipContent>
    </Tooltip>
  </TooltipProvider>
);

const NavItem = ({ item, onNavigate }) => item.soon ? <SoonItem item={item} /> : (
  <NavLink
    to={item.to} end={item.end} onClick={onNavigate}
    data-testid={`sidebar-${item.to.replaceAll("/", "-")}`}
    className={({ isActive }) =>
      `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
        isActive
          ? "bg-gradient-to-r from-pink-500/10 to-orange-500/10 text-pink-600 border border-pink-200"
          : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
      }`
    }
  >
    <item.icon className="w-4 h-4" /><span className="flex-1">{item.label}</span>{item.badge ? <span className={`ml-auto inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full ${item.badgeTone === "amber" ? "bg-amber-500" : item.badgeTone === "red" ? "bg-red-600" : "bg-pink-600"} text-white text-[10px] font-bold`} data-testid={item.badgeKey ? `nav-badge-${item.badgeKey}` : undefined}>{item.badge > 99 ? "99+" : item.badge}</span> : null}
  </NavLink>
);

function useGroupState(storeKey, groups) {
  const def = Object.fromEntries(groups.map(g => [g.group, !!g.defaultOpen]));
  const [open, setOpen] = useState(() => { try { return { ...def, ...JSON.parse(localStorage.getItem(storeKey) || "{}") }; } catch (_) { return def; } });
  const toggle = (k) => setOpen(p => { const n = { ...p, [k]: !p[k] }; localStorage.setItem(storeKey, JSON.stringify(n)); return n; });
  return [open, toggle];
}

function GroupedNav({ nav, onNavigate, storeKey }) {
  const [open, toggle] = useGroupState(storeKey, nav);
  return (
    <nav className="flex flex-col gap-1">
      {nav.map(g => (
        <div key={g.group} data-testid={`sidebar-group-${g.group.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
          <button type="button" onClick={() => toggle(g.group)} aria-expanded={!!open[g.group]}
            className="w-full flex items-center justify-between px-2 py-2 text-[10px] font-bold uppercase tracking-widest text-slate-400 hover:text-slate-700"
            data-testid={`sidebar-group-toggle-${g.group.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
            {g.group}<ChevronDown className={`w-3.5 h-3.5 transition-transform ${open[g.group] ? "" : "-rotate-90"}`} />
          </button>
          {open[g.group] && <div className="flex flex-col gap-1 mb-2">{g.items.map(item => <NavItem key={item.to} item={item} onNavigate={onNavigate} />)}</div>}
        </div>
      ))}
    </nav>
  );
}

function SidebarBody({ nav, title, roleLabel, footerAction, onNavigate, account }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const grouped = nav.length > 0 && !!nav[0].group;
  return (
    <>
      <div className="p-5 border-b border-slate-100"><Logo /></div>
      <div className="p-4 flex-1 overflow-y-auto">
        <div className="text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-3 px-2">{title}</div>
        {grouped ? <GroupedNav nav={nav} onNavigate={onNavigate} storeKey={`adminNavGroups:${user?.id || "me"}`} /> : (
          <nav className="flex flex-col gap-1">
            {nav.map((item) => <NavItem key={item.to} item={item} onNavigate={onNavigate} />)}
          </nav>
        )}
        {footerAction && (
          <button onClick={() => { onNavigate?.(); footerAction.onClick(); }} className="mt-4 pt-4 border-t border-slate-100 w-full flex items-center gap-3 px-3 py-2 text-xs font-medium text-slate-500 hover:text-pink-600 transition-colors" data-testid="sidebar-footer-action">
            <footerAction.icon className="w-3.5 h-3.5" />{footerAction.label}
          </button>
        )}
      </div>
      <div className="p-4 border-t border-slate-100">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-9 h-9 rounded-full cm-gradient flex items-center justify-center text-white font-bold text-sm">
            {((account?.name || displayName(user))[0] || "U").toUpperCase()}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-sm font-semibold text-slate-900 truncate" data-testid="sidebar-user-name">{account?.name || displayName(user)}</div>
            <div className="text-xs text-slate-500 truncate capitalize" data-testid="sidebar-user-role">{roleLabel || user?.role}</div>
            {account?.sub && <div className="text-[11px] text-slate-400 truncate font-mono" data-testid="sidebar-account-gstin">{account.sub}</div>}
          </div>
        </div>
        <button
          onClick={async () => { await logout(); navigate("/"); }}
          className="w-full flex items-center justify-center gap-2 text-sm text-slate-500 hover:text-slate-900 py-2 rounded-lg hover:bg-slate-50"
          data-testid="sidebar-logout-btn"
        >
          <LogOut className="w-4 h-4" />Logout
        </button>
      </div>
    </>
  );
}

export default function DashboardLayout({ nav, title, children, topbar = null, roleLabel, footerAction = null, account = null }) {
  const [open, setOpen] = useState(false);
  const props = { nav, title, roleLabel, footerAction, account };
  return (
    <div className="min-h-screen bg-slate-50 md:flex">
      <aside className="hidden md:flex w-64 bg-white border-r border-slate-100 flex-col shrink-0 sticky top-0 h-screen">
        <SidebarBody {...props} />
      </aside>
      <div className="md:hidden sticky top-0 z-30 bg-white border-b border-slate-100 flex items-center justify-between px-4 h-14">
        <Logo />
        <button onClick={() => setOpen(true)} className="w-10 h-10 rounded-lg flex items-center justify-center hover:bg-slate-50" aria-label="Open menu" data-testid="mobile-sidebar-toggle"><Menu className="w-5 h-5" /></button>
      </div>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-72 p-0 bg-white flex flex-col" data-testid="mobile-sidebar">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SidebarBody {...props} onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <main className="flex-1 min-w-0 overflow-x-clip"><AccountBanner />{topbar}<div className="px-4 md:px-8 pt-4 empty:hidden"><LegalUpdateBanner /></div>{children}<LegalLinks className="px-4 md:px-8 py-8 mt-8 border-t border-[#EDEDF0]" /></main>
    </div>
  );
}
