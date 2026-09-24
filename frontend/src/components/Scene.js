import React, { Suspense, useMemo, useRef } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, Grid, Bounds, GizmoHelper, GizmoViewport } from "@react-three/drei";
import { useGLTF } from "@react-three/drei";
import { FILE_BASE } from "@/lib/api";

const RAMP_COLOR = "#22d3ee";
const PLATFORM_COLOR = "#a1a1aa";
const SELECT_COLOR = "#00e5ff";

function Posts({ length, width, baseElev, rise, type }) {
  if (baseElev < 0.06) return null;
  const zs = [-width / 2, width / 2];
  const cols = [
    { x: 0, deckY: 0 },
    { x: length, deckY: type === "ramp" ? rise : 0 },
  ];
  const posts = [];
  cols.forEach((c) =>
    zs.forEach((z) => {
      const bottomY = -baseElev; // ground in local frame
      const topY = c.deckY - 0.5;
      const h = topY - bottomY;
      if (h <= 0) return;
      posts.push(
        <mesh key={`${c.x}-${z}`} position={[c.x, bottomY + h / 2, z]}>
          <boxGeometry args={[0.18, h, 0.18]} />
          <meshStandardMaterial color="#3f3f46" metalness={0.3} roughness={0.7} />
        </mesh>
      );
    })
  );
  return <group>{posts}</group>;
}

function PieceModel({ piece, selected, onSelect }) {
  const url = `${FILE_BASE}${piece.model_url}`;
  const { scene } = useGLTF(url);
  const cloned = useMemo(() => scene.clone(true), [scene]);

  return (
    <group
      position={[piece.entry_x, piece.base_elev_ft, piece.entry_z]}
      rotation={[0, -piece.heading_rad, 0]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(piece.index);
      }}
      onPointerOver={(e) => (document.body.style.cursor = "pointer")}
      onPointerOut={(e) => (document.body.style.cursor = "default")}
    >
      <primitive object={cloned} />
      <Posts
        length={piece.length_ft}
        width={piece.width_ft}
        baseElev={piece.base_elev_ft}
        rise={piece.rise_ft}
        type={piece.type}
      />
      {selected && (
        <mesh position={[piece.length_ft / 2, (piece.rise_ft || 0) / 2, 0]}>
          <boxGeometry args={[piece.length_ft + 0.25, (piece.rise_ft || 0) + 1.0, piece.width_ft + 0.25]} />
          <meshBasicMaterial color={SELECT_COLOR} wireframe transparent opacity={0.55} />
        </mesh>
      )}
    </group>
  );
}

function EmptyState() {
  return null;
}

export default function Scene({ pieces, selectedIndex, onSelect }) {
  const key = useMemo(
    () => (pieces || []).map((p) => `${p.id}:${p.model_url}`).join("|"),
    [pieces]
  );
  const controls = useRef();

  return (
    <Canvas
      camera={{ position: [24, 20, 28], fov: 45, near: 0.1, far: 2000 }}
      dpr={[1, 2]}
      gl={{ antialias: true }}
      data-testid="ramp-canvas"
    >
      <color attach="background" args={["#000000"]} />
      <fog attach="fog" args={["#000000", 80, 260]} />
      <ambientLight intensity={0.55} />
      <hemisphereLight args={["#bfefff", "#0a0a0a", 0.5]} />
      <directionalLight position={[30, 45, 20]} intensity={1.4} castShadow />
      <directionalLight position={[-20, 15, -25]} intensity={0.4} color="#00e5ff" />

      <Grid
        position={[0, 0, 0]}
        args={[400, 400]}
        cellSize={1}
        cellThickness={0.5}
        cellColor="#1f2937"
        sectionSize={10}
        sectionThickness={1}
        sectionColor="#0e7490"
        fadeDistance={160}
        fadeStrength={1.5}
        infiniteGrid
        followCamera={false}
      />

      <Suspense fallback={<EmptyState />}>
        {pieces && pieces.length > 0 ? (
          <Bounds fit clip margin={1.3} key={key}>
            {pieces.map((p) => (
              <PieceModel
                key={p.id + p.index}
                piece={p}
                selected={selectedIndex === p.index}
                onSelect={onSelect}
              />
            ))}
          </Bounds>
        ) : (
          <EmptyState />
        )}
      </Suspense>

      <OrbitControls
        ref={controls}
        makeDefault
        enableDamping
        dampingFactor={0.1}
        maxPolarAngle={Math.PI / 2.05}
        minDistance={2}
        maxDistance={400}
      />
      <GizmoHelper alignment="bottom-right" margin={[70, 70]}>
        <GizmoViewport axisColors={["#f43f5e", "#22c55e", "#00e5ff"]} labelColor="black" />
      </GizmoHelper>
    </Canvas>
  );
}
