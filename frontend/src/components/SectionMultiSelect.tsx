import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import type { Section } from "../lib/types";

/** Dropdown with checkboxes so two or more sections can be selected together. */
export default function SectionMultiSelect({
  sections,
  value,
  onChange,
  className = "",
}: {
  sections: Section[];
  value: string[];
  onChange: (ids: string[]) => void;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const toggle = (id: string) =>
    onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);

  const label =
    value.length === 0
      ? "All sections"
      : value.length === 1
        ? sections.find((s) => s.id === value[0])?.name || "1 section"
        : `${value.length} sections`;

  return (
    <div className={`relative ${className}`} ref={ref}>
      <button
        type="button"
        className="input flex w-full items-center justify-between gap-2 text-left"
        onClick={() => setOpen((o) => !o)}
      >
        <span className="truncate">{label}</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-muted" />
      </button>
      {open && (
        <div className="absolute z-40 mt-1 max-h-64 w-full min-w-56 overflow-auto rounded-xl border border-border bg-surface p-2 shadow-lg">
          {sections.length === 0 ? (
            <p className="px-2 py-1.5 text-sm text-muted">No sections</p>
          ) : (
            sections.map((s) => (
              <label
                key={s.id}
                className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface2"
              >
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-primary"
                  checked={value.includes(s.id)}
                  onChange={() => toggle(s.id)}
                />
                <span className="truncate">{s.name}</span>
              </label>
            ))
          )}
          {value.length > 0 && (
            <button
              type="button"
              className="mt-1 w-full rounded-lg px-2 py-1.5 text-left text-xs text-primary hover:bg-surface2"
              onClick={() => onChange([])}
            >
              Clear selection
            </button>
          )}
        </div>
      )}
    </div>
  );
}
