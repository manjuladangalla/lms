import { useEffect, useState } from "react";
import { api, ApiError, publicFileUrl } from "../../lib/api";
import { toast } from "../../lib/toast";
import type { Paged, User } from "../../lib/types";
import { Alert, Badge, Button, Field, Input, LoadingBlock, Modal, Pagination, Select, Table, Textarea } from "../../components/ui";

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

const empty = {
  name: "",
  email: "",
  password: "",
  role: "student",
  phone: "",
  specialty: "",
  bio: "",
  nic_number: "",
  passport_number: "",
  initial_name: "",
  student_number: "",
  address: "",
  batch_name: "",
  batch_start_year: "",
  batch_start_month: "",
  batch_end_year: "",
  batch_end_month: "",
};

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

export default function AdminStudents() {
  const [data, setData] = useState<Paged<User> | null>(null);
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ ...empty });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [profileUser, setProfileUser] = useState<User | null>(null);
  const [profileForm, setProfileForm] = useState({ specialty: "", bio: "" });
  const [editUser, setEditUser] = useState<User | null>(null);
  const [editForm, setEditForm] = useState({
    name: "",
    phone: "",
    nic_number: "",
    passport_number: "",
    driving_licence_number: "",
    initial_name: "",
    address: "",
    batch_name: "",
    batch_start_year: "",
    batch_start_month: "",
    batch_end_year: "",
    batch_end_month: "",
    avatar_url: "",
    nic_image_url: "",
    passport_image_url: "",
    driving_licence_image_url: "",
  });
  const [docUploading, setDocUploading] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), size: "15" });
      if (q) params.set("q", q);
      if (role) params.set("role", role);
      setData(await api.get<Paged<User>>(`/users?${params}`));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [q, role, page]);

  const create = async () => {
    const isStudent = form.role === "student";
    if (isStudent) {
      const message = !form.initial_name.trim()
        ? "Name with initials is required for students"
        : !form.address.trim()
          ? "Address is required for students"
          : !form.batch_start_year || !form.batch_start_month || !form.batch_end_year || !form.batch_end_month
            ? "Batch start and end month / year are required for students"
            : "";
      if (message) {
        setError(message);
        toast.error(message);
        return;
      }
    }
    setBusy(true);
    setError("");
    try {
      const payload: Record<string, unknown> = {
        name: form.name,
        email: form.email,
        password: form.password,
        role: form.role,
        phone: form.phone,
        specialty: form.specialty,
        bio: form.bio,
        nic_number: form.nic_number,
        passport_number: form.passport_number,
      };
      if (isStudent) {
        Object.assign(payload, {
          initial_name: form.initial_name,
          address: form.address,
          batch_name: form.batch_name,
          batch_start_year: Number(form.batch_start_year),
          batch_start_month: Number(form.batch_start_month),
          batch_end_year: Number(form.batch_end_year),
          batch_end_month: Number(form.batch_end_month),
          student_number: form.student_number.trim() || undefined,
        });
      }
      await api.post("/users", payload);
      setOpen(false);
      setForm({ ...empty });
      await load();
      toast.success("User created");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Create failed";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const toggleStatus = async (u: User) => {
    try {
      const next = u.status === "active" ? "suspended" : "active";
      await api.patch(`/users/${u.id}`, { status: next });
      await load();
      toast.success(next === "suspended" ? "User suspended" : "User activated");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Update failed");
    }
  };

  const openProfile = (u: User) => {
    setProfileForm({ specialty: u.specialty || "", bio: u.bio || "" });
    setProfileUser(u);
  };

  const openEdit = (u: User) => {
    setError("");
    setEditForm({
      name: u.name || "",
      phone: u.phone || "",
      nic_number: u.nic_number || "",
      passport_number: u.passport_number || "",
      driving_licence_number: u.driving_licence_number || "",
      initial_name: u.initial_name || "",
      address: u.address || "",
      batch_name: u.batch_name || "",
      batch_start_year: u.batch_start_year ? String(u.batch_start_year) : "",
      batch_start_month: u.batch_start_month ? String(u.batch_start_month) : "",
      batch_end_year: u.batch_end_year ? String(u.batch_end_year) : "",
      batch_end_month: u.batch_end_month ? String(u.batch_end_month) : "",
      avatar_url: u.avatar_url || "",
      nic_image_url: u.nic_image_url || "",
      passport_image_url: u.passport_image_url || "",
      driving_licence_image_url: u.driving_licence_image_url || "",
    });
    setEditUser(u);
  };

  type DocKind = "photo" | "nic" | "passport" | "driving";
  const uploadDoc = async (kind: DocKind, file: File) => {
    setDocUploading(kind);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("prefix", "students/documents");
      const res = await api.upload<{ url: string }>("/upload", fd);
      const field =
        kind === "photo"
          ? "avatar_url"
          : kind === "nic"
            ? "nic_image_url"
            : kind === "passport"
              ? "passport_image_url"
              : "driving_licence_image_url";
      setEditForm((f) => ({ ...f, [field]: res.url }));
      toast.success("Photo uploaded — click Save to keep it");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setDocUploading("");
    }
  };

  const saveEdit = async () => {
    if (!editUser) return;
    setBusy(true);
    setError("");
    try {
      const payload = {
        ...editForm,
        batch_start_year: editForm.batch_start_year ? Number(editForm.batch_start_year) : null,
        batch_start_month: editForm.batch_start_month ? Number(editForm.batch_start_month) : null,
        batch_end_year: editForm.batch_end_year ? Number(editForm.batch_end_year) : null,
        batch_end_month: editForm.batch_end_month ? Number(editForm.batch_end_month) : null,
      };
      await api.patch(`/users/${editUser.id}`, payload);
      setEditUser(null);
      await load();
      toast.success("Student updated");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Update failed";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const saveProfile = async () => {
    if (!profileUser) return;
    setBusy(true);
    setError("");
    try {
      await api.patch(`/users/${profileUser.id}`, profileForm);
      setProfileUser(null);
      await load();
      toast.success("Profile updated");
    } catch (e) {
      const message = e instanceof ApiError ? e.message : "Update failed";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const canCreate =
    Boolean(form.name && form.email) &&
    (form.role !== "student" ||
      Boolean(
        form.initial_name.trim() &&
          form.address.trim() &&
          form.batch_start_year &&
          form.batch_start_month &&
          form.batch_end_year &&
          form.batch_end_month,
      ));

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Users</h1>
          <p className="text-sm text-muted">Students, parents, lecturers, counsellors and administrators.</p>
        </div>
        <Button onClick={() => setOpen(true)}>Add User</Button>
      </div>

      <div className="mb-4 flex flex-wrap gap-2">
        <Input className="max-w-xs" placeholder="Search name, email, student no, NIC or passport..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} className="w-44">
          <option value="">All roles</option>
          <option value="student">Student</option>
          <option value="parent">Parent</option>
          <option value="lecturer">Lecturer</option>
          <option value="counselor">Counsellor</option>
          <option value="admin">Admin</option>
        </Select>
      </div>

      {loading ? (
        <LoadingBlock />
      ) : (
        <>
          <Table headers={["Name", "Email", "Role", "Status", "Joined", "Actions"]}>
            {(data?.items || []).map((u) => (
              <tr key={u.id} className="hover:bg-surface2/50">
                <td className="px-4 py-3">
                  <span className="font-medium">{u.name}</span>
                  {u.student_number && (
                    <span className="ml-2 inline-flex items-center rounded-md bg-primary/10 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-primary">
                      {u.student_number}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-muted">{u.email}</td>
                <td className="px-4 py-3 capitalize">{u.role}</td>
                <td className="px-4 py-3"><Badge status={u.status} /></td>
                <td className="px-4 py-3 text-muted">
                  {u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}
                </td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-1.5">
                    <Button variant="ghost" onClick={() => openEdit(u)}>
                      Edit
                    </Button>
                    {u.role === "counselor" && (
                      <Button variant="ghost" onClick={() => openProfile(u)}>
                        Profile
                      </Button>
                    )}
                    <Button variant="soft" onClick={() => toggleStatus(u)}>
                      {u.status === "active" ? "Suspend" : "Activate"}
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </Table>
          <Pagination page={data?.page || 1} total={data?.total || 0} size={data?.size || 15} onPage={setPage} />
        </>
      )}

      <Modal open={!!profileUser} onClose={() => setProfileUser(null)} title={`Profile - ${profileUser?.name || ""}`}>
        <div className="space-y-4">
          <Field label="Specialty" hint="Shown on the public counselling page.">
            <Input value={profileForm.specialty} onChange={(e) => setProfileForm({ ...profileForm, specialty: e.target.value })} />
          </Field>
          <Field label="Profile">
            <Textarea value={profileForm.bio} onChange={(e) => setProfileForm({ ...profileForm, bio: e.target.value })} />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setProfileUser(null)}>
            Cancel
          </Button>
          <Button loading={busy} onClick={saveProfile}>
            Save
          </Button>
        </div>
      </Modal>

      <Modal open={!!editUser} onClose={() => setEditUser(null)} title={editUser ? `Edit — ${editUser.name}` : ""}>
        {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}
        <div className="space-y-4">
          <Field label="Full name">
            <Input value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} />
          </Field>
          {editUser?.role === "student" && (
            <Field label="Name with initials" hint="Printed on the certificate, e.g. K. Weerasinghe.">
              <Input
                value={editForm.initial_name}
                onChange={(e) => setEditForm({ ...editForm, initial_name: e.target.value })}
                placeholder="e.g. K. Weerasinghe"
              />
            </Field>
          )}
          <Field label="Phone">
            <Input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} />
          </Field>
          {editUser?.student_number && (
            <Field label="Student number" hint="Generated automatically when the account is created.">
              <Input value={editUser.student_number} readOnly className="font-mono" />
            </Field>
          )}
          {editUser?.role === "student" && (
            <div className="rounded-xl border border-border bg-surface2/50 p-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Student profile</p>
              <div className="space-y-3">
                <Field label="Address" hint="House number, street, city.">
                  <Textarea
                    rows={2}
                    value={editForm.address}
                    onChange={(e) => setEditForm({ ...editForm, address: e.target.value })}
                    placeholder="House no, street, city"
                  />
                </Field>
                <Field label="Batch name" hint="Optional label, e.g. 2026 Intake 1.">
                  <Input
                    value={editForm.batch_name}
                    onChange={(e) => setEditForm({ ...editForm, batch_name: e.target.value })}
                    placeholder="e.g. 2026 Intake 1"
                  />
                </Field>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Batch start">
                    <div className="flex gap-2">
                      <Select
                        className="flex-1"
                        value={editForm.batch_start_month}
                        onChange={(e) => setEditForm({ ...editForm, batch_start_month: e.target.value })}
                      >
                        {monthOptions()}
                      </Select>
                      <Input
                        className="w-24"
                        inputMode="numeric"
                        placeholder="Year"
                        value={editForm.batch_start_year}
                        onChange={(e) => setEditForm({ ...editForm, batch_start_year: e.target.value })}
                      />
                    </div>
                  </Field>
                  <Field label="Batch end">
                    <div className="flex gap-2">
                      <Select
                        className="flex-1"
                        value={editForm.batch_end_month}
                        onChange={(e) => setEditForm({ ...editForm, batch_end_month: e.target.value })}
                      >
                        {monthOptions()}
                      </Select>
                      <Input
                        className="w-24"
                        inputMode="numeric"
                        placeholder="Year"
                        value={editForm.batch_end_year}
                        onChange={(e) => setEditForm({ ...editForm, batch_end_year: e.target.value })}
                      />
                    </div>
                  </Field>
                </div>
              </div>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="NIC number" hint="Optional — leave blank if not issued.">
              <Input
                maxLength={32}
                value={editForm.nic_number}
                onChange={(e) => setEditForm({ ...editForm, nic_number: e.target.value })}
                placeholder="e.g. 199012345678"
              />
            </Field>
            <Field label="Passport number" hint="Optional — leave blank if not issued.">
              <Input
                maxLength={32}
                value={editForm.passport_number}
                onChange={(e) => setEditForm({ ...editForm, passport_number: e.target.value })}
                placeholder="e.g. N1234567"
              />
            </Field>
            <Field label="Driving licence number" hint="Optional — leave blank if not issued.">
              <Input
                maxLength={32}
                value={editForm.driving_licence_number}
                onChange={(e) => setEditForm({ ...editForm, driving_licence_number: e.target.value })}
                placeholder="e.g. B1234567"
              />
            </Field>
          </div>

          <div>
            <p className="mb-2 text-sm font-semibold">Student photo & identity documents</p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {([
                { kind: "photo" as const, label: "Student photo", field: "avatar_url" as const },
                { kind: "nic" as const, label: "NIC photo", field: "nic_image_url" as const },
                { kind: "passport" as const, label: "Passport photo", field: "passport_image_url" as const },
                { kind: "driving" as const, label: "Driving licence photo", field: "driving_licence_image_url" as const },
              ]).map((doc) => {
                const value = editForm[doc.field];
                return (
                  <div key={doc.kind} className="rounded-xl border border-border p-2">
                    <p className="mb-1.5 text-xs font-semibold text-muted">{doc.label}</p>
                    {value ? (
                      <a href={publicFileUrl(value) || "#"} target="_blank" rel="noreferrer">
                        <img
                          src={publicFileUrl(value) || ""}
                          alt={doc.label}
                          className="h-24 w-full rounded-lg border border-border object-cover"
                        />
                      </a>
                    ) : (
                      <div className="grid h-24 place-items-center rounded-lg border border-dashed border-border text-[11px] text-muted">
                        No photo
                      </div>
                    )}
                    <div className="mt-2 flex gap-1.5">
                      <label
                        className={`btn-ghost flex-1 cursor-pointer justify-center px-2 py-1 text-xs ${
                          docUploading ? "pointer-events-none opacity-60" : ""
                        }`}
                      >
                        {docUploading === doc.kind ? "Uploading…" : "Upload"}
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) uploadDoc(doc.kind, f);
                            e.target.value = "";
                          }}
                        />
                      </label>
                      {value && (
                        <button
                          type="button"
                          className="btn-ghost px-2 py-1 text-xs"
                          onClick={() => setEditForm({ ...editForm, [doc.field]: "" })}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] text-muted">Photos are stored with the student record and visible to staff only.</p>
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setEditUser(null)}>Cancel</Button>
          <Button loading={busy} onClick={saveEdit}>Save</Button>
        </div>
      </Modal>

      <Modal open={open} onClose={() => setOpen(false)} title="Add User">
        {error && <div className="mb-4"><Alert type="error">{error}</Alert></div>}
        <div className="space-y-4">
          <Field label="Full name">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Email">
            <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </Field>
          <Field label="Password" hint="Default: changeme123 if left blank">
            <Input value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </Field>
          <Field label="Role">
            <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="student">Student</option>
              <option value="parent">Parent</option>
              <option value="lecturer">Lecturer</option>
              <option value="counselor">Counsellor</option>
              <option value="admin">Admin</option>
            </Select>
          </Field>
          {form.role === "student" && (
            <div className="rounded-xl border border-border bg-surface2/50 p-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Student profile</p>
              <div className="space-y-3">
                <Field label="Name with initials" hint="Printed on the certificate, e.g. K. Weerasinghe.">
                  <Input
                    value={form.initial_name}
                    onChange={(e) => setForm({ ...form, initial_name: e.target.value })}
                    placeholder="e.g. K. Weerasinghe"
                  />
                </Field>
                <Field label="Address" hint="Required for students.">
                  <Textarea
                    rows={2}
                    value={form.address}
                    onChange={(e) => setForm({ ...form, address: e.target.value })}
                    placeholder="House no, street, city"
                  />
                </Field>
                <Field label="Batch name" hint="Optional label, e.g. 2026 Intake 1.">
                  <Input
                    value={form.batch_name}
                    onChange={(e) => setForm({ ...form, batch_name: e.target.value })}
                    placeholder="e.g. 2026 Intake 1"
                  />
                </Field>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Batch start">
                    <div className="flex gap-2">
                      <Select
                        className="flex-1"
                        value={form.batch_start_month}
                        onChange={(e) => setForm({ ...form, batch_start_month: e.target.value })}
                      >
                        {monthOptions()}
                      </Select>
                      <Input
                        className="w-24"
                        inputMode="numeric"
                        placeholder="Year"
                        value={form.batch_start_year}
                        onChange={(e) => setForm({ ...form, batch_start_year: e.target.value })}
                      />
                    </div>
                  </Field>
                  <Field label="Batch end">
                    <div className="flex gap-2">
                      <Select
                        className="flex-1"
                        value={form.batch_end_month}
                        onChange={(e) => setForm({ ...form, batch_end_month: e.target.value })}
                      >
                        {monthOptions()}
                      </Select>
                      <Input
                        className="w-24"
                        inputMode="numeric"
                        placeholder="Year"
                        value={form.batch_end_year}
                        onChange={(e) => setForm({ ...form, batch_end_year: e.target.value })}
                      />
                    </div>
                  </Field>
                </div>
                <Field label="Student number" hint="Leave blank to auto-generate (e.g. STU-00001). You can override it here.">
                  <Input
                    className="font-mono"
                    value={form.student_number}
                    onChange={(e) => setForm({ ...form, student_number: e.target.value })}
                    placeholder="Auto-generated"
                  />
                </Field>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="NIC number" hint="Optional — leave blank if not issued.">
                    <Input
                      maxLength={32}
                      value={form.nic_number}
                      onChange={(e) => setForm({ ...form, nic_number: e.target.value })}
                      placeholder="e.g. 199012345678"
                    />
                  </Field>
                  <Field label="Passport number" hint="Optional — leave blank if not issued.">
                    <Input
                      maxLength={32}
                      value={form.passport_number}
                      onChange={(e) => setForm({ ...form, passport_number: e.target.value })}
                      placeholder="e.g. N1234567"
                    />
                  </Field>
                </div>
              </div>
            </div>
          )}
          {form.role === "counselor" && (
            <>
              <Field label="Specialty" hint="Shown on the public counselling page.">
                <Input value={form.specialty} onChange={(e) => setForm({ ...form, specialty: e.target.value })} placeholder="e.g. Exam stress & career guidance" />
              </Field>
              <Field label="Profile" hint="Short bio, up to a few sentences.">
                <Textarea value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} placeholder="Who they help and how they work." />
              </Field>
            </>
          )}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button loading={busy} disabled={!canCreate} onClick={create}>Create</Button>
        </div>
      </Modal>
    </div>
  );
}
