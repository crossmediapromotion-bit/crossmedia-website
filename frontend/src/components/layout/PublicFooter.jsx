import { Link } from "react-router-dom";
import { useCompany, OrgSchema } from "@/lib/company";
import { LegalLinks } from "@/components/layout/LegalLinks";

const LINKS = [
  { to: "/services", label: "Our Services" },
  { to: "/pricing", label: "Pricing" },
  { to: "/portfolio", label: "Our Portfolio" },
  { to: "/about", label: "About Us" },
  { to: "/contact", label: "Contact Us" },
];

export default function PublicFooter() {
  const c = useCompany();
  return (
    <footer className="bg-white border-t border-[#EDEDF0] text-[#6B7280] py-10 pb-44 md:pb-10 text-center text-sm print:hidden" data-testid="public-footer">
      <OrgSchema c={c} />
      <nav className="flex flex-wrap justify-center gap-x-6 gap-y-2 mb-4 font-medium text-[#111827]">
        {LINKS.map(l => (
          <Link key={l.to} to={l.to} className="hover:text-[#E0245E] transition-colors" data-testid={`footer-link-${l.to.slice(1)}`}>{l.label}</Link>
        ))}
      </nav>
      <LegalLinks className="mb-6 [&_ul]:justify-center" />
      {c?.entity_name && <p className="text-xs mb-3 px-4" data-testid="footer-address">{c.entity_name}, trading as {c.trading_name} · {c.entity_address}</p>}
      © 2020–2026 Cross Media. Founded by Hitesh Jain. All rights reserved.
    </footer>
  );
}
