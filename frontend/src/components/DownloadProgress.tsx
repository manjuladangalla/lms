import { useEffect, useState } from "react";
import type { DownloadProgress } from "../lib/download";

interface Props {
  label: string;
  startedAt: number;
  progress: DownloadProgress;
}

function formatBytes(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

/** Floating panel that shows what the server / browser is doing during a download. */
export default function DownloadProgressOverlay({ label, startedAt, progress }: Props) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const tick = () => setElapsed(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    tick();
    const id = window.setInterval(tick, 500);
    return () => window.clearInterval(id);
  }, [startedAt]);

  const { phase, received, total } = progress;
  const pct = total && total > 0 ? Math.min(100, Math.round((received / total) * 100)) : null;

  const detail =
    phase === "preparing"
      ? `Preparing the file — this can take a moment for large selections (${elapsed}s)`
      : phase === "saving"
        ? "Saving to your downloads…"
        : total
          ? `${formatBytes(received)} of ${formatBytes(total)} downloaded`
          : `${formatBytes(received)} downloaded (${elapsed}s)`;

  return (
    <div className="fixed inset-x-0 bottom-6 z-[80] flex justify-center px-4">
      <div className="w-full max-w-md rounded-2xl border border-border bg-white p-4 shadow-2xl">
        <div className="flex items-center justify-between gap-3 text-sm">
          <span className="truncate font-bold text-ink">{label}</span>
          <span className="shrink-0 font-semibold text-muted">
            {pct != null ? `${pct}%` : `${elapsed}s`}
          </span>
        </div>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface2">
          {pct != null ? (
            <div
              className="h-full rounded-full bg-primary transition-[width] duration-200"
              style={{ width: `${pct}%` }}
            />
          ) : (
            <div className="h-full w-1/2 animate-pulse rounded-full bg-primary" />
          )}
        </div>
        <p className="mt-2 text-xs text-muted">{detail}</p>
      </div>
    </div>
  );
}
