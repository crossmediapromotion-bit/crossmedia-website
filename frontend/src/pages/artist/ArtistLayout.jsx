import { Outlet } from "react-router-dom";
import { useEffect, useState } from "react";
import DashboardLayout from "@/components/layout/DashboardLayout";
import TalentDirectoryPopup from "@/components/TalentDirectoryPopup";
import ArtistTopbar from "@/components/layout/ArtistTopbar";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { accountTypeLabel, isBusiness } from "@/lib/user";
import RaiseQueryPanel from "@/components/RaiseQueryPanel";
import { PhonePrompt } from "@/components/phone/PhonePrompt";
import { syncCart } from "@/lib/cart";
import { Home, Wallet, LayoutGrid, ClipboardList, Mic, Radio, Briefcase, MessageSquare, Gift, Bell, Megaphone, FileText, Receipt, PhoneCall, Sparkles, Disc3 } from "lucide-react";

const openCount = () => { try { return parseInt(localStorage.getItem("cm_show_open_count") || "0", 10); } catch { return 0; } };
const showNewBadge = () => openCount() < 3;

const artistNav = () => [
  { to: "/artist", end: true, label: "Dashboard", icon: Home },
  { to: "/artist/influencer-marketing", label: "Influencer Marketing", icon: Megaphone },
  { to: "/artist/services/free-distribution", label: "Distribution", icon: Disc3 },
  { to: "/artist/services", end: true, label: "More Services", icon: LayoutGrid },
  { to: "/artist/wallet", label: "Credit Wallet", icon: Wallet },
  { to: "/artist/refer", label: "Refer & Earn", icon: Gift },
  { to: "/artist/campaigns", label: "My Campaigns", icon: ClipboardList },
  { to: "/artist/find-talent", label: "Find Talent", icon: Mic, badge: "FREE" },
  { to: "/artist/brand-collabs", label: "Brand Collabs", icon: Briefcase, soon: true },
  { to: "/artist/show-bookings", label: "Show Bookings", icon: Radio, badge: showNewBadge() ? "NEW" : null },
  { to: "/artist/notification-settings", label: "Notification settings", icon: Bell },
];

const businessNav = () => [
  { to: "/artist", end: true, label: "Dashboard", icon: Home },
  { to: "/artist/influencer-marketing", label: "Influencer Marketing", icon: Megaphone },
  { to: "/artist/services", end: true, label: "More Services", icon: LayoutGrid },
  { to: "/artist/wallet", label: "Credit Wallet", icon: Wallet },
  { to: "/artist/campaigns", label: "My Campaigns", icon: ClipboardList },
  { to: "/artist/custom-proposal", label: "Custom Proposal", icon: FileText },
  { to: "/artist/invoices", label: "Invoices", icon: Receipt },
  { to: "/artist/talk-to-us", label: "Talk to Us", icon: PhoneCall },
  { to: "/artist/brand-collabs", label: "Brand Collabs", icon: Briefcase, soon: true },
  { to: "/artist/show-bookings", label: "Show Bookings", icon: Radio, badge: showNewBadge() ? "NEW" : null },
  { to: "/artist/notification-settings", label: "Notification settings", icon: Bell },
];

function useGstin(on, fallback) {
  const [g, setG] = useState("");
  useEffect(() => {
    if (!on) { return; }
    api.get("/billing/addresses").then(r => setG((r.data || []).find(a => a.gstin)?.gstin || "")).catch(() => {});
  }, [on]);
  return g || fallback || "";
}

export default function ArtistLayout() {
  const { user } = useAuth();
  const biz = isBusiness(user);
  const gstin = useGstin(biz, user?.tax_id);
  const [showTalentPopup, setShowTalentPopup] = useState(false);
  const [queryOpen, setQueryOpen] = useState(false);
  useEffect(() => {
    if (biz) { return; }
    api.get("/artist/talent-popup/status").then(r => { if (r.data?.show) setShowTalentPopup(true); }).catch(() => {});
  }, [biz]);
  useEffect(() => { syncCart(); }, [user?.id]);
  const dismiss = async () => {
    setShowTalentPopup(false);
    try { await api.post("/artist/talent-popup/dismiss"); } catch {}
  };
  const account = biz ? { name: user?.company_name || user?.name, sub: gstin ? `GSTIN ${gstin}` : "GSTIN not added" } : null;
  return (
    <DashboardLayout nav={biz ? businessNav() : artistNav()} title={biz ? "Business" : "Studio"} topbar={<ArtistTopbar />} roleLabel={accountTypeLabel(user)} account={account} footerAction={{ label: "Raise a Query", icon: MessageSquare, onClick: () => setQueryOpen(true) }}>
      <PhonePrompt />
      <Outlet />
      <RaiseQueryPanel open={queryOpen} onOpenChange={setQueryOpen} />
      {!biz && <TalentDirectoryPopup open={showTalentPopup} onSkip={dismiss} onDone={() => setShowTalentPopup(false)} />}
    </DashboardLayout>
  );
}
