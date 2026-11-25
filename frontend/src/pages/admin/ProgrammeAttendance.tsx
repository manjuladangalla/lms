import { Fragment, useCallback, useEffect, useState } from "react";
import { ClipboardCheck, ListChecks, Undo2, Users } from "lucide-react";
import { api } from "../../lib/api";
import { useRealtime } from "../../lib/realtime";
import type {
  AttendanceSession,
  LiveSession,
  ProgrammeAttendance as AttendanceReport,
} from "../../lib/types";
import { Alert, Card, EmptyState, LoadingBlock, Select, Table } from "../../components/ui";
import { AttendanceStatusBadge, CountsChips, RateBadge } from "../../components/Attendance";

interface Props {
  programmeId: string;
  /** Bump to force a reload (e.g. right after saving a roll call). */
  refreshKey?: number;
  /** Open the class list — attendance is marked there. */
  onMark: (session: LiveSession) => void;
}

const toLiveSession = (s: AttendanceSession): LiveSession => ({
  id: s.id,
  programme_id: "",
  title: s.title || "Live class",
  start_time: s.start_time,
  duration_min: s.duration_min,
  status: s.status,
  lesson_id: s.lesson_id,
});

export default function ProgrammeAttendance({ programmeId, refreshKey = 0, onMark }: Props) {
  const [report, setReport] = useState<AttendanceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<"all" | "taken" | "pending">("all");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setReport(await api.get<AttendanceReport>(`/programmes/${programmeId}/attendance`));
      setError("");
    } catch {
      setError("Unable to load attendance for this course");
    } finally {
      setLoading(false);
    }
  }, [programmeId]);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, refreshKey]);

  useRealtime((event) => {
    if (event === "attendance.changed") load();
  });

  const undo = async (s: AttendanceSession) => {
    if (!window.confirm("Clear the attendance recorded for this class?")) return;
    setBusy(s.id);
    try {
      await api.delete(`/live-sessions/${s.id}/attendance`);
      await load();
    } catch {
      setError("Could not clear attendance for this class");
    } finally {
      setBusy(null);
    }
  };

  if (loading) return <LoadingBlock label="Loading attendance..." />;
  if (!report) return <Alert type="error">{error || "Attendance unavailable"}</Alert>;

  const all = report.sessions || [];
  const sessions = all.filter((s) =>
    filter === "all" ? true : filter === "taken" ? s.attendance_taken : !s.attendance_taken
  );
  const students = report.students || [];
  const average =
    students.length > 0 && students.some((s) => s.rate !== null)
      ? Math.round(
          (students.filter((s) => s.rate !== null).reduce((sum, s) => sum + (s.rate || 0), 0) /
            students.filter((s) => s.rate !== null).length) *
            10
        ) / 10
      : null;

  return (
    <div className="space-y-6">
      {error && <Alert type="error">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Classes marked</p>
          <p className="mt-1 text-2xl font-extrabold">
            {report.sessions_marked}
            <span className="text-base font-semibold text-muted"> / {report.sessions_held_or_marked}</span>
          </p>
          <p className="mt-1 text-xs text-muted">Marked of the classes held</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Students</p>
          <p className="mt-1 text-2xl font-extrabold">{students.length}</p>
          <p className="mt-1 text-xs text-muted">Enrolled in this course</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Average attendance</p>
          <p className="mt-1 text-2xl font-extrabold">{average === null ? "—" : `${average}%`}</p>
          <p className="mt-1 text-xs text-muted">Across students with marked classes</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Rate formula</p>
          <p className="mt-1 text-sm font-semibold">(Present + Late) ÷ Marked</p>
          <p className="mt-1 text-xs text-muted">Excused absences are excluded</p>
        </Card>
      </div>

      {/* ---- Per-class attendance ---- */}
      <div>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 font-bold">
              <ListChecks className="h-4 w-4 text-primary" /> Attendance by class
            </h2>
            <p className="mt-1 text-sm text-muted">
              Open the class list to mark who attended, then expand a class to review it.
            </p>
          </div>
          <Select value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)} className="w-auto">
            <option value="all">All classes ({all.length})</option>
            <option value="taken">Marked ({all.filter((s) => s.attendance_taken).length})</option>
            <option value="pending">Not marked ({all.filter((s) => !s.attendance_taken).length})</option>
          </Select>
        </div>

        {sessions.length === 0 ? (
          <EmptyState
            title={all.length === 0 ? "No classes here yet" : "No classes match this filter"}
            subtitle={
              all.length === 0
                ? "Create a live class from the Live Classes tab, then mark attendance for it."
                : "Switch the filter above to see other classes."
            }
          />
        ) : (
          <Table headers={["Class", "When", "Attendance", "Rate", "Actions"]}>
            {sessions.map((s) => (
              <Fragment key={s.id}>
                <tr>
                  <td className="px-4 py-3">
                    <button
                      className="text-left font-medium hover:text-primary"
                      onClick={() => setExpanded(expanded === s.id ? null : s.id)}
                    >
                      {s.title || "Live class"}
                      {s.attendance_taken && <span className="ml-2 text-xs font-normal text-muted">✓ marked</span>}
                    </button>
                    <div className="text-xs text-muted">
                      {s.attendance_marked_by_name ? `Marked by ${s.attendance_marked_by_name}` : ""}
                      {s.attendance_marked_at
                        ? ` · ${new Date(s.attendance_marked_at).toLocaleString()}`
                        : ""}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-sm text-muted">
                    {s.start_time ? new Date(s.start_time).toLocaleString() : "—"}
                    {s.duration_min ? ` · ${s.duration_min}m` : ""}
                    {!s.is_past && s.attendance_taken ? (
                      <span className="ml-1 text-xs">(upcoming)</span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">
                    {s.attendance_taken ? <CountsChips counts={s.counts} /> : <span className="text-xs text-muted">Not marked</span>}
                  </td>
                  <td className="px-4 py-3">
                    <RateBadge rate={s.rate} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-2">
                      <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => onMark(toLiveSession(s))}>
                        <ClipboardCheck className="mr-1 inline h-3.5 w-3.5" />
                        {s.attendance_taken ? "Edit" : "Mark"}
                      </button>
                      {s.attendance_taken && (
                        <button
                          className="btn-ghost px-3 py-1.5 text-xs"
                          disabled={busy === s.id}
                          onClick={() => undo(s)}
                        >
                          <Undo2 className="mr-1 inline h-3.5 w-3.5" /> Clear
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
                {expanded === s.id && (
                  <tr>
                    <td colSpan={5} className="bg-surface2/50 px-4 py-4">
                      {!s.attendance_taken || s.records.length === 0 ? (
                        <p className="text-sm text-muted">Attendance has not been taken for this class.</p>
                      ) : (
                        <div className="space-y-2">
                          {s.records.map((r) => (
                            <div key={r.user_id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                              <span>
                                <span className="font-medium">{r.name || r.user_id}</span>
                                {r.student_number ? (
                                  <span className="ml-2 text-xs text-muted">{r.student_number}</span>
                                ) : null}
                                {r.email ? <span className="ml-2 text-xs text-muted">{r.email}</span> : null}
                              </span>
                              <span className="flex items-center gap-2">
                                {r.note ? <span className="text-xs text-muted">{r.note}</span> : null}
                                <AttendanceStatusBadge status={r.status} />
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </Table>
        )}
      </div>

      {/* ---- Per-student rate ---- */}
      <div>
        <div className="mb-4">
          <h2 className="flex items-center gap-2 font-bold">
            <Users className="h-4 w-4 text-primary" /> Attendance rate by student
          </h2>
          <p className="mt-1 text-sm text-muted">
            Rate = (present + late) ÷ classes marked for that student. Excused absences are excluded from the
            calculation.
          </p>
        </div>
        {students.length === 0 ? (
          <EmptyState title="No students enrolled yet" />
        ) : (
          <Table headers={["Student", "Present", "Late", "Absent", "Excused", "Classes marked", "Rate"]}>
            {students.map((st) => (
              <tr key={st.user_id}>
                <td className="px-4 py-3">
                  <div className="font-medium">{st.name || st.user_id}</div>
                  <div className="text-xs text-muted">
                    {st.student_number ? `${st.student_number} · ` : ""}
                    {st.email}
                  </div>
                </td>
                <td className="px-4 py-3 text-sm">{st.counts.present}</td>
                <td className="px-4 py-3 text-sm">{st.counts.late}</td>
                <td className="px-4 py-3 text-sm">{st.counts.absent}</td>
                <td className="px-4 py-3 text-sm">{st.counts.excused}</td>
                <td className="px-4 py-3 text-sm text-muted">
                  {st.counts.marked} of {report.sessions_marked}
                </td>
                <td className="px-4 py-3">
                  <RateBadge rate={st.rate} />
                </td>
              </tr>
            ))}
          </Table>
        )}
      </div>
    </div>
  );
}
