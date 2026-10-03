"use client";

import { useEffect, useRef } from "react";

export function MouseGlow() {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!window.matchMedia("(pointer: fine)").matches) return;
    let raf = 0;
    let px = 0;
    let py = 0;

    const apply = () => {
      raf = 0;
      const el = ref.current;
      if (!el) return;
      el.style.setProperty("--glow-x", `${((px / window.innerWidth) - 0.5) * 72}px`);
      el.style.setProperty("--glow-y", `${((py / window.innerHeight) - 0.5) * 36}px`);
    };

    const onMove = (event: PointerEvent) => {
      px = event.clientX;
      py = event.clientY;
      if (!raf) raf = requestAnimationFrame(apply);
    };

    window.addEventListener("pointermove", onMove);
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);

  return <span ref={ref} className="hero-glow pointer-events-none absolute inset-0" aria-hidden />;
}
