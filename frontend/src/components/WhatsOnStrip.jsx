import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import api from "@/lib/api";
import "./whatsOn.css";

let cache = null;

const reducedMotion = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function Headline({ item }) {
  const words = item.headline.split(" ");
  const n = words.length > 6 ? 3 : 2;
  const body = <><b>{words.slice(0, n).join(" ")}</b>{words.length > n ? " " + words.slice(n).join(" ") : ""}</>;
  return item.link
    ? <a className="wo-item" href={item.link} target="_blank" rel="noopener noreferrer" data-testid={`whats-on-item-${item.id}`}>{body}</a>
    : <span className="wo-item" data-testid={`whats-on-item-${item.id}`}>{body}</span>;
}

const Group = ({ items, reps, gref }) => (
  <span ref={gref} className="wo-track">
    {Array.from({ length: reps }).flatMap((_, r) => items.map(it => (
      <span key={`${r}-${it.id}`} className="wo-track"><Headline item={it} /><span className="wo-dot" /></span>
    )))}
  </span>
);

function Marquee({ items, speed }) {
  const winRef = useRef(null);
  const trackRef = useRef(null);
  const groupRef = useRef(null);
  const hover = useRef(false);
  const [reps, setReps] = useState(1);

  useLayoutEffect(() => {
    const gw = groupRef.current?.offsetWidth || 0;
    const ww = winRef.current?.offsetWidth || 0;
    if (gw && ww && gw < ww) setReps(r => r * Math.ceil(ww / gw + 0.01));
  }, [items, reps]);

  useEffect(() => {
    let pos = winRef.current?.offsetWidth || 0;
    let v = speed;
    let last = performance.now();
    let raf;
    const tick = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      v += ((hover.current ? 0 : speed) - v) * Math.min(1, dt / 0.1);
      pos -= v * dt;
      const gw = groupRef.current?.offsetWidth || 0;
      if (gw && pos <= -gw) pos += gw;
      if (trackRef.current) trackRef.current.style.transform = `translate3d(${pos}px,0,0)`;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [speed, reps]);

  return (
    <div className="wo-window" ref={winRef} onMouseEnter={() => { hover.current = true; }} onMouseLeave={() => { hover.current = false; }} data-testid="whats-on-window">
      <span ref={trackRef} className="wo-track">
        <Group items={items} reps={reps} gref={groupRef} />
        <Group items={items} reps={reps} />
      </span>
    </div>
  );
}

function Fader({ items }) {
  const [i, setI] = useState(0);
  const [shown, setShown] = useState(true);
  useEffect(() => {
    if (items.length < 2) return;
    const t = setInterval(() => {
      setShown(false);
      setTimeout(() => { setI(x => (x + 1) % items.length); setShown(true); }, 600);
    }, 6000);
    return () => clearInterval(t);
  }, [items.length]);
  return (
    <div className="wo-window" data-testid="whats-on-window">
      <span className="wo-fade" style={{ opacity: shown ? 1 : 0 }}><Headline item={items[i % items.length]} /></span>
    </div>
  );
}

export default function WhatsOnBand() {
  const { pathname } = useLocation();
  const [data, setData] = useState(cache);
  useEffect(() => {
    if (cache) return;
    api.get("/public/whats-on").then(r => { cache = r.data; setData(r.data); }).catch(() => {});
  }, []);

  const items = data?.items || [];
  if (!items.length || (data.pages === "home" && pathname !== "/")) return null;
  return (
    <div className="wo-band" data-testid="whats-on-strip">
      <div className="wo-inner max-w-7xl mx-auto pl-4 pr-6 md:pl-6 md:pr-6">
        <div className="wo-fixed">
          <span className="wo-eq" aria-hidden="true"><i /><i /><i /><i /></span>
          <span className="wo-label" data-testid="whats-on-label">{data.label}</span>
        </div>
        <div className="wo-viewport">
          {reducedMotion() ? <Fader items={items} /> : <Marquee items={items} speed={Math.max(20, data.speed || 60)} />}
          <span className="wo-blur wo-blur-l" aria-hidden="true" />
          <span className="wo-blur wo-blur-r" aria-hidden="true" />
        </div>
      </div>
    </div>
  );
}
