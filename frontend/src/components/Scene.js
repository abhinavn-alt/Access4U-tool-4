import React, { Suspense, useMemo, useRef, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, Grid, Bounds, useBounds, GizmoHelper, GizmoViewport } from "@react-three/drei";
import { useGLTF } from "@react-three/drei";
import { FILE_BASE } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

const SELECT_COLOR = "#00e5ff";

function useAuthedModelUrl(modelPath) {
  const [objectUrl, setObjectUrl] = useState(null);

  useEffect(() => {
    let cancelled = false;
    let createdUrl = null;

    const load = async () => {
      const token = getSessionToken();
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      const res = await fetch(`${FILE_BASE}${modelPath}`, { headers });
      if (!res.ok) throw new Error(`Model fetch failed (${res.status})`);
      const blob = await res.blob();
      createdUrl = URL.createObjectURL(blob);
      if (!cancelled) setObjectUrl(createdUrl);
    };

    setObjectUrl(null);
    load().catch(() => {
      if (!cancelled) setObjectUrl(null);
    });

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [modelPath]);

  return objectUrl;
}

function PieceModelInner({ url, piece, selected, onSelect }) {
  const { scene } = useGLTF(url);
  const cloned = useMemo(() => scene.clone(true), [scene]);
  const runX = piece.vis_len_ft ?? piece.run_ft ?? piece.length_ft;

  return (
    <group
      position={[piece.entry_x, piece.base_elev_ft, piece.entry_z]}
      rotation={[0, -piece.heading_rad, 0]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(piece.index);
      }}
      onPointerOver={() => (document.body.style.cursor = "pointer")}
      onPointerOut={() => (document.body.style.cursor = "default")}
    >
      <primitive object={cloned} />
      {selected && (
        <mesh position={[runX / 2, (piece.rise_ft || 0) / 2, 0]}>
          <boxGeometry args={[runX + 0.25, (piece.rise_ft || 0) + 1.0, piece.width_ft + 0.25]} />
          <meshBasicMaterial color={SELECT_COLOR} wireframe transparent opacity={0.55} />
        </mesh>
      )}
    </group>
  );
}

function PieceModel({ piece, selected, onSelect }) {
  const url = useAuthedModelUrl(piece.model_url);
  if (!url) return null;
  return <PieceModelInner url={url} piece={piece} selected={selected} onSelect={onSelect} />;
}

function EmptyState() {
  return null;
}

function Refit({ trigger }) {
  const bounds = useBounds();
  useEffect(() => {
    const id = requestAnimationFrame(() => bounds.refresh().fit());
    const id2 = setTimeout(() => bounds.refresh().fit(), 400);
    return () => { cancelAnimationFrame(id); clearTimeout(id2); };
  }, [trigger, bounds]);
  return null;
}

export default function Scene({ pieces, selectedIndex, onSelect, onDeselect }) {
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
      onPointerMissed={(e) => { if (e.type === "click") onDeselect(); }}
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
          <Bounds fit margin={1.5} key={key}>
            <Refit trigger={key} />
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
