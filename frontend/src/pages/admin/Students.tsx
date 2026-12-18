import { useEffect, useState } from "react";
import { api, ApiError, publicFileUrl } from "../../lib/api";
import { toast } from "../../lib/toast";
import type { Batch, Location, Paged, Section, User } from "../../lib/types";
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
  certificate_name_mode: "full",
  joined_date: "",
  student_number: "",
  address: "",
  batch_id: "",
  section_id: "",
  city_id: "",
  district_id: "",
  country_id: "",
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

const emptyBatch = { name: "", start_year: "", start_month: "", end_year: "", end_month: "" };

function batchLabel(b: Batch) {
  const start = `${MONTHS[b.start_month - 1]?.slice(0, 3)} ${b.start_year}`;
  const end = `${MONTHS[b.end_month - 1]?.slice(0, 3)} ${b.end_year}`;
  return `${b.name} (${start} – ${end})`;
}

const toDateInput = (value?: string | null) => {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const fromDateInput = (value: string) => (value ? new Date(`${value}T12:00:00`).toISOString() : null);

const toDateTimeInput = (value?: string | null) => {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${toDateInput(value)}T${hh}:${mm}`;
};

// Keep the wall-clock time the admin typed (no UTC shift) so reports show the exact time.
const fromDateTimeInput = (value: string) => (value ? value : null);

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
    certificate_name_mode: "full",
    joined_date: "",
    exam_date: "",
    student_number: "",
    address: "",
    batch_id: "",
    section_id: "",
    city_id: "",
    district_id: "",
    country_id: "",
    avatar_url: "",
    nic_image_url: "",
    passport_image_url: "",
    driving_licence_image_url: "",
    certificate_delivery_method: "",
    courier_provider: "",
    courier_payment_option: "",
    courier_contact_number: "",
    bus_route_number: "",
    bus_route_name: "",
    bus_time: "",
    bus_contact_number: "",
  });
  const [docUploading, setDocUploading] = useState("");
  const [batches, setBatches] = useState<Batch[]>([]);
  const [newBatch, setNewBatch] = useState({ ...emptyBatch });
  const [batchBusy, setBatchBusy] = useState(false);
  const [sections, setSections] = useState<Section[]>([]);
  const [newSection, setNewSection] = useState("");
  const [sectionBusy, setSectionBusy] = useState(false);
  const [cities, setCities] = useState<Location[]>([]);
  const [districts, setDistricts] = useState<Location[]>([]);
  const [countries, setCountries] = useState<Location[]>([]);
  const [newLocation, setNewLocation] = useState({ city: "", district: "", country: "" });
  const [locationBusy, setLocationBusy] = useState("");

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

  const loadBatches = async () => {
    try {
      setBatches(await api.get<Batch[]>("/batches"));
    } catch {
      // keep the current options if the request fails
    }
  };

  useEffect(() => {
    loadBatches();
  }, []);

  const loadSections = async () => {
    try {
      setSections(await api.get<Section[]>("/sections"));
    } catch {
      // keep current options
    }
  };

  useEffect(() => {
    loadSections();
  }, []);

  const loadLocations = async (type: "city" | "district" | "country") => {
    try {
      const list = await api.get<Location[]>(`/locations?type=${type}`);
      if (type === "city") setCities(list);
      else if (type === "district") setDistricts(list);
      else setCountries(list);
    } catch {
      // keep existing options
    }
  };

  useEffect(() => {
    loadLocations("city");
    loadLocations("district");
    loadLocations("country");
  }, []);

  const createLocation = async (
    type: "city" | "district" | "country",
    target: "create" | "edit",
  ) => {
    const name = newLocation[type].trim();
    if (!name) {
      toast.error(`Enter a ${type} name first`);
      return;
    }
    setLocationBusy(type);
    try {
      const created = await api.post<Location>("/locations", { type, name });
      await loadLocations(type);
      if (target === "create") {
        setForm((f) => ({ ...f, [`${type}_id`]: created.id }));
      } else {
        setEditForm((f) => ({ ...f, [`${type}_id`]: created.id }));
      }
      setNewLocation((n) => ({ ...n, [type]: "" }));
      toast.success(`${type[0].toUpperCase() + type.slice(1)} created and selected`);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : `Could not create ${type}`);
    } finally {
      setLocationBusy("");
    }
  };

  const createSection = async (target: "create" | "edit") => {
    const name = newSection.trim();
    if (!name) {
      toast.error("Enter a section name first");
      return;
    }
    setSectionBusy(true);
    try {
      const created = await api.post<Section>("/sections", { name });
      await loadSections();
      if (target === "create") {
        setForm((f) => ({ ...f, section_id: created.id }));
      } else {
        setEditForm((f) => ({ ...f, section_id: created.id }));
      }
      setNewSection("");
      toast.success("Section created and selected");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not create section");
    } finally {
      setSectionBusy(false);
    }
  };

  const createBatch = async (target: "create" | "edit") => {
    if (!newBatch.start_year || !newBatch.start_month || !newBatch.end_year || !newBatch.end_month) {
      toast.error("Batch start and end month / year are required");
      return;
    }
    setBatchBusy(true);
    try {
      const created = await api.post<Batch>("/batches", {
        name: newBatch.name,
        start_year: Number(newBatch.start_year),
        start_month: Number(newBatch.start_month),
        end_year: Number(newBatch.end_year),
        end_month: Number(newBatch.end_month),
      });
      await loadBatches();
      if (target === "create") {
        setForm((f) => ({ ...f, batch_id: created.id }));
      } else {
        setEditForm((f) => ({ ...f, batch_id: created.id }));
      }
      setNewBatch({ ...emptyBatch });
      toast.success("Batch created and selected");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not create batch");
    } finally {
      setBatchBusy(false);
    }
  };

  const create = async () => {
    const isStudent = form.role === "student";
    if (isStudent) {
      const message = !form.initial_name.trim()
        ? "Name with initials is required for students"
        : !form.address.trim()
          ? "Address is required for students"
          : !form.batch_id || form.batch_id === "__new"
            ? "Select a batch for the student (or create one)"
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
          certificate_name_mode: form.certificate_name_mode,
          joined_date: fromDateInput(form.joined_date) || undefined,
          address: form.address,
          batch_id: form.batch_id,
          section_id: form.section_id || undefined,
          city_id: form.city_id || undefined,
          district_id: form.district_id || undefined,
          country_id: form.country_id || undefined,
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

  const removeUser = async (u: User) => {
    if (!confirm(`Delete ${u.name}? This cannot be undone.`)) return;
    try {
      await api.delete(`/users/${u.id}`);
      await load();
      toast.success("Student deleted");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Delete failed");
    }
  };

  const openProfile = (u: User) => {
    setProfileForm({ specialty: u.specialty || "", bio: u.bio || "" });
    setProfileUser(u);
  };

  const openEdit = (u: User) => {
    setError("");
    const matchedBatch =
      u.batch_id ||
      batches.find(
        (b) =>
          b.start_year === u.batch_start_year &&
          b.start_month === u.batch_start_month &&
          b.end_year === u.batch_end_year &&
          b.end_month === u.batch_end_month,
      )?.id ||
      "";
    const matchedSection =
      u.section_id ||
      sections.find((s) => s.name.toLowerCase() === (u.section || "").toLowerCase())?.id ||
      "";
    const matchedCity =
      u.city_id || cities.find((c) => c.name.toLowerCase() === (u.city || "").toLowerCase())?.id || "";
    const matchedDistrict =
      u.district_id ||
      districts.find((d) => d.name.toLowerCase() === (u.district || "").toLowerCase())?.id ||
      "";
    const matchedCountry =
      u.country_id ||
      countries.find((c) => c.name.toLowerCase() === (u.country || "").toLowerCase())?.id ||
      "";
    setEditForm({
      name: u.name || "",
      phone: u.phone || "",
      nic_number: u.nic_number || "",
      passport_number: u.passport_number || "",
      driving_licence_number: u.driving_licence_number || "",
      initial_name: u.initial_name || "",
      certificate_name_mode: u.certificate_name_mode || "full",
      joined_date: toDateInput(u.joined_date || u.created_at),
      exam_date: toDateTimeInput(u.exam_date),
      student_number: u.student_number || "",
      address: u.address || "",
      batch_id: matchedBatch,
      section_id: matchedSection,
      city_id: matchedCity,
      district_id: matchedDistrict,
      country_id: matchedCountry,
      avatar_url: u.avatar_url || "",
      nic_image_url: u.nic_image_url || "",
      passport_image_url: u.passport_image_url || "",
      driving_licence_image_url: u.driving_licence_image_url || "",
      certificate_delivery_method: u.certificate_delivery_method || "",
      courier_provider: u.courier_provider || "",
      courier_payment_option: u.courier_payment_option || "",
      courier_contact_number: u.courier_contact_number || "",
      bus_route_number: u.bus_route_number || "",
      bus_route_name: u.bus_route_name || "",
      bus_time: u.bus_time || "",
      bus_contact_number: u.bus_contact_number || "",
    });
    setEditUser(u);
    setNewBatch({ ...emptyBatch });
    setNewSection("");
    setNewLocation({ city: "", district: "", country: "" });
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
    if (editUser.role === "student" && editForm.batch_id === "__new") {
      toast.error("Create and select the new batch before saving");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { batch_id, section_id, city_id, district_id, country_id, joined_date, exam_date, ...rest } = editForm;
      const payload = {
        ...rest,
        ...(batch_id && batch_id !== "__new" ? { batch_id } : {}),
        ...(section_id && section_id !== "__new" ? { section_id } : {}),
        ...(city_id && city_id !== "__new" ? { city_id } : {}),
        ...(district_id && district_id !== "__new" ? { district_id } : {}),
        ...(country_id && country_id !== "__new" ? { country_id } : {}),
        ...(editUser.role === "student"
          ? { joined_date: fromDateInput(joined_date), exam_date: fromDateTimeInput(exam_date) }
          : {}),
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

  const batchPicker = (value: string, onChange: (next: string) => void, target: "create" | "edit") => (
    <div className="space-y-3">
      <Field label="Batch" hint="Pick an existing batch or create a new one.">
        <Select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Select batch</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>
              {batchLabel(b)}
            </option>
          ))}
          <option value="__new">+ Create new batch…</option>
        </Select>
      </Field>
      {value === "__new" && (
        <div className="space-y-3 rounded-xl border border-dashed border-border p-3">
          <Field label="Batch name" hint="Optional — defaults to the start/end month range.">
            <Input
              value={newBatch.name}
              onChange={(e) => setNewBatch({ ...newBatch, name: e.target.value })}
              placeholder="e.g. 2026 Intake 1"
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Batch start">
              <div className="flex gap-2">
                <Select
                  className="flex-1"
                  value={newBatch.start_month}
                  onChange={(e) => setNewBatch({ ...newBatch, start_month: e.target.value })}
                >
                  {monthOptions()}
                </Select>
                <Input
                  className="w-24"
                  inputMode="numeric"
                  placeholder="Year"
                  value={newBatch.start_year}
                  onChange={(e) => setNewBatch({ ...newBatch, start_year: e.target.value })}
                />
              </div>
            </Field>
            <Field label="Batch end">
              <div className="flex gap-2">
                <Select
                  className="flex-1"
                  value={newBatch.end_month}
                  onChange={(e) => setNewBatch({ ...newBatch, end_month: e.target.value })}
                >
                  {monthOptions()}
                </Select>
                <Input
                  className="w-24"
                  inputMode="numeric"
                  placeholder="Year"
                  value={newBatch.end_year}
                  onChange={(e) => setNewBatch({ ...newBatch, end_year: e.target.value })}
                />
              </div>
            </Field>
          </div>
          <Button type="button" variant="soft" loading={batchBusy} onClick={() => createBatch(target)}>
            Create and select
          </Button>
        </div>
      )}
    </div>
  );

  const sectionPicker = (value: string, onChange: (next: string) => void, target: "create" | "edit") => (
    <div className="space-y-3">
      <Field label="Section" hint="Pick an existing section or create a new one.">
        <Select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Select section</option>
          {sections.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
          <option value="__new">+ Create new section…</option>
        </Select>
      </Field>
      {value === "__new" && (
        <div className="space-y-3 rounded-xl border border-dashed border-border p-3">
          <Field label="Section name" hint="e.g. Section A or Morning.">
            <Input
              value={newSection}
              onChange={(e) => setNewSection(e.target.value)}
              placeholder="e.g. Section A"
            />
          </Field>
          <Button type="button" variant="soft" loading={sectionBusy} onClick={() => createSection(target)}>
            Create and select
          </Button>
        </div>
      )}
    </div>
  );

  const locationPicker = (
    kind: "city" | "district" | "country",
    label: string,
    list: Location[],
    value: string,
    onChange: (next: string) => void,
    target: "create" | "edit",
  ) => (
    <div className="space-y-2">
      <Field label={label}>
        <Select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Select {label.toLowerCase()}</option>
          {list.map((loc) => (
            <option key={loc.id} value={loc.id}>
              {loc.name}
            </option>
          ))}
          <option value="__new">+ Create new {kind}…</option>
        </Select>
      </Field>
      {value === "__new" && (
        <div className="space-y-2 rounded-xl border border-dashed border-border p-3">
          <Input
            value={newLocation[kind]}
            onChange={(e) => setNewLocation((n) => ({ ...n, [kind]: e.target.value }))}
            placeholder={`New ${kind} name`}
          />
          <Button
            type="button"
            variant="soft"
            loading={locationBusy === kind}
            onClick={() => createLocation(kind, target)}
          >
            Create and select
          </Button>
        </div>
      )}
    </div>
  );

  const defaultCountryId = countries.find((c) => c.name.toLowerCase() === "sri lanka")?.id || "";

  const canCreate =
    Boolean(form.name && form.email) &&
    (form.role !== "student" ||
      Boolean(
        form.initial_name.trim() &&
          form.address.trim() &&
          form.batch_id &&
          form.batch_id !== "__new",
      ));

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Users</h1>
          <p className="text-sm text-muted">Students, parents, lecturers, counsellors and administrators.</p>
        </div>
        <Button onClick={() => { setNewBatch({ ...emptyBatch }); setNewSection(""); setNewLocation({ city: "", district: "", country: "" }); setForm({ ...empty, joined_date: toDateInput(new Date().toISOString()), country_id: defaultCountryId }); setOpen(true); }}>Add User</Button>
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
                  {u.joined_date || u.created_at
                    ? new Date(u.joined_date || u.created_at || "").toLocaleDateString()
                    : "—"}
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
                    {u.role === "student" && (
                      <Button variant="danger" onClick={() => removeUser(u)}>
                        Delete
                      </Button>
                    )}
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
            <>
              <Field label="Name with initials" hint="e.g. K. Weerasinghe.">
                <Input
                  value={editForm.initial_name}
                  onChange={(e) => setEditForm({ ...editForm, initial_name: e.target.value })}
                  placeholder="e.g. K. Weerasinghe"
                />
              </Field>
              <Field label="Name on certificate" hint="Defaults to the full name.">
                <Select
                  value={editForm.certificate_name_mode}
                  onChange={(e) => setEditForm({ ...editForm, certificate_name_mode: e.target.value })}
                >
                  <option value="full">Full name</option>
                  <option value="initial">Name with initials</option>
                </Select>
              </Field>
              <Field label="Joined date" hint="Date the student joined the academy.">
                <Input
                  type="date"
                  value={editForm.joined_date}
                  onChange={(e) => setEditForm({ ...editForm, joined_date: e.target.value })}
                />
              </Field>
              <Field label="Exam date & time" hint="Shown in reports when 'Exam date & time' is ticked.">
                <Input
                  type="datetime-local"
                  value={editForm.exam_date}
                  onChange={(e) => setEditForm({ ...editForm, exam_date: e.target.value })}
                />
              </Field>
            </>
          )}
          <Field label="Phone">
            <Input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} />
          </Field>
          {editUser?.role === "student" && (
            <Field label="Student number" hint="Certificate number uses this number. Editable so it can be corrected/restored.">
              <Input
                value={editForm.student_number}
                onChange={(e) => setEditForm({ ...editForm, student_number: e.target.value })}
                className="font-mono"
              />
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
                <div className="grid gap-3 sm:grid-cols-2">
                  {locationPicker(
                    "city",
                    "City",
                    cities,
                    editForm.city_id,
                    (next) => setEditForm({ ...editForm, city_id: next }),
                    "edit",
                  )}
                  {locationPicker(
                    "district",
                    "District",
                    districts,
                    editForm.district_id,
                    (next) => setEditForm({ ...editForm, district_id: next }),
                    "edit",
                  )}
                </div>
                {locationPicker(
                  "country",
                  "Country",
                  countries,
                  editForm.country_id,
                  (next) => setEditForm({ ...editForm, country_id: next }),
                  "edit",
                )}
                {batchPicker(
                  editForm.batch_id,
                  (next) => setEditForm({ ...editForm, batch_id: next }),
                  "edit",
                )}
                {sectionPicker(
                  editForm.section_id,
                  (next) => setEditForm({ ...editForm, section_id: next }),
                  "edit",
                )}
              </div>
            </div>
          )}
          {editUser?.role === "student" && (
            <div className="rounded-xl border border-border bg-surface2/50 p-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Certificate delivery</p>
              <div className="space-y-3">
                <Field label="Delivery method">
                  <Select
                    value={editForm.certificate_delivery_method}
                    onChange={(e) =>
                      setEditForm({ ...editForm, certificate_delivery_method: e.target.value })
                    }
                  >
                    <option value="">Not set</option>
                    <option value="courier">Courier</option>
                    <option value="bus">Hand over to Bus</option>
                  </Select>
                </Field>
                {editForm.certificate_delivery_method === "courier" && (
                  <>
                    <Field label="Courier provider name">
                      <Input
                        value={editForm.courier_provider}
                        onChange={(e) => setEditForm({ ...editForm, courier_provider: e.target.value })}
                        placeholder="e.g. Pronto, Domex, Koombiyo"
                      />
                    </Field>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Field label="Payment option">
                        <Select
                          value={editForm.courier_payment_option}
                          onChange={(e) =>
                            setEditForm({ ...editForm, courier_payment_option: e.target.value })
                          }
                        >
                          <option value="">Not set</option>
                          <option value="paid">Paid</option>
                          <option value="cash_on_delivery">Cash on Delivery</option>
                        </Select>
                      </Field>
                      <Field label="Contact number">
                        <Input
                          value={editForm.courier_contact_number}
                          onChange={(e) =>
                            setEditForm({ ...editForm, courier_contact_number: e.target.value })
                          }
                        />
                      </Field>
                    </div>
                  </>
                )}
                {editForm.certificate_delivery_method === "bus" && (
                  <>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Field label="Bus route number">
                        <Input
                          value={editForm.bus_route_number}
                          onChange={(e) => setEditForm({ ...editForm, bus_route_number: e.target.value })}
                        />
                      </Field>
                      <Field label="Bus route name">
                        <Input
                          value={editForm.bus_route_name}
                          onChange={(e) => setEditForm({ ...editForm, bus_route_name: e.target.value })}
                        />
                      </Field>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Field label="Time">
                        <Input
                          value={editForm.bus_time}
                          onChange={(e) => setEditForm({ ...editForm, bus_time: e.target.value })}
                          placeholder="e.g. 10:30 AM"
                        />
                      </Field>
                      <Field label="Contact number">
                        <Input
                          value={editForm.bus_contact_number}
                          onChange={(e) => setEditForm({ ...editForm, bus_contact_number: e.target.value })}
                        />
                      </Field>
                    </div>
                  </>
                )}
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
                <Field label="Name with initials" hint="e.g. K. Weerasinghe.">
                  <Input
                    value={form.initial_name}
                    onChange={(e) => setForm({ ...form, initial_name: e.target.value })}
                    placeholder="e.g. K. Weerasinghe"
                  />
                </Field>
                <Field label="Name on certificate" hint="Defaults to the full name.">
                  <Select
                    value={form.certificate_name_mode}
                    onChange={(e) => setForm({ ...form, certificate_name_mode: e.target.value })}
                  >
                    <option value="full">Full name</option>
                    <option value="initial">Name with initials</option>
                  </Select>
                </Field>
                <Field label="Joined date" hint="Date the student joined the academy.">
                  <Input
                    type="date"
                    value={form.joined_date}
                    onChange={(e) => setForm({ ...form, joined_date: e.target.value })}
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
                <div className="grid gap-3 sm:grid-cols-2">
                  {locationPicker(
                    "city",
                    "City",
                    cities,
                    form.city_id,
                    (next) => setForm({ ...form, city_id: next }),
                    "create",
                  )}
                  {locationPicker(
                    "district",
                    "District",
                    districts,
                    form.district_id,
                    (next) => setForm({ ...form, district_id: next }),
                    "create",
                  )}
                </div>
                {locationPicker(
                  "country",
                  "Country",
                  countries,
                  form.country_id,
                  (next) => setForm({ ...form, country_id: next }),
                  "create",
                )}
                {batchPicker(form.batch_id, (next) => setForm({ ...form, batch_id: next }), "create")}
                {sectionPicker(form.section_id, (next) => setForm({ ...form, section_id: next }), "create")}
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
