import { useCallback, useEffect, useState } from "react";
import { ClipboardList } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { toast } from "../../lib/toast";
import { Alert, EmptyState, Input, LoadingBlock, Table } from "../../components/ui";

interface Module {
  id: string;
  title?: string;
  hours?: number | null;
}

interface StudentRow {
  id: string;
  name?: string;
  student_number?: string;
  scores: Record<string, number | null>;
}

interface Resp {
  modules: Module[];
  students: StudentRow[];
}

/**
 * Admin/lecturer entry of module results. Each cell is a percentage (0–100);
 * clearing a cell removes the recorded result.
 */
export default function ProgrammeResults({ programmeId }: { programmeId: string }) {
  const [data, setData] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await api.get<Resp>(`/programmes/${programmeId}/results`));
      setError("");
    } catch {
      setError("Unable to load results");
    }
  }, [programmeId]);

  useEffect(() => {
    load();
  }, [load]);

  const save = async (student: StudentRow, module: Module, key: string, value: string) => {
    const trimmed = value.trim();
    setBusy(key);
    try {
      if (trimmed === "") {
        await api.delete(
          `/programmes/${programmeId}/results?user_id=${encodeURIComponent(student.id)}&subject_id=${encodeURIComponent(module.id)}`
        );
        toast.success(`Result cleared — ${student.name || "student"}`);
      } else {
        const score = Number(trimmed);
        if (!Number.isFinite(score) || score < 0 || score > 100) {
          toast.error("Enter a mark between 0 and 100");
          return;
        }
        await api.put(`/programmes/${programmeId}/results`, {
          user_id: student.id,
          subject_id: module.id,
          score,
        });
        toast.success(`${module.title || "Module"} — ${student.name || "student"}: ${score}%`);
      }
      setDraft((d) => {
        const next = { ...d };
        delete next[key];
        return next;
      });
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save the result");
    } finally {
      setBusy("");
    }
  };

  if (!data) return <LoadingBlock label="Loading results..." />;

  const modules = data.modules || [];
  const students = data.students || [];

  return (
    <div className="space-y-4">
      {error && <Alert type="error">{error}</Alert>}

      <div>
        <h2 className="flex items-center gap-2 font-bold">
          <ClipboardList className="h-4 w-4 text-primary" /> Module results
        </h2>
        <p className="mt-1 text-sm text-muted">
          Enter each student’s mark for a module (0–100). Saved marks count towards the module result, the overall
          grade and the certificate. Leave a cell empty and press Tab/Enter to clear it.
        </p>
      </div>

      {modules.length === 0 || students.length === 0 ? (
        <EmptyState
          title="Nothing to record yet"
          subtitle="Add modules to the curriculum and enrol students first."
        />
      ) : (
        <Table headers={["Student", ...modules.map((m) => m.title || "Module"), ""]}>
          {students.map((student) => (
            <tr key={student.id}>
              <td className="px-4 py-3">
                <div className="font-medium">{student.name || "—"}</div>
                <div className="text-xs text-muted">{student.student_number || ""}</div>
              </td>
              {modules.map((module) => {
                const key = `${student.id}:${module.id}`;
                const value = draft[key] ?? (student.scores[module.id] != null ? String(student.scores[module.id]) : "");
                return (
                  <td key={module.id} className="px-4 py-3">
                    <Input
                      className="w-24 text-center"
                      type="number"
                      min={0}
                      max={100}
                      step={1}
                      placeholder="—"
                      value={value}
                      disabled={busy === key}
                      onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
                      onBlur={(e) => save(student, module, key, e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") (e.target as HTMLInputElement).blur();
                      }}
                    />
                  </td>
                );
              })}
              <td className="px-4 py-3 text-xs text-muted">
                {modules.every((m) => student.scores[m.id] == null) ? "No marks yet" : ""}
              </td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}
