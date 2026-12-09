import { useEffect, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent, PointerEvent as ReactPointerEvent } from "react";
import { useAuth } from "../store/auth";

const SIZE = 56; // h-14 / w-14
const EDGE = 8;
const STORAGE_KEY = "lms-wa-float-pos";

function clampPos(x: number, y: number) {
  if (typeof window === "undefined") return { x, y };
  const maxX = Math.max(EDGE, window.innerWidth - SIZE - EDGE);
  const maxY = Math.max(EDGE, window.innerHeight - SIZE - EDGE);
  return {
    x: Math.min(Math.max(EDGE, x), maxX),
    y: Math.min(Math.max(EDGE, y), maxY),
  };
}

function initialPos() {
  if (typeof window === "undefined") return { x: 0, y: 0 };
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (Number.isFinite(saved?.x) && Number.isFinite(saved?.y)) {
      return clampPos(saved.x, saved.y);
    }
  } catch {
    // ignore unreadable saved positions
  }
  return clampPos(window.innerWidth - SIZE - 20, window.innerHeight - SIZE - 20);
}

/** Floating WhatsApp chat button — drag it anywhere; the position is remembered. */
export default function WhatsAppFloat() {
  const { settings } = useAuth();
  const [pos, setPos] = useState(initialPos);
  const [dragging, setDragging] = useState(false);
  const dragRef = useRef<{ startX: number; startY: number; originX: number; originY: number } | null>(null);
  const movedRef = useRef(false);

  useEffect(() => {
    const onResize = () => setPos((p) => clampPos(p.x, p.y));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(pos));
    } catch {
      // storage may be unavailable (private mode)
    }
  }, [pos]);

  const raw = (settings?.whatsapp_number || "").replace(/[^\d]/g, "");
  if (!raw) return null;

  const msg = encodeURIComponent(settings?.whatsapp_message || "Hello, I'd like to know more about your programmes.");
  const href = `https://wa.me/${raw}?text=${msg}`;

  const onPointerDown = (e: ReactPointerEvent<HTMLAnchorElement>) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    dragRef.current = { startX: e.clientX, startY: e.clientY, originX: pos.x, originY: pos.y };
    movedRef.current = false;
    setDragging(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
    e.preventDefault();
  };

  const onPointerMove = (e: ReactPointerEvent<HTMLAnchorElement>) => {
    const drag = dragRef.current;
    if (!drag) return;
    const dx = e.clientX - drag.startX;
    const dy = e.clientY - drag.startY;
    if (Math.abs(dx) + Math.abs(dy) > 4) movedRef.current = true;
    if (movedRef.current) setPos(clampPos(drag.originX + dx, drag.originY + dy));
  };

  const onPointerUp = (e: ReactPointerEvent<HTMLAnchorElement>) => {
    if (!dragRef.current) return;
    dragRef.current = null;
    setDragging(false);
    try {
      e.currentTarget.releasePointerCapture?.(e.pointerId);
    } catch {
      // pointer may already be released
    }
  };

  const onClick = (e: ReactMouseEvent<HTMLAnchorElement>) => {
    // A drag should move the button, not open WhatsApp
    if (movedRef.current) {
      e.preventDefault();
      movedRef.current = false;
    }
  };

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Chat with us on WhatsApp (drag to move)"
      title="Chat on WhatsApp — drag to move"
      draggable={false}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onClick={onClick}
      style={{ left: pos.x, top: pos.y, touchAction: "none" }}
      className={`group fixed z-50 flex h-14 w-14 select-none items-center justify-center rounded-full bg-[#25D366] text-white shadow-lg ${
        dragging ? "cursor-grabbing scale-105 shadow-xl" : "cursor-grab transition hover:scale-110 hover:shadow-xl"
      }`}
    >
      <span className="pointer-events-none absolute inline-flex h-full w-full animate-ping rounded-full bg-[#25D366] opacity-30" />
      <svg viewBox="0 0 32 32" className="pointer-events-none relative h-7 w-7 fill-current" aria-hidden="true">
        <path d="M16.04 3C9.4 3 4 8.4 4 15.03c0 2.34.68 4.53 1.87 6.39L4 29l7.75-1.82a11.9 11.9 0 0 0 4.29.83c6.63 0 12.03-5.4 12.03-12.03C28.07 8.4 22.67 3 16.04 3zm0 21.9c-1.42 0-2.81-.38-4.03-1.1l-.29-.17-4.6 1.08 1.09-4.48-.19-.3a9.86 9.86 0 0 1-1.5-5.24c0-5.47 4.45-9.92 9.93-9.92 5.47 0 9.92 4.45 9.92 9.92s-4.45 9.21-9.33 9.21zm5.45-7.42c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.95 1.17-.17.2-.35.22-.65.07-.3-.15-1.25-.46-2.38-1.47-.88-.78-1.47-1.75-1.65-2.05-.17-.3-.02-.46.13-.61.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.02-.52-.07-.15-.67-1.62-.92-2.22-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.8.37-.27.3-1.04 1.02-1.04 2.49s1.07 2.89 1.22 3.09c.15.2 2.1 3.2 5.08 4.49.71.3 1.26.49 1.69.63.71.23 1.36.2 1.87.12.57-.09 1.76-.72 2-1.41.25-.7.25-1.29.17-1.41-.07-.12-.27-.2-.57-.35z" />
      </svg>
    </a>
  );
}
