import { useMemo, useState } from "react";
import { CheckCircle2, Factory, XCircle } from "lucide-react";
import {
  FACTORY_RUN,
  FACTORY_RUNS,
  FACTORY_SCORECARD,
  type FactoryRun,
  type FactoryRunEntry,
  type FactoryStage,
} from "../lib/evidenceSnapshot.ts";
import { computeLedgerHeadline, entryStageLabel } from "../lib/ledgerHeadline.ts";

interface FactoryRunLedgerProps {
  selectedSlug: string;
  /** Opens an accepted task (it ships in harbor_tasks/ and the Studio suite). */
  onOpenSlug?: (slug: string) => void;
}

const reached = (entries: FactoryRunEntry[], stages: FactoryStage[]) =>
  entries.filter((e) => stages.includes(e.stage)).length;

const fmtUsd = (v: number) => `$${v.toFixed(2)}`;
const fmtMin = (ms: number) => `${Math.round(ms / 60000)} min`;
const shortRepo = (repo: string) => repo.split("/").pop() || repo;

function summarizeRuns(runs: FactoryRun[]) {
  const entries = runs.flatMap((r) => r.entries);
  const proposedCount = runs.reduce((s, r) => s + r.proposedCount, 0);
  const acceptedCount = runs.reduce((s, r) => s + r.acceptedCount, 0);
  const totalCostUsd = runs.reduce((s, r) => s + r.totalCostUsd, 0);
  const totalLatencyMs = runs.reduce((s, r) => s + r.totalLatencyMs, 0);
  return { entries, proposedCount, acceptedCount, totalCostUsd, totalLatencyMs };
}

