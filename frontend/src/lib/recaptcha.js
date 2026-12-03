// Lightweight shared reCAPTCHA v3 helper. Loads once, exposes execRecaptcha(action).
const SITE_KEY = process.env.REACT_APP_RECAPTCHA_SITE_KEY || "";
let _loaded = false;

function loadScript() {
  if (_loaded || !SITE_KEY) return;
  if (document.querySelector(`script[data-recaptcha]`)) { _loaded = true; return; }
  const s = document.createElement("script");
  s.src = `https://www.google.com/recaptcha/api.js?render=${SITE_KEY}`;
  s.async = true;
  s.defer = true;
  s.setAttribute("data-recaptcha", "1");
  document.head.appendChild(s);
  _loaded = true;
}

export function initRecaptcha() {
  loadScript();
}

export async function execRecaptcha(action = "public") {
  if (!SITE_KEY) return "";
  loadScript();
  try {
    // Never hang forever if the script is blocked (ad-blockers, network): give up after ~5s.
    const ready = await new Promise((resolve) => {
      const started = Date.now();
      const tick = () => {
        if (window.grecaptcha && window.grecaptcha.ready) resolve(true);
        else if (Date.now() - started > 5000) resolve(false);
        else setTimeout(tick, 100);
      };
      tick();
    });
    if (!ready) return "";
    return await new Promise((resolve) => {
      const t = setTimeout(() => resolve(""), 5000);
      window.grecaptcha.ready(async () => {
        try {
          const token = await window.grecaptcha.execute(SITE_KEY, { action });
          clearTimeout(t); resolve(token || "");
        } catch { clearTimeout(t); resolve(""); }
      });
    });
  } catch { return ""; }
}
