import { CheckCircle2, Layers, ShieldCheck, Sparkles, Terminal } from "lucide-react";
import type { TaskPackageSummary, VariationMetrics } from "../lib/contracts.ts";
import { ALL_DIMENSIONS, isGeneratedTaskId, taskRepoSlug } from "../lib/fallbackData.ts";

interface KpiStripProps {
  metrics: VariationMetrics;
  tasks: TaskPackageSummary[];
}

export function KpiStrip({ metrics, tasks }: KpiStripProps) {
  const generatedCount = tasks.filter((t) => isGeneratedTaskId(t.taskId)).length;
  const repoCount = new Set(tasks.map((t) => taskRepoSlug(t))).size;
  const mutantsKilled = tasks.reduce((sum, t) => sum + t.mutantsKilled, 0);
  const mutantsTotal = tasks.reduce((sum, t) => sum + t.mutantsTotal, 0);
  const avgNop =
    tasks.length > 0
      ? tasks.reduce((sum, t) => sum + t.nopReward, 0) / tasks.length
      : 0.0;
  const avgOracle =
    tasks.length > 0
      ? tasks.reduce((sum, t) => sum + t.oracleReward, 0) / tasks.length
      : 1.0;

  const cards = [
    {
      label: "Verified Tasks",
      value: `${metrics.totalTasks}`,
      sub: `${generatedCount} factory-generated · ${repoCount} repos · ${metrics.dimensionsCovered.length}/${ALL_DIMENSIONS.length} dims`,
      icon: Layers,
      accent: "text-cyan-300",
      border: "border-cyan-500/25",
    },
    {
      label: "NOP Reward",
      value: avgNop.toFixed(1),
      sub: "0% F2P · 100% P2P",
      icon: Terminal,
      accent: "text-slate-100",
      border: "border-slate-800",
    },
    {
      label: "ORACLE Reward",
      value: avgOracle.toFixed(1),
      sub: "100% F2P + P2P PASS",
      icon: CheckCircle2,
      accent: "text-emerald-300",
      border: "border-emerald-500/30",
    },
    {
      label: "Mutants Killed",
      value: `${mutantsKilled}/${mutantsTotal}`,
      sub: `${Math.round(metrics.avgMutantKillRate * 100)}% avg mutation score`,
      icon: ShieldCheck,
      accent: "text-emerald-300",
      border: "border-emerald-500/30",
    },
    {
      label: "Avg Novelty Score",
      value: metrics.avgNoveltyScore.toFixed(2),
      sub: "Pairwise AST Jaccard",
      icon: Sparkles,
      accent: "text-cyan-300",
      border: "border-cyan-500/25",
    },
  ];

  return (
    <section
      aria-label="Verification KPIs"
      className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className={`rounded-xl border ${card.border} bg-[#0c1320] px-4 py-3`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-400">{card.label}</span>
              <Icon className={`h-4 w-4 shrink-0 ${card.accent}`} />
            </div>
            <div className={`mt-1.5 font-mono text-xl font-bold tabular-nums ${card.accent}`}>
              {card.value}
            </div>
            <div className="mt-0.5 text-xs text-slate-400">{card.sub}</div>
          </div>
        );
      })}
    </section>
  );
}
