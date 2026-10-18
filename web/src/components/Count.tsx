import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "../hooks";

/**
 * A number that ticks to its new value (the funnel counts, D48). The value always comes from code;
 * only the way it arrives moves. With reduced motion it simply changes.
 */
export function Count({ value, ms = 650 }: { value: number; ms?: number }) {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(value);
  const from = useRef(value);

  useEffect(() => {
    if (reduced || from.current === value) {
      from.current = value;
      setShown(value);
      return;
    }
    const start = performance.now();
    const a = from.current;
    let raf = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(Math.round(a + (value - a) * eased));
      if (t < 1) raf = requestAnimationFrame(step);
      else from.current = value;
    };
    raf = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(raf);
      from.current = value;
    };
  }, [value, ms, reduced]);

  return <span className="count">{shown.toLocaleString("en-IN")}</span>;
}
