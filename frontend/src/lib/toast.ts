/** Tiny toast store — no dependencies. Rendered by <Toaster />. */

export type ToastKind = "success" | "error" | "info";

export interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

type Listener = (items: ToastItem[]) => void;

let items: ToastItem[] = [];
let seq = 1;
const listeners = new Set<Listener>();

const emit = () => {
  const snapshot = [...items];
  listeners.forEach((fn) => fn(snapshot));
};

function push(kind: ToastKind, message: string) {
  const id = seq++;
  items = [...items, { id, kind, message }].slice(-4);
  emit();
  window.setTimeout(() => dismiss(id), kind === "error" ? 6000 : 4000);
  return id;
}

function dismiss(id: number) {
  items = items.filter((i) => i.id !== id);
  emit();
}

export const toast = {
  success: (message: string) => push("success", message),
  error: (message: string) => push("error", message),
  info: (message: string) => push("info", message),
  dismiss,
};

export function subscribeToasts(fn: Listener): () => void {
  listeners.add(fn);
  fn([...items]);
  return () => {
    listeners.delete(fn);
  };
}
