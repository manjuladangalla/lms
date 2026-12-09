import { useEffect, useState } from "react";
import { Layers, Pencil, Plus, Trash2 } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { toast } from "../../lib/toast";
import type { Batch } from "../../lib/types";
import { Alert, Badge, Button, EmptyState, Field, Input, LoadingBlock, Modal, Select, Table } from "../../components/ui";

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const empty = { name: "", start_year: "", start_month: "", end_year: "", end_month: "" };

function monthOptions() {
  return (
    <>
      <option value="">Month</option>
      {MONTHS.map((m, i) => (
        <option key={m} value={String(i + 1)}>
          {m}
        </option>
      ))}
    </>
  );
}

/** Student batches: create, rename, adjust dates and see how many students use each batch. */
export default function AdminBatches() {
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Batch | null>(null);
  const [form, setForm] = useState({ ...empty });
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      setBatches(await api.get<Batch[]>("/batches"));
      setError("");
    } catch {
      setError("Unable to load batches");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setForm({ ...empty });
    setError("");
    setOpen(true);
  };

  const openEdit = (b: Batch) => {
    setEditing(b);
    setForm({
      name: b.name,
      start_year: String(b.start_year),
      start_month: String(b.start_month),
      end_year: String(b.end_year),
      end_month: String(b.end_month),
    });
    setError("");
    setOpen(true);
  };

  const save = async () => {
    if (!form.start_year || !form.start_month || !form.end_year || !form.end_month) {
      setError("Batch start and end month / year are required");
      return;
    }
    const payload = {
      name: form.name.trim() || null,
      start_year: Number(form.start_year),
      start_month: Number(form.start_month),
      end_year: Number(form.end_year),
      end_month: Number(form.end_month),
    };
    setBusy(true);
    setError("");
    try {
      if (editing) {
        await api.patch(`/batches/${editing.id}`, payload);
        toast.success("Batch updated");
      } else {
        await api.post("/batches", payload);
        toast.success("Batch created");
      }
      setOpen(false);
      await load();
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Could not save the batch";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (b: Batch) => {
    if (!confirm(`Delete the batch "${b.name}"?`)) return;
    try {
      await api.delete(`/batches/${b.id}`);
      toast.success("Batch deleted");
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete the batch");
    }
  };

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold">
            <Layers className="h-6 w-6 text-primary" /> Batches
          </h1>
          <p className="text-sm text-muted">
            Create student batches once, then select them when adding or editing a student.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" /> New batch
        </Button>
      </div>

      {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}

      {loading ? (
        <LoadingBlock />
      ) : batches.length === 0 ? (
        <EmptyState
          title="No batches yet"
          subtitle="Create your first batch, then assign students to it."
        />
      ) : (
        <Table headers={["Batch", "Start", "End", "Students", "Actions"]}>
          {batches.map((b) => (
            <tr key={b.id} className="hover:bg-surface2/50">
              <td className="px-4 py-3 font-medium">{b.name}</td>
              <td className="px-4 py-3 text-muted">{MONTHS[b.start_month - 1]} {b.start_year}</td>
              <td className="px-4 py-3 text-muted">{MONTHS[b.end_month - 1]} {b.end_year}</td>
              <td className="px-4 py-3">
                <Badge status={String(b.student_count || 0)}>{b.student_count || 0}</Badge>
              </td>
              <td className="px-4 py-3">
                <div className="flex justify-end gap-1.5">
                  <Button variant="ghost" onClick={() => openEdit(b)}>
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                  <Button
                    variant="danger"
                    disabled={(b.student_count || 0) > 0}
                    title={(b.student_count || 0) > 0 ? "Move its students to another batch first" : "Delete batch"}
                    onClick={() => remove(b)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </td>
            </tr>
          ))}
        </Table>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? `Edit batch — ${editing.name}` : "New batch"}>
        {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}
        <div className="space-y-4">
          <Field label="Batch name" hint="Optional — defaults to the month range, e.g. January 2026 – December 2026.">
            <Input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. 2026 Intake 1"
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Start">
              <div className="flex gap-2">
                <Select
                  className="flex-1"
                  value={form.start_month}
                  onChange={(e) => setForm({ ...form, start_month: e.target.value })}
                >
                  {monthOptions()}
                </Select>
                <Input
                  className="w-24"
                  inputMode="numeric"
                  placeholder="Year"
                  value={form.start_year}
                  onChange={(e) => setForm({ ...form, start_year: e.target.value })}
                />
              </div>
            </Field>
            <Field label="End">
              <div className="flex gap-2">
                <Select
                  className="flex-1"
                  value={form.end_month}
                  onChange={(e) => setForm({ ...form, end_month: e.target.value })}
                >
                  {monthOptions()}
                </Select>
                <Input
                  className="w-24"
                  inputMode="numeric"
                  placeholder="Year"
                  value={form.end_year}
                  onChange={(e) => setForm({ ...form, end_year: e.target.value })}
                />
              </div>
            </Field>
          </div>
          {editing && (editing.student_count || 0) > 0 && (
            <p className="text-xs text-muted">
              {editing.student_count} student{editing.student_count === 1 ? "" : "s"} currently use this batch.
              Changing the name or dates updates them automatically.
            </p>
          )}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button loading={busy} onClick={save}>{editing ? "Save" : "Create"}</Button>
        </div>
      </Modal>
    </div>
  );
}
