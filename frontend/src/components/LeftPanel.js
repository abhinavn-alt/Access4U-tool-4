import React, { useRef, useState } from "react";
import {
  Upload, Boxes, Table2, FileDown, Layers, Trash2, Sparkles, Loader2, FileBox,
  Plus, Hammer, FilePlus2, MousePointerClick,
} from "lucide-react";
import { api } from "@/lib/api";

function Section({ icon: Icon, title, children, testid }) {
  return (
    <div className="border-b border-zinc-800/80" data-testid={testid}>
      <div className="flex items-center gap-2 px-4 pt-4 pb-2">
        <Icon className="w-3.5 h-3.5 text-cyan-400" />
        <span className="font-mono text-[11px] font-semibold tracking-[0.12em] uppercase text-zinc-300">
          {title}
        </span>
      </div>
      <div className="px-4 pb-4 space-y-3">{children}</div>
    </div>
  );
}

function Dropzone({ label, hint, accept, onFile, testid, busy }) {
  const ref = useRef();
  const [drag, setDrag] = useState(false);
  return (
    <div
      data-testid={testid}
      onClick={() => !busy && ref.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault(); setDrag(false);
        if (e.dataTransfer.files?.[0]) onFile(e.dataTransfer.files[0]);
      }}
      className={`group cursor-pointer rounded-md border border-dashed p-4 text-center transition-all duration-150
        ${drag ? "border-cyan-400 bg-cyan-500/10" : "border-zinc-700 bg-black/40 hover:border-cyan-400/70 hover:bg-zinc-800/60"}`}
    >
      <input ref={ref} type="file" accept={accept} className="hidden"
        onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
      <div className="flex flex-col items-center gap-1.5">
        {busy ? <Loader2 className="w-5 h-5 text-cyan-400 animate-spin" /> : <Upload className="w-5 h-5 text-zinc-500 group-hover:text-cyan-400 transition-colors" />}
        <div className="font-mono text-xs text-zinc-200">{label}</div>
        <div className="text-[10px] text-zinc-500">{hint}</div>
      </div>
    </div>
  );
}

function TabBtn({ active, onClick, icon: Icon, label, testid }) {
  return (
    <button
      data-testid={testid}
      onClick={onClick}
      className={`flex-1 h-9 flex items-center justify-center gap-1.5 text-xs font-semibold rounded-sm transition-colors
        ${active ? "bg-cyan-500 text-black" : "text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60"}`}
    >
      <Icon className="w-3.5 h-3.5" />
      {label}
    </button>
  );
}

function BuildTab({ library, onNewLayout, onAddPiece, busy }) {
  const [gtype, setGtype] = useState("ramp");
  const [glen, setGlen] = useState("8");
  const [gwid, setGwid] = useState("4");

  const addGeneric = () => {
    const len = parseFloat(glen) || 0;
    const wid = parseFloat(gwid) || 4;
    if (len <= 0) return;
    const label = gtype === "ramp" ? `${len}' RAMP` : `${len}' x ${wid}' PLATFORM`;
    onAddPiece({ label, type: gtype, length_ft: len, width_ft: wid });
  };

  return (
    <>
      <Section icon={Hammer} title="Build Layout" testid="section-build">
        <button
          data-testid="new-layout-btn"
          onClick={onNewLayout}
          className="w-full h-9 rounded-sm bg-zinc-100 text-black text-xs font-semibold hover:bg-white transition-colors flex items-center justify-center gap-1.5"
        >
          {busy === "new" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FilePlus2 className="w-3.5 h-3.5" />}
          New Empty Layout
        </button>
        <div className="flex items-start gap-1.5 text-[10px] text-zinc-500 leading-relaxed">
          <MousePointerClick className="w-3.5 h-3.5 shrink-0 text-cyan-500/70 mt-0.5" />
          Click any item below to append it to the end of the current layout. Set turns / delete in the Assembly Report panel.
        </div>
      </Section>

      <Section icon={Plus} title="Quick Add (generic)" testid="section-quickadd">
        <div className="flex rounded-sm overflow-hidden border border-zinc-800">
          {["ramp", "platform"].map((t) => (
            <button key={t} data-testid={`generic-type-${t}`} onClick={() => setGtype(t)}
              className={`flex-1 h-8 text-xs font-data capitalize transition-colors ${gtype === t ? "bg-cyan-500 text-black" : "bg-black/40 text-zinc-400 hover:text-zinc-100"}`}>
              {t}
            </button>
          ))}
        </div>
        <div className="flex gap-1.5">
          <input data-testid="generic-length-input" placeholder="length ft" value={glen}
            onChange={(e) => setGlen(e.target.value)}
            className="w-1/2 bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100" />
          <input data-testid="generic-width-input" placeholder="width ft" value={gwid}
            onChange={(e) => setGwid(e.target.value)}
            className="w-1/2 bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100" />
        </div>
        <button data-testid="generic-add-btn" onClick={addGeneric}
          className="w-full h-8 rounded-sm border border-cyan-500/60 text-cyan-300 text-xs font-semibold hover:bg-cyan-500/10 transition-colors flex items-center justify-center gap-1.5">
          <Plus className="w-3.5 h-3.5" /> Add {gtype}
        </button>
      </Section>

      <Section icon={FileBox} title={`From Library (${library?.length || 0})`} testid="section-palette">
        {(!library || library.length === 0) && (
          <div className="text-[11px] text-zinc-500 leading-relaxed">
            No STEP files yet. Upload your 3D parts in the <span className="text-cyan-400">Import</span> tab — then click them here to build with your real geometry.
          </div>
        )}
        <div className="grid grid-cols-1 gap-1.5">
          {library?.map((l) => (
            <button
              key={l.id}
              data-testid={`palette-item-${l.id}`}
              onClick={() => onAddPiece({ label: l.description, type: l.type, length_ft: l.length_ft, width_ft: l.width_ft })}
              className="group flex items-center gap-2.5 px-3 h-11 rounded-sm bg-zinc-800/40 border border-zinc-800 hover:border-cyan-400 hover:bg-cyan-950/30 transition-colors text-left"
            >
              <span className={`w-2 h-2 rounded-full ${l.type === "ramp" ? "bg-cyan-400" : "bg-zinc-400"}`} />
              <div className="min-w-0 flex-1">
                <div className="text-xs text-zinc-100 truncate">{l.description}</div>
                <div className="font-data text-[10px] text-zinc-500">{l.type} · {l.length_ft}×{l.width_ft}ft · STEP</div>
              </div>
              <Plus className="w-4 h-4 text-zinc-600 group-hover:text-cyan-400" />
            </button>
          ))}
        </div>
      </Section>
    </>
  );
}

