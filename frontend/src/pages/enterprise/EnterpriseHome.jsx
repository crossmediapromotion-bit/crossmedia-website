import { useAuth } from "@/context/AuthContext";
import { Link } from "react-router-dom";
import { FileText, Building2, MessageCircle } from "lucide-react";
export default function EnterpriseHome() {
  const { user } = useAuth();
  return (
    <div className="p-8">
      <div className="text-sm text-slate-500">Welcome</div>
      <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-8">{user?.company_name || user?.name} 🏢</h1>
      <div className="grid md:grid-cols-3 gap-4">
        <Link to="/enterprise/proposal" className="card p-6"><FileText className="w-6 h-6 text-pink-600 mb-3" /><div className="font-heading font-bold">Request a Proposal</div><div className="text-sm text-slate-500">Custom quote for your project</div></Link>
        <Link to="/enterprise/requests" className="card p-6"><Building2 className="w-6 h-6 text-pink-600 mb-3" /><div className="font-heading font-bold">My Requests</div><div className="text-sm text-slate-500">Track proposals & status</div></Link>
        <Link to="/contact" className="card p-6"><MessageCircle className="w-6 h-6 text-pink-600 mb-3" /><div className="font-heading font-bold">Account Manager</div><div className="text-sm text-slate-500">Direct concierge support</div></Link>
      </div>
    </div>
  );
}
