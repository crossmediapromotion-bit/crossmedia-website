import { useSearchParams } from "react-router-dom";

export function TabbedSection({ title, tabs, testid = "section" }) {
  const [sp, setSp] = useSearchParams();
  const cur = tabs.find(t => t.key === sp.get("tab")) || tabs[0];
  return (
    <div data-testid={`${testid}-hub`}>
      <div className="px-4 md:px-8 pt-6">
        {title && <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2">{title}</div>}
        <div className="flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
          {tabs.map(t => (
            <button key={t.key} role="tab" aria-selected={t.key === cur.key} onClick={() => setSp(t.key === tabs[0].key ? {} : { tab: t.key })}
              className={`px-3 py-2 text-sm font-semibold whitespace-nowrap border-b-2 -mb-px transition-colors ${t.key === cur.key ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500 hover:text-slate-800"}`}
              data-testid={`${testid}-tab-${t.key}`}>{t.label}</button>
          ))}
        </div>
      </div>
      <div key={cur.key}>{cur.el}</div>
    </div>
  );
}
