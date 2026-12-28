"use client";

import { Component, ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { ExtrudeGeometry, Shape } from "three";
import type { Group, Mesh } from "three";
import HeroFallbackIllustration from "@/components/landing/HeroFallbackIllustration";

function supportsWebGL(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

class CanvasErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function ShieldMesh({ position }: { position: [number, number, number] }) {
  const geom = useMemo(() => {
    const s = new Shape();
    s.moveTo(0, 0.56);
    s.lineTo(0.46, 0.36);
    s.lineTo(0.42, -0.08);
    s.quadraticCurveTo(0.32, -0.44, 0, -0.6);
    s.quadraticCurveTo(-0.32, -0.44, -0.42, -0.08);
    s.lineTo(-0.46, 0.36);
    s.closePath();
    return new ExtrudeGeometry(s, {
      depth: 0.12,
      bevelEnabled: true,
      bevelThickness: 0.04,
      bevelSize: 0.03,
      bevelSegments: 2,
    });
  }, []);

  useEffect(() => () => geom.dispose(), [geom]);

  return (
    <group position={position}>
      <mesh geometry={geom} position={[0, 0, -0.06]}>
        <meshPhysicalMaterial
          color="#2F6BFF"
          emissive="#1D4ED8"
          emissiveIntensity={0.35}
          roughness={0.22}
          metalness={0.35}
          clearcoat={0.7}
        />
      </mesh>
      {/* Checkmark accent */}
      <mesh position={[-0.08, -0.05, 0.12]} rotation={[0, 0, -0.78]}>
        <boxGeometry args={[0.07, 0.2, 0.04]} />
        <meshBasicMaterial color="#22D3EE" />
      </mesh>
      <mesh position={[0.08, 0.02, 0.12]} rotation={[0, 0, 0.72]}>
        <boxGeometry args={[0.07, 0.34, 0.04]} />
        <meshBasicMaterial color="#FFFFFF" />
      </mesh>
    </group>
  );
}

function DocumentCard({
  position,
  rotation,
  color,
  headerColor,
  accentLine,
}: {
  position: [number, number, number];
  rotation: [number, number, number];
  color: string;
  headerColor: string;
  accentLine?: string;
}) {
  return (
    <group position={position} rotation={rotation}>
      <mesh>
        <boxGeometry args={[1.38, 1.85, 0.04]} />
        <meshStandardMaterial color={color} roughness={0.5} metalness={0.08} />
      </mesh>
      <mesh position={[-0.18, 0.64, 0.025]}>
        <planeGeometry args={[0.72, 0.09]} />
        <meshBasicMaterial color={headerColor} />
      </mesh>
      {[0.4, 0.24, 0.08, -0.08, -0.24, -0.4].map((y, idx) => (
        <mesh key={idx} position={[0, y, 0.025]}>
          <planeGeometry args={[idx % 2 === 0 ? 1.02 : 0.8, 0.05]} />
          <meshBasicMaterial
            color={accentLine && idx === 3 ? accentLine : "#94A3B8"}
          />
        </mesh>
      ))}
      <mesh position={[0.24, -0.64, 0.025]}>
        <planeGeometry args={[0.52, 0.08]} />
        <meshBasicMaterial color="#2F6BFF" />
      </mesh>
    </group>
  );
}

function GlassCube({
  position,
  size,
  color,
  speed,
  reducedMotion,
}: {
  position: [number, number, number];
  size: number;
  color: string;
  speed: number;
  reducedMotion: boolean;
}) {
  const ref = useRef<Mesh | null>(null);
  useFrame(({ clock }) => {
    if (!ref.current || reducedMotion) return;
    const t = clock.getElapsedTime() * speed;
    ref.current.rotation.x = t * 0.7;
    ref.current.rotation.y = t * 0.9;
    ref.current.position.y = position[1] + Math.sin(t * 1.4) * 0.14;
  });

  return (
    <mesh ref={ref} position={position}>
      <boxGeometry args={[size, size, size]} />
      <meshPhysicalMaterial
        color={color}
        transparent
        opacity={0.42}
        roughness={0.12}
        metalness={0.15}
        clearcoat={1}
        emissive={color}
        emissiveIntensity={0.25}
      />
    </mesh>
  );
}

function HeroAssembly({
  reducedMotion,
  mouseRef,
  compact,
}: {
  reducedMotion: boolean;
  mouseRef: React.MutableRefObject<{ x: number; y: number }>;
  compact: boolean;
}) {
  const rootRef = useRef<Group | null>(null);
  const ring1Ref = useRef<Mesh | null>(null);
  const ring2Ref = useRef<Mesh | null>(null);
  const beamRef = useRef<Mesh | null>(null);

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    if (rootRef.current) {
      const targetY = mouseRef.current.x * 0.28 + (reducedMotion ? -0.14 : Math.sin(t * 0.35) * 0.14);
      const targetX = mouseRef.current.y * 0.18 + (reducedMotion ? 0.05 : Math.cos(t * 0.28) * 0.05);
      rootRef.current.rotation.y += (targetY - rootRef.current.rotation.y) * 0.06;
      rootRef.current.rotation.x += (targetX - rootRef.current.rotation.x) * 0.06;
    }
    if (ring1Ref.current && !reducedMotion) {
      ring1Ref.current.rotation.z = t * 0.28;
    }
    if (ring2Ref.current && !reducedMotion) {
      ring2Ref.current.rotation.z = -t * 0.22;
    }
    if (beamRef.current) {
      beamRef.current.position.y = reducedMotion ? 0 : Math.sin(t * 1.55) * 0.85;
    }
  });

  const scale = compact ? 0.86 : 1;

  return (
    <group ref={rootRef} scale={[scale, scale, scale]}>
      {/* Orbiting rings */}
      <mesh ref={ring1Ref} rotation={[1.22, 0.25, 0.2]}>
        <torusGeometry args={[2.05, 0.028, 16, 96]} />
        <meshBasicMaterial color="#22D3EE" transparent opacity={0.75} />
      </mesh>
      <mesh ref={ring2Ref} rotation={[0.92, -0.45, 0.1]}>
        <torusGeometry args={[1.72, 0.02, 16, 96]} />
        <meshBasicMaterial color="#7C4DFF" transparent opacity={0.68} />
      </mesh>

      {/* Back & front documents */}
      <DocumentCard
        position={[-0.78, -0.05, -0.35]}
        rotation={[0.04, 0.14, 0.12]}
        color="#1B2959"
        headerColor="#22D3EE"
      />
      <DocumentCard
        position={[0.02, 0.04, 0.08]}
        rotation={[0, -0.04, 0]}
        color="#F8FAFC"
        headerColor="#0B1026"
        accentLine="#EC4899"
      />

      {/* Scanner beam */}
      <mesh ref={beamRef} position={[0.02, 0, 0.18]}>
        <boxGeometry args={[1.72, 0.032, 0.04]} />
        <meshBasicMaterial color="#22D3EE" />
      </mesh>

      {/* Shield */}
      <ShieldMesh position={[0.92, -0.18, 0.42]} />

      {/* Floating glass cubes */}
      <GlassCube position={[-1.58, 0.82, 0.2]} size={0.34} color="#2F6BFF" speed={0.8} reducedMotion={reducedMotion} />
      <GlassCube position={[1.55, 0.78, -0.1]} size={0.28} color="#22D3EE" speed={1.0} reducedMotion={reducedMotion} />
      <GlassCube position={[-1.35, -0.88, 0.35]} size={0.24} color="#7C4DFF" speed={0.9} reducedMotion={reducedMotion} />
      <GlassCube position={[1.45, -0.92, -0.25]} size={0.22} color="#EC4899" speed={1.1} reducedMotion={reducedMotion} />
    </group>
  );
}

