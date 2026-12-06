import { useState } from "react";

const prefersReducedMotion =
  typeof window !== "undefined" &&
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// The two steel doors that swing open once when the app loads.
export default function Doors() {
  const [gone, setGone] = useState(prefersReducedMotion);
  if (gone) return null;

  return (
    <div className="doors" aria-hidden="true">
      <div className="door door-left">
        <span className="door-panel" />
        <span className="handle" />
      </div>
      <div className="door door-right" onAnimationEnd={() => setGone(true)}>
        <span className="door-panel" />
        <span className="handle" />
        <span className="keyhole" />
      </div>
    </div>
  );
}
