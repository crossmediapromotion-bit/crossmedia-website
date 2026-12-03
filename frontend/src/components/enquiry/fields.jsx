import { useRef, useState } from "react";
import api from "@/lib/api";
import { PhoneInput as SharedPhoneInput, validatePhone as sharedValidatePhone, DETECTED_COUNTRY } from "@/components/phone/PhoneInput";
import { Upload, X } from "lucide-react";

export function Field({ label, required, error, children, helper }) {
  return (
    <label className="hlc-field">
      <span className="hlc-field-label">{label}{required ? <span className="hlc-req">*</span> : null}</span>
      {children}
      {helper ? <span className="hlc-helper">{helper}</span> : null}
      {error ? <span className="hlc-error" data-testid="hlc-field-error">{error}</span> : null}
    </label>
  );
}

export function TextInput({ value, onChange, error, type = "text", maxLength, placeholder, dataTestId }) {
  return (
    <input
      type={type}
      value={value || ""}
      onChange={(e) => onChange(e.target.value)}
      maxLength={maxLength}
      placeholder={placeholder}
      className={`hlc-input ${error ? "has-error" : ""}`}
      data-testid={dataTestId}
    />
  );
}

export function TextArea({ value, onChange, error, maxLength = 300, placeholder, dataTestId, rows = 4 }) {
  return (
    <>
      <textarea
        value={value || ""}
        onChange={(e) => onChange(e.target.value)}
        maxLength={maxLength}
        placeholder={placeholder}
        rows={rows}
        className={`hlc-input hlc-textarea ${error ? "has-error" : ""}`}
        data-testid={dataTestId}
      />
      <span className="hlc-counter">{(value || "").length}/{maxLength}</span>
    </>
  );
}

