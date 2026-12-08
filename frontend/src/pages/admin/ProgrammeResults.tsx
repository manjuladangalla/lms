import { useCallback, useEffect, useState } from "react";
import { Award, ClipboardList, Download, FileCheck2, Paperclip } from "lucide-react";
import { api, ApiError, API_BASE, publicFileUrl, tokenStore } from "../../lib/api";
import { toast } from "../../lib/toast";
import { Alert, Button, EmptyState, Input, LoadingBlock, Table } from "../../components/ui";

interface ModuleCell {
  subject_id: string;
  title?: string;
  hours?: number | null;
  assignment_id?: string | null;
  max_marks: number;
  score?: number | null;
  file_url?: string | null;
}

interface FinalCell {
  exam_id?: string | null;
  max_marks: number;
  pass_marks: number;
  score?: number | null;
  file_url?: string | null;
}

interface StudentRow {
  id: string;
  name?: string;
  student_number?: string;
  modules: ModuleCell[];
  final_exam: FinalCell;
  module_grades: { module: string; hours?: number | null; grade: number | null }[];
  final_grade: number;
  pass_percent: number;
  passed: boolean;
  certificate: { id: string; cert_no?: string; status?: string; pdf_url?: string | null } | null;
}

interface Resp {
  programme: { id: string; title?: string; slug?: string };
  modules: { id: string; title?: string; hours?: number | null }[];
  final_exam: { id: string; title?: string; total_marks?: number; pass_marks?: number } | null;
  students: StudentRow[];
}

/**
 * Marks sheet for a programme: per-module assignment marks, final-exam marks,
 * proof uploads, computed result and certificate issue/download.
 */
