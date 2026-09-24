import { useEffect, useState, useCallback } from "react";
import "@/App.css";
import { Toaster, toast } from "sonner";
import Scene from "@/components/Scene";
import LeftPanel from "@/components/LeftPanel";
import RightPanel from "@/components/RightPanel";
import { api } from "@/lib/api";

function App() {
  const [plans, setPlans] = useState([]);
  const [currentPlan, setCurrentPlan] = useState(null);
  const [assembly, setAssembly] = useState(null);
  const [library, setLibrary] = useState([]);
  const [mapping, setMapping] = useState([]);
  const [selectedIndex, setSelectedIndex] = useState(null);
  const [busy, setBusy] = useState(null);

  const loadAssembly = useCallback(async (plan) => {
    if (!plan) return;
    setCurrentPlan(plan);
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

  const handleSeed = () =>
    withBusy("seed", async () => {
      await api.seed();
      const pls = await api.listPlans();
      setPlans(pls);
      await loadAssembly(pls[0]);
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

  const handleUploadStep = (payload) =>
    withBusy("step", async () => {
      await api.uploadStep(payload);
      await refreshSide();
      if (currentPlan) await loadAssembly(currentPlan);
    }, "STEP converted & added to library");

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
          onSelect={setSelectedIndex}
        />
      </div>

      <LeftPanel
        plans={plans}
        currentPlanId={currentPlan?.id}
        onSelectPlan={handleSelectPlan}
        onUploadPlan={handleUploadPlan}
        onSeed={handleSeed}
        library={library}
        onUploadStep={handleUploadStep}
        onDeleteLib={handleDeleteLib}
        mapping={mapping}
        onUploadMapping={handleUploadMapping}
        currentPlan={currentPlan}
        busy={busy}
      />

      <RightPanel
        summary={assembly?.summary}
        pieces={assembly?.pieces}
        selectedIndex={selectedIndex}
        onSelect={setSelectedIndex}
        planName={assembly?.name}
      />

      <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-10 flex items-center gap-3 px-4 h-9 bg-zinc-900/90 backdrop-blur-xl border border-zinc-800 rounded-full shadow-xl">
        <span className="font-data text-[10px] text-zinc-500">drag orbit · scroll zoom · click a piece</span>
        <span className="w-px h-3.5 bg-zinc-700" />
        <span className="font-data text-[10px] text-cyan-400">1 grid = 1 ft</span>
      </div>
    </div>
  );
}

export default App;
