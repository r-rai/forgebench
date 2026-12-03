import { CheckCircle2, Factory, XCircle } from "lucide-react";
import { FACTORY_RUN, type FactoryRunEntry, type FactoryStage } from "../lib/evidenceSnapshot.ts";

interface FactoryRunLedgerProps {
  selectedSlug: string;
  /** Opens an accepted task (it ships in harbor_tasks/ and the Studio suite). */
  onOpenSlug?: (slug: string) => void;
}

const STAGE_LABEL: Record<FactoryStage, string> = {
  contract: "Rejected at Head 0 contract gate",
  synthesis: "Rejected: a blind head failed",
  agreement: "Rejected: heads disagreed",
  seal: "Rejected at seal gate",
  accepted: "Accepted · Docker-sealed",
};

const reached = (entries: FactoryRunEntry[], stages: FactoryStage[]) =>
  entries.filter((e) => stages.includes(e.stage)).length;

const fmtUsd = (v: number) => `$${v.toFixed(2)}`;
const fmtMin = (ms: number) => `${Math.round(ms / 60000)} min`;

export function FactoryRunLedger({ selectedSlug, onOpenSlug }: FactoryRunLedgerProps) {
  const run = FACTORY_RUN;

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
            Head 0 proposes a new feature contract → Head A (patch, never sees tests) ‖ Head B
            (tests, never sees the patch) → nop 0.0 / oracle 1.0 agreement → lint, P2P, mutants,
            novelty → Docker <code className="text-slate-200">harbor run</code>. Every rejection is
            recorded.
          </p>
        </div>
        {run && (
          <span className="inline-flex shrink-0 items-center rounded-full border border-violet-500/40 bg-violet-500/15 px-3 py-1 font-mono text-sm font-bold text-violet-200">
            {run.proposedCount} proposed → {run.acceptedCount} accepted
          </span>
        )}
      </div>

      {!run ? (
        <p className="mt-4 text-xs text-slate-400">
          Not recorded yet. Run{" "}
          <code className="font-mono">
            python -m backend.cli generate --propose 5 --live --harbor
          </code>
          .
        </p>
      ) : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
            {[
              { label: "Proposed by Head 0", value: run.proposedCount },
              {
                label: "Passed contract gate",
                value: run.entries.length - reached(run.entries, ["contract"]),
              },
              {
                label: "Heads cross-checked",
                value: reached(run.entries, ["agreement", "seal", "accepted"]),
              },
              { label: "Accepted + sealed", value: run.acceptedCount },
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

          <p className="mt-2 font-mono text-[11px] text-slate-400">
            {run.modelUsed} (reasoning: {run.reasoningEffort}) · total {fmtUsd(run.totalCostUsd)} ·{" "}
            {fmtMin(run.totalLatencyMs)} model + gate time
            {run.acceptedCount > 0 && (
              <>
                {" "}
                · {fmtUsd(run.totalCostUsd / run.acceptedCount)} and{" "}
                {fmtMin(run.totalLatencyMs / run.acceptedCount)} per accepted task
              </>
            )}{" "}
            · recorded {run.recordedAt.slice(0, 10)}
          </p>

          <ul className="mt-3 flex flex-col gap-2">
            {run.entries.map((e) => {
              const isSelected = e.slug !== null && e.slug === selectedSlug;
              return (
                <li
                  key={e.index}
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
                    <span className="font-semibold text-slate-100">{e.title ?? "(no contract)"}</span>
                    <span
                      className={`ml-auto inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                        e.accepted
                          ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                          : "border-rose-500/40 bg-rose-500/10 text-rose-200"
                      }`}
                    >
                      {e.accepted ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : (
                        <XCircle className="h-3 w-3" />
                      )}
                      {STAGE_LABEL[e.stage]}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] text-slate-400">
                    {e.slug && <span className="text-cyan-300/90">{e.slug}</span>}
                    {e.validation && (
                      <span>
                        nop {e.validation.nopReward.toFixed(1)} · oracle{" "}
                        {e.validation.oracleReward.toFixed(1)} · F2P {e.validation.f2pPassed}/
                        {e.validation.f2pTotal} · mutants {e.validation.mutantsKilled}/
                        {e.validation.mutantsTotal} · novelty {e.validation.noveltyScore.toFixed(2)}
                      </span>
                    )}
                    {e.docker && (
                      <span>
                        Docker nop {e.docker.nopReward ?? "—"} / oracle {e.docker.oracleReward ?? "—"}
                      </span>
                    )}
                    <span>
                      {e.rounds} round{e.rounds === 1 ? "" : "s"} · {fmtUsd(e.estimatedCostUsd)}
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
                    <p className="mt-1 break-words text-[11px] text-slate-500">{e.rejectionReason}</p>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}
