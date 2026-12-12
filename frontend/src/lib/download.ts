import { API_BASE, tokenStore } from "./api";

export type DownloadPhase = "preparing" | "downloading" | "saving";

export interface DownloadProgress {
  phase: DownloadPhase;
  received: number;
  total: number | null;
}

export type ProgressHandler = (progress: DownloadProgress) => void;

/**
 * POST/GET a file and report live progress while the server builds it and while
 * the bytes are downloading. Content-Length is used for a percentage when the
 * server provides it; otherwise the UI falls back to elapsed time + bytes.
 */
export async function downloadFile(
  path: string,
  init: { method?: string; body?: unknown },
  filename: string,
  onProgress?: ProgressHandler,
): Promise<void> {
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (tokenStore.access) headers["Authorization"] = `Bearer ${tokenStore.access}`;

  onProgress?.({ phase: "preparing", received: 0, total: null });

  const res = await fetch(`${API_BASE}${path}`, {
    method: init.method || "POST",
    headers,
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });

  if (!res.ok) {
    let message = "Download failed";
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
    } catch {
      /* keep generic message */
    }
    throw new Error(message);
  }

  const lengthHeader = res.headers.get("Content-Length");
  const total = lengthHeader ? Number(lengthHeader) : null;
  const chunks: BlobPart[] = [];
  let received = 0;

  const reader = res.body?.getReader();
  if (reader) {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value) {
        chunks.push(value);
        received += value.length;
        onProgress?.({ phase: "downloading", received, total });
      }
    }
  } else {
    const blob = await res.blob();
    chunks.push(blob);
    received = blob.size;
  }

  onProgress?.({ phase: "saving", received, total });

  const url = window.URL.createObjectURL(new Blob(chunks));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
