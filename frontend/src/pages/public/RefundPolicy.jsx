import { useEffect } from "react";
import PublicHeader from "@/components/layout/PublicHeader";

const UPDATED = "22 October 2026";

const TEXT = `Cross Media Networks is a trading name of Cross Media Production,
#F-470/471, Major's Tower, Ground Floor, Sector 74, Industrial Area
Phase 8B, Mohali, Punjab 140307.

This policy covers artists and businesses who buy credits and services
on this platform. Payments to creators are governed separately by the
Creator Agreement.

1. HOW CREDITS WORK
Credits are bought in advance and spent on services. The price you see
is the price charged.

2. CREDITS ARE NOT REFUNDABLE AS MONEY
Once credits are purchased they are not refunded as money. In return,
they never lose their value:
  - Credits never expire. There is no time limit on using them.
  - They can be spent on any service on the platform, at any time.
  - They can be used for any song or project, not only the one you
    had in mind when you bought them. Release a song next year and
    your credits are still there.
  - You can use them to run a campaign for another artist's song from
    your own account.

Credits stay in the account they were bought in and cannot be
transferred to another account.

This does not affect the refunds described in sections 3 to 8. Where a
service is not delivered, or is not delivered as described, your
credits are returned to your wallet in full.

3. CANCELLING A CAMPAIGN
Before any creator has accepted — cancel from your campaign screen and
all credits return to your wallet in full, immediately.

After a creator has accepted — that creator's portion cannot be
cancelled while they are working, except as set out in section 4. Any
part of the campaign not yet accepted can still be cancelled and
returns in full.

4. WHEN A CREATOR DOES NOT DELIVER
If a creator has not submitted their work within 4 days of accepting,
a Cancel option appears on your campaign for that creator.

Cancelling returns those credits to your wallet in full. You can
select a replacement creator straight away, with your brief carried
over.

5. RE-DRAFTS
If a creator has not followed your brief, a re-draft is free. Our team
reviews the request within 12 working hours.

If you simply want a different version, a paid re-draft costs 30% of
that creator's original price. The creator has 15 hours to deliver it.
If they miss that window and you choose to cancel, the re-draft
credits are returned to you in full.

6. SHOW BOOKINGS
If your ads cannot go live because of a platform or account issue on
our side, the full credit amount is returned to your wallet within 5
business days.

Lead estimates shown on the Show Bookings page are estimates. Results
depend on your profile, location and season, and leads are not
guaranteed. A campaign that runs as described but produces fewer leads
than estimated is not grounds for a refund.

7. PAGES NETWORK
Page bundles are delivered manually by our team, and every post is
confirmed with a live link on your campaign screen.

If we deliver fewer pages than the bundle states, the shortfall is
credited back to your wallet on a pro-rata basis.

8. WORK ALREADY DELIVERED
Once a promo has been posted and verified, or a service has been
delivered, that work cannot be refunded. This includes posts you
approved, posts approved automatically because no response was
received within 24 hours, and completed design or production work.

If delivered work does not match your brief, raise it within 24 hours
of the post going live and our team will review it.

9. HOW REFUNDS ARE PAID
Credits returned to your wallet are available immediately and can be
spent on any service.

Where money is returned to you rather than to your wallet:
  - it goes to the original payment method only. We cannot refund to a
    different card, account or UPI ID.
  - a credit note is issued with its own number. We do not reissue or
    amend the original invoice.
  - the money typically reaches you within 5 to 7 working days after
    the credit note is issued, depending on your bank.

Some payments cannot be reversed through the payment gateway after a
certain period. Where that applies, we will tell you and arrange the
refund another way.

10. REFERRAL AND BONUS CREDITS
Referral credits and any promotional credits have no cash value and
are never refunded as money.

Where an order paid partly with referral credits is cancelled or
refunded, the referral portion returns to your referral balance and
the purchased portion returns to your purchased balance. The two are
not interchangeable.

11. HOW TO REQUEST A REFUND
Use Raise a Query in your dashboard, or email
info@crossmedianetworks.com with your account email and the campaign
or order reference. We respond within 2 working days.

12. CHARGEBACKS
If you believe something is wrong, please contact us first. Raising a
chargeback with your bank before contacting us may result in your
account being suspended while the matter is investigated with the
payment provider, which is slower for everyone.

13. CHANGES TO THIS POLICY
We may update this policy. The version in force is the one published
on this page at the time of your purchase.

14. CONTACT
Cross Media Networks
#F-470/471, Major's Tower, Ground Floor, Sector 74,
Industrial Area Phase 8B, Mohali, Punjab 140307
info@crossmedianetworks.com
+91 99887 44577 · +91 76268 00475`;

const flat = (s) => s.replace(/\n(?! {2}-| {4})/g, " ").replace(/\n {4}/g, " ");
const [intro, ...sections] = TEXT.split(/\n\n(?=\d+\. [A-Z])/);
const paras = (s) => s.split("\n\n").map(flat);

export default function RefundPolicy() {
  useEffect(() => { document.title = "Refund & Cancellation Policy — Cross Media Networks"; }, []);
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <main className="max-w-3xl mx-auto px-6 py-16" data-testid="refund-policy-page">
        <h1 className="text-4xl sm:text-5xl font-heading font-extrabold text-slate-900 mb-2">Refund &amp; Cancellation Policy</h1>
        <p className="text-sm text-slate-500 mb-10" data-testid="refund-policy-updated">Last updated: {UPDATED}</p>
        {paras(intro).map((p, i) => <p key={`i${i}`} className="mb-5 text-slate-700 leading-relaxed">{p}</p>)}
        {sections.map((s) => {
          const nl = s.indexOf("\n");
          return (
            <section key={s.slice(0, nl)} data-testid="refund-policy-section">
              <h2 className="font-heading font-bold text-lg text-slate-900 mb-2 mt-8">{s.slice(0, nl)}</h2>
              {paras(s.slice(nl + 1)).map((p, i) => <p key={i} className="mb-5 text-slate-700 leading-relaxed whitespace-pre-line">{s.startsWith("14.") ? s.slice(nl + 1) : p.replace(/\n {2}- /g, "\n• ")}</p>).slice(0, s.startsWith("14.") ? 1 : undefined)}
            </section>
          );
        })}
      </main>
    </div>
  );
}
