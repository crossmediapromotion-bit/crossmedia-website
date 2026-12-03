import { InvoiceHistory } from "@/components/billing/InvoiceHistory";

export default function BusinessInvoices() {
  return (
    <div className="p-4 md:p-8" data-testid="business-invoices-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Invoices</h1>
      <p className="text-sm text-slate-500 mt-1 mb-6">Every tax invoice and credit note for this account, with a download for each.</p>
      <InvoiceHistory />
    </div>
  );
}
