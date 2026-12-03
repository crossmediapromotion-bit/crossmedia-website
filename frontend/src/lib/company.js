import { useEffect, useState } from "react";
import api from "@/lib/api";

let cache = null;

export function useCompany() {
  const [c, setC] = useState(cache);
  useEffect(() => {
    if (cache) return;
    api.get("/public/site-settings").then(r => { cache = r.data.company || {}; setC(cache); }).catch(() => {});
  }, []);
  return c;
}

export function OrgSchema({ c }) {
  useEffect(() => {
    if (!c?.entity_name) return;
    const data = {
      "@context": "https://schema.org", "@type": "Organization",
      name: c.trading_name, legalName: c.entity_name, url: window.location.origin,
      logo: `${window.location.origin}/logo-icon.png`, email: c.email,
      telephone: (c.phones || "").split(",").map(s => s.trim()).filter(Boolean),
      address: { "@type": "PostalAddress", streetAddress: c.entity_address, addressCountry: "IN" },
    };
    let el = document.getElementById("org-schema");
    if (!el) { el = document.createElement("script"); el.type = "application/ld+json"; el.id = "org-schema"; document.head.appendChild(el); }
    el.textContent = JSON.stringify(data);
  }, [c]);
  return null;
}
