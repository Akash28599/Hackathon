"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Float, MeshDistortMaterial, Sparkles } from "@react-three/drei";
import { Bloom, EffectComposer } from "@react-three/postprocessing";
import * as THREE from "three";

export type OrbState = "idle" | "listening" | "thinking" | "speaking" | "handing_off";
export type AgentPersona = "metamate" | "ava" | "human";

interface OrbProps {
  state: OrbState;
  persona: AgentPersona;
  audioLevel?: number;
}

function OrbMeshes({ state, persona, audioLevel = 0.2 }: OrbProps) {
  const mainRef = useRef<THREE.Mesh>(null);
  const partnerRef = useRef<THREE.Mesh>(null);
  const ringRef = useRef<THREE.Mesh>(null);
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    const onVis = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const primaryColor = persona === "ava" ? "#14B8A6" : "#702CF5";
  const emissiveColor = persona === "ava" ? "#0D9488" : "#5B21B6";

  useFrame(({ clock }) => {
    if (hidden) return;
    const t = clock.getElapsedTime();

    if (mainRef.current) {
      let scale = 1.0 + Math.sin(t * 1.6) * 0.03;
      if (state === "listening") {
        scale = 1.03 + audioLevel * 0.22 + Math.sin(t * 5) * 0.04;
      } else if (state === "speaking") {
        scale = 1.06 + Math.abs(Math.sin(t * 7.5)) * 0.16;
      } else if (state === "thinking") {
        scale = 0.98 + Math.sin(t * 4) * 0.05;
      } else if (state === "handing_off") {
        scale = 0.78;
        mainRef.current.position.x = THREE.MathUtils.lerp(mainRef.current.position.x, -0.68, 0.08);
      }
      if (state !== "handing_off") {
        mainRef.current.position.x = THREE.MathUtils.lerp(mainRef.current.position.x, 0, 0.08);
      }
      mainRef.current.scale.setScalar(scale);
      mainRef.current.rotation.y = t * (state === "thinking" ? 1.4 : 0.35);
    }

    if (partnerRef.current) {
      const targetScale = state === "handing_off" ? 0.68 : 0.001;
      partnerRef.current.scale.setScalar(
        THREE.MathUtils.lerp(partnerRef.current.scale.x, targetScale, 0.1)
      );
      partnerRef.current.position.x = 0.72 + Math.cos(t * 2) * 0.08;
      partnerRef.current.position.y = Math.sin(t * 2) * 0.1;
    }

    if (ringRef.current) {
      ringRef.current.rotation.z = t * (state === "thinking" ? 1.8 : 0.25);
      ringRef.current.rotation.x = Math.PI / 2.6 + Math.sin(t * 0.8) * 0.15;
    }
  });

  const distort = useMemo(() => {
    if (state === "speaking") return 0.42;
    if (state === "listening") return 0.32;
    if (state === "thinking") return 0.48;
    return 0.22;
  }, [state]);

  return (
    <>
      <ambientLight intensity={0.6} />
      <pointLight position={[3, 3, 4]} intensity={2.2} color={primaryColor} />
      <pointLight position={[-3, -2, 2]} intensity={1.1} color="#38BDF8" />

      <Float speed={1.8} rotationIntensity={0.25} floatIntensity={0.3}>
        <mesh ref={mainRef}>
          <icosahedronGeometry args={[1.15, 16]} />
          <MeshDistortMaterial
            color={primaryColor}
            emissive={emissiveColor}
            emissiveIntensity={state === "speaking" ? 1.2 : 0.65}
            roughness={0.18}
            metalness={0.35}
            distort={distort}
            speed={state === "thinking" ? 4.2 : 2.0}
          />
        </mesh>

        <mesh ref={partnerRef} scale={0.001}>
          <icosahedronGeometry args={[0.95, 12]} />
          <MeshDistortMaterial
            color="#14B8A6"
            emissive="#0D9488"
            emissiveIntensity={0.85}
            roughness={0.2}
            metalness={0.3}
            distort={0.25}
            speed={2.2}
          />
        </mesh>

        <mesh ref={ringRef}>
          <torusGeometry args={[1.65, 0.02, 16, 80]} />
          <meshStandardMaterial
            color={primaryColor}
            emissive={primaryColor}
            emissiveIntensity={state === "thinking" ? 1.4 : 0.5}
            transparent
            opacity={0.55}
          />
        </mesh>
      </Float>

      <Sparkles
        count={state === "thinking" ? 60 : 28}
        scale={3.8}
        size={state === "thinking" ? 2.6 : 1.6}
        speed={state === "thinking" ? 1.4 : 0.4}
        color={primaryColor}
      />

      <EffectComposer>
        <Bloom mipmapBlur luminanceThreshold={0.2} intensity={0.75} />
      </EffectComposer>
    </>
  );
}

export default function OrbScene(props: OrbProps) {
  return (
    <Canvas
      dpr={[1, 1.5]}
      camera={{ position: [0, 0, 4.2], fov: 42 }}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
    >
      <OrbMeshes {...props} />
    </Canvas>
  );
}
