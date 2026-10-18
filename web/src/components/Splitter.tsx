import { useRef, type KeyboardEvent, type PointerEvent } from "react";

/** A draggable divider between two columns. It reports how far it moved; the page decides what that means. */
export function Splitter({ label, onMove, onDone }: { label: string; onMove: (dx: number) => void; onDone?: () => void }) {
  const last = useRef<number | null>(null);
  const down = (event: PointerEvent<HTMLDivElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    last.current = event.clientX;
    document.body.classList.add("dragging-cols");
  };
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (last.current === null) return;
    onMove(event.clientX - last.current);
    last.current = event.clientX;
  };
  const up = () => {
    if (last.current === null) return;
    last.current = null;
    document.body.classList.remove("dragging-cols");
    onDone?.();
  };
  const key = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowLeft") onMove(-24);
    else if (event.key === "ArrowRight") onMove(24);
    else return;
    event.preventDefault();
    onDone?.();
  };
  return (
    <div
      className="splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      tabIndex={0}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
      onKeyDown={key}
    >
      <span className="splitter-grip" />
    </div>
  );
}
