import { useEffect, useState } from "react";
import api from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { CUR_BY_COUNTRY, fmtMoney, toLocal } from "@/lib/money";

export function CreatorSignupBonus({ country }) {
  const [p, setP] = useState(null);
  useEffect(() => { api.get("/creator-bonus/program").then(r => setP(r.data)).catch(() => {}); }, []);
  if (!p?.enabled) return null;
  const cur = CUR_BY_COUNTRY[country] || "INR";
  return (
    <div className="rounded-2xl border border-pink-200 bg-pink-50 p-5 mb-6" data-testid="creator-signup-bonus">
      <div className="font-heading font-bold text-slate-900" data-testid="creator-signup-bonus-text">Sign up and get {fmtMoney(toLocal(p.welcome_inr, cur, p.rates), cur)} bonus added instantly</div>
      <p className="text-sm text-slate-600 mt-1" data-testid="creator-signup-bonus-grow">Post on time, in HD, exactly to the brief — and your bonus grows with every campaign.</p>
    </div>
  );
}

export function CreatorReferralNotAvailable() {
  return (
    <div className="p-8 max-w-xl" data-testid="refer-not-available">
      <BackLink to="/creator" label="Dashboard" />
      <h1 className="text-2xl font-heading font-extrabold text-slate-900">Not available for creator accounts</h1>
      <p className="text-slate-600 mt-2">The referral program is for artist and label / business accounts.</p>
    </div>
  );
}
