import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  GitCommit,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import type { HealthResponse } from "../lib/contracts.ts";
import { PINNED_SHORT_COMMIT, taskReleaseLabel } from "../lib/fallbackData.ts";

interface HeroHeaderProps {
  health: HealthResponse;
  fallbackUsed: boolean;
  latencyMs: number;
  isRunningFactory: boolean;
  isExportingSuite: boolean;
  exportNotice: string | null;
  onRunDemoFactory: () => void;
  onExportSuite: () => void;
}

export function HeroHeader({
  health,
  fallbackUsed,
  latencyMs,
  isRunningFactory,
  isExportingSuite,
  exportNotice,
  onRunDemoFactory,
  onExportSuite,
}: HeroHeaderProps) {
  const shortCommit = health.baseCommit
    ? health.baseCommit.slice(0, 7)
    : PINNED_SHORT_COMMIT;
  const repoLabels = (health.repos && health.repos.length > 0 ? health.repos : [health.repo]).map(
    taskReleaseLabel
  );

  return (
    <header className="rounded-2xl border border-slate-800/90 bg-gradient-to-br from-[#0d1422] via-[#0a101b] to-[#080d16] p-4 shadow-2xl shadow-black/40 sm:p-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0 space-y-2.5">
          <div className="flex flex-wrap items-center gap-3">
            <div className="h-11 w-11 shrink-0 overflow-hidden rounded-xl border border-emerald-500/35 bg-[#070b12] shadow-md shadow-emerald-500/10">
              <img
                src="/forgebench-mark.jpg"
                alt="ForgeBench emblem"
                className="h-full w-full object-cover"
              />
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold tracking-tight text-slate-50 sm:text-2xl">
                  ForgeBench
                </h1>
                <span className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-xs font-medium text-cyan-300">
                  Harbor v{health.harborVersion}
                </span>
              </div>
              <p className="text-sm text-slate-300">
                <span className="font-mono text-emerald-300">{repoLabels.join(" · ")}</span> ·
                Multi-Repo RLVR Coding Task Factory &amp; AST Mutation Verifier
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              title={`Pinned base_commit: ${health.baseCommit}`}
              className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-emerald-300"
            >
              <GitCommit className="h-3.5 w-3.5 shrink-0" />
              <span>base_commit {shortCommit}</span>
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              <span className="font-sans font-medium">PASS_TO_PASS Verified</span>
            </span>

            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium ${
                health.minimaxConfigured && !fallbackUsed
                  ? "border-cyan-500/35 bg-cyan-500/10 text-cyan-300"
                  : "border-slate-700 bg-slate-800/80 text-slate-300"
              }`}
            >
              <Cpu className="h-3.5 w-3.5 shrink-0" />
              <span>
                {health.minimaxConfigured && !fallbackUsed
                  ? "MiniMax-M3 Live Connected"
                  : "MiniMax-M3 / M3.1-Flash (Replay)"}
              </span>
            </span>

            {fallbackUsed ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-300">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <span>Recorded Run (Pre-Verified Harbor Output)</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-300">
                <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                <span>Live FastAPI Verifier</span>
              </span>
            )}

            <span className="rounded-full border border-slate-800 bg-slate-900/90 px-2.5 py-1 font-mono text-slate-300 tabular-nums">
              {latencyMs}ms
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 lg:shrink-0">
          <button
            type="button"
            onClick={onRunDemoFactory}
            disabled={isRunningFactory}
            className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400 focus:outline-none focus:ring-2 focus:ring-emerald-400 focus:ring-offset-2 focus:ring-offset-[#070b12] disabled:cursor-wait disabled:opacity-80"
          >
            {isRunningFactory ? (
              <RefreshCw className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4 fill-current" />
            )}
            <span>{isRunningFactory ? "Synthesizing..." : "Run Demo Factory"}</span>
            <span className="rounded bg-slate-950/20 px-1.5 py-0.5 font-mono text-[11px] font-bold uppercase tracking-wide text-slate-950">
              Demo Mode
            </span>
          </button>

          <button
            type="button"
            onClick={onExportSuite}
            disabled={isExportingSuite}
            className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-slate-700 bg-slate-900/90 px-4 py-2.5 text-sm font-medium text-slate-100 transition hover:border-cyan-500/50 hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-cyan-400 focus:ring-offset-2 focus:ring-offset-[#070b12] disabled:opacity-70"
          >
            <Download className="h-4 w-4 text-cyan-400" />
            <span>{isExportingSuite ? "Packaging..." : "Export Suite (.zip)"}</span>
          </button>
        </div>
      </div>

      {exportNotice && (
        <div
          role="status"
          className="mt-3 flex items-center gap-2 rounded-lg border border-cyan-500/30 bg-cyan-950/30 px-3 py-1.5 text-xs text-cyan-200"
        >
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
          <span>{exportNotice}</span>
        </div>
      )}
    </header>
  );
}
