import PublicHeader from "@/components/layout/PublicHeader";
import HomeLeadSection from "@/components/HomeLeadSection";
import HeroEcosystem from "@/components/HeroEcosystem";
import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { usePageTitle } from "@/lib/pageTitle";
import api from "@/lib/api";
import { ArrowRight } from "lucide-react";

const HOW_STEPS = [
  ["Buy Credits", "Top up once, from any package"],
  ["Pick a Service", "Influencer, ads, playlisting, AI video"],
  ["Launch Campaign", "We run it, you approve it"],
  ["Track & Grow", "Live reporting in your dashboard"],
];

export default function Home() {
  usePageTitle("home");
  const [c, setC] = useState({});

  useEffect(() => {
    api.get("/homepage-content").then(r => setC(r.data));
  }, []);

  return (
    <div className="bg-white">
      <PublicHeader />

      <HeroEcosystem content={c} />

      <HomeLeadSection />

      {/* TRUSTED */}
      <section className="bg-slate-50 py-16 border-y border-slate-100">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-10">
            <div className="text-xs font-bold uppercase tracking-widest text-slate-500 mb-2">Trusted Across Music & Entertainment</div>
            <h2 className="text-3xl font-heading font-bold text-slate-900">Artists, Labels & Brands We Work With</h2>
          </div>
          {(() => {
            const ARTISTS = [
              { name: "AP Dhillon", handle: "@apdhillon", url: "https://instagram.com/apdhillon", img: "/artists/ap-dhillon.webp" },
              { name: "Diljit Dosanjh", handle: "@diljitdosanjh", url: "https://instagram.com/diljitdosanjh", img: "/artists/diljit-dosanjh.webp" },
              { name: "Gippy Grewal", handle: "@gippygrewal", url: "https://instagram.com/gippygrewal", img: "/artists/gippy-grewal.webp" },
              { name: "Guru Randhawa", handle: "@gururandhawa", url: "https://instagram.com/gururandhawa", img: "/artists/guru-randhawa.webp" },
              { name: "Honey Singh", handle: "@yoyohoneysingh", url: "https://instagram.com/yoyohoneysingh", img: "/artists/honey-singh.webp" },
              { name: "Mankirt Aulakh", handle: "@mankirtaulakh", url: "https://instagram.com/mankirtaulakh", img: "/artists/mankirt-aulakh.webp" },
              { name: "Prabh Gill", handle: "@prabhgillmusic", url: "https://instagram.com/prabhgillmusic", img: "/artists/prabh-gill.webp" },
              { name: "Ranjit Bawa", handle: "@ranjitbawa", url: "https://instagram.com/ranjitbawa", img: "/artists/ranjit-bawa.webp" },
            ];
            const initials = (n) => n.split(" ").map(s => s[0]).slice(0,2).join("");
            const testid = (n) => `artist-${n.toLowerCase().replace(/\s+/g, '-')}`;
            return (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-10">
                {ARTISTS.map(a => (
                  <a
                    key={a.name}
                    href={a.url}
                    target="_blank"
                    rel="noreferrer"
                    className="card p-5 flex flex-col items-center text-center transition-all duration-200 hover:-translate-y-1 hover:shadow-xl"
                    data-testid={testid(a.name)}
                  >
                    <div className="relative w-20 h-20 sm:w-24 sm:h-24 rounded-full overflow-hidden ring-1 ring-slate-200 mb-3 bg-gradient-to-br from-pink-500 to-orange-500 flex items-center justify-center text-white font-heading font-bold text-xl">
                      <span className="absolute inset-0 flex items-center justify-center">{initials(a.name)}</span>
                      <img
                        src={a.img}
                        alt={a.name}
                        className="relative w-full h-full object-cover"
                        loading="lazy"
                        onError={(e) => { e.currentTarget.style.display = 'none'; }}
                      />
                    </div>
                    <div className="font-heading font-bold text-slate-900 text-sm sm:text-base">{a.name}</div>
                    <div className="text-xs text-slate-500 mt-0.5">{a.handle}</div>
                  </a>
                ))}
              </div>
            );
          })()}
          {(() => {
            const LOGOS = [
              { name: "Believe", src: "/logos/believe.webp" },
              { name: "Mahindra", src: "/logos/mahindra.webp" },
              { name: "T-Series", src: "/logos/tseries.webp" },
              { name: "VinFast", src: "/logos/vinfast.webp" },
              { name: "White Hill Studios", src: "/logos/whitehill.webp" },
              { name: "Ishtar Punjabi", src: "/logos/ishtar.webp" },
            ];
            const Card = ({ l }) => (
              <div className="card logo-card p-5 h-24 flex items-center justify-center shrink-0" data-testid={`label-${l.name.toLowerCase().replace(/\s+/g, '-')}`}>
                <img src={l.src} alt={l.name} title={l.name} className="max-h-14 max-w-full object-contain" loading="lazy" />
              </div>
            );
            return (
              <>
                {/* Desktop / tablet: static grid — 3 per row on sm, 6 per row on lg */}
                <div className="hidden sm:grid grid-cols-3 lg:grid-cols-6 gap-4">
                  {LOGOS.map(l => <Card key={l.name} l={l} />)}
                </div>
                {/* Mobile: infinite-scroll marquee */}
                <div className="sm:hidden overflow-hidden -mx-6 px-6" data-testid="logo-marquee">
                  <div className="logo-marquee-track flex gap-4 w-max">
                    {[...LOGOS, ...LOGOS].map((l, i) => (
                      <div key={`${l.name}-${i}`} className="w-40"><Card l={l} /></div>
                    ))}
                  </div>
                </div>
              </>
            );
          })()}
        </div>
      </section>

      {/* SERVICES */}
      <section className="max-w-7xl mx-auto px-6 pt-20 pb-2" data-testid="services-intro-section">
        <div className="text-center">
          <div className="badge-accent mb-3">Artist Services</div>
          <h2 className="svc-head-h2 font-heading" data-testid="services-headline">Every service your music needs.<br /><span className="lt-grad-text">Right here. No running around.</span></h2>
          <p className="svc-head-sub" data-testid="services-subline">One platform, one team, one bill. No agencies to coordinate, no middlemen, no wondering who to call when something goes wrong.</p>
        </div>
      </section>

      {/* ONE WALLET */}
      <section className="lt-section hiw-section" data-testid="how-it-works-section">
        <div className="lt-clouds" aria-hidden="true"><div className="lt-cloud lt-cloud-a" /><div className="lt-cloud lt-cloud-b" /><div className="lt-cloud lt-cloud-c" /></div>
        <div className="hiw-grid lt-inner">
          <div>
            <span className="lt-pill">How It Works</span>
            <h2 className="hiw-h2 font-heading">One Wallet.<br /><span className="lt-grad-text">Every Service.</span></h2>
            <p className="hiw-body">Buy credits once. Use them across influencer marketing, playlisting, ads, movie promotion, AI production and more — all inside one dashboard.</p>
            <Link to="/pricing" className="hiw-btn" data-testid="one-wallet-cta">See Credit Packages <ArrowRight className="w-4 h-4" /></Link>
          </div>
          <div className="hiw-steps">
            {HOW_STEPS.map(([title, line], i) => (
              <div key={title} className="hiw-step" data-testid={`how-step-${i + 1}`}>
                <div className="hiw-num lt-grad-text font-heading">0{i + 1}</div>
                <div className="hiw-title font-heading">{title}</div>
                <div className="hiw-line">{line}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

    </div>
  );
}
