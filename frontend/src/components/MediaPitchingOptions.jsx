import { CheckCircle2, Phone, Send, Sparkles, AlertCircle } from "lucide-react";
import { useState } from "react";
import RequestCallModal from "@/components/RequestCallModal";

/**
 * Two-option block for the TV & Radio Pitching service page.
 * Renders inside both the public detail page and the artist free-service page.
 * @param {() => void} onSubmitFree - triggered by the "Submit for Free Pitching" button
 */
export default function MediaPitchingOptions({ onSubmitFree }) {
  const [showCall, setShowCall] = useState(false);

  return (
    <section className="mt-10 mb-10" data-testid="media-pitching-options">
      <div className="text-center mb-6">
        <h2 className="text-2xl md:text-3xl font-heading font-extrabold text-slate-900 mb-2">Choose how you want to pitch</h2>
        <p className="text-sm text-slate-500 max-w-xl mx-auto">Every artist gets our free pitching. New and independent artists usually get faster, guaranteed results with paid pitching.</p>
      </div>

      <div className="grid md:grid-cols-5 gap-5 items-stretch">
        {/* FREE CARD */}
        <div className="md:col-span-2 card p-6 flex flex-col" data-testid="mp-free-card">
          <div className="flex items-center gap-2 mb-3">
            <span className="text-[10px] font-bold uppercase tracking-widest cm-gradient text-white rounded-full px-3 py-1">FREE</span>
          </div>
          <h3 className="text-xl font-heading font-extrabold text-slate-900 mb-2">Free Pitching</h3>
          <p className="text-sm text-slate-600 mb-4">We share your song with programming teams at TV channels and radio stations.</p>

          <ul className="space-y-1.5 text-sm text-slate-700 mb-4">
            {["Pitched to TV, radio, press and blogs", "Each station decides in-house", "No cost to you"].map(p => (
              <li key={p} className="flex gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" /> {p}</li>
            ))}
          </ul>

          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 mb-4" data-testid="mp-free-honest">
            <div className="flex gap-2">
              <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <p className="text-xs text-amber-900 leading-relaxed">Airplay is their decision. We cannot promise it.</p>
            </div>
          </div>

          <button onClick={onSubmitFree} className="btn-outline w-full justify-center mt-auto" data-testid="mp-submit-free">
            <Send className="w-4 h-4" /> Submit for Free Pitching
          </button>
        </div>

        {/* PAID CARD */}
        <div className="md:col-span-3 relative rounded-2xl p-[2px] cm-gradient flex" data-testid="mp-paid-card">
          <div className="rounded-[14px] bg-white p-6 flex flex-col w-full pt-9 relative">
            <div className="absolute -top-0 left-1/2 -translate-x-1/2 cm-gradient text-white text-[10px] font-bold uppercase tracking-widest px-4 py-1.5 rounded-b-lg whitespace-nowrap">
              Recommended for new & independent artists
            </div>

            <div className="flex items-center gap-2 mb-3">
              <span className="text-[10px] font-bold uppercase tracking-widest bg-[#FDEBF1] text-[#E0245E] rounded-full px-3 py-1">PAID</span>
              <Sparkles className="w-4 h-4 text-orange-500" />
            </div>
            <h3 className="text-2xl font-heading font-extrabold text-slate-900 mb-2">Paid Pitching</h3>
            <p className="text-slate-600 mb-5">Confirmed plays on TV and radio. No waiting on a programming decision.</p>

            <ul className="space-y-2 text-sm text-slate-700 mb-5">
              <li className="flex gap-2"><CheckCircle2 className="w-4 h-4 text-pink-600 shrink-0 mt-0.5" /> Guaranteed plays on partner channels and stations</li>
              <li className="flex gap-2"><CheckCircle2 className="w-4 h-4 text-pink-600 shrink-0 mt-0.5" /> Radio only, TV only, or both</li>
              <li className="flex gap-2"><CheckCircle2 className="w-4 h-4 text-pink-600 shrink-0 mt-0.5" /> Written report with channel, date and time</li>
            </ul>

            <button onClick={() => setShowCall(true)} className="btn-primary w-full justify-center mt-auto" data-testid="mp-request-call">
              <Phone className="w-4 h-4" /> Request a Call
            </button>
            <p className="text-xs text-slate-500 text-center mt-2">Our team will call you with options and pricing.</p>
          </div>
        </div>
      </div>

      <RequestCallModal open={showCall} onClose={() => setShowCall(false)} slug="media-pitching-paid" serviceName="TV & Radio Pitching — Paid Pitching" />
    </section>
  );
}
