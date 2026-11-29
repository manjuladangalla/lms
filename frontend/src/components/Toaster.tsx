import { useEffect, useState } from "react";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";
import { subscribeToasts, toast } from "../lib/toast";
import type { ToastItem } from "../lib/toast";

const styles: Record<ToastItem["kind"], { box: string; icon: React.ReactNode }> = {
  success: {
    box: "border-success/30 bg-success/10",
    icon: <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success" />,
  },
  error: {
    box: "border-danger/30 bg-danger/10",
    icon: <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger" />,
  },
  info: {
    box: "border-primary/30 bg-primary/10",
    icon: <Info className="mt-0.5 h-5 w-5 shrink-0 text-primary" />,
  },
};

/** Fixed-position toast stack — mounted once at the app root. */
export default function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);

  useEffect(() => subscribeToasts(setItems), []);

  if (items.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 top-4 z-[100] flex flex-col items-center gap-2 px-4 sm:items-end sm:px-6"
    >
      {items.map((t) => {
        const s = styles[t.kind];
        return (
          <div
            key={t.id}
            className={`pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl border p-3 text-sm shadow-soft backdrop-blur ${s.box}`}
          >
            {s.icon}
            <p className="flex-1 break-words">{t.message}</p>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => toast.dismiss(t.id)}
              className="rounded p-0.5 text-muted transition hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
