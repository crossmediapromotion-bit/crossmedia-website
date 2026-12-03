import { useState } from "react";
import { toast } from "sonner";
import { PhoneCall } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PhoneE164Input, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";

export function PhonePrompt() {
  const { user, refresh } = useAuth();
  const [phone, setPhone] = useState("");
  if (!user?.phone_needs_update) return null;
  const save = async () => {
    if (!isValidE164(phone)) return toast.error(phoneErrorFor(phone));
    try { await api.put("/me/phone", { phone }); toast.success("Phone number saved"); refresh(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="px-8 pt-6">
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 flex flex-col md:flex-row md:items-center gap-3" data-testid="phone-prompt">
      <div className="flex items-center gap-2 text-sm font-semibold text-amber-900 md:w-64"><PhoneCall className="w-4 h-4" />Please add your phone number</div>
      <PhoneE164Input value={phone} onChange={setPhone} testid="phone-prompt-input" className="flex-1" />
      <button onClick={save} className="btn-primary" data-testid="phone-prompt-save">Save</button>
    </div>
    </div>
  );
}