export function FactoryRunLedger({ selectedSlug, onOpenSlug }: FactoryRunLedgerProps) {
  const allRuns = useMemo<FactoryRun[]>(
    () => (FACTORY_RUNS.length > 0 ? FACTORY_RUNS : FACTORY_RUN ? [FACTORY_RUN] : []),
    []
  );
  const [repoFilter, setRepoFilter] = useState<string>("all");
  const [typeFilter, setTypeFilter] = useState<string>("all");

  const availableTypes = useMemo(() => {
    const s = new Set<string>();
    for (const r of allRuns) {
      for (const e of r.entries) {
        s.add(e.taskType || "feature");
      }
    }
    return Array.from(s).sort();
  }, [allRuns]);

  const groupedRepos = useMemo(() => {
    const groups = new Map<string, FactoryRun[]>();
    for (const r of allRuns) {
      const repo = r.repo ?? "pallets/click";
      const filteredEntries =
        typeFilter === "all"
          ? r.entries
          : r.entries.filter((e) => (e.taskType || "feature") === typeFilter);
      if (typeFilter !== "all" && filteredEntries.length === 0) continue;
      const scopedRun: FactoryRun =
        typeFilter === "all"
          ? r
          : {
              ...r,
              entries: filteredEntries,
              proposedCount: filteredEntries.length,
              acceptedCount: filteredEntries.filter((x) => x.accepted).length,
              totalCostUsd: filteredEntries.reduce((sum, x) => sum + x.estimatedCostUsd, 0),
              totalLatencyMs: filteredEntries.reduce((sum, x) => sum + x.latencyMs, 0),
            };
      const list = groups.get(repo) ?? [];
      list.push(scopedRun);
      groups.set(repo, list);
    }
    return Array.from(groups.entries());
  }, [allRuns, typeFilter]);

  const visibleGroups = useMemo(
    () =>
      repoFilter === "all"
        ? groupedRepos
        : groupedRepos.filter(([repo]) => repo === repoFilter),
    [groupedRepos, repoFilter]
  );

  const visibleRuns = useMemo(() => visibleGroups.flatMap(([, runs]) => runs), [visibleGroups]);
  const headline = useMemo(
    () => computeLedgerHeadline(FACTORY_SCORECARD, allRuns),
    [allRuns]
  );
  const shown = useMemo(() => summarizeRuns(visibleRuns), [visibleRuns]);

  return (
    <section
      aria-label="Factory Run Ledger"
      className="rounded-2xl border border-violet-500/25 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-2 border-b border-slate-800/80 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
            <Factory className="h-4 w-4 text-violet-400" />
            <span>Factory Run Ledger</span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Head 0 proposes a new contract → Head A (patch, never sees tests) ‖ Head B (tests,
            never sees the patch) → nop 0.0 / oracle 1.0 agreement → lint, P2P, mutants, novelty
            → Docker <code className="text-slate-200">harbor run</code>. Scorecard totals:{" "}
            {headline.totalRuns} runs, {headline.proposedCount} → {headline.acceptedCount} (
            {headline.yieldPct} yield, {fmtUsd(headline.totalCostUsd)} total); showing{" "}
            {headline.detailedRuns} of {headline.totalRuns} runs below.
          </p>
        </div>
        {(allRuns.length > 0 || headline.totalRuns > 0) && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex shrink-0 items-center rounded-full border border-violet-500/40 bg-violet-500/15 px-3 py-1 font-mono text-sm font-bold text-violet-200">
              {headline.totalRuns} runs · {headline.proposedCount} → {headline.acceptedCount} (
              {headline.yieldPct})
            </span>
            {headline.acceptedCount > 0 && (
              <span className="inline-flex shrink-0 items-center rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-emerald-200 tabular-nums">
                {fmtUsd(headline.costPerAccepted)} / accepted task
              </span>
            )}
          </div>
        )}
      </div>

      {allRuns.length === 0 ? (
        <p className="mt-4 text-xs text-slate-400">
          Not recorded yet. Run{" "}
          <code className="font-mono">
            python -m backend.cli generate --propose 5 --live --harbor
          </code>
          .
        </p>
      ) : (
        <>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-0.5">
                <button
                  type="button"
                  onClick={() => setRepoFilter("all")}
                  className={`cursor-pointer rounded-md px-2.5 py-1 font-mono text-[11px] transition ${
                    repoFilter === "all"
                      ? "bg-violet-500/20 font-semibold text-violet-200"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  All repos ({allRuns.length} of {headline.totalRuns} runs)
                </button>
                {groupedRepos.map(([repo, runs]) => {
                  const s = summarizeRuns(runs);
                  return (
                    <button
                      key={repo}
                      type="button"
                      onClick={() => setRepoFilter(repo)}
                      className={`cursor-pointer rounded-md px-2.5 py-1 font-mono text-[11px] transition ${
                        repoFilter === repo
                          ? "bg-cyan-500/20 font-semibold text-cyan-200"
                          : "text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {shortRepo(repo)} ({s.proposedCount}→{s.acceptedCount})
                    </button>
                  );
                })}
              </div>

              {availableTypes.length > 0 && (
                <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-0.5">
                  <button
                    type="button"
                    onClick={() => setTypeFilter("all")}
                    className={`cursor-pointer rounded-md px-2 py-1 font-mono text-[11px] transition ${
                      typeFilter === "all"
                        ? "bg-emerald-500/20 font-semibold text-emerald-200"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    All types
                  </button>
                  {availableTypes.map((tt) => (
                    <button
                      key={tt}
                      type="button"
                      onClick={() => setTypeFilter(tt)}
                      className={`cursor-pointer rounded-md px-2 py-1 font-mono text-[11px] transition ${
                        typeFilter === tt
                          ? "bg-rose-500/20 font-semibold text-rose-200"
                          : "text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {tt}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <p className="font-mono text-[11px] text-slate-400">
              {visibleRuns.length} run{visibleRuns.length === 1 ? "" : "s"} · total{" "}
              {fmtUsd(shown.totalCostUsd)} · {fmtMin(shown.totalLatencyMs)} model + gate time
              {shown.acceptedCount > 0 && (
                <>
                  {" "}
                  · {fmtUsd(shown.totalCostUsd / shown.acceptedCount)} per accepted task
                </>
              )}
            </p>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
            {[
              { label: "Proposed by Head 0", value: shown.proposedCount },
              {
                label: "Passed contract gate",
                value: shown.entries.length - reached(shown.entries, ["contract"]),
              },
              {
                label: "Heads cross-checked",
                value: reached(shown.entries, ["agreement", "seal", "escalated", "accepted"]),
              },
              { label: "Accepted + sealed", value: shown.acceptedCount },
            ].map((step) => (
              <div
                key={step.label}
                className="rounded-lg border border-slate-800 bg-slate-900/50 px-3 py-2"
              >
                <div className="font-mono text-lg font-bold text-slate-100 tabular-nums">
                  {step.value}
                </div>
                <div className="text-[11px] text-slate-400">{step.label}</div>
              </div>
            ))}
          </div>

          <div className="mt-4 space-y-4">
            {visibleGroups.map(([repo, runs]) => {
              const repoSummary = summarizeRuns(runs);
              const tag = runs[0]?.releaseTag;
              return (
                <div
                  key={repo}
                  className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3 sm:p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-cyan-300">
                        {repo}
                        {tag ? `@${tag}` : ""}
                      </span>
                      <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                        {runs.length} run{runs.length === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-slate-400 tabular-nums">
                      {repoSummary.proposedCount} proposed → {repoSummary.acceptedCount} accepted ·{" "}
                      {fmtUsd(repoSummary.totalCostUsd)}
                      {repoSummary.acceptedCount > 0 &&
                        ` (${fmtUsd(repoSummary.totalCostUsd / repoSummary.acceptedCount)}/task)`}
                    </div>
                  </div>

                  <div className="mt-3 space-y-3">
                    {runs.map((run, runIdx) => (
                      <div key={`${repo}-${run.recordedAt}-${runIdx}`} className="space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-slate-400">
                          <span>
                            Run {runIdx + 1} · {run.modelUsed} (reasoning: {run.reasoningEffort}) ·{" "}
                            {run.recordedAt.slice(0, 10)}
                          </span>
                          <span>
                            {run.proposedCount} → {run.acceptedCount} · {fmtUsd(run.totalCostUsd)} ·{" "}
                            {fmtMin(run.totalLatencyMs)}
                          </span>
                        </div>

                        <ul className="flex flex-col gap-2">
                          {run.entries.map((e) => {
                            const isSelected = e.slug !== null && e.slug === selectedSlug;
                            return (
                              <li
                                key={`${runIdx}-${e.index}`}
                                className={`rounded-lg border px-3 py-2 text-xs ${
                                  isSelected
                                    ? "border-violet-500/50 bg-violet-500/10"
                                    : "border-slate-800 bg-slate-900/40"
                                }`}
                              >
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-mono text-slate-500">#{e.index}</span>
                                  <span className="rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[11px] text-slate-300">
                                    {e.dimension}
                                  </span>
                                  <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200">
                                    {e.taskType || "feature"} · {e.instructionStyle || "technical"}
                                  </span>
                                  <span className="font-semibold text-slate-100">
                                    {e.title ?? "(no contract)"}
                                  </span>
                                  <span
                                    className={`ml-auto inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                                      e.accepted
                                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                                        : e.stage === "escalated"
                                        ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                                        : "border-rose-500/40 bg-rose-500/10 text-rose-200"
                                    }`}
                                  >
                                    {e.accepted ? (
                                      <CheckCircle2 className="h-3 w-3" />
                                    ) : (
                                      <XCircle className="h-3 w-3" />
                                    )}
                                    {entryStageLabel(e)}
                                  </span>
                                </div>
                                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] text-slate-400">
                                  {e.slug && <span className="text-cyan-300/90">{e.slug}</span>}
                                  {e.validation && (
                                    <span>
                                      nop {e.validation.nopReward.toFixed(1)} · oracle{" "}
                                      {e.validation.oracleReward.toFixed(1)} · F2P{" "}
                                      {e.validation.f2pPassed}/{e.validation.f2pTotal} · mutants{" "}
                                      {e.validation.mutantsKilled}/{e.validation.mutantsTotal} ·
                                      novelty {e.validation.noveltyScore.toFixed(2)}
                                    </span>
                                  )}
                                  {e.docker && (
                                    <span>
                                      Docker nop {e.docker.nopReward ?? "—"} / oracle{" "}
                                      {e.docker.oracleReward ?? "—"}
                                    </span>
                                  )}
                                  <span>
                                    {e.rounds} round{e.rounds === 1 ? "" : "s"} ·{" "}
                                    {fmtUsd(e.estimatedCostUsd)}
                                  </span>
                                  {e.accepted && e.slug && onOpenSlug && (
                                    <button
                                      type="button"
                                      onClick={() => onOpenSlug(e.slug as string)}
                                      className="cursor-pointer rounded border border-violet-500/40 px-1.5 py-0.5 text-violet-200 hover:bg-violet-500/15"
                                    >
                                      open task
                                    </button>
                                  )}
                                </div>
                                {e.rejectionReason && (
                                  <p className="mt-1 break-words text-[11px] text-slate-500">
                                    {e.rejectionReason}
                                  </p>
                                )}
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
