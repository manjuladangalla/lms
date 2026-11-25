import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CalendarCheck, Users } from "lucide-react";
import { api } from "../../lib/api";
import { useRealtime } from "../../lib/realtime";
import type { ProgrammeAttendanceOverviewItem } from "../../lib/types";
import { Alert, Card, EmptyState, LoadingBlock, Table } from "../../components/ui";
import { RateBadge } from "../../components/Attendance";

export default function AdminAttendance() {
  const [items, setItems] = useState<ProgrammeAttendanceOverviewItem[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await api.get<{ items: ProgrammeAttendanceOverviewItem[] }>("/attendance/overview");
      setItems(r.items || []);
      setError("");
    } catch {
      setError("Unable to load attendance overview");
    } finally {
      /* nothing */
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtime((event) => {
    if (event === "attendance.changed") load();
  });

  if (!items) return <LoadingBlock label="Loading attendance..." />;

  const withRate = items.filter((i) => i.average_rate !== null);
  const overall = withRate.length
    ? Math.round((withRate.reduce((s, i) => s + (i.average_rate || 0), 0) / withRate.length) * 10) / 10
    : null;
  const marked = items.reduce((s, i) => s + i.sessions_marked, 0);
  const held = items.reduce((s, i) => s + i.sessions_held, 0);

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-extrabold">Attendance</h1>
        <p className="text-sm text-muted">
          Attendance rate per programme. Open a course to see every class and mark or review its roll call.
        </p>
      </div>

      {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-muted">
            <CalendarCheck className="h-3.5 w-3.5" /> Classes marked
          </p>
          <p className="mt-1 text-2xl font-extrabold">
            {marked}
            <span className="text-base font-semibold text-muted"> / {held}</span>
          </p>
        </Card>
        <Card className="p-4">
          <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-muted">
            <Users className="h-3.5 w-3.5" /> Courses
          </p>
          <p className="mt-1 text-2xl font-extrabold">{items.length}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Average attendance</p>
          <p className="mt-1 text-2xl font-extrabold">{overall === null ? "—" : `${overall}%`}</p>
        </Card>
      </div>

      {items.length === 0 ? (
        <EmptyState title="No courses yet" subtitle="Create a programme first, then mark attendance for its live classes." />
      ) : (
        <div>
          <Table headers={["Programme", "Students", "Classes held", "Classes marked", "Students with attendance", "Average rate", ""]}>
            {items.map((i) => (
              <tr key={i.programme_id}>
                <td className="px-4 py-3 font-medium">{i.title || i.programme_id}</td>
                <td className="px-4 py-3 text-sm">{i.students}</td>
                <td className="px-4 py-3 text-sm">{i.sessions_held}</td>
                <td className="px-4 py-3 text-sm">
                  {i.sessions_marked}
                  <span className="text-muted"> / {i.sessions_held}</span>
                </td>
                <td className="px-4 py-3 text-sm text-muted">{i.students_with_attendance}</td>
                <td className="px-4 py-3">
                  <RateBadge rate={i.average_rate} />
                </td>
                <td className="px-4 py-3 text-right">
                  <Link to={`/admin/programmes/${i.programme_id}?tab=attendance`} className="btn-ghost px-3 py-1.5 text-xs">
                    Open <ArrowRight className="ml-1 inline h-3.5 w-3.5" />
                  </Link>
                </td>
              </tr>
            ))}
          </Table>
        </div>
      )}
    </div>
  );
}
