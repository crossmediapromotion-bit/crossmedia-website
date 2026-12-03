import { Outlet } from "react-router-dom";
import { PhonePrompt } from "@/components/phone/PhonePrompt";
import DashboardLayout from "@/components/layout/DashboardLayout";
import { Home, FileText, ClipboardList, Bell } from "lucide-react";
const nav = [
  { to: "/enterprise", end: true, label: "Dashboard", icon: Home },
  { to: "/enterprise/proposal", label: "Request Proposal", icon: FileText },
  { to: "/enterprise/requests", label: "My Requests", icon: ClipboardList },
  { to: "/enterprise/notification-settings", label: "Notification settings", icon: Bell },
];
export default function EnterpriseLayout() { return <DashboardLayout nav={nav} title="Enterprise"><PhonePrompt /><Outlet /></DashboardLayout>; }