export default function LeftPanel({
  tab, setTab,
  plans, currentPlanId, onSelectPlan, onDeletePlan, onUploadPlan, onSeed,
  library, onUploadStep, onDeleteLib,
  mapping, onUploadMapping, currentPlan, busy,
  onNewLayout, onAddPiece,
}) {
  const [stepForm, setStepForm] = useState({ description: "", type: "ramp", length_ft: "", width_ft: "4" });
  const [stepFile, setStepFile] = useState(null);
  const stepRef = useRef();

  const submitStep = async () => {
    if (!stepFile || !stepForm.description || !stepForm.length_ft) return;
    await onUploadStep({ file: stepFile, ...stepForm });
    setStepForm({ description: "", type: "ramp", length_ft: "", width_ft: "4" });
    setStepFile(null);
    if (stepRef.current) stepRef.current.value = "";
  };

  return (
    <div
      data-testid="left-dock"
      className="absolute top-4 left-4 bottom-4 w-[340px] bg-zinc-900/95 backdrop-blur-2xl border border-zinc-800 rounded-lg flex flex-col shadow-2xl z-10 overflow-hidden"
    >
      <div className="flex items-center gap-2.5 px-4 h-14 border-b border-zinc-800 shrink-0">
        <div className="w-8 h-8 rounded bg-cyan-500 flex items-center justify-center">
          <Layers className="w-4.5 h-4.5 text-black" strokeWidth={2.5} />
        </div>
        <div>
          <div className="font-mono text-sm font-bold text-zinc-50 leading-none">RAMP ASSEMBLER</div>
          <div className="text-[10px] text-zinc-500 mt-0.5">plan → 3D · 1in / 1ft pitch</div>
        </div>
      </div>

      <div className="flex gap-1 p-2 border-b border-zinc-800 shrink-0">
        <TabBtn active={tab === "import"} onClick={() => setTab("import")} icon={Boxes} label="Import" testid="tab-import" />
        <TabBtn active={tab === "build"} onClick={() => setTab("build")} icon={Hammer} label="Build" testid="tab-build" />
      </div>

      <div className="flex-1 overflow-y-auto scroll-thin">
        {tab === "build" ? (
          <BuildTab library={library} onNewLayout={onNewLayout} onAddPiece={onAddPiece} busy={busy} />
        ) : (
          <>
            <Section icon={Boxes} title="Top-View Plan (PDF)" testid="section-plan">
              <Dropzone testid="upload-plan-dropzone" label="Drop / choose .pdf plan"
                hint="rectangles + size & type labels" accept=".pdf" onFile={onUploadPlan} busy={busy === "plan"} />
              <div className="flex items-center gap-2">
                <button data-testid="load-demo-btn" onClick={onSeed}
                  className="flex-1 flex items-center justify-center gap-1.5 h-8 rounded-sm bg-cyan-500 text-black text-xs font-semibold hover:bg-cyan-400 transition-colors">
                  {busy === "seed" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                  Load Demo
                </button>
                <a data-testid="sample-pdf-link" href={api.samplePdfUrl}
                  className="h-8 px-2.5 flex items-center rounded-sm border border-zinc-700 text-zinc-300 text-[11px] hover:border-cyan-400 hover:text-cyan-400 transition-colors">
                  sample.pdf
                </a>
              </div>
              {plans?.length > 0 && (
                <div className="space-y-1 pt-1">
                  {plans.map((pl) => (
                    <div key={pl.id}
                      className={`w-full px-2.5 py-1.5 rounded-sm text-xs flex items-center gap-2 transition-colors
                        ${currentPlanId === pl.id ? "bg-cyan-950/40 border-l-2 border-cyan-400 text-cyan-100" : "text-zinc-400 hover:bg-zinc-800/60 border-l-2 border-transparent"}`}>
                      <button data-testid={`plan-item-${pl.id}`} onClick={() => onSelectPlan(pl.id)} className="flex items-center gap-2 min-w-0 flex-1 text-left">
                        <FileBox className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">{pl.name}</span>
                      </button>
                      <span className="font-data text-[10px] text-zinc-500">{pl.pieces?.length}pc</span>
                      <button data-testid={`plan-delete-${pl.id}`} onClick={() => onDeletePlan(pl.id)} className="text-zinc-600 hover:text-rose-400">
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </Section>

            <Section icon={Table2} title="Mapping Sheet (CSV/XLSX)" testid="section-mapping">
              <Dropzone testid="upload-mapping-dropzone" label="Drop / choose mapping"
                hint="description → 3D file" accept=".csv,.xlsx,.xlsm" onFile={onUploadMapping} busy={busy === "mapping"} />
              <div className="flex items-center justify-between">
                <span className="font-data text-[10px] text-zinc-500">{mapping?.length || 0} rows loaded</span>
                <a href={api.sampleMappingUrl} data-testid="sample-mapping-link" className="text-[10px] text-cyan-400 hover:underline">sample.csv</a>
              </div>
            </Section>

            <Section icon={FileBox} title="3D Library (STEP)" testid="section-library">
              <input ref={stepRef} type="file" accept=".step,.stp" data-testid="step-file-input"
                onChange={(e) => setStepFile(e.target.files?.[0] || null)}
                className="block w-full text-[11px] text-zinc-400 file:mr-2 file:py-1 file:px-2 file:rounded-sm file:border-0 file:bg-zinc-800 file:text-zinc-200 file:text-[11px] file:cursor-pointer" />
              <div className="grid grid-cols-2 gap-2">
                <input data-testid="step-description-input" placeholder="Description (label)" value={stepForm.description}
                  onChange={(e) => setStepForm({ ...stepForm, description: e.target.value })}
                  className="col-span-2 bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100" />
                <select data-testid="step-type-select" value={stepForm.type}
                  onChange={(e) => setStepForm({ ...stepForm, type: e.target.value })}
                  className="bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100">
                  <option value="ramp">ramp</option>
                  <option value="platform">platform</option>
                </select>
                <div className="flex gap-1.5">
                  <input data-testid="step-length-input" placeholder="len ft" value={stepForm.length_ft}
                    onChange={(e) => setStepForm({ ...stepForm, length_ft: e.target.value })}
                    className="w-1/2 bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100" />
                  <input data-testid="step-width-input" placeholder="wid ft" value={stepForm.width_ft}
                    onChange={(e) => setStepForm({ ...stepForm, width_ft: e.target.value })}
                    className="w-1/2 bg-black/50 border border-zinc-800 focus:border-cyan-400 focus:outline-none text-xs font-data h-8 rounded-sm px-2 text-zinc-100" />
                </div>
              </div>
              <button data-testid="upload-step-btn" onClick={submitStep}
                disabled={!stepFile || !stepForm.description || !stepForm.length_ft || busy === "step"}
                className="w-full h-8 rounded-sm border border-cyan-500/60 text-cyan-300 text-xs font-semibold hover:bg-cyan-500/10 transition-colors disabled:opacity-40 flex items-center justify-center gap-1.5">
                {busy === "step" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                Add STEP to Library
              </button>
              {library?.length > 0 && (
                <div className="max-h-32 overflow-y-auto scroll-thin space-y-1 pt-1">
                  {library.map((l) => (
                    <div key={l.id} data-testid={`lib-item-${l.id}`} className="flex items-center gap-2 px-2 py-1 rounded-sm bg-zinc-800/40 text-[11px]">
                      <span className={`w-1.5 h-1.5 rounded-full ${l.type === "ramp" ? "bg-cyan-400" : "bg-zinc-400"}`} />
                      <span className="truncate flex-1 text-zinc-200">{l.description}</span>
                      <span className="font-data text-[10px] text-zinc-500">{l.length_ft}'</span>
                      <button onClick={() => onDeleteLib(l.id)} data-testid={`lib-delete-${l.id}`} className="text-zinc-600 hover:text-rose-400">
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </>
        )}
      </div>

      <div className="p-3 border-t border-zinc-800 shrink-0">
        <a data-testid="export-glb-link" href={currentPlan ? api.exportUrl(currentPlan.id) : undefined}
          className={`w-full h-9 rounded-sm flex items-center justify-center gap-2 text-xs font-semibold transition-colors
            ${currentPlan ? "bg-zinc-100 text-black hover:bg-white" : "bg-zinc-800 text-zinc-600 pointer-events-none"}`}>
          <FileDown className="w-4 h-4" />
          Download Assembled 3D (.step)
        </a>
      </div>
    </div>
  );
}
