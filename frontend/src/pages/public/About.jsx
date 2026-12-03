import PublicHeader from "@/components/layout/PublicHeader";
import { usePageTitle } from "@/lib/pageTitle";

const TEAM = [
  { src: "/team/hitesh.jpg", name: "Hitesh Jain", role: "CEO & Founder", lead: true, testid: "team-hitesh" },
  { src: "/team/anmol.jpg", name: "Anmol Arora", role: "Creative Director", testid: "team-anmol" },
  { src: "/team/sachin.jpg", name: "Sachin", role: "Sr. Campaign Manager", testid: "team-sachin" },
  { src: "/team/deepika.jpg", name: "Deepika", role: "Influencer Marketing Executive", testid: "team-deepika" },
  { src: "/team/gurwinder.jpg", name: "Gurwinder", role: "Video Editor", testid: "team-gurwinder" },
];

const TeamCard = ({ src, name, role, lead, testid }) => (
  <div className="flex flex-col items-center text-center" data-testid={testid}>
    <div className="w-40 h-40 md:w-48 md:h-48 rounded-full bg-white overflow-hidden ring-1 ring-[#EDEDF0] shadow-xl mb-5">
      <img src={src} alt={name} className="w-full h-full object-cover" loading="lazy" />
    </div>
    <div className="text-lg md:text-xl font-heading font-bold text-[#111827]">{name}</div>
    {lead && <div className="mt-1 h-[3px] w-10 rounded-full bg-gradient-to-r from-pink-500 to-orange-500" />}
    <div className="mt-2 text-sm font-medium text-[#E0245E]">{role}</div>
  </div>
);

export default function About() {
  usePageTitle("about");
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-4xl mx-auto px-6 py-14">
        <div className="badge-accent mb-3">About Cross Media</div>
        <h1 className="text-5xl md:text-6xl font-heading font-extrabold text-slate-900 mb-8">A unified ecosystem for the music & entertainment industry.</h1>
        <p className="text-lg text-slate-600 leading-relaxed mb-6">
          Cross Media was founded in <strong className="text-slate-900">2020 by Hitesh Jain</strong> with a vision to build a unified ecosystem for the music and entertainment industry.
        </p>
        <p className="text-lg text-slate-600 leading-relaxed mb-6">
          What started as a boutique marketing studio has grown into a full-stack platform spanning digital advertising, creative production, AI-powered content, music growth, rights & royalty assistance, and end-to-end movie marketing — powering hundreds of releases across languages and labels.
        </p>
        <p className="text-lg text-slate-600 leading-relaxed">
          <strong className="text-slate-900">Founder Vision:</strong> Artists, labels and entertainment teams should be able to create, market and grow through one connected ecosystem.
        </p>
      </section>

      {/* The Team */}
      <section className="w-full lt-section" data-testid="the-team-section">
        <div className="lt-clouds" aria-hidden="true"><div className="lt-cloud lt-cloud-a" /><div className="lt-cloud lt-cloud-b" /><div className="lt-cloud lt-cloud-c" /></div>
        <div className="lt-inner max-w-6xl mx-auto px-6 py-20 md:py-24">
          <div className="text-center mb-14">
            <h2 className="text-4xl md:text-5xl font-heading font-extrabold tracking-tight mb-3 text-[#111827]">The Team</h2>
            <p className="italic text-[#6B7280] text-base md:text-lg mb-6">The people behind every frame, every campaign, every release.</p>
            <p className="text-[#6B7280] text-sm md:text-base max-w-3xl mx-auto leading-relaxed">
              Behind every release, every campaign and every film is one core team that carries the work end to end — concept, production, promotion and delivery. They are the reason the work stays consistent, and the reason the company keeps moving forward.
            </p>
          </div>

          <div className="flex flex-wrap justify-center gap-y-14 gap-x-8">
            {TEAM.map((m) => <div key={m.name} className="w-full sm:w-[calc(50%-16px)] md:w-[calc(33.333%-21.34px)]"><TeamCard {...m} /></div>)}
          </div>
        </div>
      </section>
    </div>
  );
}