export function Select({ value, onChange, options, error, placeholder, dataTestId }) {
  return (
    <select
      value={value || ""}
      onChange={(e) => onChange(e.target.value)}
      className={`hlc-input hlc-select ${error ? "has-error" : ""}`}
      data-testid={dataTestId}
    >
      <option value="">{placeholder || "Select…"}</option>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

export function Chips({ options, value, onChange, multi, dataTestId, maxSelect }) {
  const toggle = (opt) => {
    if (multi) {
      const arr = Array.isArray(value) ? value : [];
      if (arr.includes(opt)) onChange(arr.filter(x => x !== opt));
      else {
        if (maxSelect && arr.length >= maxSelect) return;
        onChange([...arr, opt]);
      }
    } else {
      onChange(opt);
    }
  };
  const isOn = (opt) => multi ? (Array.isArray(value) && value.includes(opt)) : value === opt;
  return (
    <div className="hlc-chips" data-testid={dataTestId}>
      {options.map((o) => (
        <button
          type="button"
          key={o}
          onClick={() => toggle(o)}
          className={`hlc-chip ${isOn(o) ? "is-on" : ""}`}
          data-testid={`${dataTestId}-${o.replace(/\s+/g,'-').toLowerCase().slice(0,30)}`}
        >
          {o}
        </button>
      ))}
    </div>
  );
}

export function ChoiceCards({ options, value, onChange, dataTestId }) {
  return (
    <div className="hlc-choice-cards" data-testid={dataTestId}>
      {options.map((o) => (
        <button
          type="button"
          key={o}
          onClick={() => onChange(o)}
          className={`hlc-choice-card ${value === o ? "is-on" : ""}`}
        >
          {o}
        </button>
      ))}
    </div>
  );
}

export function PhoneInput({ value, onChange, country, onCountryChange, error }) {
  return <SharedPhoneInput country={country || DETECTED_COUNTRY} onCountryChange={onCountryChange} value={value} onChange={onChange} testid="hlc-phone-input" placeholder="Phone / WhatsApp" className={error ? "has-error" : ""} />;
}

export function validatePhone(num, country) {
  return sharedValidatePhone(num, country);
}

export function validateEmail(email) {
  if (!email) return { ok: false, error: "Enter your email address" };
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return { ok: false, error: "Enter a valid email address" };
  return { ok: true };
}

export function isUrlLike(s) {
  const low = (s || "").trim().toLowerCase();
  if (!low) return false;
  if (/^https?:\/\//.test(low) || low.startsWith("www.")) return true;
  return /^[a-z0-9-]+\.[a-z]{2,}/.test(low);
}

export function ensureFutureDate(iso) {
  if (!iso) return { ok: false, error: "Pick a date" };
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (new Date(iso) < today) return { ok: false, error: "Pick a future date" };
  return { ok: true };
}

export function DateInput({ value, onChange, error, min, dataTestId, disabled }) {
  return (
    <input
      type="date"
      value={value || ""}
      min={min || new Date().toISOString().slice(0, 10)}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled}
      className={`hlc-input hlc-date ${error ? "has-error" : ""}`}
      data-testid={dataTestId}
    />
  );
}

// Upload component: file picker with per-file progress, remove, retry.
export function FileUpload({ files, onChange, kind, accept, min, max, maxSize, helper, dataTestId }) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState([]);

  const pushFile = async (fileObj) => {
    const tmpId = Math.random().toString(36).slice(2);
    setUploading(prev => [...prev, { tmpId, name: fileObj.name, progress: 0, failed: false }]);
    const form = new FormData();
    form.append("file", fileObj);
    form.append("kind", kind);
    try {
      const r = await api.post("/public/home-enquiries/upload", form, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (p) => {
          const pct = Math.round((p.loaded * 100) / (p.total || 1));
          setUploading(prev => prev.map(x => x.tmpId === tmpId ? { ...x, progress: pct } : x));
        },
      });
      setUploading(prev => prev.filter(x => x.tmpId !== tmpId));
      onChange([...(files || []), r.data]);
    } catch (e) {
      const msg = e?.response?.data?.detail || "Upload failed";
      setUploading(prev => prev.map(x => x.tmpId === tmpId ? { ...x, failed: true, error: msg } : x));
    }
  };

  const handleFiles = (fileList) => {
    const incoming = Array.from(fileList || []);
    const remaining = (max || 10) - (files?.length || 0) - uploading.filter(x => !x.failed).length;
    const batch = incoming.slice(0, Math.max(0, remaining));
    const errors = [];
    const ok = [];
    for (const f of batch) {
      const ext = f.name.split(".").pop().toLowerCase();
      const okExt = (accept || []).includes(ext);
      if (!okExt) { errors.push(`${f.name}: unsupported type`); continue; }
      if (maxSize && f.size > maxSize) { errors.push(`${f.name}: larger than ${(maxSize / (1024*1024)).toFixed(0)}MB`); continue; }
      ok.push(f);
    }
    if (errors.length) alert(errors.join("\n"));
    ok.forEach(pushFile);
  };

  const removeFile = (key) => onChange((files || []).filter(f => f.key !== key));
  const retry = (tmpId) => setUploading(prev => prev.filter(x => x.tmpId !== tmpId));

  const totalCount = (files?.length || 0) + uploading.filter(x => !x.failed).length;
  return (
    <div className="hlc-upload" data-testid={dataTestId}>
      <input
        ref={inputRef}
        type="file"
        multiple={max > 1}
        accept={(accept || []).map(e => `.${e}`).join(",")}
        onChange={(e) => { handleFiles(e.target.files); e.target.value = ""; }}
        className="hidden"
        data-testid={`${dataTestId}-input`}
      />
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        disabled={totalCount >= (max || 10)}
        className="hlc-upload-btn"
      >
        <Upload className="w-4 h-4" /> Add files
      </button>
      {helper ? <div className="hlc-helper hlc-upload-helper">{helper}</div> : null}
      <div className="hlc-upload-list">
        {(files || []).map(f => (
          <div key={f.key} className="hlc-upload-row">
            <div className="hlc-upload-name">{f.name}</div>
            <div className="hlc-upload-size">{(f.size / 1024).toFixed(0)} KB</div>
            <button type="button" onClick={() => removeFile(f.key)} className="hlc-upload-remove" aria-label={`Remove ${f.name}`}><X className="w-4 h-4" /></button>
          </div>
        ))}
        {uploading.map(u => (
          <div key={u.tmpId} className="hlc-upload-row">
            <div className="hlc-upload-name">{u.name}</div>
            {u.failed ? (
              <>
                <div className="hlc-upload-err">{u.error || "Failed"}</div>
                <button type="button" onClick={() => retry(u.tmpId)} className="hlc-upload-remove">Dismiss</button>
              </>
            ) : (
              <div className="hlc-upload-progress"><div style={{ width: `${u.progress}%` }} /></div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// LocalStorage draft hook
export function useDraft(key, initial) {
  const [state, setState] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw);
        // Never restore files from draft — must be re-attached
        return { ...initial, ...parsed, _restored: true, files: initial.files || [], photo_files: initial.photo_files || [], audio_file: initial.audio_file || null };
      }
    } catch (_) {}
    return initial;
  });
  const save = (next) => {
    setState(next);
    try {
      const { files, photo_files, audio_file, ...rest } = next;
      localStorage.setItem(key, JSON.stringify(rest));
    } catch (_) {}
  };
  const clear = () => { try { localStorage.removeItem(key); } catch (_) {} };
  return [state, save, clear];
}
