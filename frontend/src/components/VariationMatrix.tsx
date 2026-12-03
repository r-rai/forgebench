import { useMemo, useState } from "react";
import { CheckCircle2, Download, Layers } from "lucide-react";
import type { TaskPackageSummary, VariationMetrics } from "../lib/contracts.ts";
import { isGeneratedTaskId, taskRepoShort, taskRepoSlug } from "../lib/fallbackData.ts";

function OriginBadge({ taskId }: { taskId: string }) {
  return isGeneratedTaskId(taskId) ? (
    <span className="ml-1.5 inline-flex items-center rounded-full border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 align-middle font-mono text-[10px] font-semibold text-violet-200">
      factory-generated
    </span>
  ) : (
    <span className="ml-1.5 inline-flex items-center rounded-full border border-slate-600/60 bg-slate-800/60 px-1.5 py-0.5 align-middle font-mono text-[10px] text-slate-300">
      curated
    </span>
  );
}

function RepoBadge({ repoShort }: { repoShort: string }) {
  const isMarshmallow = repoShort === "marshmallow";
  return (
    <span
      className={`ml-1.5 inline-flex items-center rounded-full border px-1.5 py-0.5 align-middle font-mono text-[10px] font-semibold ${
        isMarshmallow
          ? "border-amber-500/40 bg-amber-500/15 text-amber-200"
          : "border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
      }`}
    >
      {repoShort}
    </span>
  );
}

interface VariationMatrixProps {
  tasks: TaskPackageSummary[];
  selectedTaskId: string;
  metrics: VariationMetrics;
  onSelectTask: (summary: TaskPackageSummary) => void;
  onExportTaskById: (taskId: string) => void;
}

