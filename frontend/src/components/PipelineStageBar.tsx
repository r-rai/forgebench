import { CheckCircle2, ChevronRight, Loader2, Sparkles } from "lucide-react";
import type { PipelineStageEvent } from "../lib/api.ts";
import type { VariationDimension } from "../lib/contracts.ts";
import { ALL_DIMENSIONS, DIMENSION_META } from "../lib/fallbackData.ts";

interface PipelineStageBarProps {
  selectedDimension: VariationDimension;
  stages: PipelineStageEvent[];
  isRunning: boolean;
  modelUsed: string | null;
  factoryLatencyMs: number | null;
  factoryFallbackUsed: boolean;
  onSelectDimension: (dim: VariationDimension) => void;
}

export function PipelineStageBar({
  selectedDimension,
  stages,
  isRunning,
  modelUsed,
  factoryLatencyMs,
  factoryFallbackUsed,
  onSelectDimension,
}: PipelineStageBarProps) {
  const activeOrLastStage =
    stages.find((s) => s.status === "active") ??
    [...stages].reverse().find((s) => s.status === "completed") ??
    stages[0];

  return (
    <section
      aria-label="Synthesis Pipeline and Dimension Selector"
      className="rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            1. Orthogonal Variation Dimension Selector
          </h2>
          <p className="mt-0.5 text-sm text-slate-300">
            {DIMENSION_META[selectedDimension].subsystem}:{" "}
            <span className="text-slate-400">
              {DIMENSION_META[selectedDimension].summary}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {ALL_DIMENSIONS.map((dim) => {
            const meta = DIMENSION_META[dim];
            const active = dim === selectedDimension;
            return (
              <button
                key={dim}
                type="button"
                onClick={() => onSelectDimension(dim)}
                className={`cursor-pointer rounded-lg border px-3 py-1.5 text-xs font-medium transition focus:outline-none focus:ring-2 focus:ring-emerald-400 ${
                  active
                    ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-300 shadow-sm shadow-emerald-500/10"
                    : "border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-700 hover:text-slate-100"
                }`}
              >
                <span className="font-mono">{dim}</span>
                <span className="ml-1.5 hidden text-[11px] text-slate-400 sm:inline">
                  ({meta.label})
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="mt-4">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
            <span>2. Live Synthesis &amp; Verification Stream</span>
            {isRunning && (
              <span className="rounded-full border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] text-cyan-300">
                STREAMING
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            {modelUsed && (
              <span className="rounded-md border border-slate-800 bg-slate-900 px-2 py-0.5 font-mono text-slate-300">
                {modelUsed}
              </span>
            )}
            {factoryLatencyMs !== null && (
              <span className="rounded-md border border-slate-800 bg-slate-900 px-2 py-0.5 font-mono text-emerald-300 tabular-nums">
                {factoryLatencyMs}ms
              </span>
            )}
            {factoryFallbackUsed && (
              <span className="rounded-md border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 text-amber-300">
                Pre-Verified Replay
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {stages.map((stage, idx) => {
            const isActive = stage.status === "active";
            const isCompleted = stage.status === "completed";

            return (
              <div
                key={stage.stageId}
                className={`relative flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-xs transition ${
                  isActive
                    ? "border-cyan-400/60 bg-cyan-500/10 text-cyan-200 shadow-sm shadow-cyan-500/15"
                    : isCompleted
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                      : "border-slate-800/90 bg-slate-900/60 text-slate-400"
                }`}
              >
                <div className="flex min-w-0 items-center gap-2">
                  {isActive ? (
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin text-cyan-400" />
                  ) : isCompleted ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  ) : (
                    <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-slate-700 font-mono text-[10px] text-slate-400">
                      {stage.index}
                    </span>
                  )}
                  <span className="truncate font-medium">{stage.label}</span>
                </div>

                {stage.elapsedMs > 0 && (
                  <span className="shrink-0 font-mono text-[11px] opacity-80 tabular-nums">
                    {stage.elapsedMs}ms
                  </span>
                )}

                {idx < stages.length - 1 && (
                  <ChevronRight className="hidden h-3.5 w-3.5 shrink-0 text-slate-600 lg:block" />
                )}
              </div>
            );
          })}
        </div>

        {activeOrLastStage && (
          <p className="mt-2.5 truncate font-mono text-xs text-slate-400">
            <span className="text-cyan-400">&gt;</span> {activeOrLastStage.detail}
          </p>
        )}
      </div>
    </section>
  );
}
