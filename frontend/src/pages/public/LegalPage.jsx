import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import PublicHeader from "@/components/layout/PublicHeader";
import api from "@/lib/api";
import { setPageMeta } from "@/components/portfolio/shared";

const HEAD = /^(\d+)\.\s+(.+)$/;
const slugify = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

export function parseDoc(body) {
  const intro = [], sections = [];
  for (const line of (body || "").split("\n")) {
    const m = line.match(HEAD);
    if (m && m[2] === m[2].toUpperCase()) sections.push({ id: `s${m[1]}-${slugify(m[2])}`, num: m[1], title: m[2], lines: [] });
    else (sections.length ? sections[sections.length - 1].lines : intro).push(line);
  }
  return { intro, sections };
}

const Para = ({ lines }) => lines.join("\n").split(/\n\s*\n/).filter(p => p.trim()).map((p, i) => <p key={i} className="whitespace-pre-line mb-3">{p.trim()}</p>);

export default function LegalPage({ slug: fixed }) {
  const params = useParams();
  const slug = fixed || params.slug;
  const [d, setD] = useState(null);
  useEffect(() => { api.get(`/legal/${slug}`).then(r => { setD(r.data); setPageMeta({ title: `${r.data.title} — Cross Media`, description: r.data.title }); }); }, [slug]);
  useEffect(() => { if (d && window.location.hash) { document.getElementById(window.location.hash.slice(1))?.scrollIntoView(); } }, [d]);
  if (!d) return <div className="bg-white min-h-screen"><PublicHeader /><p className="p-10 text-slate-400">Loading…</p></div>;
  const { intro, sections } = parseDoc(d.body);
  return (
    <div className="bg-white min-h-screen">
      <div className="print:hidden"><PublicHeader /></div>
      <div className="max-w-6xl mx-auto px-6 py-12 lg:grid lg:grid-cols-[220px_1fr] lg:gap-12" data-testid={`legal-page-${slug}`}>
        <aside className="hidden lg:block print:hidden"><nav className="sticky top-24 text-sm space-y-1.5 max-h-[80vh] overflow-y-auto" data-testid="legal-toc">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">Contents</div>
          {sections.map(s => <a key={s.id} href={`#${s.id}`} className="block text-slate-600 hover:text-[#E0245E]">{s.num}. {s.title.charAt(0) + s.title.slice(1).toLowerCase()}</a>)}
        </nav></aside>
        <article className="max-w-[760px] text-[15px] leading-7 text-slate-700">
          <h1 className="text-4xl font-heading font-extrabold text-[#111827]" data-testid="legal-title">{d.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-4 text-sm text-slate-500">
            <span data-testid="legal-updated">Last updated: {new Date(d.updated_at).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })} · Version {d.version}</span>
            <button type="button" onClick={() => window.print()} className="print:hidden text-[#E0245E] font-semibold hover:underline" data-testid="legal-download-pdf">Download PDF</button>
          </div>
          <div className="mt-8"><Para lines={intro} /></div>
          {sections.map(s => (
            <section key={s.id} id={s.id} className="scroll-mt-24 mt-8" data-testid={`legal-section-${s.num}`}>
              <h2 className="group font-heading font-bold text-lg text-[#111827] mb-2">{s.num}. {s.title} <a href={`#${s.id}`} className="opacity-0 group-hover:opacity-100 text-[#E0245E] text-sm print:hidden" aria-label="Link to this section">#</a></h2>
              <Para lines={s.lines} />
            </section>
          ))}
          <p className="mt-10 text-sm text-slate-500 print:hidden">See also: <Link to="/terms" className="underline">Terms</Link> · <Link to="/privacy" className="underline">Privacy</Link> · <Link to="/creator-terms" className="underline">Creator Agreement</Link> · <Link to="/nda" className="underline">Pre-Release Confidentiality</Link></p>
        </article>
      </div>
    </div>
  );
}
