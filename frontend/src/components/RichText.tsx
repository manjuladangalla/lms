import { useState } from "react";
import type { ReactNode } from "react";

/**
 * Lightweight, dependency-free rich text for programme summaries/descriptions.
 *
 * Supports the formatting people already use when drafting WhatsApp posts:
 *   *bold*      **bold**      _italic_   __italic__   ~strikethrough~   ~~strike~~
 *   https://auto-linked URLs, line breaks, and flag emoji (rendered as images
 *   because Windows has no flag glyphs and shows "LK" instead).
 *
 * Everything is rendered as React nodes — no dangerouslySetInnerHTML, so pasted
 * content can never inject markup.
 */

const INLINE_RE =
  /(\*\*[^*\n]+\*\*|\*[^*\n]+\*|__[^_\n]+__|_[^_\n]+_|~~[^~\n]+~~|~[^~\n]+~|https?:\/\/[^\s<>()]+)/gu;

const FLAG_SPLIT_RE = /([\u{1F1E6}-\u{1F1FF}]{2})/gu;
const FLAG_TEST_RE = /^[\u{1F1E6}-\u{1F1FF}]{2}$/u;
const URL_TEST_RE = /^https?:\/\//i;
const TRAILING_PUNCT = /[.,;:!?]+$/;

/** Visible-character budget, shared across the whole render. */
interface Budget {
  left: number;
  cut: boolean;
}

const flagCode = (emoji: string): string =>
  Array.from(emoji)
    .map((ch) => String.fromCharCode((ch.codePointAt(0) || 0) - 0x1f1e6 + 65))
    .join("")
    .toLowerCase();

/** A country flag as an image, with a graceful fall back to the raw emoji. */
function Flag({ emoji }: { emoji: string }) {
  const code = flagCode(emoji);
  const [src, setSrc] = useState(`/flags/${code}.svg`);
  const [failed, setFailed] = useState(false);

  if (failed) return <span>{emoji}</span>;
  return (
    <img
      src={src}
      alt={code.toUpperCase()}
      title={code.toUpperCase()}
      loading="lazy"
      className="inline-block h-[0.95em] w-[1.4em] rounded-[2px] object-cover align-[-0.15em]"
      onError={() => {
        // Unknown local flag → try the CDN once, then give up and show the emoji.
        if (src.startsWith("/flags/")) setSrc(`https://flagcdn.com/${code}.svg`);
        else setFailed(true);
      }}
    />
  );
}

/** Plain run of text: flags become images, everything else stays as-is. */
function renderText(text: string, keyPrefix: string, budget: Budget | null): ReactNode[] {
  const nodes: ReactNode[] = [];
  text.split(FLAG_SPLIT_RE).forEach((part, i) => {
    if (!part) return;

    if (FLAG_TEST_RE.test(part)) {
      if (budget) {
        if (budget.left <= 0) {
          budget.cut = true;
          return;
        }
        budget.left -= 1;
      }
      nodes.push(<Flag key={`${keyPrefix}-flag-${i}`} emoji={part} />);
      return;
    }

    if (!budget) {
      nodes.push(part);
      return;
    }

    if (budget.left <= 0) {
      budget.cut = true;
      return;
    }
    const chars = Array.from(part);
    if (chars.length <= budget.left) {
      budget.left -= chars.length;
      nodes.push(part);
      return;
    }
    nodes.push(chars.slice(0, budget.left).join(""));
    budget.left = 0;
    budget.cut = true;
  });
  return nodes;
}

function renderInline(text: string, keyPrefix: string, budget: Budget | null): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  INLINE_RE.lastIndex = 0;

  while ((match = INLINE_RE.exec(text)) !== null) {
    if (budget && budget.left <= 0) {
      budget.cut = true;
      break;
    }

    const token = match[0];
    const start = match.index;
    if (start > last) nodes.push(...renderText(text.slice(last, start), `${keyPrefix}-p${last}`, budget));
    // The gap may have used the last of the budget — don't open an empty element.
    if (budget && budget.left <= 0) {
      budget.cut = true;
      break;
    }

    const key = `${keyPrefix}-i${start}`;
    const inner = (s: string) => renderText(s, `${key}-in`, budget);

    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(
        <strong key={key} className="font-bold">
          {inner(token.slice(2, -2))}
        </strong>
      );
    } else if (token.startsWith("__") && token.endsWith("__")) {
      nodes.push(
        <em key={key} className="italic">
          {inner(token.slice(2, -2))}
        </em>
      );
    } else if (token.startsWith("~~") && token.endsWith("~~")) {
      nodes.push(
        <s key={key} className="line-through">
          {inner(token.slice(2, -2))}
        </s>
      );
    } else if (token.startsWith("*") && token.endsWith("*") && token.length > 2) {
      nodes.push(
        <strong key={key} className="font-bold">
          {inner(token.slice(1, -1))}
        </strong>
      );
    } else if (token.startsWith("_") && token.endsWith("_") && token.length > 2) {
      nodes.push(
        <em key={key} className="italic">
          {inner(token.slice(1, -1))}
        </em>
      );
    } else if (token.startsWith("~") && token.endsWith("~") && token.length > 2) {
      nodes.push(
        <s key={key} className="line-through">
          {inner(token.slice(1, -1))}
        </s>
      );
    } else if (URL_TEST_RE.test(token)) {
      const trailing = token.match(TRAILING_PUNCT)?.[0] ?? "";
      const href = trailing ? token.slice(0, -trailing.length) : token;
      nodes.push(
        <a
          key={key}
          href={href}
          target="_blank"
          rel="noreferrer noopener"
          className="break-words font-semibold text-primary underline underline-offset-2"
        >
          {href}
        </a>
      );
      if (trailing) nodes.push(trailing);
    } else {
      nodes.push(token);
    }

    last = start + token.length;
  }

  if (!budget?.cut && last < text.length) {
    nodes.push(...renderText(text.slice(last), `${keyPrefix}-p${last}`, budget));
  }
  return nodes;
}

/** Drop trailing whitespace so a truncated line doesn't end with a gap before "…". */
function trimTail(nodes: ReactNode[]): ReactNode[] {
  const out = [...nodes];
  while (out.length) {
    const lastNode = out[out.length - 1];
    if (typeof lastNode !== "string") break;
    const trimmed = lastNode.replace(/\s+$/, "");
    if (trimmed) {
      out[out.length - 1] = trimmed;
      break;
    }
    out.pop();
  }
  return out;
}

export default function RichText({
  text,
  className = "",
  maxChars,
}: {
  text?: string | null;
  className?: string;
  /** Show at most this many visible characters, then an ellipsis. Markers/flags handled safely. */
  maxChars?: number;
}) {
  if (!text) return null;

  const budget: Budget | null = maxChars && maxChars > 0 ? { left: maxChars, cut: false } : null;
  let nodes = renderInline(text, "rt", budget);
  if (budget?.cut) nodes = [...trimTail(nodes), "…"];

  return <div className={`whitespace-pre-line break-words ${className}`}>{nodes}</div>;
}
