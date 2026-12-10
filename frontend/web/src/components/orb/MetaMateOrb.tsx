"use client";

import dynamic from "next/dynamic";
import { Component, type ReactNode, useEffect, useState } from "react";
import type { AgentPersona, OrbState } from "./OrbScene";

export type { AgentPersona, OrbState };

const OrbScene = dynamic(() => import("./OrbScene"), {
  ssr: false,
  loading: () => <OrbFallback2D state="idle" persona="metamate" />,
});

function OrbFallback2D({ state, persona }: { state: OrbState; persona: AgentPersona }) {
  const gradient =
    persona === "ava"
      ? "from-teal-400 via-emerald-500 to-cyan-600 shadow-teal-500/40"
      : "from-violet-400 via-purple-600 to-indigo-700 shadow-violet-500/40";

  return (
    <div className="w-full h-full flex items-center justify-center">
      <div
        className={`relative h-28 w-28 rounded-full bg-gradient-to-br ${gradient} shadow-2xl transition-transform duration-500 ${
          state === "speaking"
            ? "scale-110 animate-pulse"
            : state === "thinking"
              ? "scale-95 animate-spin"
              : "scale-100"
        }`}
      >
        <div className="absolute inset-2 rounded-full bg-white/15 backdrop-blur-sm" />
      </div>
    </div>
  );
}

class WebGLErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}

export function MetaMateOrb({
  state = "idle",
  persona = "metamate",
  audioLevel = 0.2,
  className = "h-56 w-56",
}: {
  state?: OrbState;
  persona?: AgentPersona;
  audioLevel?: number;
  className?: string;
}) {
  const [reducedMotion, setReducedMotion] = useState(false);
  const [webglOk, setWebglOk] = useState(true);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = () => setReducedMotion(mq.matches);
    mq.addEventListener("change", onChange);

    try {
      const c = document.createElement("canvas");
      const gl = c.getContext("webgl2") || c.getContext("webgl");
      if (!gl) setWebglOk(false);
    } catch {
      setWebglOk(false);
    }
    return () => mq.removeEventListener("change", onChange);
  }, []);

  return (
    <div className={`relative ${className}`} aria-label={`MetaMate ${persona} orb (${state})`}>
      {reducedMotion || !webglOk ? (
        <OrbFallback2D state={state} persona={persona} />
      ) : (
        <WebGLErrorBoundary fallback={<OrbFallback2D state={state} persona={persona} />}>
          <OrbScene state={state} persona={persona} audioLevel={audioLevel} />
        </WebGLErrorBoundary>
      )}
    </div>
  );
}
