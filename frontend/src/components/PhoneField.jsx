import { useState } from "react";
import { getCountryCallingCode } from "libphonenumber-js";
import { PhoneInput, mainIso } from "@/components/phone/PhoneInput";

const isoForDial = (code) => mainIso(code) || "IN";

export default function PhoneField({ value, onChange, code, onCodeChange, testid = "phone-field", error }) {
  const [iso, setIso] = useState(() => {
    const i = isoForDial(code);
    if (`+${getCountryCallingCode(i)}` !== code) setTimeout(() => onCodeChange?.(`+${getCountryCallingCode(i)}`), 0);
    return i;
  });
  const setCountry = (i) => { setIso(i); onCodeChange?.(`+${getCountryCallingCode(i)}`); };
  return <PhoneInput country={iso} onCountryChange={setCountry} value={value} onChange={onChange} testid={testid} error={error} placeholder="Phone number" />;
}
