import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Play,
  RefreshCw,
} from "lucide-react";
import type { EvalRunResponse, TaskPackageDetail } from "../lib/contracts.ts";
import { DiffCodeView } from "./DiffCodeView.tsx";

interface EvalArenaProps {
  task: TaskPackageDetail;
  evalResult: EvalRunResponse | null;
  isEvaluating: boolean;
  onRunEval: (taskId: string) => void;
}

export function EvalArena({
  task,
  evalResult,
  isEvaluating,
  onRunEval,
}: EvalArenaProps) {
  const [showPatch, setShowPatch] = useState(true);

  const rewardPct = evalResult ? Math.round(evalResult.reward * 100) : 0;
  const rewardColor =
    evalResult && evalResult.reward >= 1
      ? "text-emerald-300"
      : evalResult && evalResult.reward > 0
        ? "text-cyan-300"
        : "text-amber-300";

  return (
    <section
      aria-label="Candidate Agent Eval Arena"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Cpu className="h-4 w-4 text-cyan-400" />
            <span>Candidate Agent Eval Arena</span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Fractional Harbor scoring: <code className="text-slate-200">0.0</code> if any
            P2P fails, else <code className="text-slate-200">f2pPassed / f2pTotal</code>
          </p>
        </div>

        <button
          type="button"
          onClick={() => onRunEval(task.taskId)}
          disabled={isEvaluating}
          className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-xl border border-cyan-500/50 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:cursor-wait disabled:opacity-75"
        >
          {isEvaluating ? (
            <RefreshCw className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Play className="h-3.5 w-3.5 fill-current" />
          )}
          <span>
            {isEvaluating
              ? "Evaluating MiniMax..."
              : "Evaluate Candidate Agent (MiniMax)"}
          </span>
        </button>
      </div>

      {isEvaluating && (
        <div className="mt-4 flex items-center gap-3 rounded-xl border border-cyan-500/35 bg-cyan-950/25 px-4 py-3 text-xs text-cyan-200">
          <Activity className="h-4 w-4 shrink-0 animate-pulse text-cyan-400" />
          <div>
            <div className="font-semibold">
              Evaluating MiniMax-M3.1-Flash on {task.slug}...
            </div>
            <div className="text-cyan-300/80">
              Applying candidate patch &amp; running {task.failToPass.length} F2P +{" "}
              {task.passToPassCount} P2P checks
            </div>
          </div>
        </div>
      )}

      {evalResult ? (
        <div className="mt-4 space-y-4">
          {/* Telemetry Badges */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-md border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 font-mono font-medium text-cyan-300">
              {evalResult.modelUsed}
            </span>
            <span className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 font-mono text-slate-300 tabular-nums">
              {evalResult.latencyMs}ms
            </span>
            {evalResult.fallbackUsed ? (
              <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-amber-300">
                <AlertTriangle className="h-3.5 w-3.5" />
                <span>Recorded Run (Pre-Verified Harbor Output)</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Live MiniMax Eval</span>
              </span>
            )}
          </div>

          {/* Fractional Reward Bar + F2P/P2P Breakdown */}
          <div className="rounded-xl border border-slate-800 bg-[#080d16] p-3.5">
            <div className="flex items-end justify-between gap-2">
              <div>
                <div className="text-xs text-slate-400">Harbor Fractional Reward</div>
                <div className={`font-mono text-2xl font-bold tabular-nums ${rewardColor}`}>
                  {evalResult.reward.toFixed(2)}
                </div>
              </div>

              <div className="flex gap-3 text-right font-mono text-xs tabular-nums">
                <div>
                  <div className="text-slate-400">F2P Nodes</div>
                  <div className="font-semibold text-slate-100">
                    {evalResult.f2pPassed}/{evalResult.f2pTotal}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">P2P Suite</div>
                  <div className="font-semibold text-emerald-300">
                    {evalResult.p2pPassed}/{evalResult.p2pTotal}
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  evalResult.reward >= 1 ? "bg-emerald-400" : "bg-cyan-400"
                }`}
                style={{ width: `${rewardPct}%` }}
              />
            </div>
          </div>

          {/* Candidate Patch Diff Preview */}
          <div>
            <button
              type="button"
              onClick={() => setShowPatch((prev) => !prev)}
              className="mb-2 flex w-full cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-700"
            >
              <span className="font-mono">Candidate Patch Diff ({evalResult.taskId})</span>
              {showPatch ? (
                <ChevronUp className="h-4 w-4 text-slate-400" />
              ) : (
                <ChevronDown className="h-4 w-4 text-slate-400" />
              )}
            </button>

            {showPatch && (
              <DiffCodeView
                content={evalResult.patchDiff}
                mode="diff"
                maxHeightClass="max-h-[260px]"
              />
            )}
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-xl border border-dashed border-slate-800 bg-[#080d16] p-6 text-center text-xs text-slate-400">
          <div className="font-semibold text-slate-200">Not yet evaluated</div>
          <p className="mt-1">
            No recorded <span className="font-mono text-slate-200">MiniMax-M3.1-Flash</span>{" "}
            run for <span className="font-mono text-slate-200">{task.slug}</span>. Run{" "}
            <code className="font-mono text-cyan-300">
              python -m backend.cli validate --eval --export-seed seed/demo-data.json
            </code>{" "}
            with <code className="font-mono text-slate-300">MINIMAX_API_KEY</code> to record one.
          </p>
        </div>
      )}
    </section>
  );
}
