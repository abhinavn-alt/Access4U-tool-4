import { useEffect, useState, useCallback, useRef } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import "@/App.css";
import { Toaster, toast } from "sonner";
import Scene from "@/components/Scene";
import LeftPanel from "@/components/LeftPanel";
import RightPanel from "@/components/RightPanel";
import AuthGate from "@/components/AuthGate";
import AuthCallbackPage from "@/pages/AuthCallbackPage";
import { api } from "@/lib/api";

function uid() {
  return (crypto?.randomUUID?.() || `id-${Date.now()}-${Math.random().toString(16).slice(2)}`);
}

function parseStepName(filename) {
  const base = filename.replace(/\.(step|stp)$/i, "").trim();
  const nums = base.match(/\d+(?:\.\d+)?/g) || [];
  return {
    description: base,
    length_ft: parseFloat(nums[0]) || 0,
    width_ft: nums[1] !== undefined ? parseFloat(nums[1]) : 4,
  };
}

function RampAssemblerApp() {
  const [plans, setPlans] = useState([]);
  const [currentPlan, setCurrentPlan] = useState(null);
  const [assembly, setAssembly] = useState(null);
  const [library, setLibrary] = useState([]);
  const [mapping, setMapping] = useState([]);
  const [selectedIndex, setSelectedIndex] = useState(null);
  const [busy, setBusy] = useState(null);
  const [tab, setTab] = useState("import");
  const planPiecesRef = useRef([]);
  const toggleSelect = useCallback((idx) => setSelectedIndex((cur) => (cur === idx ? null : idx)), []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") setSelectedIndex(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadAssembly = useCallback(async (plan) => {
    if (!plan) return;
    setCurrentPlan(plan);
    planPiecesRef.current = plan.pieces || [];
    setSelectedIndex(null);
    const data = await api.getAssembly(plan.id);
    setAssembly(data);
  }, []);

  const refreshSide = useCallback(async () => {
    const [lib, map] = await Promise.all([api.getLibrary(), api.getMapping()]);
    setLibrary(lib);
    setMapping(map.entries || []);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        let pls = await api.listPlans();
        if (!pls.length) {
          await api.seed();
          pls = await api.listPlans();
        }
        setPlans(pls);
        if (pls[0]) await loadAssembly(pls[0]);
        await refreshSide();
      } catch (e) {
        toast.error("Failed to initialize: " + (e?.message || e));
      }
    })();
  }, [loadAssembly, refreshSide]);

  const withBusy = async (tag, fn, okMsg) => {
    setBusy(tag);
    try {
      const r = await fn();
      if (okMsg) toast.success(okMsg);
      return r;
    } catch (e) {
      toast.error(e?.response?.data?.detail || e?.message || "Operation failed");
    } finally {
      setBusy(null);
    }
  };

  // ---- persistence for builder edits (ref avoids stale/racey rapid clicks)
  const persistPieces = async (planId, pieces) => {
    planPiecesRef.current = pieces;
    const updated = await api.updatePieces(planId, pieces);
    setCurrentPlan(updated);
    setPlans((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    const asm = await api.getAssembly(planId);
    setAssembly(asm);
    return asm;
  };

  const ensurePlan = async () => {
    if (currentPlan?.id && currentPlan.source_filename === "builder") return currentPlan;
    const p = await api.createPlan("My Ramp");
    toast.info("Started a new layout");
    setPlans((prev) => [p, ...prev]);
    setCurrentPlan(p);
    planPiecesRef.current = [];
    setAssembly({ plan_id: p.id, name: p.name, pieces: [], summary: null });
    return p;
  };

  const handleNewLayout = () =>
    withBusy("new", async () => {
      const p = await api.createPlan("My Ramp");
      setPlans((prev) => [p, ...prev]);
      await loadAssembly(p);
      setTab("build");
    }, "New empty layout created");

  const handleAddPiece = (item) =>
    withBusy("add", async () => {
      const p = await ensurePlan();
      const piece = {
        id: uid(),
        label: item.label,
        type: item.type,
        length_ft: Number(item.length_ft),
        width_ft: Number(item.width_ft),
        turn_deg: 0,
        lateral_in: 0,
        forward_in: 0,
      };
      const asm = await persistPieces(p.id, [...planPiecesRef.current, piece]);
      setSelectedIndex((asm?.pieces?.length || 1) - 1);
    });

  const handleSetTurn = (pieceId, turn) =>
    withBusy("turn", async () => {
      if (!currentPlan?.id) return;
      const np = planPiecesRef.current.map((x) => (x.id === pieceId ? { ...x, turn_deg: turn } : x));
      await persistPieces(currentPlan.id, np);
    });

  const handleSetLateral = (pieceId, delta) =>
    withBusy("lateral", async () => {
      if (!currentPlan?.id) return;
      const np = planPiecesRef.current.map((x) =>
        x.id === pieceId ? { ...x, lateral_in: (Number(x.lateral_in) || 0) + delta } : x
      );
      await persistPieces(currentPlan.id, np);
    });

  const handleSetForward = (pieceId, delta) =>
    withBusy("forward", async () => {
      if (!currentPlan?.id) return;
      const np = planPiecesRef.current.map((x) =>
        x.id === pieceId ? { ...x, forward_in: (Number(x.forward_in) || 0) + delta } : x
      );
      await persistPieces(currentPlan.id, np);
    });

  const handleRemovePiece = (pieceId) =>
    withBusy("remove", async () => {
      if (!currentPlan?.id) return;
      const np = planPiecesRef.current.filter((x) => x.id !== pieceId);
      await persistPieces(currentPlan.id, np);
      setSelectedIndex(null);
    });

  const handleSeed = () =>
    withBusy("seed", async () => {
      await api.seed();
      const pls = await api.listPlans();
      setPlans(pls);
      const demo = pls.find((p) => p.name?.includes("demo")) || pls[0];
      await loadAssembly(demo);
      setTab("import");
      await refreshSide();
    }, "Demo plan loaded");

  const handleUploadPlan = (file) =>
    withBusy("plan", async () => {
      const plan = await api.uploadPlan(file);
      const pls = await api.listPlans();
      setPlans(pls);
      await loadAssembly(plan);
    }, "Plan parsed & assembled");

  const handleSelectPlan = async (id) => {
    const pl = plans.find((p) => p.id === id);
    if (pl) await loadAssembly(pl);
  };

  const handleDeletePlan = (id) =>
    withBusy("plandel", async () => {
      await api.deletePlan(id);
      const pls = await api.listPlans();
      setPlans(pls);
      if (currentPlan?.id === id) {
        if (pls[0]) await loadAssembly(pls[0]);
        else { setCurrentPlan(null); setAssembly(null); planPiecesRef.current = []; }
      }
    });

  const handleUploadSteps = (type, files) =>
    withBusy("step", async () => {
      let ok = 0;
      const failed = [];
      for (const file of files) {
        const parsed = parseStepName(file.name);
        let length_ft = parsed.length_ft;
        if (type === "starter") length_ft = Math.max(0, length_ft - 0.1875);
        const { description, width_ft } = parsed;
        if (!(length_ft > 0)) { failed.push(`${file.name} (no length number)`); continue; }
        try {
          await api.uploadStep({ file, description, type, length_ft, width_ft });
          ok++;
        } catch (e) {
          failed.push(file.name);
        }
      }
      await refreshSide();
      if (currentPlan) await loadAssembly(currentPlan);
      if (ok) toast.success(`Added ${ok} ${type}${ok > 1 ? "s" : ""} to library`);
      if (failed.length) toast.error(`${failed.length} failed: ${failed.join(", ")}`);
    });

  const handleDeleteLib = (id) =>
    withBusy("libdel", async () => {
      await api.deleteLibrary(id);
      await refreshSide();
      if (currentPlan) await loadAssembly(currentPlan);
    });

  const handleUploadMapping = (file) =>
    withBusy("mapping", async () => {
      await api.uploadMapping(file);
      await refreshSide();
      if (currentPlan) await loadAssembly(currentPlan);
    }, "Mapping sheet loaded");

  return (
    <div className="dark h-screen w-screen overflow-hidden relative bg-zinc-950 text-zinc-100">
      <Toaster theme="dark" position="top-center" richColors />

      <div className="absolute inset-0 z-0" data-testid="viewport">
        <Scene
          pieces={assembly?.pieces || []}
          selectedIndex={selectedIndex}
          onSelect={toggleSelect}
          onDeselect={() => setSelectedIndex(null)}
        />
      </div>

      <LeftPanel
        tab={tab}
        setTab={setTab}
        plans={plans}
        currentPlanId={currentPlan?.id}
        onSelectPlan={handleSelectPlan}
        onDeletePlan={handleDeletePlan}
        onUploadPlan={handleUploadPlan}
        onSeed={handleSeed}
        library={library}
        onUploadSteps={handleUploadSteps}
        onDeleteLib={handleDeleteLib}
        mapping={mapping}
        onUploadMapping={handleUploadMapping}
        currentPlan={currentPlan}
        busy={busy}
        onNewLayout={handleNewLayout}
        onAddPiece={handleAddPiece}
      />

      <RightPanel
        summary={assembly?.summary}
        pieces={assembly?.pieces}
        selectedIndex={selectedIndex}
        onSelect={toggleSelect}
        onDeselect={() => setSelectedIndex(null)}
        planName={assembly?.name}
        editable={currentPlan?.source_filename === "builder"}
        onSetTurn={handleSetTurn}
        onSetLateral={handleSetLateral}
        onSetForward={handleSetForward}
        onRemovePiece={handleRemovePiece}
      />

      <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-10 flex items-center gap-3 px-4 h-9 bg-zinc-900/90 backdrop-blur-xl border border-zinc-800 rounded-full shadow-xl">
        <span className="font-data text-[10px] text-zinc-500">drag orbit · scroll zoom · click a piece</span>
        <span className="w-px h-3.5 bg-zinc-700" />
        <span className="font-data text-[10px] text-cyan-400">1 grid = 1 ft</span>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/auth/callback" element={<AuthCallbackPage />} />
        <Route
          path="/*"
          element={
            <AuthGate>
              <RampAssemblerApp />
            </AuthGate>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
