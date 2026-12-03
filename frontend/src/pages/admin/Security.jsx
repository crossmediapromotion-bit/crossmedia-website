import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, Download, ShieldCheck } from "lucide-react";
import api, { formatErr } from "@/lib/api";

function RecoveryCodes({ codes, onDone }) {
  const [saved, setSaved] = useState(false);
  const text = `Cross Media Networks — admin recovery codes\nEach code works once.\n\n${codes.join("\n")}\n`;
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a"); a.href = url; a.download = "cross-media-recovery-codes.txt"; a.click(); URL.revokeObjectURL(url);
  };
  const copy = () => navigator.clipboard.writeText(text).then(() => toast.success("Copied"));
  return (
    <div className="space-y-4" data-testid="recovery-codes">
      <p className="text-sm text-slate-600">Save these 10 recovery codes somewhere safe. Each one works once if you lose your phone. <b>They won't be shown again.</b></p>
      <div className="grid grid-cols-2 gap-2 font-mono text-sm bg-slate-50 border border-[#EDEDF0] rounded-xl p-4" data-testid="recovery-codes-list">{codes.map(c => <span key={c}>{c}</span>)}</div>
      <div className="flex gap-2"><button onClick={download} className="btn-outline text-sm" data-testid="recovery-download"><Download className="w-4 h-4" />Download</button><button onClick={copy} className="btn-outline text-sm" data-testid="recovery-copy"><Copy className="w-4 h-4" />Copy</button></div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={saved} onChange={e => setSaved(e.target.checked)} data-testid="recovery-saved-tick" />I have saved these</label>
      <button disabled={!saved} onClick={onDone} className="btn-primary disabled:opacity-50" data-testid="recovery-done">Done</button>
    </div>
  );
}

function CodeAction({ label, onSubmit, testid }) {
  const [code, setCode] = useState("");
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(code).then(() => setCode("")); }} className="flex gap-2 flex-wrap">
      <input className="input-field w-40 font-mono" placeholder="6-digit code" value={code} onChange={e => setCode(e.target.value)} inputMode="numeric" maxLength={6} data-testid={`${testid}-code`} />
      <button disabled={code.length !== 6} className="btn-outline text-sm disabled:opacity-50" data-testid={`${testid}-submit`}>{label}</button>
    </form>
  );
}

export default function AdminSecurity() {
  const [st, setSt] = useState(null);
  const [setup, setSetup] = useState(null);
  const [codes, setCodes] = useState(null);
  const [code, setCode] = useState("");
  const load = () => api.get("/auth/2fa/status").then(r => setSt(r.data));
  useEffect(() => { load(); }, []);
  const err = (e) => toast.error(formatErr(e.response?.data?.detail));

  const start = () => api.post("/auth/2fa/setup").then(r => setSetup(r.data)).catch(err);
  const enable = (e) => { e.preventDefault(); api.post("/auth/2fa/enable", { code }).then(r => { setSetup(null); setCode(""); setSt({ ...st, enabled: true }); setCodes(r.data.recovery_codes); }).catch(err); };
  const regen = (c) => api.post("/auth/2fa/recovery-codes", { code: c }).then(r => setCodes(r.data.recovery_codes)).catch(err);
  const disable = (c) => api.post("/auth/2fa/disable", { code: c }).then(() => { toast.success("Two-factor turned off"); load(); }).catch(err);

  if (!st) return null;
  return (
    <div className="p-8 max-w-2xl space-y-6" data-testid="admin-security-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Security</h1>
      <div className="card p-6 space-y-4">
        <div className="flex items-center gap-2"><ShieldCheck className={`w-5 h-5 ${st.enabled ? "text-emerald-600" : "text-slate-400"}`} />
          <h2 className="font-heading font-bold">Two-factor sign-in</h2>
          <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${st.enabled ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`} data-testid="twofa-status">{st.enabled ? "On" : "Off"}</span></div>
        {codes ? <RecoveryCodes codes={codes} onDone={() => { setCodes(null); load(); }} /> : setup ? (
          <form onSubmit={enable} className="space-y-3" data-testid="twofa-setup">
            <p className="text-sm text-slate-600">Scan this with an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password, Authy).</p>
            <img src={setup.qr} alt="Two-factor QR code" className="w-48 h-48 border border-[#EDEDF0] rounded-xl" data-testid="twofa-qr" />
            <p className="text-sm text-slate-600">Can't scan it? Enter this key by hand:</p>
            <code className="block font-mono text-sm bg-slate-50 border border-[#EDEDF0] rounded-lg p-3 break-all select-all" data-testid="twofa-secret">{setup.secret.match(/.{1,4}/g).join(" ")}</code>
            <input className="input-field w-40 font-mono" placeholder="6-digit code" value={code} onChange={e => setCode(e.target.value)} inputMode="numeric" maxLength={6} data-testid="twofa-enable-code" />
            <div className="flex gap-2"><button disabled={code.length !== 6} className="btn-primary disabled:opacity-50" data-testid="twofa-enable-submit">Turn on</button><button type="button" onClick={() => setSetup(null)} className="btn-outline" data-testid="twofa-setup-cancel">Cancel</button></div>
          </form>
        ) : st.enabled ? (
          <div className="space-y-4">
            <p className="text-sm text-slate-600" data-testid="twofa-codes-left">{st.codes_left} of 10 recovery codes left.</p>
            <div><p className="text-xs font-semibold text-slate-600 mb-1">New recovery codes (old ones stop working)</p><CodeAction label="Regenerate codes" onSubmit={regen} testid="twofa-regen" /></div>
            <div><p className="text-xs font-semibold text-slate-600 mb-1">Turn two-factor off</p><CodeAction label="Turn off" onSubmit={disable} testid="twofa-disable" /></div>
          </div>
        ) : (
          <div className="space-y-3"><p className="text-sm text-slate-600">Add a 6-digit code from your phone to every admin sign-in.</p><button onClick={start} className="btn-primary" data-testid="twofa-start">Set up two-factor</button></div>
        )}
      </div>
    </div>
  );
}
