import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  GitBranch,
  HelpCircle,
  Pause,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  NOT_RECORDED_TEXT,
  PIPELINE_SPAN_STAGES,
  SIMULATED_REPLAY_LEDGER,
  buildWaterfallRows,
  computeSimulationStepState,
  formatMetricDurationMs,
  formatMetricUsd,
  getExplainCardModel,
  type OrchestratedItem,
  type OrchestratedLedger,
  type PipelineSpanStage,
} from "../lib/orchestrationTypes.ts";

interface AgentTimelineProps {
  ledger: OrchestratedLedger | null;
}

const STAGE_STYLE: Record<PipelineSpanStage, string> = {
  Router: "border-cyan-500/40 bg-cyan-500/15 text-cyan-200",
  Specialist: "border-violet-500/40 bg-violet-500/15 text-violet-200",
  Probe: "border-sky-500/40 bg-sky-500/15 text-sky-200",
  Gates: "border-emerald-500/40 bg-emerald-500/15 text-emerald-200",
  Judge: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  Revise: "border-fuchsia-500/40 bg-fuchsia-500/15 text-fuchsia-200",
  Policy: "border-indigo-500/40 bg-indigo-500/15 text-indigo-200",
  Human: "border-rose-500/40 bg-rose-500/15 text-rose-200",
};

const BAR_FILL: Record<PipelineSpanStage, string> = {
  Router: "bg-cyan-400",
  Specialist: "bg-violet-400",
  Probe: "bg-sky-400",
  Gates: "bg-emerald-400",
  Judge: "bg-amber-400",
  Revise: "bg-fuchsia-400",
  Policy: "bg-indigo-400",
  Human: "bg-rose-400",
};

const EXPLAIN_TONE: Record<string, string> = {
  accept: "border-emerald-500/35 bg-emerald-500/10 text-emerald-200",
  escalate: "border-amber-500/35 bg-amber-500/10 text-amber-200",
  reject: "border-rose-500/35 bg-rose-500/10 text-rose-200",
  defer: "border-slate-600 bg-slate-800/70 text-slate-200",
};

function providerBadgeTone(provider?: string | null): string {
  const p = (provider ?? "").toLowerCase();
  if (p === "gemini") return "border-cyan-500/35 bg-cyan-500/10 text-cyan-200";
  if (p === "minimax") return "border-violet-500/35 bg-violet-500/10 text-violet-200";
  if (p === "groq") return "border-amber-500/35 bg-amber-500/10 text-amber-200";
  if (p === "human") return "border-rose-500/35 bg-rose-500/10 text-rose-200";
  return "border-slate-700 bg-slate-900 text-slate-300";
}

