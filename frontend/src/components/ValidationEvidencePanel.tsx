import { CheckCircle2, Lock, ShieldCheck, XCircle } from "lucide-react";
import type { TaskPackageDetail, ValidationEvidence } from "../lib/contracts.ts";
import { FACTORY_RUNS } from "../lib/evidenceSnapshot.ts";

interface ValidationEvidencePanelProps {
  validation: ValidationEvidence;
  taskTitle: string;
  task?: TaskPackageDetail;
}

export function ValidationEvidencePanel({
  validation,
  taskTitle,
  task,
}: ValidationEvidencePanelProps) {
  const taskType = task?.taskType || "feature";
  const instrStyle = task?.instructionStyle || "technical";
  const isBugfix = taskType === "bugfix";
  const isRefactor = taskType === "refactor";
  const isBusiness = instrStyle === "business";
  const minMutantsRequired = isBugfix ? 0 : 3;

  const matchedAmb = task?.slug
    ? FACTORY_RUNS.flatMap((r) => r.entries).find(
        (e) => e.slug === task.slug && Boolean(e.ambiguity)
      )?.ambiguity ?? null
    : null;

  const gates = [
    {
      label: "harbor lint",
      value: validation.harborLintPassed ? "PASS" : "FAIL",
      ok: validation.harborLintPassed,
      sub: "Schema v1.4",
    },
    {
      label: "NOP Agent (-a nop)",
      value: validation.nopReward.toFixed(1),
      ok: validation.nopReward === 0,
      sub: `0/${validation.f2pTotal} F2P`,
    },
    {
      label: "ORACLE Agent (-a oracle)",
      value: validation.oracleReward.toFixed(1),
      ok: validation.oracleReward === 1,
      sub: `${validation.f2pPassed}/${validation.f2pTotal} F2P`,
    },
    {
      label: "P2P Integrity",
      value: validation.p2pSha256Verified ? "SHA-256 LOCK" : "UNVERIFIED",
      ok: validation.p2pSha256Verified,
      sub: `${validation.p2pPassed}/${validation.p2pTotal} pass`,
    },
    {
      label: isRefactor
        ? "Helper-P2P Mutants"
        : isBugfix
          ? "Defect Guard (no hack)"
          : "AST Mutants Killed",
      value: `${validation.mutantsKilled}/${validation.mutantsTotal}`,
      ok: validation.mutantsKilled >= minMutantsRequired,
      sub: isBugfix
        ? "Bugfix regression P2P+F2P"
        : `Mutation score ${Math.round(
            (validation.mutantsKilled / Math.max(validation.mutantsTotal, 1)) * 100
          )}% (>= ${minMutantsRequired})`,
    },
    {
      label: "Novelty Gate",
      value: validation.noveltyScore.toFixed(2),
      ok: isBugfix || validation.noveltyScore >= 0.55,
      sub: isBugfix ? "Procedural BugSmith" : "AST Jaccard (>= 0.55)",
    },
  ];

  return (
    <section
      aria-label="5-Gate Validation and AST Mutation Evidence"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <span>5-Gate Validation &amp; AST Mutation Evidence</span>
          </h2>
          <p className="mt-0.5 truncate text-xs text-slate-400">{taskTitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300">
            {taskType} · {instrStyle}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-emerald-300">
            <Lock className="h-3 w-3" />
            Deterministic Proof
          </span>
        </div>
      </div>

      {/* Deterministic Gate Pills */}
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {gates.map((gate) => (
          <div
            key={gate.label}
            className={`rounded-xl border px-3 py-2.5 ${
              gate.ok
                ? "border-emerald-500/30 bg-emerald-950/20"
                : "border-rose-500/40 bg-rose-950/20"
            }`}
          >
            <div className="flex items-center justify-between gap-1 text-[11px] text-slate-400">
              <span className="truncate">{gate.label}</span>
              {gate.ok ? (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              ) : (
                <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
              )}
            </div>
            <div className="mt-1 font-mono text-sm font-bold text-slate-100 tabular-nums">
              {gate.value}
            </div>
            <div className="text-[11px] text-slate-400">{gate.sub}</div>
          </div>
        ))}
      </div>

      {(matchedAmb || (isRefactor && task?.refactorMetrics)) && (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-[#080d16] px-3 py-2 font-mono text-[11px] text-slate-300">
          {matchedAmb && (
            <span
              className={`rounded border px-2 py-0.5 ${
                matchedAmb.passedGate
                  ? "border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-200"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-200"
              }`}
            >
              {isBusiness ? "Business Ambiguity Gate" : "Blind-Solver Gate"}: k={matchedAmb.k} · valid=
              {matchedAmb.valid}/{matchedAmb.k} · passed={matchedAmb.passed}/{matchedAmb.k} ·{" "}
              {matchedAmb.refined ? "refined" : "no-refine"}
            </span>
          )}
          {isRefactor && task?.refactorMetrics && (
            <span className="rounded border border-indigo-500/40 bg-indigo-500/10 px-2 py-0.5 text-indigo-200">
              Refactor Deltas: LOC {task.refactorMetrics.linesBefore}→{task.refactorMetrics.linesAfter} (
              {task.refactorMetrics.linesDelta >= 0 ? "+" : ""}
              {task.refactorMetrics.linesDelta}) · Branches {task.refactorMetrics.branchesBefore}→
              {task.refactorMetrics.branchesAfter} (
              {task.refactorMetrics.branchesDelta >= 0 ? "+" : ""}
              {task.refactorMetrics.branchesDelta})
            </span>
          )}
        </div>
      )}

      {/* AST mutation evidence: every evaluated mutant, killed or survived */}
      <div className="mt-4 space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold uppercase tracking-wider text-slate-400">
            Git Worktree AST Mutation Score
          </span>
          <span className="font-mono text-emerald-300 tabular-nums">
            {validation.mutantsKilled}/{validation.mutantsTotal} KILLED
          </span>
        </div>

        <div className="space-y-2">
          {validation.mutants.map((mutant) => (
            <div
              key={mutant.mutantId}
              className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-xs font-semibold text-cyan-300">
                    {mutant.mutantId}
                  </span>
                  <span className="truncate font-mono text-xs font-medium text-slate-200">
                    {mutant.mutationType}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs text-slate-300 tabular-nums">
                    reward: {mutant.reward.toFixed(2)}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                      mutant.killed
                        ? "border border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : "border border-rose-500/40 bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {mutant.killed ? "KILLED" : "SURVIVED"}
                  </span>
                </div>
              </div>

              <p className="mt-1.5 text-xs text-slate-400">{mutant.description}</p>

              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-amber-400 transition-all"
                  style={{ width: `${Math.round(mutant.reward * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
