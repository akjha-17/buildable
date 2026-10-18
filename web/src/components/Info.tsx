// The "i" button and its note: how a section's data was made, or what a step does, out of the way until asked for.
// The note is drawn over the page (a portal), so no scrolling box clips it. It follows its button when the page
// scrolls, and closes on a second click, a click anywhere else, Escape, or once its button scrolls out of sight.

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

const GAP = 6;
const EDGE = 8;

export function Info({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState<{ top: number; left: number; width: number } | null>(null);
  const [moved, setMoved] = useState(0); // bumped on scroll and resize, to place the note again
  const button = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);

  // Below the button and right-aligned to it; above it when there is no room below; always inside the window.
  useLayoutEffect(() => {
    if (!open) {
      setAt(null);
      return;
    }
    const b = button.current?.getBoundingClientRect();
    if (!b) return;
    // Gone under the docked bars at the top, or off the bottom: close rather than float over them.
    const docked = Math.max(0, ...[".topbar", ".run-head"].map((s) => document.querySelector(s)?.getBoundingClientRect().bottom ?? 0));
    if (b.top < docked || b.top > window.innerHeight) {
      setOpen(false);
      return;
    }
    const width = Math.min(340, window.innerWidth - 2 * EDGE);
    const left = Math.max(EDGE, Math.min(b.right - width, window.innerWidth - width - EDGE));
    const height = pop.current?.offsetHeight ?? 0;
    const below = b.bottom + GAP;
    const top = below + height > window.innerHeight - EDGE && b.top - GAP - height > EDGE ? b.top - GAP - height : below;
    setAt((now) => (now && now.top === top && now.left === left && now.width === width ? now : { top, left, width }));
  }, [open, at, moved]);

  useEffect(() => {
    if (!open) return;
    const inside = (target: EventTarget | null) =>
      target instanceof Node && (button.current?.contains(target) || pop.current?.contains(target));
    const down = (e: PointerEvent) => {
      if (!inside(e.target)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    let frame = 0;
    const away = (e: Event) => {
      if (inside(e.target)) return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => setMoved((n) => n + 1));
    };
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("keydown", key);
    window.addEventListener("scroll", away, true);
    window.addEventListener("resize", away);
    return () => {
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("keydown", key);
      window.removeEventListener("scroll", away, true);
      window.removeEventListener("resize", away);
      cancelAnimationFrame(frame);
    };
  }, [open]);

  return (
    <span className={`info ${className}`}>
      <button
        ref={button}
        type="button"
        className="info-btn"
        aria-label={label}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((s) => !s);
        }}
      >
        i
      </button>
      {open &&
        createPortal(
          <div
            ref={pop}
            className="info-pop"
            role="note"
            aria-label={label}
            style={at ? { top: at.top, left: at.left, width: at.width } : { top: -9999, left: -9999 }}
            onClick={(e) => e.stopPropagation()}
          >
            {children}
          </div>,
          document.body,
        )}
    </span>
  );
}
