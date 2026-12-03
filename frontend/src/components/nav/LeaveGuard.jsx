import { useCallback, useEffect, useRef } from "react";
import { useBlocker } from "react-router-dom";
import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogCancel, AlertDialogAction } from "@/components/ui/alert-dialog";

let skip = false;
export const allowLeave = () => { skip = true; setTimeout(() => { skip = false; }, 0); };

export function LeaveGuard({ when }) {
  const leaving = useRef(false);
  const blocker = useBlocker(useCallback(({ currentLocation, nextLocation }) => {
    if (skip || leaving.current) return false;
    return !!when && currentLocation.pathname !== nextLocation.pathname;
  }, [when]));
  useEffect(() => {
    if (!when) { return undefined; }
    const h = (e) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", h);
    return () => { window.removeEventListener("beforeunload", h); };
  }, [when]);
  const open = blocker.state === "blocked";
  useEffect(() => { if (blocker.state === "unblocked") leaving.current = false; }, [blocker.state]);
  const leave = () => { leaving.current = true; blocker.proceed?.(); };
  return (
    <AlertDialog open={open} onOpenChange={(o) => { if (!o && open && !leaving.current) blocker.reset(); }}>
      <AlertDialogContent data-testid="leave-form-dialog">
        <AlertDialogHeader>
          <AlertDialogTitle>Leave this form?</AlertDialogTitle>
          <AlertDialogDescription>Your answers will not be saved.</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={() => blocker.reset?.()} data-testid="leave-form-stay">Stay</AlertDialogCancel>
          <AlertDialogAction onClick={leave} className="bg-slate-900 hover:bg-slate-800" data-testid="leave-form-leave">Leave</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
