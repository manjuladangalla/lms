import { useCallback, useEffect, useState } from "react";
import { Award, ClipboardList, Download, FileCheck2, Paperclip } from "lucide-react";
import { api, ApiError, publicFileUrl } from "../../lib/api";
import { downloadFile, type DownloadProgress } from "../../lib/download";
import { toast } from "../../lib/toast";
import type { Batch, Section } from "../../lib/types";
import { Alert, Button, EmptyState, Field, Input, LoadingBlock, Modal, Select, Table } from "../../components/ui";
import DownloadProgressOverlay from "../../components/DownloadProgress";
import SectionMultiSelect from "../../components/SectionMultiSelect";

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
  email?: string;
  phone?: string;
  student_number?: string;
  nic_number?: string | null;
  passport_number?: string | null;
  address?: string | null;
  batch_id?: string | null;
  batch_name?: string | null;
  section_id?: string | null;
  section?: string | null;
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
  const [selected, setSelected] = useState<string[]>([]);
  const [issueDate, setIssueDate] = useState("");
  const [reportOpen, setReportOpen] = useState(false);
  const [reportFields, setReportFields] = useState<Record<string, boolean>>({
    student_name: true,
    initial_name: true,
    registration_no: true,
    address: true,
    city: true,
    district: true,
    country: true,
    phone: true,
    certificate_name: true,
    batch: true,
    section: true,
    joined_date: true,
  });
  const [reportBusy, setReportBusy] = useState(false);
  const [activeDownload, setActiveDownload] = useState<{
    label: string;
    startedAt: number;
    progress: DownloadProgress;
  } | null>(null);
  const [reportFormat, setReportFormat] = useState<"pdf" | "docx">("pdf");
  const [reportOrientation, setReportOrientation] = useState<"landscape" | "portrait">("landscape");
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [batchFilter, setBatchFilter] = useState("");
  const [sectionFilters, setSectionFilters] = useState<string[]>([]);
  const [search, setSearch] = useState("");

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (batchFilter) params.set("batch_id", batchFilter);
      sectionFilters.forEach((id) => params.append("section_ids", id));
      const query = params.toString() ? `?${params.toString()}` : "";
      setData(await api.get<Resp>(`/programmes/${programmeId}/marks${query}`));
      setError("");
    } catch {
      setError("Unable to load the marks sheet");
    }
  }, [programmeId, batchFilter, sectionFilters]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    api.get<Batch[]>("/batches").then(setBatches).catch(() => setBatches([]));
    api.get<Section[]>("/sections").then(setSections).catch(() => setSections([]));
  }, []);

  useEffect(() => {
    // Selections refer to the visible rows — reset them when the filter changes
    setSelected([]);
  }, [batchFilter, sectionFilters.join(","), search]);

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

  const toggleSelected = (id: string) =>
    setSelected((current) =>
      current.includes(id) ? current.filter((x) => x !== id) : [...current, id],
    );

  const issueSelected = async () => {
    if (selected.length === 0) {
      toast.error("Select at least one student first");
      return;
    }
    setIssuing(true);
    try {
      const res = await api.post<{ issued: { cert_no?: string }[]; skipped: { reason?: string }[] }>(
        `/programmes/${programmeId}/certificates/issue`,
        {
          user_ids: selected,
          ...(issueDate ? { completion_date: new Date(`${issueDate}T12:00:00`).toISOString() } : {}),
        },
      );
      if (res.issued.length === 0 && res.skipped.length > 0) {
        toast.error(`Not eligible: ${res.skipped[0].reason || "unknown reason"}`);
      } else {
        toast.success(
          `Issued ${res.issued.length} certificate(s)${res.skipped.length ? ` · ${res.skipped.length} not eligible` : ""}`,
        );
      }
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not issue certificates");
    } finally {
      setIssuing(false);
    }
  };

  const runDownload = async (
    path: string,
    init: { method?: string; body?: unknown },
    filename: string,
    label: string,
  ) => {
    const startedAt = Date.now();
    setActiveDownload({ label, startedAt, progress: { phase: "preparing", received: 0, total: null } });
    try {
      await downloadFile(path, init, filename, (progress) =>
        setActiveDownload({ label, startedAt, progress }),
      );
    } finally {
      setActiveDownload(null);
    }
  };

  const downloadZip = async () => {
    if (selected.length === 0) {
      toast.error("Select at least one student first");
      return;
    }
    try {
      const params = new URLSearchParams();
      selected.forEach((id) => params.append("user_ids", id));
      await runDownload(
        `/programmes/${programmeId}/certificates.zip?${params.toString()}`,
        { method: "GET" },
        `${data?.programme?.slug || "programme"}-certificates.zip`,
        `Downloading ZIP — ${selected.length} student(s)`,
      );
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    }
  };

  const openReport = () => {
    if (selected.length === 0) {
      toast.error("Select at least one student first");
      return;
    }
    setReportFields({ student_name: true, initial_name: true, registration_no: true, address: true, city: true, district: true, country: true, phone: true, certificate_name: true, batch: true, section: true, joined_date: true, exam_date: false, delivery_method: false, courier_provider: false, courier_payment_option: false, courier_contact_number: false, bus_route_number: false, bus_route_name: false, bus_time: false, bus_contact_number: false });
    setReportOpen(true);
  };

  const downloadReport = async () => {
    const fields = Object.entries(reportFields)
      .filter(([, checked]) => checked)
      .map(([key]) => key);
    if (fields.length === 0) {
      toast.error("Tick at least one field to display");
      return;
    }
    setReportBusy(true);
    try {
      await runDownload(
        `/programmes/${programmeId}/report`,
        { body: { user_ids: selected, fields, format: reportFormat, orientation: reportOrientation } },
        `${data?.programme?.slug || "programme"}-report.${reportFormat}`,
        `Generating report — ${selected.length} student(s)`,
      );
      setReportOpen(false);
      toast.success(`Report downloaded for ${selected.length} student(s)`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    } finally {
      setReportBusy(false);
    }
  };

  if (!data) return <LoadingBlock label="Loading marks..." />;

  const modules = data.modules || [];
  const allStudents = data.students || [];
  const term = search.trim().toLowerCase();
  const students = term
    ? allStudents.filter((s) =>
        [s.name, s.email, s.phone, s.student_number, s.nic_number, s.passport_number, s.address, s.batch_name]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(term)),
      )
    : allStudents;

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
            Enter each student’s module assignment and final-exam marks, attach the proof (photo/PDF), tick the
            students you want, then issue or download only those certificates.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <label className="flex items-center gap-2 text-xs font-medium text-muted">
            Issue date (optional)
            <Input
              type="date"
              className="w-40"
              value={issueDate}
              onChange={(e) => setIssueDate(e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button variant="soft" loading={issuing} disabled={selected.length === 0} onClick={issueSelected}>
              <Award className="h-4 w-4" /> Issue for selected ({selected.length})
            </Button>
            <Button variant="ghost" disabled={selected.length === 0} onClick={downloadZip}>
              <Download className="h-4 w-4" /> Download selected (ZIP)
            </Button>
            <Button disabled={selected.length === 0} onClick={openReport}>
              Download report
            </Button>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Input
          className="max-w-xs"
          placeholder="Search name, student no, NIC, passport, address..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <span className="text-sm font-medium text-muted">Filter by batch</span>
        <Select
          value={batchFilter}
          onChange={(e) => setBatchFilter(e.target.value)}
          className="w-64"
        >
          <option value="">All batches</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </Select>
        {batchFilter && (
          <Button variant="ghost" onClick={() => setBatchFilter("")}>
            Clear
          </Button>
        )}
        <span className="text-sm font-medium text-muted">Filter by section</span>
        <SectionMultiSelect
          sections={sections}
          value={sectionFilters}
          onChange={setSectionFilters}
          className="w-52"
        />
        {sectionFilters.length > 0 && (
          <Button variant="ghost" onClick={() => setSectionFilters([])}>
            Clear
          </Button>
        )}
        <span className="text-xs text-muted">
          Showing {students.length} student{students.length === 1 ? "" : "s"}
        </span>
      </div>

      {modules.length === 0 || students.length === 0 ? (
        <EmptyState
          title={students.length === 0 && (batchFilter || sectionFilters.length > 0) ? "No students in this filter" : "Nothing to record yet"}
          subtitle={
            students.length === 0 && (batchFilter || sectionFilters.length > 0)
              ? "Choose another batch/section or clear the filters."
              : "Add modules (with assignments) and enrol students first."
          }
        />
      ) : (
        <>
          <label className="flex items-center gap-2 text-sm text-muted">
            <input
              type="checkbox"
              className="h-4 w-4 accent-primary"
              checked={students.length > 0 && selected.length === students.length}
              onChange={(e) => setSelected(e.target.checked ? students.map((s) => s.id) : [])}
            />
            Select all ({selected.length}/{students.length})
          </label>
          <Table
            headers={[
              "Select",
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
                  <td className="px-3 py-3">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-primary"
                      checked={selected.includes(student.id)}
                      onChange={() => toggleSelected(student.id)}
                      aria-label={`Select ${student.name || "student"}`}
                    />
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{student.name || "—"}</div>
                    <div className="text-xs text-muted">{student.student_number || ""}</div>
                    {student.batch_name && (
                      <div className="text-xs text-muted">{student.batch_name}</div>
                    )}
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
                    {Math.trunc(student.final_grade)}%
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
        </>
      )}

      <p className="text-xs text-muted">
        Proof files are stored with the result. Final result = module assignments counted with the assessment weight and
        the final exam with the exam weight (Programme → Settings).
      </p>

      <Modal open={reportOpen} onClose={() => setReportOpen(false)} title={`Download report — ${selected.length} student(s)`}>
        <p className="mb-3 text-xs text-muted">
          Tick the details to print on each student card. The PDF will contain one bordered card per selected student.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Format" hint="Word (.docx) can be edited after download.">
            <Select value={reportFormat} onChange={(e) => setReportFormat(e.target.value as "pdf" | "docx")}>
              <option value="pdf">PDF</option>
              <option value="docx">Word (.docx) — editable</option>
            </Select>
          </Field>
          <Field label="Orientation" hint="Portrait stacks each student's card one below another.">
            <Select
              value={reportOrientation}
              onChange={(e) => setReportOrientation(e.target.value as "landscape" | "portrait")}
            >
              <option value="landscape">Landscape — 4 cards per page (2 × 2)</option>
              <option value="portrait">Portrait — 2 cards per page (stacked)</option>
            </Select>
          </Field>
        </div>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {[
            ["student_name", "Full name"],
            ["initial_name", "Name with initials"],
            ["registration_no", "Registration No"],
            ["address", "Address"],
            ["city", "City"],
            ["district", "District"],
            ["country", "Country"],
            ["phone", "Telephone number"],
            ["certificate_name", "Certificate name"],
            ["batch", "Batch"],
            ["section", "Section"],
            ["joined_date", "Joined date"],
            ["exam_date", "Exam date & time"],
            ["delivery_method", "Delivery method"],
            ["courier_provider", "Courier provider name"],
            ["courier_payment_option", "Courier payment option"],
            ["courier_contact_number", "Courier contact number"],
            ["bus_route_number", "Bus route number"],
            ["bus_route_name", "Bus route name"],
            ["bus_time", "Bus time"],
            ["bus_contact_number", "Bus contact number"],
          ].map(([key, label]) => (
            <label
              key={key}
              className="flex cursor-pointer items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm hover:bg-surface2/60"
            >
              <input
                type="checkbox"
                className="h-4 w-4 accent-primary"
                checked={Boolean(reportFields[key])}
                onChange={(e) => setReportFields((f) => ({ ...f, [key]: e.target.checked }))}
              />
              {label}
            </label>
          ))}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setReportOpen(false)}>Cancel</Button>
          <Button loading={reportBusy} onClick={downloadReport}>Download report PDF</Button>
        </div>
      </Modal>

      {activeDownload && (
        <DownloadProgressOverlay
          label={activeDownload.label}
          startedAt={activeDownload.startedAt}
          progress={activeDownload.progress}
        />
      )}
    </div>
  );
}

