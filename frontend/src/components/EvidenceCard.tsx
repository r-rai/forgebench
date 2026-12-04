import { ExternalLink, Gauge, Layers, Repeat, ScanSearch } from "lucide-react";
import {
  CONTAMINATION,
  DIFFICULTY,
  REPEATABILITY,
  VARIATION_MATRIX,
} from "../lib/evidenceSnapshot.ts";

interface EvidenceCardProps {
  slug: string;
  taskTitle: string;
}

const LABEL_TONE: Record<string, string> = {
  hard: "border-rose-500/40 bg-rose-500/15 text-rose-200",
  medium: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  easy: "border-emerald-500/40 bg-emerald-500/15 text-emerald-200",
  reject: "border-slate-500/40 bg-slate-500/15 text-slate-200",
};

export function EvidenceCard({ slug, taskTitle }: EvidenceCardProps) {
  const diff = DIFFICULTY?.bySlug[slug] ?? null;
  const diffSummary = DIFFICULTY?.summary ?? null;
  const cont = CONTAMINATION?.bySlug[slug] ?? null;
  const contRepo = cont?.repo ?? CONTAMINATION?.repo ?? "";
  const rep = REPEATABILITY;
  const repTask = rep?.grader.bySlug[slug] ?? null;

  const bySymbol = new Map<string, { issue: number; pr: number; urls: string[] }>();
  for (const q of cont?.queries ?? []) {
    const entry = bySymbol.get(q.symbol) ?? { issue: 0, pr: 0, urls: [] };
    entry[q.kind] = q.totalCount;
    entry.urls.push(...q.hits.map((h) => h.url));
    bySymbol.set(q.symbol, entry);
  }

  return (
    <section
      aria-label="Task Evidence Card"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="border-b border-slate-800/80 pb-3">
        <h2 className="text-sm font-bold text-slate-100">Evidence Card</h2>
        <p className="mt-0.5 truncate text-xs text-slate-400">{taskTitle}</p>
      </div>

      {/* Eval-derived difficulty + v3 spread */}
      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <Gauge className="h-3.5 w-3.5 text-amber-400" /> Eval-derived difficulty
          </span>
          {diff?.label ? (
            <span
              className={`rounded-full border px-2 py-0.5 font-mono text-[11px] font-bold ${LABEL_TONE[diff.label]}`}
            >
              {diff.label}
            </span>
          ) : (
            <span className="font-mono text-[11px] text-slate-500">unlabelled</span>
          )}
        </div>

        {diffSummary && (
          <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-slate-800/80 bg-[#080d16] px-2.5 py-1.5 font-mono text-[11px] text-slate-300">
            <span className="text-slate-400">{diffSummary.evalHarness ?? "eval"} suite:</span>
            <span className="rounded border border-slate-700 px-1.5 py-0.5 text-slate-200">
              {diffSummary.reject} reject
            </span>
            <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-1.5 py-0.5 text-emerald-200">
              {diffSummary.easy} easy
            </span>
            <span className="rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 text-amber-200">
              {diffSummary.medium} medium
            </span>
            <span className="rounded border border-rose-500/35 bg-rose-500/10 px-1.5 py-0.5 text-rose-200">
              {diffSummary.hard} hard
            </span>
            <span className="ml-auto text-slate-400">
              {diffSummary.hardFormatLimited}/{diffSummary.hard} hard format-limited
            </span>
          </div>
        )}

        {DIFFICULTY?.byTaskType && Object.keys(DIFFICULTY.byTaskType).length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-slate-800/80 bg-[#080d16] px-2.5 py-1.5 font-mono text-[11px] text-slate-300">
            <span className="text-slate-400">By type:</span>
            {Object.entries(DIFFICULTY.byTaskType).map(([tt, grp]) => (
              <span
                key={tt}
                className="rounded border border-slate-700 bg-slate-900/70 px-1.5 py-0.5 text-slate-200"
              >
                {tt} ({grp.evaluated}/{grp.total} eval:{" "}
                {[
                  grp.counts.reject ? `${grp.counts.reject}R` : "",
                  grp.counts.easy ? `${grp.counts.easy}E` : "",
                  grp.counts.medium ? `${grp.counts.medium}M` : "",
                  grp.counts.hard ? `${grp.counts.hard}H` : "",
                ]
                  .filter(Boolean)
                  .join("/") || "pending"}
                )
              </span>
            ))}
          </div>
        )}

        {!diff ? (
          <p className="text-xs text-slate-500">Not recorded for this task.</p>
        ) : (
          <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3 text-xs text-slate-300">
            <div>
              Solved at{" "}
              <span className="font-mono text-slate-100">
                {diff.solvedAt.length}/{diff.levelsEvaluated.length}
              </span>{" "}
              reasoning levels
              {diff.solvedAt.length > 0 && (
                <span className="font-mono text-slate-400"> ({diff.solvedAt.join(", ")})</span>
              )}
              {diff.meanReward !== null && (
                <span className="text-slate-400"> · mean reward {diff.meanReward.toFixed(2)}</span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[11px] text-slate-400">
              {Object.entries(diff.outcomes).map(([outcome, n]) => (
                <span key={outcome} className="rounded border border-slate-800 px-1.5 py-0.5">
                  {outcome} ×{n}
                </span>
              ))}
            </div>
            {diff.formatLimited && (
              <p className="mt-1.5 text-[11px] text-amber-300/90">
                At least one miss failed with "patch did not apply"; see outcomes breakdown above.
              </p>
            )}
            {diff.reason && <p className="mt-1.5 text-[11px] text-slate-500">{diff.reason}</p>}
            <p className="mt-1.5 text-[11px] text-slate-500">
              {DIFFICULTY?.caveat} · {diff.evalModel ?? "model n/a"}
              {diff.evalHarness ? ` (${diff.evalHarness})` : ""} · task.toml today:{" "}
              {diff.currentTaskTomlDifficulty ?? "n/a"}
            </p>
          </div>
        )}
      </div>

      {/* Reliability & Repeatability */}
      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <Repeat className="h-3.5 w-3.5 text-emerald-400" /> Reliability &amp; Repeatability
          </span>
          {rep ? (
            <span
              className={`rounded-full border px-2 py-0.5 font-mono text-[11px] font-bold ${
                rep.summary.graderZeroVariance && rep.summary.packagingIdentical
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                  : "border-amber-500/40 bg-amber-500/15 text-amber-200"
              }`}
            >
              {rep.grader.summary.maxVariance.toFixed(3)} variance · {rep.grader.summary.totalRuns}/
              {rep.grader.summary.totalRuns} Docker
            </span>
          ) : (
            <span className="font-mono text-[11px] text-slate-500">not recorded</span>
          )}
        </div>

        {!rep ? (
          <p className="text-xs text-slate-500">
            Not recorded yet. Run <code className="font-mono">python3 scripts/repeatability.py</code>.
          </p>
        ) : (
          <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3 text-xs text-slate-300">
            {repTask && (
              <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                <span>
                  {rep.summary.trialsPerAgent}× Docker nop:{" "}
                  <span className="text-slate-100">
                    [{repTask.nopRewards.map((r) => r.toFixed(1)).join(", ")}]
                  </span>
                </span>
                <span>
                  {rep.summary.trialsPerAgent}× Docker oracle:{" "}
                  <span className="text-emerald-300">
                    [{repTask.oracleRewards.map((r) => r.toFixed(1)).join(", ")}]
                  </span>
                </span>
              </div>
            )}
            <div className="mt-1.5 flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-400">
              <span>
                Suite: {rep.grader.summary.zeroVarianceTasks}/{rep.grader.summary.taskCount} tasks
                zero-variance
              </span>
              <span>·</span>
              <span>
                Packaging SHA-256 ({rep.packaging.packageCount}×2):{" "}
                <span className="text-cyan-300">
                  {rep.packaging.run1Sha256?.slice(0, 12) ?? "—"}
                </span>{" "}
                ({rep.packaging.treesIdentical ? "identical" : "mismatch"})
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Upstream contamination search */}
      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <ScanSearch className="h-3.5 w-3.5 text-cyan-400" /> Upstream contamination search
          </span>
          {cont && (
            <span
              className={`rounded-full border px-2 py-0.5 font-mono text-[11px] font-bold ${
                cont.totalHits === 0
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                  : "border-amber-500/40 bg-amber-500/15 text-amber-200"
              }`}
            >
              {cont.totalHits} {cont.totalHits === 1 ? "hit" : "hits"}
            </span>
          )}
        </div>
        {!cont || !CONTAMINATION ? (
          <p className="text-xs text-slate-500">Not searched for this task yet.</p>
        ) : (
          <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3 text-xs">
            <table className="w-full text-left">
              <thead className="text-[11px] text-slate-500">
                <tr>
                  <th className="pb-1 font-medium">Symbol</th>
                  <th className="pb-1 text-right font-medium">Issues</th>
                  <th className="pb-1 text-right font-medium">PRs</th>
                </tr>
              </thead>
              <tbody className="font-mono text-slate-200">
                {[...bySymbol.entries()].map(([symbol, e]) => (
                  <tr key={symbol}>
                    <td className="py-0.5 text-cyan-300/90">{symbol}</td>
                    <td className="py-0.5 text-right tabular-nums">{e.issue}</td>
                    <td className="py-0.5 text-right tabular-nums">{e.pr}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {[...bySymbol.values()].some((e) => e.urls.length > 0) && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {[...new Set([...bySymbol.values()].flatMap((e) => e.urls))].map((url) => (
                  <a
                    key={url}
                    href={url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[11px] text-slate-300 hover:border-cyan-500/50"
                  >
                    #{url.split("/").pop()} <ExternalLink className="h-3 w-3" />
                  </a>
                ))}
              </div>
            )}
            <p className="mt-2 text-[11px] text-slate-500">
              Exact-phrase GitHub search of {contRepo} issues + PRs on{" "}
              {CONTAMINATION.searchedAt.slice(0, 10)}. A hit is prior upstream discussion, not proof
              of training-data leakage.
            </p>
          </div>
        )}
      </div>

      {/* Multi-Dimensional Variation Matrix Summary */}
      {VARIATION_MATRIX && (
        <div className="mt-4 space-y-2">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
              <Layers className="h-3.5 w-3.5 text-violet-400" /> Variation Matrix Coverage
            </span>
            <span className="rounded-full border border-violet-500/40 bg-violet-500/15 px-2 py-0.5 font-mono text-[11px] font-bold text-violet-200">
              {VARIATION_MATRIX.totalTasks} tasks · {VARIATION_MATRIX.cells.length} cells
            </span>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3 font-mono text-[11px] text-slate-300">
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(VARIATION_MATRIX.byTaskType).map(([k, v]) => (
                <span key={`tt-${k}`} className="rounded border border-emerald-500/35 bg-emerald-500/10 px-1.5 py-0.5 text-emerald-200">
                  type:{k}={v}
                </span>
              ))}
              {Object.entries(VARIATION_MATRIX.byStyle).map(([k, v]) => (
                <span key={`st-${k}`} className="rounded border border-fuchsia-500/35 bg-fuchsia-500/10 px-1.5 py-0.5 text-fuchsia-200">
                  style:{k}={v}
                </span>
              ))}
              {Object.entries(VARIATION_MATRIX.byRepo).map(([k, v]) => (
                <span key={`rp-${k}`} className="rounded border border-cyan-500/35 bg-cyan-500/10 px-1.5 py-0.5 text-cyan-200">
                  {k.split("/").pop()}={v}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
