import type { AttendanceCounts, AttendanceStatus } from "../lib/types";

const statusStyles: Record<string, string> = {
  present: "bg-success/15 text-success",
  late: "bg-warning/15 text-warning",
  absent: "bg-danger/15 text-danger",
  excused: "bg-primary/15 text-primary",
};

export function AttendanceStatusBadge({ status }: { status?: AttendanceStatus | null }) {
  if (!status) return <span className="badge bg-surface2 text-muted">Not marked</span>;
  return <span className={`badge ${statusStyles[status] || "bg-surface2 text-muted"}`}>{status}</span>;
}

/** 85%+ green, 70–84% amber, below 70% red, nothing marked grey. */
export function rateTone(rate: number | null | undefined): string {
  if (rate === null || rate === undefined) return "bg-surface2 text-muted";
  if (rate >= 85) return "bg-success/15 text-success";
  if (rate >= 70) return "bg-warning/15 text-warning";
  return "bg-danger/15 text-danger";
}

export function RateBadge({ rate }: { rate: number | null | undefined }) {
  return (
    <span className={`badge ${rateTone(rate)}`}>
      {rate === null || rate === undefined ? "—" : `${rate}%`}
    </span>
  );
}

/** present · late · absent · excused chips. */
export function CountsChips({ counts }: { counts: AttendanceCounts }) {
  if (!counts || !counts.total) return <span className="text-xs text-muted">No record</span>;
  const chip = (n: number, label: string, cls: string) =>
    n > 0 ? (
      <span key={label} className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${cls}`}>
        {n} {label}
      </span>
    ) : null;
  return (
    <span className="inline-flex flex-wrap gap-1.5">
      {chip(counts.present, "present", "bg-success/15 text-success")}
      {chip(counts.late, "late", "bg-warning/15 text-warning")}
      {chip(counts.absent, "absent", "bg-danger/15 text-danger")}
      {chip(counts.excused, "excused", "bg-primary/15 text-primary")}
    </span>
  );
}
