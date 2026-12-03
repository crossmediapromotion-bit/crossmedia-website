import { Outlet, useLocation } from "react-router-dom";
import { AdminErrorBoundary } from "@/components/admin/AdminErrorBoundary";
import { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import { AdminSearch } from "@/components/admin/AdminSearch";
import api from "@/lib/api";
import { useAccess, sectionOfRoute, canView } from "@/lib/access";
import { Lock, ListChecks } from "lucide-react";
import { Home, ClipboardList, Users, UserCircle, DollarSign, Layers, Wallet, Palette, Film, ShieldCheck, Mic, Radio, Gift, Briefcase, Newspaper, Inbox, Settings, Calculator, FileText, Package, Megaphone, MessageSquare, Globe, Receipt, KeyRound, Bell, CheckCircle2, Building2, Scale, RotateCcw, Phone } from "lucide-react";

const GROUPS = [
  { group: "Dashboard", defaultOpen: true, items: [{ to: "/admin", end: true, label: "Dashboard", icon: Home }] },
  { group: "People", defaultOpen: true, items: [
    { to: "/admin/creators", label: "Creators", icon: Users },
    { to: "/admin/artists", label: "Artists", icon: UserCircle },
    { to: "/admin/businesses", label: "Businesses", icon: Building2 },
    { to: "/admin/talent", label: "Talent", icon: Mic },
    { to: "/admin/brand-collabs", label: "Brand Collabs", icon: Briefcase },
  ] },
  { group: "Work queues", items: [
    { to: "/admin/campaigns", label: "Campaigns", icon: ClipboardList },
    { to: "/admin/campaign-drafts", label: "Campaign Drafts", icon: Film },
    { to: "/admin/promo-verification", label: "Promo Verification", icon: CheckCircle2 },
    { to: "/admin/redrafts", label: "Re-drafts", icon: RotateCcw },
    { to: "/admin/distribution", label: "Distribution", icon: Radio, badgeKey: "dist_at_risk" },
    { to: "/admin/show-bookings", label: "Show Bookings", icon: Radio },
    { to: "/admin/expert-talk", label: "Expert Talk", icon: Mic },
    { to: "/admin/legal-consults", label: "Legal Consultations", icon: Scale, roles: ["owner", "manager"] },
  ] },
  { group: "Leads", items: [
    { to: "/admin/enquiries", label: "Enquiries", icon: Inbox },
    { to: "/admin/call-requests", label: "Call Requests", icon: Phone, roles: ["owner", "manager"] },
    { to: "/admin/queries", label: "Queries", icon: MessageSquare },
    { to: "/admin/calculator-leads", label: "Calculator Leads", icon: Calculator, roles: ["owner", "manager"] },
    { to: "/admin/home-leads", label: "Home Lead Cards", icon: Megaphone, badgeKey: "home_leads_unread" },
  ] },
  { group: "Products & pricing", items: [
    { to: "/admin/bundles", label: "Bundles & Packages", icon: Receipt },
    { to: "/admin/paid-services", label: "Services", icon: Package },
    { to: "/admin/service-pages", label: "Service Pages", icon: FileText },
    { to: "/admin/pricing", label: "Pricing Engine", icon: DollarSign },
    { to: "/admin/calculator-settings", label: "Calculator settings", icon: Calculator, roles: ["owner", "manager"] },
  ] },
  { group: "Money", items: [
    { to: "/admin/finance", label: "Finance", icon: Receipt, roles: ["owner", "finance"] },
    { to: "/admin/withdrawals", label: "Withdrawals", icon: Wallet },
    { to: "/admin/referrals", label: "Referrals", icon: Gift },
  ] },
  { group: "Site", items: [
    { to: "/admin/site-settings", label: "Site Settings", icon: Settings },
    { to: "/admin/page-titles", label: "Page Titles", icon: Settings, roles: ["owner", "manager"] },
    { to: "/admin/portfolio", label: "Portfolio", icon: Layers },
    { to: "/admin/homepage", label: "Homepage Studio", icon: Palette },
    { to: "/admin/news", label: "News & Events", icon: Newspaper },
    { to: "/admin/whats-on", label: "What's On", icon: Radio },
    { to: "/admin/legal", label: "Legal Pages", icon: FileText },
    { to: "/admin/notification-templates", label: "Notification Templates", icon: Bell },
    { to: "/admin/countries", label: "Serviceable Countries", icon: Globe },
  ] },
  { group: "Admin", items: [
    { to: "/admin/approvals", label: "Approvals", icon: ListChecks, section: "team", badgeKey: "approvals" },
    { to: "/admin/approvals/mine", label: "My approval requests", icon: ListChecks, notOwner: true },
    { to: "/admin/team", label: "Admin Team", icon: ShieldCheck, section: "team" },
    { to: "/admin/audit-log", label: "Audit Log", icon: FileText, section: "team" },
    { to: "/admin/security", label: "Security", icon: KeyRound },
    { to: "/admin/notification-settings", label: "My Notifications", icon: Bell },
  ] },
];

export default function AdminLayout() {
  const loc = useLocation();
  const [unread, setUnread] = useState(0);
  const [distRisk, setDistRisk] = useState({ n: 0, tone: "red" });
  const [role, setRole] = useState(null);
  const acc = useAccess();
  useEffect(() => { if (acc) setRole(acc.role); }, [acc]);
  useEffect(() => {
    let on = true;
    const load = async () => {
      try { const r = await api.get("/admin/home-enquiries/unread-count"); if (on) setUnread(r.data.unread || 0); } catch (_) {}
      try { const r = await api.get("/admin/distribution/deadlines"); if (on) setDistRisk(r.data.red ? { n: r.data.red, tone: "red" } : { n: r.data.amber || 0, tone: "amber" }); } catch (_) {}
    };
    load();
    const t = setInterval(load, 45000);
    return () => { on = false; clearInterval(t); };
  }, []);
  const badgeFor = (n) => (n.badgeKey === "dist_at_risk" ? { badge: distRisk.n || undefined, badgeTone: distRisk.tone } : n.badgeKey === "approvals" ? { badge: acc?.pending_approvals || undefined, badgeTone: "red" } : { badge: unread || undefined });
  const visible = (n) => (n.notOwner ? acc && !acc.owner : canView(acc, n.section || sectionOfRoute(n.to))) && (!n.roles || n.roles.includes(role) || role === "owner" || (role === "team_member" && n.roles.includes("manager")));
  const nav = GROUPS.map(g => ({ ...g, items: g.items.filter(visible).map(n => (n.badgeKey ? { ...n, ...badgeFor(n) } : n)) })).filter(g => g.items.length);
  const allowed = !acc || canView(acc, sectionOfRoute(loc.pathname));
  const body = allowed ? <Outlet /> : (
    <div className="p-10 max-w-lg" data-testid="admin-no-access"><Lock className="w-8 h-8 text-slate-400 mb-3" />
      <h1 className="text-2xl font-heading font-extrabold text-slate-900">You do not have access to this page</h1>
      <p className="text-slate-600 mt-2">{sectionOfRoute(loc.pathname) === "team" || sectionOfRoute(loc.pathname) === "products" || sectionOfRoute(loc.pathname) === "site" ? "This is an Owner-only area." : "Ask the Owner to add this section to your account."}</p></div>
  );
  return <DashboardLayout nav={nav} title="Admin Panel" topbar={<AdminSearch />}><AdminErrorBoundary resetKey={loc.pathname + loc.search}>{body}</AdminErrorBoundary></DashboardLayout>;
}
