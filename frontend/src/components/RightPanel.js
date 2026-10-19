import React from "react";
import { TrendingUp, Ruler, MoveUp, ListOrdered, CornerUpRight, CornerUpLeft, Minus, CheckCircle2, CircleDashed, Trash2, ArrowUp, ChevronLeft, ChevronRight, ChevronUp, ChevronDown, IterationCw, X } from "lucide-react";

function Metric({ label, value, unit }) {
  return (
    <div className="bg-black/40 border border-zinc-800 rounded-sm px-2.5 py-2">
      <div className="text-[9px] uppercase tracking-wider text-zinc-500">{label}</div>
      <div className="font-data text-cyan-400 text-sm font-medium mt-0.5">
        {value}
        <span className="text-[10px] text-zinc-500 ml-0.5">{unit}</span>
      </div>
    </div>
  );
}

function TurnIcon({ deg }) {
  if (Math.abs(Math.abs(deg) - 180) < 3) return <IterationCw className="w-3.5 h-3.5 text-amber-400" />;
  if (deg > 3) return <CornerUpLeft className="w-3.5 h-3.5 text-amber-400" />;
  if (deg < -3) return <CornerUpRight className="w-3.5 h-3.5 text-amber-400" />;
  return <Minus className="w-3.5 h-3.5 text-zinc-600" />;
}

function KV({ k, v, accent }) {
  return (
    <div className="flex items-baseline justify-between gap-2 py-1 border-b border-dashed border-zinc-800/70">
      <span className="text-[11px] text-zinc-500">{k}</span>
      <span className={`font-data text-xs ${accent ? "text-cyan-400" : "text-zinc-200"}`}>{v}</span>
    </div>
  );
}

