import { useEffect, useRef, useState } from "react";
import { api, ApiError, API_BASE, publicFileUrl, tokenStore } from "../../lib/api";
import { downloadFile, type DownloadProgress } from "../../lib/download";
import type { Batch, CertField, CertificateTemplate, Paged, Certificate, Section } from "../../lib/types";
import { useAuth } from "../../store/auth";
import { Alert, Badge, Button, Field, Input, LoadingBlock, Modal, Pagination, Select, Table } from "../../components/ui";
import SectionMultiSelect from "../../components/SectionMultiSelect";
import DownloadProgressOverlay from "../../components/DownloadProgress";
import { toast } from "../../lib/toast";
import { UserPicker, type PickerUser } from "../../components/UserPicker";

/** A course the student finished that has no certificate yet. */
type Candidate = {
  id: string;
  title: string;
  type?: string | null;
  progress_percent?: number;
  completed_at?: string | null;
};

type StudentHit = { id: string; name: string; email: string; student_number?: string | null };

const toDateInput = (value?: string | null) => {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const fromDateInput = (value: string) => (value ? new Date(`${value}T12:00:00`).toISOString() : null);

const FIELD_LABELS: Record<string, string> = {
  heading: "Heading",
  institute_name: "Institute name",
  student_name: "Student name",
  programme_name: "Programme / course",
  completion_date: "Completion date",
  final_grade: "Final grade",
  cert_no: "Certificate no",
  issuer: "Authorised by",
  qr: "QR code",
};

const SAMPLE_VALUES: Record<string, string> = {
  heading: "CERTIFICATE OF COMPLETION",
  institute_name: "Sample Institute",
  student_name: "John Doe",
  programme_name: "Web Development Bootcamp",
  completion_date: "Completion Date: 01 January 2026",
  final_grade: "Final Grade: 90%",
  cert_no: "Certificate No: LMS-2026-000001",
  issuer: "Authorized by: Sample Institute",
};

type Tab = "list" | "template";

export default function AdminCertificates() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [tab, setTab] = useState<Tab>("list");

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Certificates</h1>
          <p className="text-sm text-muted">
            Issue QR-verified certificates — system PDF or pre-printed fill-in layout.
          </p>
        </div>
      </div>

      <div className="mb-5 flex gap-1 border-b border-border">
        <button
          className={`px-4 py-2 text-sm font-semibold ${tab === "list" ? "border-b-2 border-primary text-primary" : "text-muted hover:text-ink"}`}
          onClick={() => setTab("list")}
        >
          Certificates
        </button>
        <button
          className={`px-4 py-2 text-sm font-semibold ${tab === "template" ? "border-b-2 border-primary text-primary" : "text-muted hover:text-ink"}`}
          onClick={() => setTab("template")}
        >
          Print template{!isAdmin ? " (view only)" : ""}
        </button>
      </div>

      {tab === "list" ? <CertificatesList /> : <TemplateDesigner readOnly={!isAdmin} />}
    </div>
  );
}

/* ---------------- List + actions ---------------- */

