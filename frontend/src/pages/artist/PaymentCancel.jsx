import { Link } from "react-router-dom";
import { XCircle } from "lucide-react";
export default function PaymentCancel() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="card p-10 max-w-md w-full text-center">
        <XCircle className="w-14 h-14 mx-auto mb-4 text-slate-400" />
        <h1 className="text-2xl font-heading font-extrabold mb-2">Payment cancelled</h1>
        <p className="text-slate-500 mb-6">No charge was made. You can try a different package any time.</p>
        <Link to="/artist/wallet?buy=1" className="btn-primary w-full justify-center" data-testid="payment-cancel-back">Back to Credit Wallet</Link>
      </div>
    </div>
  );
}
