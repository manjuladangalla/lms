import { useEffect, useState } from "react";
import { Pencil, Plus, Tags, Trash2 } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { toast } from "../../lib/toast";
import type { Section } from "../../lib/types";
import { Alert, Badge, Button, EmptyState, Field, Input, LoadingBlock, Modal, Table } from "../../components/ui";

/** Student sections: create, rename and see how many students use each section. */
export default function AdminSections() {
  const [sections, setSections] = useState<Section[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Section | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      setSections(await api.get<Section[]>("/sections"));
      setError("");
    } catch {
      setError("Unable to load sections");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setName("");
    setError("");
    setOpen(true);
  };

  const openEdit = (s: Section) => {
    setEditing(s);
    setName(s.name);
    setError("");
    setOpen(true);
  };

  const save = async () => {
    if (!name.trim()) {
      setError("Section name is required");
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (editing) {
        await api.patch(`/sections/${editing.id}`, { name: name.trim() });
        toast.success("Section updated");
      } else {
        await api.post("/sections", { name: name.trim() });
        toast.success("Section created");
      }
      setOpen(false);
      await load();
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Could not save the section";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (s: Section) => {
    if (!confirm(`Delete the section "${s.name}"?`)) return;
    try {
      await api.delete(`/sections/${s.id}`);
      toast.success("Section deleted");
      await load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete the section");
    }
  };

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold">
            <Tags className="h-6 w-6 text-primary" /> Sections
          </h1>
          <p className="text-sm text-muted">
            Create student sections once, then select them when adding or editing a student.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" /> New section
        </Button>
      </div>

      {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}

      {loading ? (
        <LoadingBlock />
      ) : sections.length === 0 ? (
        <EmptyState title="No sections yet" subtitle="Create your first section, then assign students to it." />
      ) : (
        <Table headers={["Section", "Students", "Actions"]}>
          {sections.map((s) => (
            <tr key={s.id} className="hover:bg-surface2/50">
              <td className="px-4 py-3 font-medium">{s.name}</td>
              <td className="px-4 py-3">
                <Badge status={String(s.student_count || 0)}>{s.student_count || 0}</Badge>
              </td>
              <td className="px-4 py-3">
                <div className="flex justify-end gap-1.5">
                  <Button variant="ghost" onClick={() => openEdit(s)}>
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                  <Button
                    variant="danger"
                    disabled={(s.student_count || 0) > 0}
                    title={(s.student_count || 0) > 0 ? "Move its students to another section first" : "Delete section"}
                    onClick={() => remove(s)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </td>
            </tr>
          ))}
        </Table>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? `Edit section — ${editing.name}` : "New section"}>
        {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}
        <Field label="Section name" hint="e.g. Section A or Morning.">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Section A" />
        </Field>
        {editing && (editing.student_count || 0) > 0 && (
          <p className="mt-2 text-xs text-muted">
            {editing.student_count} student{editing.student_count === 1 ? "" : "s"} use this section. Renaming updates them automatically.
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button loading={busy} onClick={save}>{editing ? "Save" : "Create"}</Button>
        </div>
      </Modal>
    </div>
  );
}
