import { BarChart3, Compass, Scale, Wallet } from "lucide-react";
import {
  NOT_RECORDED_TEXT,
  formatMetricDurationMs,
  formatMetricPercent,
  formatMetricUsd,
  formatScoreValue,
  getCalibrationTargetStatus,
  summarizeSpend,
  type FactoryScorecard,
  type JudgeCalibration,
  type RouterCalibration,
} from "../lib/orchestrationTypes.ts";

interface ScorecardPanelProps {
  scorecard: FactoryScorecard | null;
  judgeCalibration: JudgeCalibration | null;
  routerCalibration: RouterCalibration | null;
}

function modeBadgeStyle(mode: string): string {
  if (mode === "enforce") {
    return "border-emerald-500/40 bg-emerald-500/15 text-emerald-200";
  }
  if (mode === "advisory") {
    return "border-amber-500/40 bg-amber-500/15 text-amber-200";
  }
  return "border-slate-700 bg-slate-800 text-slate-300";
}

export function ScorecardPanel({
  scorecard,
  judgeCalibration,
  routerCalibration,
}: ScorecardPanelProps) {
  const spend = summarizeSpend(scorecard?.spendByProvider);
  const judgeProviders = judgeCalibration
    ? Object.values(judgeCalibration.providers)
    : [];

  return (
    <section
      aria-label="Orchestration Scorecard and Calibration"
      className="space-y-4 rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      {/* 1. Factory Scorecard (H1) */}
      <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 sm:p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
              <BarChart3 className="h-4 w-4 text-emerald-400" />
              <span>Factory Scorecard (H1)</span>
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Session-level yield, acceptance cost, gate reject breakdown, escalations, and
              per-provider spend.
            </p>
          </div>
          <span className="font-mono text-[11px] text-slate-400">
            {scorecard?.recordedAt
              ? `Recorded ${scorecard.recordedAt.slice(0, 10)}`
              : NOT_RECORDED_TEXT}
          </span>
        </div>

        {!scorecard ? (
          <p className="mt-3 text-xs text-slate-400">
            Factory scorecard:{" "}
            <span className="font-mono text-slate-300">{NOT_RECORDED_TEXT}</span>. Run{" "}
            <code className="font-mono text-slate-300">
              python3 scripts/factory_scorecard.py
            </code>
            .
          </p>
        ) : (
          <div className="mt-3 space-y-3">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
              {[
                {
                  label: "Yield",
                  value: formatMetricPercent(scorecard.yield),
                  sub:
                    scorecard.proposedCount !== null &&
                    scorecard.proposedCount !== undefined &&
                    scorecard.acceptedCount !== null &&
                    scorecard.acceptedCount !== undefined
                      ? `${scorecard.acceptedCount}/${scorecard.proposedCount} accepted`
                      : "accepted / proposed",
                },
                {
                  label: "Cost / Accepted",
                  value: formatMetricUsd(scorecard.costPerAccepted),
                  sub:
                    scorecard.minutesPerAccepted !== null &&
                    scorecard.minutesPerAccepted !== undefined
                      ? `${scorecard.minutesPerAccepted.toFixed(1)} min / accepted`
                      : formatMetricDurationMs(null),
                },
                {
                  label: "First-Pass Rate",
                  value: formatMetricPercent(scorecard.firstPassRate),
                  sub: "0 revision rounds",
                },
                {
                  label: "Gate Reject Rate",
                  value: formatMetricPercent(scorecard.gateRejectRate?.overall),
                  sub:
                    scorecard.gateRejectRate &&
                    Object.keys(scorecard.gateRejectRate.byGate).length > 0
                      ? `${Object.keys(scorecard.gateRejectRate.byGate).length} gates tracked`
                      : NOT_RECORDED_TEXT,
                },
                {
                  label: "Escalation Rate",
                  value: formatMetricPercent(scorecard.escalationRate?.overall),
                  sub:
                    scorecard.escalationRate &&
                    Object.keys(scorecard.escalationRate.byReason).length > 0
                      ? `${Object.keys(scorecard.escalationRate.byReason).length} reasons`
                      : NOT_RECORDED_TEXT,
                },
              ].map((tile) => (
                <div
                  key={tile.label}
                  className="rounded-lg border border-slate-800 bg-[#0b111d] px-3 py-2"
                >
                  <div className="text-[11px] font-medium text-slate-400">{tile.label}</div>
                  <div className="mt-1 font-mono text-base font-bold text-slate-100 tabular-nums">
                    {tile.value}
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-slate-500">
                    {tile.sub}
                  </div>
                </div>
              ))}
            </div>

            {/* Gate & escalation rate breakdowns + MiniMax vs Gemini spend */}
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
              <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-2.5 text-xs">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Gate Rejects by Gate
                </div>
                {scorecard.gateRejectRate &&
                Object.keys(scorecard.gateRejectRate.byGate).length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[11px]">
                    {Object.entries(scorecard.gateRejectRate.byGate).map(([gate, rate]) => (
                      <span
                        key={gate}
                        className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-200"
                      >
                        {gate}: {formatMetricPercent(rate)}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 font-mono text-[11px] text-slate-500">
                    {NOT_RECORDED_TEXT}
                  </p>
                )}
              </div>

              <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-2.5 text-xs">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Escalations by Reason
                </div>
                {scorecard.escalationRate &&
                Object.keys(scorecard.escalationRate.byReason).length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[11px]">
                    {Object.entries(scorecard.escalationRate.byReason).map(
                      ([reason, rate]) => (
                        <span
                          key={reason}
                          className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-amber-200"
                        >
                          {reason}: {formatMetricPercent(rate)}
                        </span>
                      )
                    )}
                  </div>
                ) : (
                  <p className="mt-2 font-mono text-[11px] text-slate-500">
                    {NOT_RECORDED_TEXT}
                  </p>
                )}
              </div>

              <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    <Wallet className="h-3.5 w-3.5 text-cyan-400" /> MiniMax vs Gemini Spend
                  </span>
                  <span className="font-mono text-[11px] text-slate-300 tabular-nums">
                    {spend.hasAnySpend ? formatMetricUsd(spend.totalUsd) : NOT_RECORDED_TEXT}
                  </span>
                </div>

                {spend.hasAnySpend ? (
                  <div className="mt-2 space-y-1.5">
                    <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-900">
                      <div
                        className="bg-violet-400"
                        style={{ width: `${spend.minimaxSharePct}%` }}
                      />
                      <div
                        className="bg-cyan-400"
                        style={{ width: `${spend.geminiSharePct}%` }}
                      />
                    </div>
                    <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px] tabular-nums">
                      <span className="text-violet-300">
                        MiniMax: {formatMetricUsd(spend.minimaxUsd)}
                        {scorecard.spendByProvider?.minimaxCapUsd
                          ? ` / $${scorecard.spendByProvider.minimaxCapUsd.toFixed(0)}`
                          : ""}
                      </span>
                      <span className="text-cyan-300">
                        Gemini: {formatMetricUsd(spend.geminiUsd)}
                        {scorecard.spendByProvider?.geminiCapUsd
                          ? ` / $${scorecard.spendByProvider.geminiCapUsd.toFixed(0)}`
                          : ""}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="mt-2 font-mono text-[11px] text-slate-500">
                    {NOT_RECORDED_TEXT}
                  </p>
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 2. Judge Calibration + 3. Router Confusion Matrix */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Judge Calibration per Provider */}
        <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-bold text-slate-100">
                <Scale className="h-4 w-4 text-amber-400" />
                <span>Judge Calibration by Provider</span>
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Targets: recall ≥ 0.75 &amp; clean accept ≥ 0.75 before P9 flips from
                advisory to enforce.
              </p>
            </div>
            {judgeCalibration?.smallSampleCaveat && (
              <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                {judgeCalibration.smallSampleCaveat}
              </span>
            )}
          </div>

          {!judgeCalibration || judgeProviders.length === 0 ? (
            <p className="mt-3 text-xs text-slate-400">
              Judge calibration:{" "}
              <span className="font-mono text-slate-300">{NOT_RECORDED_TEXT}</span>. Run{" "}
              <code className="font-mono text-slate-300">
                python3 scripts/judge_calibration.py --dry-run
              </code>
              .
            </p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {judgeProviders.map((prov) => {
                const status = getCalibrationTargetStatus(prov);
                return (
                  <div
                    key={prov.provider}
                    className="rounded-lg border border-slate-800 bg-[#0b111d] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-bold text-slate-100">
                          {prov.provider}
                        </span>
                        {prov.model && (
                          <span className="font-mono text-[11px] text-slate-400">
                            {prov.model}
                          </span>
                        )}
                      </div>
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${modeBadgeStyle(
                          prov.mode
                        )}`}
                      >
                        {prov.mode}
                      </span>
                    </div>

                    <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                      <div>
                        <div className="text-slate-500">Recall</div>
                        <div
                          className={`font-bold tabular-nums ${
                            status.recallMet ? "text-emerald-300" : "text-amber-300"
                          }`}
                        >
                          {formatMetricPercent(prov.recall)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500">Clean Accept</div>
                        <div
                          className={`font-bold tabular-nums ${
                            status.cleanAcceptMet ? "text-emerald-300" : "text-amber-300"
                          }`}
                        >
                          {formatMetricPercent(prov.cleanAcceptRate)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500">Cohen&apos;s κ</div>
                        <div className="font-bold text-cyan-200 tabular-nums">
                          {formatScoreValue(prov.cohensKappa)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500">Samples</div>
                        <div className="font-bold text-slate-200 tabular-nums">
                          n={prov.sampleCount}
                        </div>
                      </div>
                    </div>

                    {prov.byTaskType && Object.keys(prov.byTaskType).length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-2 font-mono text-[10px]">
                        {Object.entries(prov.byTaskType).map(([taskType, cal]) => (
                          <span
                            key={taskType}
                            className={`rounded border px-1.5 py-0.5 ${modeBadgeStyle(
                              cal.mode
                            )}`}
                          >
                            {taskType}: {cal.mode} (R {formatMetricPercent(cal.recall, 0)})
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Router Confusion Matrix & Retrieval Recall@5 */}
        <div className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-bold text-slate-100">
                <Compass className="h-4 w-4 text-cyan-400" />
                <span>Router Confusion Matrix &amp; Retrieval Recall@5</span>
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Route-only calibration over <code className="text-slate-300">seed/requests.json</code>{" "}
                with H4 BM25 module grounding.
              </p>
            </div>
            {routerCalibration?.inSampleNote && (
              <span className="rounded border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-200">
                {routerCalibration.inSampleNote}
              </span>
            )}
          </div>

          {!routerCalibration ? (
            <p className="mt-3 text-xs text-slate-400">
              Router calibration:{" "}
              <span className="font-mono text-slate-300">{NOT_RECORDED_TEXT}</span>. Run{" "}
              <code className="font-mono text-slate-300">
                python3 -m backend.cli request --file seed/requests.json --route-only
              </code>
              .
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-[#0b111d] px-2.5 py-2">
                  <div className="text-slate-500">Accuracy</div>
                  <div className="mt-0.5 font-bold text-slate-100 tabular-nums">
                    {formatMetricPercent(routerCalibration.accuracy)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0b111d] px-2.5 py-2">
                  <div className="text-slate-500">Recall@5 (H4)</div>
                  <div className="mt-0.5 font-bold text-cyan-200 tabular-nums">
                    {formatMetricPercent(routerCalibration.retrievalRecallAt5)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0b111d] px-2.5 py-2">
                  <div className="text-slate-500">Esc. Precision</div>
                  <div className="mt-0.5 font-bold text-emerald-200 tabular-nums">
                    {formatMetricPercent(routerCalibration.escalationPrecision)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0b111d] px-2.5 py-2">
                  <div className="text-slate-500">OOS Precision</div>
                  <div className="mt-0.5 font-bold text-slate-200 tabular-nums">
                    {formatMetricPercent(routerCalibration.outOfScopePrecision)}
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#0b111d]">
                <table className="w-full border-collapse text-left font-mono text-[11px]">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="px-2.5 py-2">expected \ pred</th>
                      {routerCalibration.labels.map((pred) => (
                        <th key={pred} className="px-2.5 py-2 text-center">
                          {pred}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {routerCalibration.labels.map((exp) => (
                      <tr key={exp}>
                        <th className="px-2.5 py-1.5 font-semibold text-slate-300">
                          {exp}
                        </th>
                        {routerCalibration.labels.map((pred) => {
                          const count =
                            routerCalibration.confusionMatrix[exp]?.[pred] ?? 0;
                          const isDiag = exp === pred;
                          return (
                            <td
                              key={pred}
                              className={`px-2.5 py-1.5 text-center tabular-nums ${
                                isDiag && count > 0
                                  ? "bg-emerald-500/15 font-bold text-emerald-200"
                                  : !isDiag && count > 0
                                    ? "bg-amber-500/15 font-semibold text-amber-200"
                                    : "text-slate-500"
                              }`}
                            >
                              {count}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