export function AgentTimeline({ ledger }: AgentTimelineProps) {
  const hasRecorded = Boolean(ledger && ledger.items.length > 0);
  const [useSimulateFixture, setUseSimulateFixture] = useState<boolean>(!hasRecorded);

  useEffect(() => {
    if (hasRecorded) {
      setUseSimulateFixture(false);
    }
  }, [hasRecorded]);

  const activeLedger: OrchestratedLedger =
    !useSimulateFixture && ledger && ledger.items.length > 0
      ? ledger
      : SIMULATED_REPLAY_LEDGER;

  const isSimulated = Boolean(activeLedger.isSimulated || useSimulateFixture || !hasRecorded);

  const [selectedItemId, setSelectedItemId] = useState<string>(
    activeLedger.items[0]?.itemId ?? ""
  );

  const selectedItem: OrchestratedItem | null = useMemo(
    () =>
      activeLedger.items.find((item) => item.itemId === selectedItemId) ??
      activeLedger.items[0] ??
      null,
    [activeLedger, selectedItemId]
  );

  const totalSpans = selectedItem?.spans.length ?? 0;
  const [stepCount, setStepCount] = useState<number>(totalSpans);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);

  useEffect(() => {
    setStepCount(selectedItem?.spans.length ?? 0);
    setIsPlaying(false);
  }, [selectedItem?.itemId, selectedItem?.spans.length]);

  useEffect(() => {
    if (!isPlaying || totalSpans === 0) return;
    const timer = window.setInterval(() => {
      setStepCount((curr) => {
        if (curr >= totalSpans) {
          setIsPlaying(false);
          return curr;
        }
        return curr + 1;
      });
    }, 750);
    return () => window.clearInterval(timer);
  }, [isPlaying, totalSpans]);

  const stepState = useMemo(
    () =>
      selectedItem
        ? computeSimulationStepState(selectedItem, stepCount)
        : null,
    [selectedItem, stepCount]
  );

  const waterfallRows = useMemo(
    () =>
      selectedItem
        ? buildWaterfallRows(selectedItem.spans, selectedItem.totalLatencyMs)
        : [],
    [selectedItem]
  );

  const visibleRows = waterfallRows.slice(0, stepState?.stepIndex ?? waterfallRows.length);
  const explain = useMemo(
    () => (selectedItem ? getExplainCardModel(selectedItem) : null),
    [selectedItem]
  );

  const startPlayback = () => {
    if (totalSpans === 0) return;
    if (stepCount >= totalSpans) {
      setStepCount(1);
    }
    setIsPlaying(true);
  };

  return (
    <section
      aria-label="Orchestration Agent Timeline"
      className="rounded-2xl border border-cyan-500/25 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
              <Activity className="h-4 w-4 shrink-0 text-cyan-400" />
              <span>Agent Timeline &amp; G8 Decision Trace</span>
            </h2>
            {isSimulated ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-200">
                <Sparkles className="h-3 w-3" /> Simulated Replay (--simulate)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-200">
                <ShieldCheck className="h-3 w-3" /> Recorded v2 Ledger
              </span>
            )}
            {activeLedger.headHash && (
              <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                head {activeLedger.headHash.slice(0, 12)}
                {activeLedger.hashVerified ? " · chain ok" : ""}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            {hasRecorded ? (
              <>
                OTel GenAI spans across{" "}
                <code className="text-slate-200">
                  Router → Specialist → Probe → Gates → Judge → Revise → Policy → Human
                </code>{" "}
                with G8 deterministic rule explanations.
              </>
            ) : (
              <>
                Recorded orchestrated ledger:{" "}
                <span className="font-mono text-slate-300">{NOT_RECORDED_TEXT}</span>. Showing
                interactive <code className="text-slate-200">--simulate</code> offline replay
                scenarios (no live API calls).
              </>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {hasRecorded && (
            <button
              type="button"
              onClick={() => setUseSimulateFixture((v) => !v)}
              className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-[11px] text-slate-200 hover:border-cyan-500/50"
            >
              {useSimulateFixture ? "Show Recorded Ledger" : "Switch to --simulate Demo"}
            </button>
          )}
        </div>
      </div>

      {/* Item selector + --simulate step-through playback bar */}
      <div className="mt-3 flex flex-col gap-2.5 rounded-xl border border-slate-800 bg-[#080d16] p-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-1.5">
          {activeLedger.items.map((item) => {
            const active = item.itemId === selectedItem?.itemId;
            return (
              <button
                key={item.itemId}
                type="button"
                onClick={() => setSelectedItemId(item.itemId)}
                className={`cursor-pointer rounded-lg border px-2.5 py-1 text-left font-mono text-[11px] transition ${
                  active
                    ? "border-cyan-500/60 bg-cyan-500/15 font-semibold text-cyan-200"
                    : "border-slate-800 bg-slate-900/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                <span>{item.itemId}</span>
                <span className="ml-1.5 text-[10px] opacity-80">
                  ({item.policyRule ?? item.routedType})
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 font-mono text-[11px] text-slate-400">
            --simulate step {stepState?.stepIndex ?? 0}/{stepState?.totalSteps ?? 0}
          </span>
          <button
            type="button"
            aria-label="Reset simulation"
            onClick={() => {
              setIsPlaying(false);
              setStepCount(1);
            }}
            className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-slate-500"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            aria-label="Previous step"
            disabled={!stepState || stepState.stepIndex <= 0}
            onClick={() => {
              setIsPlaying(false);
              setStepCount((c) => Math.max(0, c - 1));
            }}
            className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => (isPlaying ? setIsPlaying(false) : startPlayback())}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-1 font-mono text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/25"
          >
            {isPlaying ? (
              <>
                <Pause className="h-3.5 w-3.5" /> Pause
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" /> Play
              </>
            )}
          </button>
          <button
            type="button"
            aria-label="Next step"
            disabled={!stepState || stepState.stepIndex >= stepState.totalSteps}
            onClick={() => {
              setIsPlaying(false);
              setStepCount((c) => Math.min(totalSpans, c + 1));
            }}
            className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              setIsPlaying(false);
              setStepCount(totalSpans);
            }}
            className="cursor-pointer rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-300 hover:border-slate-500"
          >
            All
          </button>
        </div>
      </div>

      {!selectedItem ? (
        <p className="mt-4 text-xs text-slate-400">No orchestrated items ({NOT_RECORDED_TEXT}).</p>
      ) : (
        <div className="mt-4 space-y-4">
          {/* Canonical 8-stage pipeline strip */}
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-8">
            {PIPELINE_SPAN_STAGES.map((stage) => {
              const reached = stepState?.reachedStages.includes(stage) ?? false;
              const isCurrent =
                stepState?.activeSpan &&
                visibleRows[visibleRows.length - 1]?.stage === stage;
              return (
                <div
                  key={stage}
                  className={`flex items-center justify-between gap-1 rounded-lg border px-2.5 py-1.5 font-mono text-[11px] transition ${
                    isCurrent
                      ? STAGE_STYLE[stage]
                      : reached
                        ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
                        : "border-slate-800/80 bg-slate-900/40 text-slate-500"
                  }`}
                >
                  <span className="truncate">{stage}</span>
                  {reached && <CheckCircle2 className="h-3 w-3 shrink-0" />}
                </div>
              );
            })}
          </div>

          {/* Selected item summary + journey line */}
          <div className="rounded-xl border border-slate-800/90 bg-[#080d16] px-3 py-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <span className="font-semibold text-slate-100">
                  {selectedItem.title ?? selectedItem.itemId}
                </span>
                {selectedItem.repo && (
                  <span className="ml-2 font-mono text-[11px] text-cyan-300">
                    {selectedItem.repo}
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-300 tabular-nums">
                <span>cost: {formatMetricUsd(stepState?.cumulativeCostUsd ?? 0, 3)}</span>
                <span>time: {formatMetricDurationMs(stepState?.cumulativeLatencyMs ?? 0)}</span>
                <span>rounds: {selectedItem.rounds}</span>
              </div>
            </div>
            {selectedItem.journeyLine && (
              <p className="mt-1.5 break-all rounded border border-slate-800 bg-[#070b12] px-2 py-1 font-mono text-[11px] text-slate-300">
                {selectedItem.journeyLine}
              </p>
            )}
          </div>

          {/* Waterfall + G8 Why Card */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="space-y-2 lg:col-span-2">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <span className="flex items-center gap-1.5">
                  <GitBranch className="h-3.5 w-3.5 text-cyan-400" />
                  Trace Span Waterfall
                </span>
                <span className="font-mono font-normal text-slate-500">
                  click a span to step
                </span>
              </div>

              <div className="space-y-2">
                {waterfallRows.map((row, idx) => {
                  const isRevealed = idx < (stepState?.stepIndex ?? waterfallRows.length);
                  const isActive = idx === (stepState?.stepIndex ?? 0) - 1;
                  return (
                    <button
                      key={row.span.spanId}
                      type="button"
                      onClick={() => {
                        setIsPlaying(false);
                        setStepCount(idx + 1);
                      }}
                      className={`w-full cursor-pointer rounded-xl border p-2.5 text-left transition ${
                        isActive
                          ? "border-cyan-500/60 bg-cyan-500/10"
                          : isRevealed
                            ? "border-slate-800 bg-[#080d16] hover:border-slate-700"
                            : "border-slate-900 bg-[#080d16]/40 opacity-40 hover:opacity-75"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[11px] text-slate-500">
                            #{row.span.seq}
                          </span>
                          <span
                            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${STAGE_STYLE[row.stage]}`}
                          >
                            {row.stage}
                          </span>
                          <span className="truncate font-mono text-[11px] font-medium text-slate-200">
                            {row.span.name}
                          </span>
                          {(row.span.provider || row.span.model) && (
                            <span
                              className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${providerBadgeTone(
                                row.span.provider
                              )}`}
                            >
                              {[row.span.provider, row.span.model]
                                .filter(Boolean)
                                .join(" · ")}
                            </span>
                          )}
                          {row.span.policyRule && (
                            <span className="rounded border border-indigo-500/40 bg-indigo-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-indigo-200">
                              {row.span.policyRule}
                              {row.span.mode ? ` (${row.span.mode})` : ""}
                            </span>
                          )}
                          {row.span.blindnessCheck && (
                            <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">
                              G2: {row.span.blindnessCheck}
                            </span>
                          )}
                        </div>

                        <div className="flex shrink-0 items-center gap-3 font-mono text-[11px] text-slate-300 tabular-nums">
                          <span>{formatMetricDurationMs(row.span.latencyMs)}</span>
                          <span className="text-emerald-300">
                            {formatMetricUsd(row.span.costUsd, 3)}
                          </span>
                        </div>
                      </div>

                      {/* Waterfall timing bar */}
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-900">
                        <div
                          className={`h-full rounded-full transition-all ${BAR_FILL[row.stage]}`}
                          style={{
                            marginLeft: `${row.offsetPct}%`,
                            width: `${row.widthPct}%`,
                          }}
                        />
                      </div>

                      {row.span.explanation && (
                        <p className="mt-1.5 break-words text-[11px] text-slate-400">
                          {row.span.explanation}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* G8 Explanation Card */}
            {explain && (
              <div className="flex flex-col rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 text-xs">
                <div className="flex items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
                  <span className="flex items-center gap-1.5 font-bold text-slate-100">
                    <HelpCircle className="h-4 w-4 text-amber-400" />
                    <span>{explain.heading}</span>
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 font-mono text-[11px] font-bold ${
                      EXPLAIN_TONE[explain.tone]
                    }`}
                  >
                    {explain.policyRule}
                    {explain.mode ? ` · ${explain.mode}` : ""}
                  </span>
                </div>

                <p className="mt-3 break-words leading-relaxed text-slate-200">
                  {explain.explanation}
                </p>

                {explain.wouldHave && (
                  <p className="mt-2 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-1 font-mono text-[11px] text-amber-200">
                    wouldHave: {explain.wouldHave}
                  </p>
                )}

                <div className="mt-3 space-y-1.5 border-t border-slate-800/80 pt-3">
                  <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    G8 Policy Inputs Used
                  </div>
                  {explain.inputsUsed.length === 0 ? (
                    <p className="font-mono text-[11px] text-slate-500">
                      {NOT_RECORDED_TEXT}
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {explain.inputsUsed.map((entry) => (
                        <span
                          key={entry.key}
                          className="rounded border border-slate-800 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300"
                        >
                          <span className="text-slate-500">{entry.key}:</span>{" "}
                          <span className="text-cyan-200">{entry.value}</span>
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {selectedItem.requestText && (
                  <div className="mt-auto border-t border-slate-800/80 pt-3 text-[11px] text-slate-400">
                    <span className="font-semibold text-slate-300">Request: </span>
                    <span className="break-words">{selectedItem.requestText}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