export default function RightPanel({ summary, pieces, selectedIndex, onSelect, onDeselect, planName, editable, onSetTurn, onSetLateral, onSetForward, onRemovePiece }) {
  const sel = pieces?.find((p) => p.index === selectedIndex);
  const turnBtns = [
    { deg: -90, icon: CornerUpRight, title: "turn right 90°" },
    { deg: 0, icon: ArrowUp, title: "straight" },
    { deg: 90, icon: CornerUpLeft, title: "turn left 90°" },
    { deg: 180, icon: IterationCw, title: "U-turn 180°" },
  ];
  return (
    <div
      data-testid="right-dock"
      className="absolute top-4 right-4 bottom-4 w-[320px] bg-zinc-900/95 backdrop-blur-2xl border border-zinc-800 rounded-lg flex flex-col shadow-2xl z-10 overflow-hidden"
    >
      <div className="px-4 h-14 flex flex-col justify-center border-b border-zinc-800 shrink-0">
        <div className="font-mono text-[11px] font-semibold tracking-[0.12em] uppercase text-zinc-300">Assembly Report</div>
        <div className="text-[10px] text-zinc-500 truncate">{planName || "—"}{editable ? " · editable" : ""}</div>
      </div>

      {/* summary metrics */}
      <div className="p-4 grid grid-cols-2 gap-2 border-b border-zinc-800 shrink-0">
        <Metric label="Total Run" value={summary?.total_length_ft ?? 0} unit="ft" />
        <Metric label="Total Rise" value={summary?.total_rise_in ?? 0} unit="in" />
        <Metric label="Max Elevation" value={summary?.max_elev_ft ?? 0} unit="ft" />
        <Metric label="Pieces" value={summary?.piece_count ?? 0} unit={`${summary?.ramp_count ?? 0}R/${summary?.platform_count ?? 0}P`} />
      </div>

      {/* sequence */}
      <div className="flex items-center gap-2 px-4 pt-3 pb-1.5 shrink-0">
        <ListOrdered className="w-3.5 h-3.5 text-cyan-400" />
        <span className="font-mono text-[11px] font-semibold tracking-[0.12em] uppercase text-zinc-300">Piece Sequence</span>
      </div>
      <div className="flex-1 overflow-y-auto scroll-thin px-2 pb-2" data-testid="piece-sequence">
        {(!pieces || pieces.length === 0) && (
          <div className="text-center text-zinc-600 text-xs py-8 font-mono">
            {editable ? "click library / quick-add items to build" : "no pieces"}
          </div>
        )}
        {pieces?.map((p) => {
          const active = selectedIndex === p.index;
          return (
            <div
              key={p.id + p.index}
              className={`rounded-sm mb-1 transition-colors ${active ? "bg-cyan-950/40 border-l-2 border-cyan-400" : "hover:bg-zinc-800/50 border-l-2 border-transparent"}`}
            >
              <button
                data-testid={`piece-item-${p.index}`}
                onClick={() => onSelect(p.index)}
                className="w-full text-left px-2.5 py-2 flex items-center gap-2.5"
              >
                <span className="font-data text-[10px] text-zinc-600 w-4">{p.index + 1}</span>
                <span className={`w-2 h-2 rounded-full shrink-0 ${p.type === "platform" ? "bg-zinc-400" : "bg-cyan-400"}`} />
                <div className="min-w-0 flex-1">
                  <div className="text-xs text-zinc-200 truncate">{p.label}</div>
                  <div className="font-data text-[10px] text-zinc-500">
                    {p.type} · {p.length_ft}×{p.width_ft}ft
                    {p.rise_in > 0 && <span className="text-cyan-500/80"> · +{p.rise_in}"</span>}
                  </div>
                </div>
                {p.resolved
                  ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500/80" title="STEP model matched" />
                  : <CircleDashed className="w-3.5 h-3.5 text-zinc-600" title="procedural placeholder" />}
                {!editable && <TurnIcon deg={p.turn_deg} />}
              </button>
              {editable && (
                <div className="px-2.5 pb-2 space-y-1.5" data-testid={`piece-controls-${p.index}`}>
                  <div className="flex items-center gap-1">
                    <span className="text-[9px] text-zinc-600 mr-1">turn after:</span>
                    {turnBtns.map((b) => (
                      <button
                        key={b.deg}
                        data-testid={`turn-${b.deg}-${p.index}`}
                        onClick={() => onSetTurn(p.id, b.deg)}
                        title={b.title}
                        className={`w-6 h-6 rounded-sm flex items-center justify-center transition-colors
                          ${Math.round(p.turn_deg) === b.deg ? "bg-cyan-500 text-black" : "bg-zinc-800 text-zinc-400 hover:text-zinc-100"}`}
                      >
                        <b.icon className="w-3.5 h-3.5" />
                      </button>
                    ))}
                    <button
                      data-testid={`remove-piece-${p.index}`}
                      onClick={() => onRemovePiece(p.id)}
                      title="remove piece"
                      className="ml-auto w-6 h-6 rounded-sm flex items-center justify-center bg-zinc-800 text-zinc-500 hover:text-rose-400 transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="flex items-center gap-1">
                    <span className="text-[9px] text-zinc-600 mr-1">lateral:</span>
                    <button
                      data-testid={`lateral-left-${p.index}`}
                      onClick={() => onSetLateral(p.id, -1)}
                      title="move 1 inch left"
                      className="w-6 h-6 rounded-sm flex items-center justify-center bg-zinc-800 text-zinc-400 hover:text-cyan-300 transition-colors"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                    </button>
                    <span data-testid={`lateral-value-${p.index}`} className="font-data text-[10px] text-zinc-300 w-14 text-center">
                      {p.lateral_in === 0 ? "center" : `${p.lateral_in > 0 ? "+" : ""}${p.lateral_in}"`}
                    </span>
                    <button
                      data-testid={`lateral-right-${p.index}`}
                      onClick={() => onSetLateral(p.id, 1)}
                      title="move 1 inch right"
                      className="w-6 h-6 rounded-sm flex items-center justify-center bg-zinc-800 text-zinc-400 hover:text-cyan-300 transition-colors"
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="flex items-center gap-1">
                    <span className="text-[9px] text-zinc-600 mr-1">fwd/back:</span>
                    <button
                      data-testid={`forward-back-${p.index}`}
                      onClick={() => onSetForward(p.id, -1)}
                      title="move 1 inch backward"
                      className="w-6 h-6 rounded-sm flex items-center justify-center bg-zinc-800 text-zinc-400 hover:text-cyan-300 transition-colors"
                    >
                      <ChevronDown className="w-3.5 h-3.5" />
                    </button>
                    <span data-testid={`forward-value-${p.index}`} className="font-data text-[10px] text-zinc-300 w-14 text-center">
                      {p.forward_in === 0 ? "0\"" : `${p.forward_in > 0 ? "+" : ""}${p.forward_in}"`}
                    </span>
                    <button
                      data-testid={`forward-fwd-${p.index}`}
                      onClick={() => onSetForward(p.id, 1)}
                      title="move 1 inch forward"
                      className="w-6 h-6 rounded-sm flex items-center justify-center bg-zinc-800 text-zinc-400 hover:text-cyan-300 transition-colors"
                    >
                      <ChevronUp className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* inspector */}
      {sel && (
        <div className="p-4 border-t border-zinc-800 shrink-0" data-testid="piece-inspector">
          <div className="flex items-center gap-2 mb-2">
            <span className={`w-2.5 h-2.5 rounded-full ${sel.type === "platform" ? "bg-zinc-400" : "bg-cyan-400"}`} />
            <span className="font-mono text-sm font-semibold text-zinc-50 truncate">{sel.label}</span>
            <button
              data-testid="deselect-piece-btn"
              onClick={onDeselect}
              title="deselect (Esc)"
              className="ml-auto flex items-center gap-1 px-2 h-6 rounded-sm bg-zinc-800 text-zinc-400 hover:text-zinc-100 text-[10px] transition-colors"
            >
              <X className="w-3 h-3" /> Deselect
            </button>
          </div>
          <KV k="Type" v={sel.type} />
          <KV k="Length / Width" v={`${sel.length_ft}ft × ${sel.width_ft}ft`} />
          <KV k="Heading" v={`${sel.heading_deg}°`} />
          <KV k="Turn after" v={`${sel.turn_deg}°`} />
          <KV k="Start elevation" v={`${sel.base_elev_ft} ft`} />
          <KV k="Lateral offset" v={sel.lateral_in === 0 ? "center" : `${sel.lateral_in > 0 ? "+" : ""}${sel.lateral_in} in`} accent={sel.lateral_in !== 0} />
          <KV k="Fwd / back offset" v={sel.forward_in === 0 ? "0 in" : `${sel.forward_in > 0 ? "+" : ""}${sel.forward_in} in`} accent={sel.forward_in !== 0} />
          <KV k="Rise" v={`${sel.rise_in} in`} accent={sel.rise_in > 0} />
          <KV k="End elevation" v={`${sel.exit_elev_ft} ft`} accent />
          <KV k="3D model" v={sel.resolved ? "STEP matched" : "placeholder"} />
        </div>
      )}
    </div>
  );
}
