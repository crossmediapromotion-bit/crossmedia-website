import { Link } from "react-router-dom";

const LEGAL = [
  ["/terms", "Terms & Conditions"],
  ["/privacy", "Privacy Policy"],
  ["/refund-policy", "Refund & Cancellation"],
  ["/creator-terms", "Creator Agreement"],
];

export function LegalLinks({ className = "" }) {
  return (
    <nav className={`print:hidden ${className}`} aria-label="Legal" data-testid="footer-legal">
      <div className="text-xs font-bold uppercase tracking-widest text-slate-900 mb-2">Legal</div>
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm font-medium text-slate-800">
        {LEGAL.map(([to, label]) => (
          <li key={to}><Link to={to} className="underline-offset-2 hover:underline hover:text-[#E0245E]" data-testid={`footer-legal-${to.slice(1)}`}>{label}</Link></li>
        ))}
      </ul>
    </nav>
  );
}
