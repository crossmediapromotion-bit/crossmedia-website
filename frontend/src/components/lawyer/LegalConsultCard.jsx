import { useEffect, useState } from "react";
import { Scale } from "lucide-react";
import api from "@/lib/api";
import { LegalConsultForm } from "./LegalConsultForm";

export function LegalConsultCard({ testid = "lawyer-card", onBooked }) {
  const [offer, setOffer] = useState(null);
  const [wallet, setWallet] = useState(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    api.get("/legal-consult/offer").then(r => setOffer(r.data)).catch(() => {});
    api.get("/wallet").then(r => setWallet(r.data)).catch(() => {});
  }, []);
  if (!offer?.available) return null;
  return (
    <div className="rounded-3xl p-6 md:p-7 bg-[#FDEBF1] border-2 border-[#F8D3E0]" data-testid={testid}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4 min-w-0 flex-1">
          <div className="w-11 h-11 rounded-xl cm-gradient flex items-center justify-center shrink-0"><Scale className="w-5 h-5 text-white" /></div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-xl font-heading font-extrabold text-slate-900">Connect to a Lawyer</h3>
              <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-2 py-0.5">Paid</span>
            </div>
            <p className="text-slate-700 mt-2 max-w-xl" data-testid={`${testid}-text`}>Speak to an independent lawyer about your contracts, royalties or rights. Tell us what you need help with and our team will confirm a time with you, usually within 2 working days.</p>
            <div className="text-slate-600 mt-2"><b className="text-2xl font-heading font-extrabold text-slate-900" data-testid={`${testid}-credits`}>{offer.credits.toLocaleString("en-IN")}</b> credits</div>
            <p className="text-sm text-slate-700 mt-2 max-w-xl" data-testid={`${testid}-disclaimer`}>{offer.disclaimer}</p>
          </div>
        </div>
        <button onClick={() => setOpen(true)} className="btn-primary" data-testid={`${testid}-book`}>Book a consultation</button>
      </div>
      {open && <LegalConsultForm offer={offer} wallet={wallet} onClose={() => setOpen(false)} onBooked={(b) => { setOpen(false); onBooked?.(b); }} />}
    </div>
  );
}
