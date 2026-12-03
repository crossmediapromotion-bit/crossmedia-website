import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Clock, ShieldCheck, XCircle } from "lucide-react";
import { WalletCards } from "@/components/creator/WalletCards";
import { PhotoBanner } from "@/pages/creator/Profile";
import { usePromoSummary, OutstandingAdvance } from "@/components/creator/PromoMoney";
import { ConfirmBanner } from "@/components/creator/MyProfileParts";
import { PeriodSwitch, StatTiles, MoneyBlock, PromoChart, SponsorCard, CARD } from "@/components/creator/dash/DashBlocks";
import { PromoList, PendingStrip } from "@/components/creator/dash/PromoList";

function VerifBanner({ status }) {
  if (status === "pending") return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5 flex items-start gap-3" data-testid="creator-verif-banner-pending">
      <Clock className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
      <div><div className="font-heading font-bold text-amber-800">Your profile is under review</div>
        <div className="text-sm text-amber-700 mt-1">Our team is verifying your account. You'll unlock opportunities & briefs within 24–48 hours.</div></div>
    </div>);
  if (status === "rejected") return (
    <div className="rounded-2xl border border-red-200 bg-red-50 p-5 flex items-start gap-3" data-testid="creator-verif-banner-rejected">
      <XCircle className="w-5 h-5 text-red-500 shrink-0 mt-0.5" />
      <div><div className="font-heading font-bold text-red-800">Application not approved</div>
        <div className="text-sm text-red-700 mt-1">Contact <a href="mailto:info@crossmedianetworks.com" className="underline">info@crossmedianetworks.com</a> if you'd like to appeal.</div></div>
    </div>);
  if (status === "verified") return (
    <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 flex items-center gap-3" data-testid="creator-verif-banner-verified">
      <ShieldCheck className="w-5 h-5 text-emerald-600 shrink-0" />
      <div className="text-sm text-emerald-800 font-bold">You're verified — new opportunities are visible in your Opportunities tab.</div>
    </div>);
  return null;
}

export default function CreatorHome() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [w, setW] = useState(null);
  const [prof, setProf] = useState(null);
  const [period, setPeriod] = useState("month");
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/creator/wallet").then(r => setW(r.data)); api.get("/creator/profile").then(r => setProf(r.data)); }, []);
  useEffect(() => { api.get("/creator/dashboard", { params: { period } }).then(r => setD(r.data)).catch(() => setD(null)); }, [period]);
  const [ps] = usePromoSummary();
  const [qs] = useSearchParams();
  const [sel, setSel] = useState("earned");
  const [hov, setHov] = useState(null);
  const [preset, setPreset] = useState(null);
  const ctx = { sel, active: hov ?? sel, select: setSel, hover: setHov, brand: qs.get("look") === "brand" };
  const onList = (status) => setPreset({ status, n: Date.now() });
  return (
    <div className="p-4 md:p-8 space-y-5 max-w-6xl text-[#111827]" data-testid="creator-dashboard">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="text-sm text-[#6B7280]">Welcome</div><h1 className="text-3xl md:text-4xl font-heading font-extrabold">{user?.name}</h1></div>
        <PeriodSwitch value={period} onChange={setPeriod} />
      </div>
      {d && <StatTiles d={d} ctx={ctx} onList={onList} />}
      {d && <MoneyBlock m={d.money} gate={d.gate} ctx={ctx} onEarnings={() => nav("/creator/earnings#earnings-history")}
        onWithdrawals={() => nav("/creator/earnings#withdraw-requests")} onWithdraw={() => nav("/creator/earnings")} />}
      {d && <PromoChart chart={d.chart} />}
      <SponsorCard on={!!d?.sponsor_interest} />
      <PhotoBanner p={prof} />
      <VerifBanner status={user?.verification_status} />
      <ConfirmBanner />
      <OutstandingAdvance s={ps} />
      <WalletCards w={w} onWithdraw={() => nav("/creator/earnings")} gate={ps?.withdraw} />
      <section className="space-y-3">
        <div className={`${CARD} p-4`}><div className="text-sm font-bold mb-2">What you owe us right now</div>{d && <PendingStrip rows={d.pending} />}</div>
        <PromoList preset={preset} />
      </section>
    </div>
  );
}
