"use client";

import { useEffect, useRef } from "react";

type Star = {
  x: number;
  y: number;
  r: number;
  base: number;
  amp: number;
  speed: number;
  phase: number;
  tint: string;
};

type Meteor = {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
};

const TINTS = [
  "255,255,255",
  "255,255,255",
  "209,250,224",
  "186,230,253",
  "209,250,229",
];

/** Fixed milky-way backdrop: twinkling mint/sky starfield with occasional shooting stars. */
export function CosmosBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvasEl = canvasRef.current;
    const context = canvasEl?.getContext("2d");
    if (!canvasEl || !context) return;
    const canvas: HTMLCanvasElement = canvasEl;
    const ctx: CanvasRenderingContext2D = context;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let stars: Star[] = [];
    let meteors: Meteor[] = [];
    let w = 0;
    let h = 0;
    let nextMeteorAt = performance.now() + 5000;

    function seed() {
      const count = Math.min(220, Math.floor((w * h) / 9000));
      stars = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: Math.random() * 1.3 + 0.3,
        base: Math.random() * 0.5 + 0.25,
        amp: Math.random() * 0.35 + 0.1,
        speed: Math.random() * 1.4 + 0.4,
        phase: Math.random() * Math.PI * 2,
        tint: TINTS[Math.floor(Math.random() * TINTS.length)],
      }));
    }

    function resize(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      seed();
    }

    function drawFrame(ctx: CanvasRenderingContext2D, t: number) {
      ctx.clearRect(0, 0, w, h);
      const time = t / 1000;
      for (const star of stars) {
        const alpha = reduced
          ? star.base
          : star.base + star.amp * Math.sin(time * star.speed + star.phase);
        ctx.beginPath();
        ctx.fillStyle = `rgba(${star.tint},${Math.max(0, Math.min(1, alpha)).toFixed(3)})`;
        ctx.arc(star.x, star.y, star.r, 0, Math.PI * 2);
        ctx.fill();
      }
      if (!reduced) {
        if (time * 1000 > nextMeteorAt) {
          nextMeteorAt = time * 1000 + 6000 + Math.random() * 6000;
          const mx = w * (0.25 + Math.random() * 0.7);
          meteors.push({
            x: mx,
            y: -20,
            vx: -(3 + Math.random() * 3),
            vy: 4 + Math.random() * 3,
            life: 0,
            maxLife: 60 + Math.random() * 30,
          });
        }
        meteors = meteors.filter((m) => m.life < m.maxLife);
        for (const m of meteors) {
          m.life += 1;
          m.x += m.vx;
          m.y += m.vy;
          const fade = 1 - m.life / m.maxLife;
          const tailX = m.x - m.vx * 9;
          const tailY = m.y - m.vy * 9;
          const gradient = ctx.createLinearGradient(m.x, m.y, tailX, tailY);
          gradient.addColorStop(0, `rgba(224,242,254,${(0.9 * fade).toFixed(3)})`);
          gradient.addColorStop(1, "rgba(224,242,254,0)");
          ctx.strokeStyle = gradient;
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.moveTo(m.x, m.y);
          ctx.lineTo(tailX, tailY);
          ctx.stroke();
        }
      }
    }

    function loop(t: number) {
      if (!document.hidden) drawFrame(ctx, t);
      raf = requestAnimationFrame(loop);
    }

    const onResize = () => resize(canvas, ctx);
    resize(canvas, ctx);
    window.addEventListener("resize", onResize);
    if (reduced) {
      drawFrame(ctx, 1200);
    } else {
      raf = requestAnimationFrame(loop);
    }
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return (
    <div aria-hidden className="cosmos">
      <div className="cosmos-band" />
      <div className="cosmos-core" />
      <div className="cosmos-nebula-a anim-float-slow" />
      <div className="cosmos-nebula-b anim-float" />
      <canvas ref={canvasRef} />
    </div>
  );
}
