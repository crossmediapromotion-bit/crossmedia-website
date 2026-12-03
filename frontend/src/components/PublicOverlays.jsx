import { useState, useCallback } from "react";
import { useLocation } from "react-router-dom";
import WhatsAppFAB from "@/components/WhatsAppFAB";
import StickyMobileCTA from "@/components/StickyMobileCTA";
import QuickEnquiryModal from "@/components/QuickEnquiryModal";

// Mount at top of app. Detects public routes and shows the WhatsApp FAB,
// sticky mobile CTA, and hosts the shared Quick Enquiry modal.
export default function PublicOverlays() {
  const location = useLocation();
  const [modal, setModal] = useState({ open: false, entry: "Homepage" });
  const openModal = useCallback((entry) => setModal({ open: true, entry: entry || "Sticky CTA" }), []);

  const path = location.pathname;
  const isDashboard = /^\/(artist|admin|creator|enterprise)(\/|$)/.test(path);
  const isPayment = path.startsWith("/payment/");
  const isAuthPage = path === "/login" || path.startsWith("/signup");
  const show = !isDashboard && !isPayment && !isAuthPage;
  if (!show) return null;

  const pageKey =
    path === "/" ? "home"
    : path.startsWith("/services") ? "services"
    : path === "/pricing" ? "pricing"
    : path === "/free-services" ? "free_services"
    : path === "/calculator" ? "calculator"
    : path === "/contact" ? "contact"
    : "default";

  return (
    <>
      <WhatsAppFAB pageKey={pageKey} />
      <StickyMobileCTA onClick={openModal} />
      <QuickEnquiryModal
        open={modal.open}
        onClose={() => setModal({ open: false, entry: modal.entry })}
        entryPoint={modal.entry}
        pageKey={pageKey}
      />
      {/* expose open helper on window for pages to trigger */}
      <ExposeOpener open={openModal} />
    </>
  );
}

function ExposeOpener({ open }) {
  if (typeof window !== "undefined") {
    window.__cmOpenEnquiry = open;
  }
  return null;
}
