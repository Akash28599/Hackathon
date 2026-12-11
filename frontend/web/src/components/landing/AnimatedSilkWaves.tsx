"use client";

import { useEffect, useRef } from "react";

/**
 * Bottom silk waves of the hero, drawn inside the hero's <svg viewBox="0 0 1440 700">.
 * Shapes come from layered sine waves sampled across the width and joined with
 * Catmull-Rom curves, so every frame is smooth. Animated with requestAnimationFrame
 * (pauses automatically in background tabs); still when `animate` is false.
 */

type Point = [number, number];

const BOTTOM = 710;

/** Smooth path through points (Catmull-Rom converted to cubic Béziers). */
function smoothPath(points: Point[]): string {
  let d = `M${points[0][0].toFixed(1)},${points[0][1].toFixed(1)}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i - 1] ?? points[i];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[i + 2] ?? p2;
    const c1x = p1[0] + (p2[0] - p0[0]) / 6;
    const c1y = p1[1] + (p2[1] - p0[1]) / 6;
    const c2x = p2[0] - (p3[0] - p1[0]) / 6;
    const c2y = p2[1] - (p3[1] - p1[1]) / 6;
    d += ` C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
  }
  return d;
}

function sample(x0: number, x1: number, count: number, y: (x: number) => number): Point[] {
  return Array.from({ length: count }, (_, i) => {
    const x = x0 + ((x1 - x0) * i) / (count - 1);
    return [x, y(x)];
  });
}

/** Lavender crest across the full width (and the white highlight that rides it). */
function crestY(x: number, t: number, phase = 0): number {
  return (
    605 +
    24 * Math.sin(x * 0.0045 + t * 0.35 + phase) +
    13 * Math.sin(x * 0.0095 - t * 0.5 + 1.3 + phase)
  );
}

function shapes(t: number) {
  const crest = sample(-10, 1450, 11, (x) => crestY(x, t));
  const line = sample(-10, 1450, 11, (x) => crestY(x, t, 0.35) + 20);
  // Gold wash rises from the bottom-left (x=190) toward the right edge
  const gold = sample(190, 1450, 9, (x) => {
    const ramp = Math.min(1, (x - 190) / 260);
    const base = 708 - ((x - 190) / 1260) * 155;
    return base + ramp * 20 * Math.sin(x * 0.005 - t * 0.28 + 0.6);
  });
  return {
    crest: `${smoothPath(crest)} L1450,${BOTTOM} L-10,${BOTTOM} Z`,
    gold: `${smoothPath(gold)} L1450,${BOTTOM} Z`,
    line: smoothPath(line),
  };
}

const INITIAL = shapes(0);

export function AnimatedSilkWaves({ animate }: { animate: boolean }) {
  const crestRef = useRef<SVGPathElement>(null);
  const goldRef = useRef<SVGPathElement>(null);
  const lineRef = useRef<SVGPathElement>(null);

  useEffect(() => {
    if (!animate) {
      crestRef.current?.setAttribute("d", INITIAL.crest);
      goldRef.current?.setAttribute("d", INITIAL.gold);
      lineRef.current?.setAttribute("d", INITIAL.line);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const s = shapes((now - start) / 1000);
      crestRef.current?.setAttribute("d", s.crest);
      goldRef.current?.setAttribute("d", s.gold);
      lineRef.current?.setAttribute("d", s.line);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [animate]);

  return (
    <>
      {/* Lavender-purple silk wave across the bottom edge */}
      <path ref={crestRef} d={INITIAL.crest} fill="url(#silkPurpleBottom)" />
      {/* Bottom-right golden wash */}
      <path ref={goldRef} d={INITIAL.gold} fill="url(#silkGoldBottom)" opacity="0.85" />
      {/* Luminous highlight riding the crest */}
      <path
        ref={lineRef}
        d={INITIAL.line}
        stroke="#FFFFFF"
        strokeOpacity="0.55"
        strokeWidth="2"
        fill="none"
      />
    </>
  );
}
