import PublicHeader from "@/components/layout/PublicHeader";
import { usePageTitle } from "@/lib/pageTitle";
import { useNavigate } from "react-router-dom";
import { PlansGrid } from "@/components/credits/PlansGrid";

export default function Pricing() {
  usePageTitle("pricing");
  const nav = useNavigate();
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-6xl mx-auto px-6 py-14">
        <div className="mb-10">
          <div className="badge-accent mb-3">Credit Plans</div>
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-heading font-extrabold text-slate-900 mb-4">One wallet. Every service.</h1>
          <p className="text-slate-600 max-w-2xl">Credits power every Cross Media service.</p>
        </div>
        <PlansGrid onChoose={() => nav("/get-started")} cta="Buy Credits" publicPricing />
      </section>
    </div>
  );
}
