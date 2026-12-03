import { CheckCircle2, Lock, ShieldCheck, XCircle } from "lucide-react";
import type { ValidationEvidence } from "../lib/contracts.ts";

interface ValidationEvidencePanelProps {
  validation: ValidationEvidence;
  taskTitle: string;
}

export function ValidationEvidencePanel({
  validation,
  taskTitle,
}: ValidationEvidencePanelProps) {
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
      label: "AST Mutants Killed",
      value: `${validation.mutantsKilled}/${validation.mutantsTotal}`,
      // Gate matches the CLI: >= 3 mutants of the oracle patch must be killed.
      ok: validation.mutantsKilled >= 3,
      sub: `Mutation score ${Math.round(
        (validation.mutantsKilled / Math.max(validation.mutantsTotal, 1)) * 100
      )}%`,
    },
    {
      label: "Novelty Gate",
      value: validation.noveltyScore.toFixed(2),
      ok: validation.noveltyScore >= 0.55,
      sub: "AST Jaccard (>= 0.55)",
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

        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-emerald-300">
          <Lock className="h-3 w-3" />
          Deterministic Proof
        </span>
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