export default function HeroScene3D({ compact = false }: { compact?: boolean }) {
  const [webglOk, setWebglOk] = useState<boolean | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);
  const mouseRef = useRef({ x: 0, y: 0 });

  useEffect(() => {
    setWebglOk(supportsWebGL());
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  if (webglOk !== true) {
    return <HeroFallbackIllustration compact={compact} />;
  }

  return (
    <CanvasErrorBoundary fallback={<HeroFallbackIllustration compact={compact} />}>
      <div
        onMouseMove={(e) => {
          if (reducedMotion) return;
          const rect = e.currentTarget.getBoundingClientRect();
          const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
          const ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
          mouseRef.current = { x: nx, y: ny };
        }}
        onMouseLeave={() => {
          mouseRef.current = { x: 0, y: 0 };
        }}
        className={`relative w-full overflow-hidden rounded-xl border border-white/10 bg-[#0B1026] ${
          compact ? "h-full min-h-[320px]" : "h-[380px]"
        }`}
        aria-label="3D interactive scene of floating documents, glass cubes, shield, and orbital rings"
      >
        <Canvas
          camera={{ position: [0, 0.1, compact ? 4.8 : 4.5], fov: 40 }}
          dpr={[1, 1.5]}
          gl={{ antialias: true, alpha: false }}
        >
          <color attach="background" args={["#0B1026"]} />
          <ambientLight intensity={0.85} />
          <directionalLight position={[4, 5, 5]} intensity={1.35} color="#FFFFFF" />
          <pointLight position={[-3, 2, 3]} intensity={18} color="#2F6BFF" />
          <pointLight position={[3, -2, 2.5]} intensity={14} color="#7C4DFF" />
          <pointLight position={[0, 2.5, 2]} intensity={8} color="#22D3EE" />
          <HeroAssembly reducedMotion={reducedMotion} mouseRef={mouseRef} compact={compact} />
        </Canvas>
        {!compact && (
          <div className="pointer-events-none absolute bottom-3 left-4 right-4 flex items-center justify-between text-[11px] text-slate-300/90">
            <span>Move pointer for parallax</span>
            <span>{reducedMotion ? "Reduced motion active" : "PO · Contract · Invoice"}</span>
          </div>
        )}
      </div>
    </CanvasErrorBoundary>
  );
}