export function VariationMatrix({
  tasks,
  selectedTaskId,
  metrics,
  onSelectTask,
  onExportTaskById,
}: VariationMatrixProps) {
  const [repoFilter, setRepoFilter] = useState<string>("all");

  const repoCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const t of tasks) {
      const repo = taskRepoSlug(t);
      counts.set(repo, (counts.get(repo) ?? 0) + 1);
    }
    return Array.from(counts.entries());
  }, [tasks]);

  const visibleTasks = useMemo(
    () =>
      repoFilter === "all" ? tasks : tasks.filter((t) => taskRepoSlug(t) === repoFilter),
    [tasks, repoFilter]
  );

  return (
    <section
      aria-label="5-Dimension Variation Matrix"
      className="rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
            <Layers className="h-4 w-4 text-emerald-400" />
            <span>5-Dimension Multi-Repo Variation Matrix</span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Orthogonal AST Extension-Point Cartography across{" "}
            <code className="text-slate-200">
              {repoCounts.map(([repo]) => repo).join(" & ") || "pallets/click"}
            </code>{" "}
            · {metrics.dimensionsCovered.length}/5 dimensions covered · Avg Novelty{" "}
            <span className="font-mono text-cyan-300 tabular-nums">
              {metrics.avgNoveltyScore.toFixed(2)}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-0.5">
            <button
              type="button"
              onClick={() => setRepoFilter("all")}
              className={`cursor-pointer rounded-md px-2 py-1 font-mono text-[11px] transition ${
                repoFilter === "all"
                  ? "bg-emerald-500/20 font-semibold text-emerald-200"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              All ({tasks.length})
            </button>
            {repoCounts.map(([repo, count]) => (
              <button
                key={repo}
                type="button"
                onClick={() => setRepoFilter(repo)}
                className={`cursor-pointer rounded-md px-2 py-1 font-mono text-[11px] transition ${
                  repoFilter === repo
                    ? "bg-cyan-500/20 font-semibold text-cyan-200"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {taskRepoShort({ slug: "", repo })} ({count})
              </button>
            ))}
          </div>

          <span className="rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-emerald-300 tabular-nums">
            Oracle Pass: {Math.round(metrics.oraclePassRate * 100)}%
          </span>
          <span className="rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 font-mono text-cyan-300 tabular-nums">
            Kill Rate: {Math.round(metrics.avgMutantKillRate * 100)}%
          </span>
        </div>
      </div>

      {/* Desktop Table */}
      <div className="mt-4 hidden overflow-x-auto md:block">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
              <th className="py-2.5 pr-3 font-semibold">Dimension</th>
              <th className="px-3 py-2.5 font-semibold">Task &amp; Target Modules</th>
              <th className="px-3 py-2.5 font-semibold">Novelty</th>
              <th className="px-3 py-2.5 font-semibold">Mutants</th>
              <th className="px-3 py-2.5 font-semibold">NOP / ORACLE</th>
              <th className="px-3 py-2.5 font-semibold">MiniMax Eval</th>
              <th className="py-2.5 pl-3 text-right font-semibold">Package</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {visibleTasks.map((task) => {
              const selected = task.taskId === selectedTaskId;
              const repoShort = taskRepoShort(task);
              return (
                <tr
                  key={task.taskId}
                  onClick={() => onSelectTask(task)}
                  className={`cursor-pointer transition ${
                    selected ? "bg-emerald-500/10" : "hover:bg-slate-900/80"
                  }`}
                >
                  <td className="py-3 pr-3 align-middle">
                    <span
                      className={`inline-block rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                        selected
                          ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-200"
                          : "border-slate-700 bg-slate-900 text-slate-300"
                      }`}
                    >
                      {task.dimension}
                    </span>
                  </td>

                  <td className="px-3 py-3 align-middle">
                    <div className="font-semibold text-slate-100">
                      {task.title}
                      <RepoBadge repoShort={repoShort} />
                      <OriginBadge taskId={task.taskId} />
                    </div>
                    <div className="mt-0.5 flex flex-wrap gap-1.5 font-mono text-[11px] text-slate-400">
                      {task.targetModules.map((mod) => (
                        <span key={mod} className="text-cyan-300/90">
                          {mod}
                        </span>
                      ))}
                    </div>
                  </td>

                  <td className="px-3 py-3 align-middle">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="h-full rounded-full bg-cyan-400"
                          style={{ width: `${Math.round(task.noveltyScore * 100)}%` }}
                        />
                      </div>
                      <span className="font-mono text-slate-200 tabular-nums">
                        {task.noveltyScore.toFixed(2)}
                      </span>
                    </div>
                  </td>

                  <td className="px-3 py-3 align-middle font-mono tabular-nums">
                    <span className="inline-flex items-center gap-1 text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {task.mutantsKilled}/{task.mutantsTotal}
                    </span>
                  </td>

                  <td className="px-3 py-3 align-middle font-mono tabular-nums">
                    <span className="text-slate-300">{task.nopReward.toFixed(1)}</span>
                    <span className="mx-1 text-slate-600">/</span>
                    <span className="font-semibold text-emerald-300">
                      {task.oracleReward.toFixed(1)}
                    </span>
                  </td>

                  <td className="px-3 py-3 align-middle font-mono tabular-nums">
                    {task.minimaxReward !== null ? (
                      <span
                        className={`rounded border px-2 py-0.5 font-semibold ${
                          task.minimaxReward >= 1
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                            : "border-cyan-500/40 bg-cyan-500/10 text-cyan-300"
                        }`}
                      >
                        {task.minimaxReward.toFixed(2)}
                      </span>
                    ) : (
                      <span className="text-slate-500">Pending</span>
                    )}
                  </td>

                  <td
                    className="py-3 pl-3 text-right align-middle"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      onClick={() => onExportTaskById(task.taskId)}
                      className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-200 transition hover:border-emerald-500/50 hover:text-emerald-300"
                    >
                      <Download className="h-3 w-3" />
                      <span>.zip</span>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile Card List (Zero Horizontal Overflow at 390x844) */}
      <div className="mt-4 space-y-3 md:hidden">
        {visibleTasks.map((task) => {
          const selected = task.taskId === selectedTaskId;
          const repoShort = taskRepoShort(task);
          return (
            <div
              key={task.taskId}
              onClick={() => onSelectTask(task)}
              className={`cursor-pointer rounded-xl border p-3.5 transition ${
                selected
                  ? "border-emerald-500/60 bg-emerald-500/10"
                  : "border-slate-800 bg-[#080d16]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1">
                  <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-300">
                    {task.dimension}
                  </span>
                  <RepoBadge repoShort={repoShort} />
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onExportTaskById(task.taskId);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-200"
                >
                  <Download className="h-3 w-3" />
                  <span>.zip</span>
                </button>
              </div>

              <div className="mt-2 text-sm font-semibold text-slate-100">
                {task.title}
                <OriginBadge taskId={task.taskId} />
              </div>

              <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[11px] text-cyan-300/90">
                {task.targetModules.map((mod) => (
                  <span key={mod}>{mod}</span>
                ))}
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-800/80 pt-2.5 font-mono text-[11px] tabular-nums">
                <div>
                  <div className="text-slate-500">Novelty</div>
                  <div className="text-slate-200">{task.noveltyScore.toFixed(2)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Mutants</div>
                  <div className="text-emerald-300">
                    {task.mutantsKilled}/{task.mutantsTotal}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">MiniMax</div>
                  <div className="text-cyan-300">
                    {task.minimaxReward !== null ? task.minimaxReward.toFixed(2) : "—"}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
