export function PrivacyConsent({ checked, onChange, testid = "privacy-consent" }) {
  return (
    <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid={testid}>
      <input type="checkbox" className="mt-1" checked={checked} onChange={e => onChange(e.target.checked)} data-testid={`${testid}-checkbox`} />
      <span>I agree to the <a href="/privacy" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Privacy Policy</a> <span className="text-pink-600">*</span></span>
    </label>
  );
}

export function TermsConsent({ checked, onChange, testid = "checkout-terms" }) {
  return (
    <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid={testid}>
      <input type="checkbox" className="mt-1" checked={checked} onChange={e => onChange(e.target.checked)} data-testid={`${testid}-checkbox`} />
      <span>I agree to the <a href="/terms" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Terms</a> and the <a href="/refund-policy" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">refund policy</a> <span className="text-pink-600">*</span></span>
    </label>
  );
}

export function CreditsTerm({ testid = "credits-term" }) {
  return <p className="text-base font-semibold text-slate-900" data-testid={testid}>Credits never expire and can be used on any service or any song, at any time. Purchased credits are not refunded as money.</p>;
}

export function NdaBox({ checked, onChange, testid = "nda-box" }) {
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4 text-sm space-y-2" data-testid={testid}>
      <div className="font-bold text-slate-900">🔒 Your unreleased track stays private</div>
      <p className="text-slate-600">We treat anything you upload before release as confidential. Only the team members working on your campaign can access it. Creators receive the audio only when you approve it, under the same confidentiality terms. We do not share it, publish it, or use it anywhere else. <a href="/nda" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Read the full terms</a></p>
      <label className="flex items-start gap-2 cursor-pointer"><input type="checkbox" className="mt-1" checked={checked} onChange={e => onChange(e.target.checked)} data-testid={`${testid}-checkbox`} /><span>I understand this track will be kept confidential until release <span className="text-pink-600">*</span></span></label>
    </div>
  );
}
