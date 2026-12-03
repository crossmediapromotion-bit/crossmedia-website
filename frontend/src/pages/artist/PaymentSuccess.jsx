import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";

export default function PaymentSuccess() {
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const [state, setState] = useState({ status: "polling", tries: 0 });

  useEffect(() => {
    const sessionId = sp.get("session_id");
    if (!sessionId) { setState({ status: "error" }); return; }
    let cancelled = false;
    let tries = 0;
    const poll = async () => {
      tries += 1;
      try {
        const { data } = await api.get(`/payments/status/${sessionId}`);
        if (cancelled) return;
        if (data.payment_status === "paid") { setState({ status: "paid" }); return; }
        if (data.payment_status === "expired" || data.payment_status === "failed") { setState({ status: "failed" }); return; }
        if (tries >= 20) { setState({ status: "timeout" }); return; }
        setState({ status: "polling", tries });
        setTimeout(poll, 2000);
      } catch { if (!cancelled) setState({ status: "error" }); }
    };
    poll();
    return () => { cancelled = true; };
  }, [sp]);

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="card p-10 max-w-md w-full text-center">
        {state.status === "polling" && (<>
          <Loader2 className="w-14 h-14 mx-auto mb-4 text-pink-500 animate-spin" />
          <h1 className="text-2xl font-heading font-extrabold mb-2" data-testid="payment-status-polling">Confirming your payment…</h1>
          <p className="text-slate-500 text-sm">Hang tight while we confirm your payment with the bank.</p>
        </>)}
        {state.status === "paid" && (<>
          <div className="w-16 h-16 rounded-full cm-gradient flex items-center justify-center mx-auto mb-4"><CheckCircle2 className="w-8 h-8 text-white" /></div>
          <h1 className="text-3xl font-heading font-extrabold mb-2 cm-gradient-text" data-testid="payment-status-paid">Payment successful!</h1>
          <p className="text-slate-500 mb-6">Credits are now in your wallet.</p>
          {sessionStorage.getItem("cm_return_to") ? (
            <button onClick={() => { const to = sessionStorage.getItem("cm_return_to"); sessionStorage.removeItem("cm_return_to"); nav(to); }} className="btn-primary w-full justify-center" data-testid="payment-success-continue">Back to your cart</button>
          ) : (
          <button onClick={() => nav("/artist/wallet")} className="btn-primary w-full justify-center" data-testid="payment-success-continue">Go to Wallet</button>)}
        </>)}
        {state.status === "failed" && (<>
          <XCircle className="w-14 h-14 mx-auto mb-4 text-red-500" />
          <h1 className="text-2xl font-heading font-extrabold mb-2" data-testid="payment-status-failed">Payment failed</h1>
          <p className="text-slate-500 mb-6">Please try again from the Buy Credits page.</p>
          <button onClick={() => nav("/artist/wallet?buy=1")} className="btn-primary w-full justify-center" data-testid="payment-try-again">Try Again</button>
        </>)}
        {(state.status === "error" || state.status === "timeout") && (<>
          <h1 className="text-2xl font-heading font-extrabold mb-2" data-testid="payment-status-pending">Still confirming your payment…</h1>
          <p className="text-slate-500 mb-6">If credits don't appear in your wallet within a minute, contact support.</p>
          <button onClick={() => nav("/artist/wallet")} className="btn-primary w-full justify-center">Check Wallet</button>
        </>)}
      </div>
    </div>
  );
}
