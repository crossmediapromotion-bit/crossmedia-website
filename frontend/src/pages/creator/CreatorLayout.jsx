import { Outlet } from "react-router-dom";
import DashboardLayout from "@/components/layout/DashboardLayout";
import { PhonePrompt } from "@/components/phone/PhonePrompt";
import { Home, Wallet, Briefcase, Film, Award, UserCircle, Bell } from "lucide-react";
import { NotificationBell } from "@/components/layout/ArtistTopbar";
const nav = [
  { to: "/creator", end: true, label: "Dashboard", icon: Home },
  { to: "/creator/opportunities", label: "Opportunities", icon: Briefcase },
  { to: "/creator/drafts", label: "My Drafts", icon: Film },
  { to: "/creator/earnings", label: "Wallet", icon: Wallet },
  { to: "/creator/bonus-rules", label: "Bonus rules", icon: Award },
  { to: "/creator/profile", label: "My Profile", icon: UserCircle },
  { to: "/creator/notification-settings", label: "Notification settings", icon: Bell },
];
export default function CreatorLayout() { return <DashboardLayout nav={nav} title="Creator Studio"><div className="flex justify-end px-4 md:px-8 pt-5" data-testid="creator-topbar"><NotificationBell sound allTo={null} /></div><PhonePrompt /><Outlet /></DashboardLayout>; }