function CertificatesList() {
  const [data, setData] = useState<Paged<Certificate> | null>(null);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [batchFilter, setBatchFilter] = useState("");
  const [sectionFilters, setSectionFilters] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<PickerUser | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [optionsLoading, setOptionsLoading] = useState(false);
  const [selectedProg, setSelectedProg] = useState("");
  const [eligibility, setEligibility] = useState<{ eligible: boolean; reason: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [issueDate, setIssueDate] = useState("");
  const [editing, setEditing] = useState<Certificate | null>(null);
  const [editValues, setEditValues] = useState<Record<string, string>>({});
  const [editIssueDate, setEditIssueDate] = useState("");
  const [editBusy, setEditBusy] = useState(false);
  const [editError, setEditError] = useState("");
  const [dateEditing, setDateEditing] = useState<Certificate | null>(null);
  const [dateValue, setDateValue] = useState("");
  const [dateBusy, setDateBusy] = useState(false);
  const [dateError, setDateError] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [activeDownload, setActiveDownload] = useState<{
    label: string;
    startedAt: number;
    progress: DownloadProgress;
  } | null>(null);
  const [bulkDateOpen, setBulkDateOpen] = useState(false);
  const [bulkDateValue, setBulkDateValue] = useState("");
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
  const [reportFormat, setReportFormat] = useState<"pdf" | "docx">("pdf");
  const [reportOrientation, setReportOrientation] = useState<"landscape" | "portrait">("landscape");

  const load = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), size: "100" });
      if (q) params.set("q", q);
      if (batchFilter) params.set("batch_id", batchFilter);
      sectionFilters.forEach((id) => params.append("section_ids", id));
      setData(await api.get<Paged<Certificate>>(`/certificates?${params.toString()}`));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [q, page, batchFilter, sectionFilters]);

  useEffect(() => {
    api.get<Batch[]>("/batches").then(setBatches).catch(() => setBatches([]));
    api.get<Section[]>("/sections").then(setSections).catch(() => setSections([]));
  }, []);

  const openIssue = async () => {
    setPicked(null);
    setSelectedProg("");
    setCandidates([]);
    setEligibility(null);
    setError("");
    setIssueDate("");
    setOpen(true);
  };

  const onSelectUser = async (uid: string) => {
    setSelectedProg("");
    setCandidates([]);
    setOptionsLoading(true);
    try {
      // Completed courses of this student that have no certificate yet
      const r = await api.get<{ student: StudentHit; items: Candidate[] }>(
        `/certificates/issue-options/${uid}`
      );
      setCandidates(r.items);
    } catch {
      setCandidates([]);
    } finally {
      setOptionsLoading(false);
    }
  };

  const onPick = (u: PickerUser | null) => {
    setPicked(u);
    setEligibility(null);
    if (u) onSelectUser(u.id);
    else {
      setSelectedProg("");
      setCandidates([]);
    }
  };

  const selectedUser = picked?.id || "";

  const onSelectProgramme = async (pid: string) => {
    setSelectedProg(pid);
    if (selectedUser && pid) {
      try {
        const r = await api.get<{ eligible: boolean; reason: string }>(
          `/certificates/eligibility/${pid}?user_id=${selectedUser}`
        );
        setEligibility(r);
      } catch {
        setEligibility({ eligible: false, reason: "Check failed" });
      }
    }
  };

  const issue = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post("/certificates", {
        user_id: selectedUser,
        programme_id: selectedProg,
        ...(issueDate ? { completion_date: fromDateInput(issueDate) } : {}),
      });
      setOpen(false);
      setPicked(null);
      setSelectedProg("");
      setCandidates([]);
      setEligibility(null);
      setIssueDate("");
      await load();
      toast.success("Certificate issued");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Issue failed";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (id: string) => {
    if (!confirm("Revoke this certificate?")) return;
    try {
      await api.post(`/certificates/${id}/revoke`);
      await load();
      toast.success("Certificate revoked");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Revoke failed");
    }
  };

  const activate = async (id: string) => {
    if (!confirm("Activate this certificate again?")) return;
    try {
      await api.post(`/certificates/${id}/activate`);
      await load();
      toast.success("Certificate activated");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Activate failed");
    }
  };

  const downloadTranscript = async (c: Certificate) => {
    try {
      const res = await fetch(`${API_BASE}/certificates/${c.id}/transcript`, {
        headers: tokenStore.access ? { Authorization: `Bearer ${tokenStore.access}` } : {},
      });
      if (!res.ok) throw new Error("Download failed");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${c.cert_no.replace(/\//g, "-")}-transcript.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not download transcript");
    }
  };

  const regenerate = async (id: string) => {
    try {
      await api.post(`/certificates/${id}/regenerate`, { mode: "all" });
      await load();
      toast.success("Certificate PDFs regenerated");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Regenerate failed");
    }
  };

  const openEdit = (c: Certificate) => {
    setEditing(c);
    setEditError("");
    setEditIssueDate(toDateInput(c.completion_date));
    setEditValues({
      student_name: c.print_values?.student_name || c.student_name,
      programme_name: c.print_values?.programme_name || c.programme_name,
      final_grade: c.print_values?.final_grade || "",
      issuer: c.print_values?.issuer || "",
      heading: c.print_values?.heading || "",
      institute_name: c.print_values?.institute_name || "",
      cert_no: c.print_values?.cert_no || "",
    });
  };

  const saveEdit = async (regenerateToo: boolean) => {
    if (!editing) return;
    setEditBusy(true);
    setEditError("");
    try {
      // Blank fields clear their override (fall back to the issued values)
      const payload: Record<string, string> = {};
      for (const [k, v] of Object.entries(editValues)) {
        const isDefaulted =
          (k === "student_name" && v === editing.student_name) ||
          (k === "programme_name" && v === editing.programme_name);
        payload[k] = isDefaulted ? "" : v;
      }
      // The real issue date drives the printed date now — clear any old text override
      payload["completion_date"] = "";
      await api.put(`/certificates/${editing.id}`, {
        print_values: payload,
        ...(editIssueDate ? { completion_date: fromDateInput(editIssueDate) } : {}),
      });
      if (regenerateToo) await api.post(`/certificates/${editing.id}/regenerate`, { mode: "all" });
      setEditing(null);
      await load();
      toast.success("Certificate values saved");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Save failed";
      setEditError(message);
      toast.error(message);
    } finally {
      setEditBusy(false);
    }
  };

  const openIssueDate = (c: Certificate) => {
    setDateEditing(c);
    setDateValue(toDateInput(c.completion_date));
    setDateError("");
  };

  const saveIssueDate = async () => {
    if (!dateEditing) return;
    if (!dateValue) {
      setDateError("Choose an issue date first");
      return;
    }
    setDateBusy(true);
    setDateError("");
    try {
      await api.put(`/certificates/${dateEditing.id}`, {
        print_values: { completion_date: "" },
        completion_date: fromDateInput(dateValue),
      });
      await api.post(`/certificates/${dateEditing.id}/regenerate`, { mode: "all" });
      setDateEditing(null);
      await load();
      toast.success("Issue date updated and PDFs regenerated");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Update failed";
      setDateError(message);
      toast.error(message);
    } finally {
      setDateBusy(false);
    }
  };

  const toggleSelected = (id: string) =>
    setSelected((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));

  const pageIds = (data?.items || []).map((c) => c.id);
  const allSelected = pageIds.length > 0 && pageIds.every((id) => selected.includes(id));

  const toggleAll = () =>
    setSelected((current) =>
      allSelected ? current.filter((id) => !pageIds.includes(id)) : Array.from(new Set([...current, ...pageIds])),
    );

  const postDownload = async (path: string, body: unknown, filename: string, label: string) => {
    const startedAt = Date.now();
    setActiveDownload({ label, startedAt, progress: { phase: "preparing", received: 0, total: null } });
    try {
      await downloadFile(path, { body }, filename, (progress) =>
        setActiveDownload({ label, startedAt, progress }),
      );
    } finally {
      setActiveDownload(null);
    }
  };

  const requireSelection = () => {
    if (selected.length === 0) {
      toast.error("Select at least one certificate first");
      return false;
    }
    return true;
  };

  const downloadSelected = async () => {
    if (!requireSelection()) return;
    setBulkBusy(true);
    try {
      await postDownload(
        "/certificates/bulk-download",
        { cert_ids: selected },
        "selected-certificates.zip",
        `Downloading ZIP — ${selected.length} certificate(s)`,
      );
      toast.success(`Downloaded ${selected.length} certificate(s)`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBulkBusy(false);
    }
  };

  const regenerateSelected = async () => {
    if (!requireSelection()) return;
    setBulkBusy(true);
    try {
      const res = await api.post<{ regenerated: number; errors?: string[] }>(
        "/certificates/bulk-regenerate",
        { cert_ids: selected },
      );
      await load();
      toast.success(`Regenerated ${res.regenerated} certificate(s)`);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Regenerate failed");
    } finally {
      setBulkBusy(false);
    }
  };

  const openBulkDate = () => {
    if (!requireSelection()) return;
    setBulkDateValue(toDateInput(new Date().toISOString()));
    setBulkDateOpen(true);
  };

  const applyBulkDate = async () => {
    if (!bulkDateValue) {
      toast.error("Choose an issue date");
      return;
    }
    setBulkBusy(true);
    try {
      const res = await api.post<{ updated: number; errors?: string[] }>(
        "/certificates/bulk-issue-date",
        { cert_ids: selected, completion_date: fromDateInput(bulkDateValue) },
      );
      setBulkDateOpen(false);
      await load();
      toast.success(`Issue date updated on ${res.updated} certificate(s)`);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Update failed");
    } finally {
      setBulkBusy(false);
    }
  };

  const openReport = () => {
    if (!requireSelection()) return;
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
    setBulkBusy(true);
    try {
      await postDownload(
        "/certificates/report",
        { cert_ids: selected, fields, format: reportFormat, orientation: reportOrientation },
        `selected-certificates-report.${reportFormat}`,
        `Generating report — ${selected.length} certificate(s)`,
      );
      setReportOpen(false);
      toast.success(`Report downloaded for ${selected.length} certificate(s)`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBulkBusy(false);
    }
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-1 flex-nowrap items-center gap-2 overflow-x-auto">
          <Input className="min-w-0 max-w-sm flex-1" placeholder="Search cert no, name, NIC, passport, address..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          <Select
            className="w-44 shrink-0"
            value={batchFilter}
            onChange={(e) => { setBatchFilter(e.target.value); setPage(1); }}
          >
            <option value="">All batches</option>
            {batches.map((b) => (
              <option key={b.id} value={b.id}>{b.name}</option>
            ))}
          </Select>
          <SectionMultiSelect
            sections={sections}
            value={sectionFilters}
            onChange={(ids) => { setSectionFilters(ids); setPage(1); }}
            className="w-44 shrink-0"
          />
        </div>
        <Button onClick={openIssue}>Issue Certificate</Button>
      </div>

      {loading ? (
        <LoadingBlock />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-border bg-surface2/40 px-3 py-2">
            <label className="flex items-center gap-2 text-sm text-muted">
              <input
                type="checkbox"
                className="h-4 w-4 accent-primary"
                checked={allSelected}
                onChange={toggleAll}
              />
              Select all ({selected.length} selected)
            </label>
            <div className="ml-auto flex flex-wrap gap-2">
              <Button variant="ghost" disabled={selected.length === 0 || bulkBusy} onClick={downloadSelected}>
                Download selected (ZIP)
              </Button>
              <Button variant="ghost" disabled={selected.length === 0 || bulkBusy} onClick={regenerateSelected}>
                Regenerate selected
              </Button>
              <Button variant="ghost" disabled={selected.length === 0 || bulkBusy} onClick={openBulkDate}>
                Change issue date
              </Button>
              <Button variant="soft" disabled={selected.length === 0 || bulkBusy} onClick={openReport}>
                Download report
              </Button>
            </div>
          </div>
          <Table headers={["Select", "Certificate No", "Student", "Programme", "Grade", "Completed", "Status", "Actions"]}>
            {(data?.items || []).map((c) => (
              <tr key={c.id} className="hover:bg-surface2/50">
                <td className="px-3 py-3">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-primary"
                    checked={selected.includes(c.id)}
                    onChange={() => toggleSelected(c.id)}
                    aria-label={`Select ${c.cert_no}`}
                  />
                </td>
                <td className="px-4 py-3 font-mono text-sm font-semibold">{c.cert_no}</td>
                <td className="px-4 py-3">
                  {c.print_values?.student_name || c.student_name}
                  {c.student_number && (
                    <span className="ml-2 font-mono text-[11px] text-muted">{c.student_number}</span>
                  )}
                </td>
                <td className="px-4 py-3">{c.print_values?.programme_name || c.programme_name}</td>
                <td className="px-4 py-3 font-semibold">{c.final_grade != null ? `${Math.trunc(c.final_grade)}%` : "—"}</td>
                <td className="px-4 py-3 text-muted">
                  {c.completion_date ? new Date(c.completion_date).toLocaleDateString() : "—"}
                </td>
                <td className="px-4 py-3"><Badge status={c.status} /></td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-2">
                    <a href={`/verify?cert_no=${encodeURIComponent(c.cert_no)}`} target="_blank" rel="noreferrer" className="btn-ghost px-3 py-1.5 text-xs">
                      Verify
                    </a>
                    {c.pdf_url && (
                      <a href={publicFileUrl(c.pdf_url) || "#"} target="_blank" rel="noreferrer" className="btn-ghost px-3 py-1.5 text-xs">
                        PDF
                      </a>
                    )}
                    {c.print_pdf_url && (
                      <a href={publicFileUrl(c.print_pdf_url) || "#"} target="_blank" rel="noreferrer" className="btn-ghost px-3 py-1.5 text-xs">
                        Print
                      </a>
                    )}
                    <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => downloadTranscript(c)}>
                      Transcript
                    </button>
                    <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => openIssueDate(c)}>
                      Issue date
                    </button>
                    <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => openEdit(c)}>
                      Edit details
                    </button>
                    <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => regenerate(c.id)}>
                      Regenerate
                    </button>
                    {c.status === "issued" && (
                      <button className="btn-danger px-3 py-1.5 text-xs" onClick={() => revoke(c.id)}>
                        Revoke
                      </button>
                    )}
                    {c.status === "revoked" && (
                      <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => activate(c.id)}>
                        Activate
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
          <Pagination page={data?.page || 1} total={data?.total || 0} size={data?.size || 100} onPage={setPage} />
        </>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title="Issue Certificate">
        {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}
        <div className="space-y-4">
          <Field label="Search student" hint="Search by name, NIC, passport or student number.">
            <UserPicker
              value={picked}
              onChange={onPick}
              placeholder="e.g. Kamal, 199012345678 or STU-00001"
              autoFocus
            />
          </Field>

          {!selectedUser && (
            <p className="rounded-xl bg-surface2 p-3 text-sm text-muted">
              Select a student first — only their completed courses will be offered below.
            </p>
          )}

          {selectedUser && (
            <Field label="Course (completed, no certificate yet)">
              {optionsLoading ? (
                <LoadingBlock label="Loading courses..." />
              ) : candidates.length === 0 ? (
                <Alert type="warning">
                  This student has no completed course awaiting a certificate. Certificates appear here
                  once the course is 100% complete.
                </Alert>
              ) : (
                <>
                  <select
                    className="input"
                    value={selectedProg}
                    onChange={(e) => onSelectProgramme(e.target.value)}
                  >
                    <option value="">Select course...</option>
                    {candidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title}
                      </option>
                    ))}
                  </select>
                  {selectedProg &&
                    (() => {
                      const c = candidates.find((x) => x.id === selectedProg);
                      if (!c) return null;
                      return (
                        <p className="mt-1.5 text-xs text-muted">
                          Completed {c.completed_at ? new Date(c.completed_at).toLocaleDateString() : "—"}
                          {typeof c.progress_percent === "number" ? ` · ${c.progress_percent}% progress` : ""}
                        </p>
                      );
                    })()}
                </>
              )}
            </Field>
          )}

          {eligibility && (
            <Alert type={eligibility.eligible ? "success" : "warning"}>
              {eligibility.reason}
            </Alert>
          )}

          <Field label="Issue date" hint="Optional — defaults to today. This date is printed on the certificate.">
            <Input type="date" value={issueDate} onChange={(e) => setIssueDate(e.target.value)} />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button loading={busy} disabled={!selectedUser || !selectedProg} onClick={issue}>
            Issue
          </Button>
        </div>
      </Modal>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing ? `Edit details — ${editing.cert_no}` : ""}>
        {editError && <div className="mb-4"><Alert type="error">{editError}</Alert></div>}
        <p className="mb-3 text-xs text-muted">
          These values are filled into the pre-printed certificate. Leave a field empty to use the issued
          value, or type custom text. Save then regenerate the PDFs.
        </p>
        <Field label="Issue date" hint="Date printed on the certificate. Save & regenerate PDFs to apply.">
          <Input type="date" value={editIssueDate} onChange={(e) => setEditIssueDate(e.target.value)} />
        </Field>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {[
            ["student_name", "Student name"],
            ["programme_name", "Programme / course"],
            ["final_grade", "Final grade text"],
            ["institute_name", "Institute name"],
            ["heading", "Heading"],
            ["cert_no", "Certificate no text"],
            ["issuer", "Authorised by"],
          ].map(([key, label]) => (
            <Field key={key} label={label as string}>
              <Input
                value={editValues[key] || ""}
                placeholder={key === "student_name" ? editing?.student_name : key === "programme_name" ? editing?.programme_name : "default"}
                onChange={(e) => setEditValues((v) => ({ ...v, [key]: e.target.value }))}
              />
            </Field>
          ))}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
          <Button variant="soft" loading={editBusy} disabled={busy} onClick={() => saveEdit(false)}>
            Save
          </Button>
          <Button loading={editBusy} onClick={() => saveEdit(true)}>
            Save & regenerate PDFs
          </Button>
        </div>
      </Modal>

      <Modal
        open={!!dateEditing}
        onClose={() => setDateEditing(null)}
        title={dateEditing ? `Issue date — ${dateEditing.cert_no}` : ""}
      >
        {dateError && <div className="mb-4"><Alert type="error">{dateError}</Alert></div>}
        <p className="mb-3 text-xs text-muted">
          Set the date printed on this certificate, then regenerate both PDFs so the new date is applied.
        </p>
        <Field label="Issue date">
          <Input type="date" value={dateValue} onChange={(e) => setDateValue(e.target.value)} />
        </Field>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setDateEditing(null)}>Cancel</Button>
          <Button loading={dateBusy} onClick={saveIssueDate}>
            Update date &amp; regenerate
          </Button>
        </div>
      </Modal>

      <Modal open={bulkDateOpen} onClose={() => setBulkDateOpen(false)} title={`Change issue date — ${selected.length} certificate(s)`}>
        <p className="mb-3 text-xs text-muted">
          The same issue date will be applied to every selected certificate, then their PDFs will be regenerated.
        </p>
        <Field label="Issue date">
          <Input type="date" value={bulkDateValue} onChange={(e) => setBulkDateValue(e.target.value)} />
        </Field>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setBulkDateOpen(false)}>Cancel</Button>
          <Button loading={bulkBusy} onClick={applyBulkDate}>
            Update &amp; regenerate selected
          </Button>
        </div>
      </Modal>

      <Modal open={reportOpen} onClose={() => setReportOpen(false)} title={`Report fields — ${selected.length} certificate(s)`}>
        <p className="mb-3 text-xs text-muted">
          Tick the details to print on each student name-tag card. The PDF will contain one card per selected student.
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
          <Button loading={bulkBusy} onClick={downloadReport}>
            Download report PDF
          </Button>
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

/* ---------------- Template designer ---------------- */

function TemplateDesigner({ readOnly }: { readOnly: boolean }) {
  const [template, setTemplate] = useState<CertificateTemplate | null>(null);
  const [selected, setSelected] = useState<string>("student_name");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [wCm, setWCm] = useState("");
  const [hCm, setHCm] = useState("");
  const previewRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{ key: string; startX: number; startY: number; fx: number; fy: number } | null>(null);

  useEffect(() => {
    api.get<CertificateTemplate>("/certificates/template").then(setTemplate).catch(() => setError("Failed to load template"));
  }, []);

  useEffect(() => {
    const move = (e: MouseEvent) => {
      const d = dragRef.current;
      if (!d || !template || !previewRef.current) return;
      const rect = previewRef.current.getBoundingClientRect();
      if (!rect.width) return;
      const dx = (e.clientX - d.startX) * (template.page.width / rect.width);
      const dy = (e.clientY - d.startY) * (template.page.height / rect.height);
      setTemplate((t) => {
        if (!t) return t;
        const f = t.fields[d.key];
        if (!f) return t;
        return {
          ...t,
          fields: {
            ...t.fields,
            [d.key]: {
              ...f,
              x: Math.round(Math.max(0, Math.min(t.page.width, d.fx + dx))),
              y: Math.round(Math.max(0, Math.min(t.page.height, d.fy - dy))),
            },
          },
        };
      });
    };
    const up = () => {
      dragRef.current = null;
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
  }, [template]);

  const updateField = (key: string, patch: Partial<CertField>) => {
    setTemplate((t) => (t ? { ...t, fields: { ...t.fields, [key]: { ...t.fields[key], ...patch } } } : t));
  };

  // Page size is stored in PDF points; the admin works in centimetres (1 cm = 72/2.54 pt).
  const PT_PER_CM = 72 / 2.54;

  const cmOf = (pt: number) => String(Math.round((pt / PT_PER_CM) * 10) / 10);

  useEffect(() => {
    if (template) {
      setWCm(cmOf(template.page.width));
      setHCm(cmOf(template.page.height));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [template?.page.width, template?.page.height]);

  const setPageSize = (wCm: number, hCm: number) => {
    if (!Number.isFinite(wCm) || !Number.isFinite(hCm) || wCm < 5 || hCm < 5) return;
    setTemplate((t) => {
      if (!t) return t;
      const width = Math.round(wCm * PT_PER_CM * 100) / 100;
      const height = Math.round(hCm * PT_PER_CM * 100) / 100;
      const rw = width / t.page.width;
      const rh = height / t.page.height;
      const rs = Math.min(rw, rh);
      const fields: Record<string, CertField> = {};
      // Scale positions with the sheet so the layout keeps its proportions.
      for (const [key, f] of Object.entries(t.fields)) {
        fields[key] = {
          ...f,
          x: Math.round(f.x * rw),
          y: Math.round(f.y * rh),
          size: Math.max(4, Math.round(f.size * rs * 10) / 10),
        };
      }
      return { ...t, page: { width, height }, fields };
    });
  };

  const save = async () => {
    if (!template) return;
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const saved = await api.put<CertificateTemplate>("/certificates/template", template);
      setTemplate(saved);
      setMessage("Template saved. Existing certificates need ‘Regenerate’ to pick up new positions.");
      toast.success("Print template saved");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Save failed";
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  };

  if (!template) return <LoadingBlock />;

  const pw = template.page.width;
  const ph = template.page.height;
  const sel = template.fields[selected];

  const alignStyle = (f: CertField): React.CSSProperties => {
    const base: React.CSSProperties = { position: "absolute", bottom: `${(f.y / ph) * 100}%` };
    if ((f.align || "center") === "center") { base.left = `${(f.x / pw) * 100}%`; base.transform = "translateX(-50%)"; }
    else if (f.align === "right") { base.left = `${(f.x / pw) * 100}%`; base.transform = "translateX(-100%)"; }
    else { base.left = `${(f.x / pw) * 100}%`; }
    return base;
  };

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <div className="mb-3 flex items-center justify-between">
          <p className="text-sm text-muted">
            Drag fields on the sheet so they line up with the certificate background — {Math.round(pw)}×{Math.round(ph)} pt
            ({cmOf(pw)}×{cmOf(ph)} cm).
          </p>
          {!readOnly && (
            <div className="flex gap-2">
              <Button variant="soft" onClick={() => setTemplate({ page: { width: pw, height: ph }, fields: {} }) } loading={saving}>
                Reset positions
              </Button>
              <Button onClick={save} loading={saving}>Save template</Button>
            </div>
          )}
        </div>
        {message && <div className="mb-3"><Alert type="success">{message}</Alert></div>}
        {error && <div className="mb-3"><Alert type="error">{error}</Alert></div>}

        <div
          ref={previewRef}
          className="relative w-full select-none border-2 border-border bg-white shadow-soft"
          style={{ aspectRatio: `${pw} / ${ph}` }}
        >
          {/* Sample certificate behind the fields so positions can be matched visually */}
          <img
            src="/certificate-sample.jpg"
            alt="Certificate background"
            draggable={false}
            className="pointer-events-none absolute inset-0 h-full w-full select-none object-fill"
          />
          <div className="pointer-events-none absolute inset-3 border border-dashed border-gray-300" />
          {Object.entries(template.fields).map(([key, f]) => {
            const value =
              key === "qr" ? "" : SAMPLE_VALUES[key] || key;
            const dim = { opacity: f.visible === false ? 0.3 : 1 };
            if (key === "qr") {
              return (
                <div
                  key={key}
                  onMouseDown={(e) => { if (readOnly) return; e.preventDefault(); dragRef.current = { key, startX: e.clientX, startY: e.clientY, fx: f.x, fy: f.y }; setSelected(key); }}
                  className={`absolute flex cursor-move items-center justify-center border border-gray-400 bg-gray-100 text-[10px] text-gray-500 ${selected === key ? "ring-2 ring-primary" : ""}`}
                  style={{ ...alignStyle(f), width: `${(f.size / pw) * 100}%`, aspectRatio: "1", ...dim }}
                  title="QR"
                >
                  QR
                </div>
              );
            }
            return (
              <div
                key={key}
                onMouseDown={(e) => { if (readOnly) return; e.preventDefault(); dragRef.current = { key, startX: e.clientX, startY: e.clientY, fx: f.x, fy: f.y }; setSelected(key); }}
                className={`absolute cursor-move whitespace-nowrap text-gray-900 ${selected === key ? "rounded bg-primary/10 ring-2 ring-primary" : ""}`}
                style={{
                  ...alignStyle(f),
                  fontSize: `${Math.max(6, (f.size / ph) * (previewRef.current?.clientHeight || 400))}px`,
                  ...dim,
                }}
                title={FIELD_LABELS[key]}
              >
                {value}
              </div>
            );
          })}
        </div>
        <p className="mt-2 text-xs text-muted">
          Font size shown is scaled to the preview — the PDF uses the exact point size. Text baseline sits at the field's Y position.
        </p>
      </div>

      <div>
        <div className="mb-4 rounded-2xl border border-border bg-surface p-4">
          <h3 className="mb-3 font-bold">Certificate size</h3>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Width (cm)">
              <Input
                type="number"
                step="0.1"
                min="5"
                max="100"
                disabled={readOnly}
                value={wCm}
                onChange={(e) => setWCm(e.target.value)}
                onBlur={() => {
                  const w = parseFloat(wCm);
                  const h = parseFloat(hCm);
                  if (w >= 5 && h >= 5) setPageSize(w, h);
                  else if (template) {
                    setWCm(cmOf(template.page.width));
                    setHCm(cmOf(template.page.height));
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") (e.target as HTMLInputElement).blur();
                }}
              />
            </Field>
            <Field label="Height (cm)">
              <Input
                type="number"
                step="0.1"
                min="5"
                max="100"
                disabled={readOnly}
                value={hCm}
                onChange={(e) => setHCm(e.target.value)}
                onBlur={() => {
                  const w = parseFloat(wCm);
                  const h = parseFloat(hCm);
                  if (w >= 5 && h >= 5) setPageSize(w, h);
                  else if (template) {
                    setWCm(cmOf(template.page.width));
                    setHCm(cmOf(template.page.height));
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") (e.target as HTMLInputElement).blur();
                }}
              />
            </Field>
          </div>
          <p className="mt-2 text-xs text-muted">
            Match your certificate paper — A4 is 21.0 × 29.7 cm. Field positions scale with the sheet, then drag to fine-tune.
          </p>
        </div>

        <div className="rounded-2xl border border-border bg-surface p-4">
          <h3 className="mb-3 font-bold">Fields</h3>
          <div className="mb-4 flex flex-wrap gap-1.5">
            {Object.keys(template.fields).map((key) => (
              <button
                key={key}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium ${selected === key ? "bg-primary text-white" : "bg-surface2 text-muted hover:text-ink"}`}
                onClick={() => setSelected(key)}
              >
                {FIELD_LABELS[key] || key}
              </button>
            ))}
          </div>

          {sel && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <Field label="X (pt)">
                  <Input
                    type="number"
                    disabled={readOnly}
                    value={Math.round(sel.x)}
                    onChange={(e) => updateField(selected, { x: Number(e.target.value) })}
                  />
                </Field>
                <Field label="Y (pt)">
                  <Input
                    type="number"
                    disabled={readOnly}
                    value={Math.round(sel.y)}
                    onChange={(e) => updateField(selected, { y: Number(e.target.value) })}
                  />
                </Field>
                <Field label="Font size (pt)">
                  <Input
                    type="number"
                    disabled={readOnly || selected === "qr"}
                    value={Math.round(sel.size)}
                    onChange={(e) => updateField(selected, { size: Number(e.target.value) })}
                  />
                </Field>
                <Field label="Align">
                  <select
                    className="input"
                    disabled={readOnly}
                    value={sel.align || "center"}
                    onChange={(e) => updateField(selected, { align: e.target.value as CertField["align"] })}
                  >
                    <option value="left">Left</option>
                    <option value="center">Center</option>
                    <option value="right">Right</option>
                  </select>
                </Field>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  disabled={readOnly}
                  checked={sel.visible !== false}
                  onChange={(e) => updateField(selected, { visible: e.target.checked })}
                />
                Visible on print
              </label>
              <p className="text-xs text-muted">
                X/Y are PDF points from the bottom-left corner (page {Math.round(pw)}×{Math.round(ph)}).
                Turn off fields that are already printed on your paper.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}


