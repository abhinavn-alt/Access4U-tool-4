import React from "react";
import { TrendingUp, Ruler, MoveUp, ListOrdered, CornerUpRight, CornerUpLeft, Minus, CheckCircle2, CircleDashed } from "lucide-react";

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

export default function RightPanel({ summary, pieces, selectedIndex, onSelect, planName }) {
  const sel = pieces?.find((p) => p.index === selectedIndex);
  return (
    <div
      data-testid="right-dock"
      className="absolute top-4 right-4 bottom-4 w-[320px] bg-zinc-900/95 backdrop-blur-2xl border border-zinc-800 rounded-lg flex flex-col shadow-2xl z-10 overflow-hidden"
    >
      <div className="px-4 h-14 flex flex-col justify-center border-b border-zinc-800 shrink-0">
        <div className="font-mono text-[11px] font-semibold tracking-[0.12em] uppercase text-zinc-300">Assembly Report</div>
        <div className="text-[10px] text-zinc-500 truncate">{planName || "—"}</div>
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
          <div className="text-center text-zinc-600 text-xs py-8 font-mono">no pieces</div>
        )}
        {pieces?.map((p) => (
          <button
            key={p.id + p.index}
            data-testid={`piece-item-${p.index}`}
            onClick={() => onSelect(p.index)}
            className={`w-full text-left px-2.5 py-2 rounded-sm mb-1 flex items-center gap-2.5 transition-colors
              ${selectedIndex === p.index ? "bg-cyan-950/40 border-l-2 border-cyan-400" : "hover:bg-zinc-800/50 border-l-2 border-transparent"}`}
          >
            <span className="font-data text-[10px] text-zinc-600 w-4">{p.index + 1}</span>
            <span className={`w-2 h-2 rounded-full shrink-0 ${p.type === "ramp" ? "bg-cyan-400" : "bg-zinc-400"}`} />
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
            <TurnIcon deg={p.turn_deg} />
          </button>
        ))}
      </div>

      {/* inspector */}
      {sel && (
        <div className="p-4 border-t border-zinc-800 shrink-0" data-testid="piece-inspector">
          <div className="flex items-center gap-2 mb-2">
            <span className={`w-2.5 h-2.5 rounded-full ${sel.type === "ramp" ? "bg-cyan-400" : "bg-zinc-400"}`} />
            <span className="font-mono text-sm font-semibold text-zinc-50">{sel.label}</span>
          </div>
          <KV k="Type" v={sel.type} />
          <KV k="Length / Width" v={`${sel.length_ft}ft × ${sel.width_ft}ft`} />
          <KV k="Heading" v={`${sel.heading_deg}°`} />
          <KV k="Turn after" v={`${sel.turn_deg}°`} />
          <KV k="Start elevation" v={`${sel.base_elev_ft} ft`} />
          <KV k="Rise" v={`${sel.rise_in} in`} accent={sel.rise_in > 0} />
          <KV k="End elevation" v={`${sel.exit_elev_ft} ft`} accent />
          <KV k="3D model" v={sel.resolved ? "STEP matched" : "placeholder"} />
        </div>
      )}
    </div>
  );
}
