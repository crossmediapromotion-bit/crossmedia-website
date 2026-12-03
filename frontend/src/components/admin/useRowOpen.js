import { useNavigate } from "react-router-dom";

const INNER = "a,button,input,select,textarea,label,summary,details,[role=dialog],[data-row-stop]";

// One behaviour for every admin list row: click/Enter opens the record, Cmd/Ctrl/middle-click opens it in a new tab, inner controls keep their own job.
export function useRowOpen() {
  const navigate = useNavigate();
  return (href, onOpen) => {
    const go = (e) => {
      if (e.target.closest(INNER) && e.target.closest(INNER) !== e.currentTarget) return;
      if (window.getSelection?.().toString()) return;
      if (e.metaKey || e.ctrlKey || e.button === 1) { window.open(href, "_blank", "noopener"); return; }
      if (onOpen) onOpen(); else navigate(href);
    };
    return {
      role: "link", tabIndex: 0, "data-href": href,
      onClick: go,
      onAuxClick: (e) => { if (e.button === 1) go(e); },
      onKeyDown: (e) => { if (e.key === "Enter" && e.target === e.currentTarget) go(e); },
      className: "cursor-pointer transition-colors hover:bg-pink-50/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-pink-400",
    };
  };
}