export default function ProgrammeResults({ programmeId }: { programmeId: string }) {
  const [data, setData] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [issuing, setIssuing] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.get<Resp>(`/programmes/${programmeId}/marks`));
      setError("");
    } catch {
      setError("Unable to load the marks sheet");
    }
  }, [programmeId]);

  useEffect(() => {
    load();
  }, [load]);

  const saveModule = async (student: StudentRow, module: ModuleCell, key: string, raw: string) => {
    if (!module.assignment_id) {
      toast.error("Create an assignment for this module first");
      return;
    }
    setBusy(key);
    try {
      if (!raw.trim()) {
        await api.delete(`/assignments/${module.assignment_id}/results/${student.id}`);
        toast.success("Mark cleared");
      } else {
        const score = Number(raw);
        if (!Number.isFinite(score) || score < 0 || score > module.max_marks) {
          toast.error(`Enter a mark between 0 and ${module.max_marks}`);
          return;
        }
        await api.post(`/assignments/${module.assignment_id}/results`, {
          user_id: student.id,
          score,
          file_url: module.file_url || null,
        });
        toast.success(`${module.title || "Module"} — ${student.name || "student"}: ${score}`);
      }
      setDraft((d) => {
        const next = { ...d };
        delete next[key];
        return next;
      });
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save the mark");
    } finally {
      setBusy("");
    }
  };

  const saveFinal = async (student: StudentRow, key: string, raw: string) => {
    const examId = student.final_exam.exam_id;
    if (!examId) {
      toast.error("Create a final exam for this programme first");
      return;
    }
    setBusy(key);
    try {
      if (!raw.trim()) {
        await api.delete(`/exams/${examId}/results/${student.id}`);
        toast.success("Final exam mark cleared");
      } else {
        const score = Number(raw);
        if (!Number.isFinite(score) || score < 0 || score > student.final_exam.max_marks) {
          toast.error(`Enter a mark between 0 and ${student.final_exam.max_marks}`);
          return;
        }
        await api.post(`/exams/${examId}/results`, {
          user_id: student.id,
          score,
          file_url: student.final_exam.file_url || null,
        });
        toast.success(`Final exam — ${student.name || "student"}: ${score}`);
      }
      setDraft((d) => {
        const next = { ...d };
        delete next[key];
        return next;
      });
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save the final exam mark");
    } finally {
      setBusy("");
    }
  };

  const uploadProof = async (
    student: StudentRow,
    target: { kind: "module"; module: ModuleCell } | { kind: "final" },
    file: File
  ) => {
    const key =
      target.kind === "module" ? `${student.id}:${target.module.subject_id}:proof` : `${student.id}:final:proof`;
    const scoreKey = target.kind === "module" ? `${student.id}:${target.module.subject_id}` : `${student.id}:final`;
    const raw = draft[scoreKey] ?? String(
      target.kind === "module" ? student.modules.find((m) => m.subject_id === target.module.subject_id)?.score ?? "" : student.final_exam.score ?? ""
    );
    if (!raw.trim()) {
      toast.error("Enter the mark first, then attach the proof");
      return;
    }
    setBusy(key);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("prefix", "results/proof");
      const uploaded = await api.upload<{ url: string }>("/upload", fd);
      if (target.kind === "module" && target.module.assignment_id) {
        await api.post(`/assignments/${target.module.assignment_id}/results`, {
          user_id: student.id,
          score: Number(raw),
          file_url: uploaded.url,
        });
      } else if (target.kind === "final" && student.final_exam.exam_id) {
        await api.post(`/exams/${student.final_exam.exam_id}/results`, {
          user_id: student.id,
          score: Number(raw),
          file_url: uploaded.url,
        });
      }
      toast.success("Proof uploaded");
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setBusy("");
    }
  };

  const issueAll = async () => {
    setIssuing(true);
    try {
      const res = await api.post<{ issued: { cert_no?: string }[]; skipped: { reason?: string }[] }>(
        `/programmes/${programmeId}/certificates/issue`
      );
      toast.success(`Issued ${res.issued.length} certificate(s)${res.skipped.length ? ` · ${res.skipped.length} not eligible` : ""}`);
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not issue certificates");
    } finally {
      setIssuing(false);
    }
  };

  const downloadZip = async () => {
    try {
      const res = await fetch(`${API_BASE}/programmes/${programmeId}/certificates.zip`, {
        headers: tokenStore.access ? { Authorization: `Bearer ${tokenStore.access}` } : {},
      });
      if (!res.ok) throw new Error("Download failed");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${data?.programme?.slug || "programme"}-certificates.zip`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    }
  };

  if (!data) return <LoadingBlock label="Loading marks..." />;

  const modules = data.modules || [];
  const students = data.students || [];

  const cellEditor = (student: StudentRow, module: ModuleCell) => {
    const scoreKey = `${student.id}:${module.subject_id}`;
    const value = draft[scoreKey] ?? (module.score != null ? String(module.score) : "");
    const proof = module.file_url;
    return (
      <div className="flex items-center gap-1">
        <Input
          className="w-20 text-center"
          type="number"
          min={0}
          max={module.max_marks}
          value={value}
          disabled={!module.assignment_id || busy === scoreKey}
          onChange={(e) => setDraft((d) => ({ ...d, [scoreKey]: e.target.value }))}
          onBlur={(e) => saveModule(student, module, scoreKey, e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          }}
        />
        <label
          className={`cursor-pointer text-muted hover:text-primary ${!module.assignment_id || busy ? "pointer-events-none opacity-40" : ""}`}
          title={proof ? "Replace proof" : "Attach proof (photo/PDF)"}
        >
          <Paperclip className="h-4 w-4" />
          <input
            type="file"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) uploadProof(student, { kind: "module", module }, f);
              e.target.value = "";
            }}
          />
        </label>
        {proof && (
          <a href={publicFileUrl(proof) || "#"} target="_blank" rel="noreferrer" title="View proof" className="text-success">
            <FileCheck2 className="h-4 w-4" />
          </a>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {error && <Alert type="error">{error}</Alert>}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 font-bold">
            <ClipboardList className="h-4 w-4 text-primary" /> Marks &amp; certificates
          </h2>
          <p className="mt-1 text-sm text-muted">
            Enter each student’s module assignment and final-exam marks, attach the proof (photo/PDF), then issue
            certificates for everyone who passed.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="soft" loading={issuing} onClick={issueAll}>
            <Award className="h-4 w-4" /> Issue certificates for passed
          </Button>
          <Button variant="ghost" onClick={downloadZip}>
            <Download className="h-4 w-4" /> Download all (ZIP)
          </Button>
        </div>
      </div>

      {modules.length === 0 || students.length === 0 ? (
        <EmptyState
          title="Nothing to record yet"
          subtitle="Add modules (with assignments) and enrol students first."
        />
      ) : (
        <Table
          headers={[
            "Student",
            ...modules.map((m) => m.title || "Module"),
            data.final_exam ? data.final_exam.title || "Final exam" : "Final exam",
            "Final result",
            "Certificate",
          ]}
        >
          {students.map((student) => {
            const finalKey = `${student.id}:final`;
            const finalValue =
              draft[finalKey] ?? (student.final_exam.score != null ? String(student.final_exam.score) : "");
            return (
              <tr key={student.id}>
                <td className="px-4 py-3">
                  <div className="font-medium">{student.name || "—"}</div>
                  <div className="text-xs text-muted">{student.student_number || ""}</div>
                </td>
                {student.modules.map((module) => (
                  <td key={module.subject_id} className="px-4 py-3">
                    {cellEditor(student, module)}
                  </td>
                ))}
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1">
                    <Input
                      className="w-20 text-center"
                      type="number"
                      min={0}
                      max={student.final_exam.max_marks}
                      value={finalValue}
                      disabled={!student.final_exam.exam_id || busy === finalKey}
                      onChange={(e) => setDraft((d) => ({ ...d, [finalKey]: e.target.value }))}
                      onBlur={(e) => saveFinal(student, finalKey, e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") (e.target as HTMLInputElement).blur();
                      }}
                    />
                    <label
                      className={`cursor-pointer text-muted hover:text-primary ${!student.final_exam.exam_id || busy ? "pointer-events-none opacity-40" : ""}`}
                      title={student.final_exam.file_url ? "Replace proof" : "Attach proof"}
                    >
                      <Paperclip className="h-4 w-4" />
                      <input
                        type="file"
                        hidden
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) uploadProof(student, { kind: "final" }, f);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    {student.final_exam.file_url && (
                      <a
                        href={publicFileUrl(student.final_exam.file_url) || "#"}
                        target="_blank"
                        rel="noreferrer"
                        title="View proof"
                        className="text-success"
                      >
                        <FileCheck2 className="h-4 w-4" />
                      </a>
                    )}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <div className={`font-semibold ${student.passed ? "text-success" : "text-danger"}`}>
                    {student.final_grade}%
                  </div>
                  <div className="text-xs text-muted">
                    {student.passed ? "Passed" : "Below"} {student.pass_percent}%
                  </div>
                </td>
                <td className="px-4 py-3">
                  {student.certificate ? (
                    <div className="space-y-1">
                      <div className="text-xs font-semibold text-success">{student.certificate.cert_no}</div>
                      {student.certificate.pdf_url && (
                        <a
                          href={publicFileUrl(student.certificate.pdf_url) || "#"}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                        >
                          <Download className="h-3 w-3" /> PDF
                        </a>
                      )}
                    </div>
                  ) : student.passed ? (
                    <span className="text-xs text-warning">Ready to issue</span>
                  ) : (
                    <span className="text-xs text-muted">Not passed</span>
                  )}
                </td>
              </tr>
            );
          })}
        </Table>
      )}

      <p className="text-xs text-muted">
        Proof files are stored with the result. Final result = module assignments counted with the assessment weight and
        the final exam with the exam weight (Programme → Settings).
      </p>
    </div>
  );
}

