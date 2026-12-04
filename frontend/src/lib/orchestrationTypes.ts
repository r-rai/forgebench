/**
 * Orchestration, governance, scorecard, and trace-span types for ForgeBench W8-W12.
 * Separate from contracts.ts so backend/app/schemas.py parity checks stay untouched.
 * Null fields mean "not recorded yet" — never invent live metrics or claims.
 */

export type EnforcementMode = "enforce" | "advisory" | "log_only";

export type PipelineSpanStage =
  | "Router"
  | "Specialist"
  | "Probe"
  | "Gates"
  | "Judge"
  | "Revise"
  | "Policy"
  | "Human";

export const PIPELINE_SPAN_STAGES: readonly PipelineSpanStage[] = [
  "Router",
  "Specialist",
  "Probe",
  "Gates",
  "Judge",
  "Revise",
  "Policy",
  "Human",
] as const;

export const NOT_RECORDED_TEXT = "not recorded yet";

export interface ProviderSpend {
  minimaxUsd: number | null;
  geminiUsd: number | null;
  groqUsd?: number | null;
  totalUsd?: number | null;
  minimaxCapUsd?: number | null;
  geminiCapUsd?: number | null;
}

export interface DeterministicGateCheck {
  name: string;
  status: "pass" | "fail" | "skip";
  detail?: string | null;
}

export interface DeterministicGateReport {
  overallPass: boolean;
  checks: DeterministicGateCheck[];
  summary?: string | null;
}

export interface JudgeCitation {
  criterion: string;
  issue: string;
  quote?: string | null;
  test?: string | null;
  target?: string | null;
}

export interface ScorecardBreakdownRow {
  key: string;
  label: string;
  proposed: number;
  accepted: number;
  yield: number | null;
  costUsd: number | null;
  costPerAccepted: number | null;
}

export interface FactoryScorecard {
  recordedAt: string | null;
  runCount?: number | null;
  proposedCount?: number | null;
  acceptedCount?: number | null;
  yield: number | null;
  costPerAccepted: number | null;
  minutesPerAccepted: number | null;
  firstPassRate: number | null;
  gateRejectRate: {
    overall: number | null;
    byGate: Record<string, number>;
  } | null;
  escalationRate: {
    overall: number | null;
    byReason: Record<string, number>;
  } | null;
  humanOverrideRate: number | null;
  revisionSuccessRate: number | null;
  judgeHumanAgreement: number | null;
  routerAccuracy: number | null;
  repeatFailureRate: number | null;
  spendByProvider: ProviderSpend | null;
  judgeCalibrationSummary?: Record<
    string,
    Record<
      string,
      {
        recall: number | null;
        cleanAcceptRate: number | null;
        mode: EnforcementMode;
      }
    >
  > | null;
  byRun?: ScorecardBreakdownRow[];
  byTaskType?: ScorecardBreakdownRow[];
  byRepo?: ScorecardBreakdownRow[];
  byStyle?: ScorecardBreakdownRow[];
}

export interface JudgeTaskTypeCalibration {
  recall: number | null;
  cleanAcceptRate: number | null;
  precision: number | null;
  mode: EnforcementMode;
  sampleCount: number;
}

export interface JudgeCorruptionStat {
  detected: number;
  total: number;
  rate: number | null;
}

export interface JudgeProviderCalibration {
  provider: string;
  model: string | null;
  recall: number | null;
  cleanAcceptRate: number | null;
  precision: number | null;
  cohensKappa: number | null;
  mode: EnforcementMode;
  sampleCount: number;
  humanAgreement?: number | null;
  byTaskType?: Record<string, JudgeTaskTypeCalibration>;
  byCorruption?: Record<string, JudgeCorruptionStat>;
}

export interface JudgeCalibration {
  recordedAt: string | null;
  sampleCount: number;
  smallSampleCaveat?: string | null;
  providers: Record<string, JudgeProviderCalibration>;
  pairwiseKappa?: Record<string, number | null>;
}

export interface RouterCalibration {
  recordedAt: string | null;
  totalRequests: number;
  accuracy: number | null;
  escalationPrecision: number | null;
  retrievalRecallAt5: number | null;
  outOfScopePrecision: number | null;
  inSampleNote?: string | null;
  labels: string[];
  confusionMatrix: Record<string, Record<string, number>>;
  misrouteCaughtCount?: number | null;
  clarificationCount?: number | null;
}

export interface TraceSpan {
  seq: number;
  traceId: string;
  spanId: string;
  parentSpanId: string | null;
  name: string;
  agent: string;
  stage?: PipelineSpanStage | string;
  round: number;
  startTime: string;
  endTime: string;
  latencyMs: number;
  costUsd: number;
  provider?: string | null;
  model?: string | null;
  policyRule?: string | null;
  mode?: EnforcementMode | null;
  verdict?: string | null;
  decision?: string | null;
  explanation?: string | null;
  inputsUsed?: Record<string, unknown> | null;
  wouldHave?: string | null;
  blindnessCheck?: "pass" | "fail" | "exempt" | null;
  artifactsShown?: Array<{ kind: string; sha256: string }>;
  attributes?: Record<string, string | number | boolean | null>;
  error?: string | null;
}

export interface OrchestratedItem {
  itemId: string;
  slug?: string | null;
  title?: string | null;
  repo?: string | null;
  requestText?: string | null;
  routedType: string;
  routeConfidence: number | null;
  status: string;
  policyRule: string | null;
  policyMode?: EnforcementMode | null;
  decision: string;
  explanation: string | null;
  inputsUsed?: Record<string, unknown> | null;
  wouldHave?: string | null;
  rounds: number;
  totalCostUsd: number;
  totalLatencyMs: number;
  journeyLine?: string | null;
  gatesPassed: boolean | null;
  gateReport: DeterministicGateReport | null;
  routerSummary?: {
    ranked: Array<{ type: string; confidence: number }>;
    rationale: string;
    targetModules: string[];
    clarifyingQuestions?: string[];
    provider?: string | null;
    model?: string | null;
  } | null;
  judgeSummary?: {
    verdict: string;
    meanScore: number | null;
    scores: Record<string, number>;
    citations: JudgeCitation[];
    rationale?: string | null;
    provider?: string | null;
    model?: string | null;
  } | null;
  spans: TraceSpan[];
}

export interface OrchestratedLedger {
  schemaVersion: number;
  runId: string;
  recordedAt: string | null;
  profile?: string | null;
  repo?: string | null;
  baseCommit?: string | null;
  headHash: string | null;
  hashVerified?: boolean | null;
  replayVerified?: boolean | null;
  modesSha256?: string | null;
  modes?: Record<string, EnforcementMode>;
  spendByProvider: ProviderSpend | null;
  isSimulated?: boolean;
  items: OrchestratedItem[];
}

export interface EscalationItem {
  escalationId: string;
  itemId: string;
  slug?: string | null;
  title?: string | null;
  repo?: string | null;
  reason: string;
  policyRule?: string | null;
  createdAt?: string | null;
  requestText?: string | null;
  routerType?: string | null;
  routerConfidence?: number | null;
  routerRationale: string | null;
  clarifyingQuestions?: string[];
  judgeVerdict?: string | null;
  judgeMeanScore?: number | null;
  judgeRationale: string | null;
  judgeCitations: JudgeCitation[];
  gateReport: DeterministicGateReport;
}

export interface WaterfallRow {
  span: TraceSpan;
  stage: PipelineSpanStage;
  offsetPct: number;
  widthPct: number;
}

export interface SimulationStepState {
  stepIndex: number;
  totalSteps: number;
  visibleSpans: TraceSpan[];
  activeSpan: TraceSpan | null;
  reachedStages: PipelineSpanStage[];
  cumulativeCostUsd: number;
  cumulativeLatencyMs: number;
  currentRule: string | null;
  completed: boolean;
}

export interface ExplainCardModel {
  heading: string;
  tone: "accept" | "escalate" | "reject" | "defer";
  policyRule: string;
  mode: EnforcementMode | null;
  explanation: string;
  inputsUsed: Array<{ key: string; value: string }>;
  wouldHave: string | null;
}

export function formatMetricPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return NOT_RECORDED_TEXT;
  }
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatMetricUsd(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return NOT_RECORDED_TEXT;
  }
  return `$${value.toFixed(digits)}`;
}

export function formatMetricDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) {
    return NOT_RECORDED_TEXT;
  }
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`;
  return `${(ms / 60_000).toFixed(1)}m`;
}

export function formatScoreValue(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return NOT_RECORDED_TEXT;
  }
  return value.toFixed(digits);
}

export function hasFailedGate(gateReport: DeterministicGateReport | null | undefined): boolean {
  if (!gateReport) return true;
  if (!gateReport.overallPass) return true;
  return gateReport.checks.some((check) => check.status === "fail");
}

export function getCalibrationTargetStatus(cal: JudgeProviderCalibration): {
  recallMet: boolean;
  cleanAcceptMet: boolean;
  targetMet: boolean;
} {
  const recallMet = cal.recall !== null && cal.recall >= 0.75;
  const cleanAcceptMet = cal.cleanAcceptRate !== null && cal.cleanAcceptRate >= 0.75;
  return {
    recallMet,
    cleanAcceptMet,
    targetMet: recallMet && cleanAcceptMet,
  };
}

export function summarizeSpend(spend: ProviderSpend | null | undefined): {
  minimaxUsd: number;
  geminiUsd: number;
  groqUsd: number;
  totalUsd: number;
  minimaxSharePct: number;
  geminiSharePct: number;
  hasAnySpend: boolean;
} {
  const minimaxUsd = spend?.minimaxUsd ?? 0;
  const geminiUsd = spend?.geminiUsd ?? 0;
  const groqUsd = spend?.groqUsd ?? 0;
  const hasAnySpend =
    spend !== null &&
    spend !== undefined &&
    (spend.minimaxUsd !== null || spend.geminiUsd !== null || (spend.totalUsd ?? null) !== null);
  const totalUsd = spend?.totalUsd ?? minimaxUsd + geminiUsd + groqUsd;
  const denom = minimaxUsd + geminiUsd;
  const minimaxSharePct = denom > 0 ? Math.round((minimaxUsd / denom) * 100) : 0;
  const geminiSharePct = denom > 0 ? 100 - minimaxSharePct : 0;
  return {
    minimaxUsd,
    geminiUsd,
    groqUsd,
    totalUsd,
    minimaxSharePct,
    geminiSharePct,
    hasAnySpend,
  };
}

export function inferSpanStage(span: TraceSpan): PipelineSpanStage {
  if (span.stage && (PIPELINE_SPAN_STAGES as readonly string[]).includes(span.stage)) {
    return span.stage as PipelineSpanStage;
  }
  const agent = span.agent.toLowerCase();
  const name = span.name.toLowerCase();
  if (agent === "router" || name.includes("router")) return "Router";
  if (agent === "human" || name.includes("human")) return "Human";
  if (agent === "orchestrator" || name.startsWith("decide")) return "Policy";
  if (agent === "probe" || name.includes("probe")) return "Probe";
  if (agent === "gates" || name.startsWith("gate") || name.includes("harbor_run")) return "Gates";
  if (agent === "judge" || name.includes("judge")) return "Judge";
  if (span.round > 0 && (agent.startsWith("head") || agent === "bugsmith")) return "Revise";
  return "Specialist";
}

export function buildWaterfallRows(
  spans: TraceSpan[],
  totalLatencyMs?: number | null
): WaterfallRow[] {
  if (spans.length === 0) return [];
  const cumulativeSum = spans.reduce((sum, s) => sum + Math.max(0, s.latencyMs), 0);
  const denom = Math.max(totalLatencyMs ?? 0, cumulativeSum, 1);

  let cursor = 0;
  return spans.map((span) => {
    const dur = Math.max(0, span.latencyMs);
    const offsetPct = Math.min(96, Math.max(0, (cursor / denom) * 100));
    const rawWidth = (dur / denom) * 100;
    const widthPct = Math.max(4, Math.min(100 - offsetPct, rawWidth));
    cursor += dur;
    return {
      span,
      stage: inferSpanStage(span),
      offsetPct,
      widthPct,
    };
  });
}

export function computeSimulationStepState(
  item: OrchestratedItem,
  stepCount: number
): SimulationStepState {
  const totalSteps = item.spans.length;
  const clamped = Math.max(0, Math.min(totalSteps, stepCount));
  const visibleSpans = item.spans.slice(0, clamped);
  const activeSpan = visibleSpans.length > 0 ? visibleSpans[visibleSpans.length - 1] : null;
  const reachedSet = new Set<PipelineSpanStage>();
  let cumulativeCostUsd = 0;
  let cumulativeLatencyMs = 0;
  let currentRule: string | null = null;

  for (const span of visibleSpans) {
    reachedSet.add(inferSpanStage(span));
    cumulativeCostUsd += span.costUsd;
    cumulativeLatencyMs += span.latencyMs;
    if (span.policyRule) {
      currentRule = span.policyRule;
    }
  }

  return {
    stepIndex: clamped,
    totalSteps,
    visibleSpans,
    activeSpan,
    reachedStages: PIPELINE_SPAN_STAGES.filter((s) => reachedSet.has(s)),
    cumulativeCostUsd: Number(cumulativeCostUsd.toFixed(4)),
    cumulativeLatencyMs,
    currentRule: currentRule ?? (clamped === totalSteps ? item.policyRule : null),
    completed: totalSteps > 0 && clamped === totalSteps,
  };
}

export function getExplainCardModel(item: OrchestratedItem): ExplainCardModel {
  const decision = item.decision.toLowerCase();
  let heading = "Why decided";
  let tone: ExplainCardModel["tone"] = "escalate";

  if (decision === "accept" || item.status === "accepted" || item.status === "published") {
    heading = "Why accepted";
    tone = "accept";
  } else if (decision === "reject" || item.status === "rejected") {
    heading = "Why rejected";
    tone = "reject";
  } else if (decision === "defer" || item.status === "deferred") {
    heading = "Why deferred";
    tone = "defer";
  } else {
    heading = "Why escalated";
    tone = "escalate";
  }

  const inputsUsed = Object.entries(item.inputsUsed ?? {}).map(([key, val]) => ({
    key,
    value: typeof val === "string" ? val : JSON.stringify(val),
  }));

  return {
    heading,
    tone,
    policyRule: item.policyRule ?? "n/a",
    mode: item.policyMode ?? null,
    explanation: item.explanation ?? NOT_RECORDED_TEXT,
    inputsUsed,
    wouldHave: item.wouldHave ?? null,
  };
}

/**
 * Static --simulate replay fixture covering the 3 canonical orchestration flows
 * from docs/ORCHESTRATION-PLAN.md §8.10 (marked isSimulated: true; never live).
 */
export const SIMULATED_REPLAY_LEDGER: OrchestratedLedger = {
  schemaVersion: 2,
  runId: "sim-replay-v2-demo",
  recordedAt: null,
  profile: "click",
  repo: "pallets/click",
  baseCommit: "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
  headHash: "sim-e3b0c44298fc1c149afbf4c8996fb924",
  hashVerified: true,
  replayVerified: true,
  isSimulated: true,
  spendByProvider: {
    minimaxUsd: 0.44,
    geminiUsd: 0.036,
    groqUsd: 0,
    totalUsd: 0.476,
    minimaxCapUsd: 12.0,
    geminiCapUsd: 10.0,
  },
  items: [
    {
      itemId: "sim-req-01",
      slug: "click-mutex-option-groups",
      title: "Mutually exclusive option groups (--json vs --yaml)",
      repo: "pallets/click",
      requestText:
        "Allow CLI authors to mark two options as mutually exclusive so passing both raises a UsageError naming the conflicting flags.",
      routedType: "feature",
      routeConfidence: 0.91,
      status: "accepted",
      policyRule: "P7",
      policyMode: "enforce",
      decision: "accept",
      explanation:
        "All deterministic gates passed and Judge rated every rubric criterion >= 3 (mean 4.33), satisfying P7 auto-accept.",
      inputsUsed: {
        gates: "all_pass",
        judgeVerdict: "accept",
        judgeMean: 4.33,
        minCriterion: 4,
        rounds: 0,
      },
      rounds: 0,
      totalCostUsd: 0.142,
      totalLatencyMs: 18400,
      journeyLine:
        "item=sim-req-01 route=feature(0.91) probe=pass gates=pass judge=accept(4.33) rule=P7 rounds=0 cost=$0.14 time=18s",
      gatesPassed: true,
      gateReport: {
        overallPass: true,
        checks: [
          { name: "nop", status: "pass", detail: "reward=0.0" },
          { name: "oracle", status: "pass", detail: "reward=1.0 (5/5 F2P)" },
          { name: "p2p", status: "pass", detail: "100% SHA-256 verified" },
          { name: "mutants", status: "pass", detail: "5/6 killed" },
          { name: "leak", status: "pass", detail: "0 shared windows" },
        ],
      },
      spans: [
        {
          seq: 1,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-router",
          parentSpanId: null,
          name: "invoke_agent router",
          agent: "router",
          stage: "Router",
          round: 0,
          startTime: "2026-12-04T00:00:00Z",
          endTime: "2026-12-04T00:00:01Z",
          latencyMs: 920,
          costUsd: 0.004,
          provider: "gemini",
          model: "gemini-flash",
          verdict: "feature",
          blindnessCheck: "pass",
        },
        {
          seq: 2,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-spec",
          parentSpanId: "sp-01-router",
          name: "chat MiniMax-M3 (Head 0 + Head A || Head B)",
          agent: "headA",
          stage: "Specialist",
          round: 0,
          startTime: "2026-12-04T00:00:01Z",
          endTime: "2026-12-04T00:00:12Z",
          latencyMs: 11200,
          costUsd: 0.124,
          provider: "minimax",
          model: "MiniMax-M3",
          verdict: "candidate_built",
          blindnessCheck: "pass",
        },
        {
          seq: 3,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-probe",
          parentSpanId: "sp-01-spec",
          name: "probe feature_precondition",
          agent: "probe",
          stage: "Probe",
          round: 0,
          startTime: "2026-12-04T00:00:12Z",
          endTime: "2026-12-04T00:00:13Z",
          latencyMs: 680,
          costUsd: 0,
          provider: "deterministic",
          model: "ast-probe",
          verdict: "pass",
        },
        {
          seq: 4,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-gates",
          parentSpanId: "sp-01-probe",
          name: "execute_tool harbor_gates",
          agent: "gates",
          stage: "Gates",
          round: 0,
          startTime: "2026-12-04T00:00:13Z",
          endTime: "2026-12-04T00:00:17Z",
          latencyMs: 4200,
          costUsd: 0,
          provider: "deterministic",
          model: "docker-harbor",
          verdict: "all_pass",
        },
        {
          seq: 5,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-judge",
          parentSpanId: "sp-01-gates",
          name: "invoke_agent judge",
          agent: "judge",
          stage: "Judge",
          round: 0,
          startTime: "2026-12-04T00:00:17Z",
          endTime: "2026-12-04T00:00:18Z",
          latencyMs: 1380,
          costUsd: 0.014,
          provider: "gemini",
          model: "gemini-flash",
          verdict: "accept",
          blindnessCheck: "pass",
        },
        {
          seq: 6,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-01-policy",
          parentSpanId: "sp-01-judge",
          name: "decide P7",
          agent: "orchestrator",
          stage: "Policy",
          round: 0,
          startTime: "2026-12-04T00:00:18Z",
          endTime: "2026-12-04T00:00:18Z",
          latencyMs: 20,
          costUsd: 0,
          provider: "deterministic",
          model: "policy.py",
          policyRule: "P7",
          mode: "enforce",
          decision: "accept",
          explanation:
            "All deterministic gates passed and Judge rated every rubric criterion >= 3 (mean 4.33), satisfying P7 auto-accept.",
        },
      ],
    },
    {
      itemId: "sim-req-02",
      slug: "marshmallow-strict-unknown-fields",
      title: "Per-field unknown policy override on Nested schema",
      repo: "marshmallow-code/marshmallow",
      requestText:
        "Allow Nested fields to specify unknown=EXCLUDE independently of the parent Schema Meta.unknown setting.",
      routedType: "feature",
      routeConfidence: 0.87,
      status: "accepted",
      policyRule: "P7",
      policyMode: "enforce",
      decision: "accept",
      explanation:
        "Judge cited missing edge-case test for unknown=RAISE override in Round 0 (P8 revise); Head B added the test and Round 1 passed P7.",
      inputsUsed: {
        gates: "all_pass",
        judgeVerdict: "accept",
        judgeMean: 4.17,
        minCriterion: 4,
        rounds: 1,
      },
      rounds: 1,
      totalCostUsd: 0.214,
      totalLatencyMs: 24900,
      journeyLine:
        "item=sim-req-02 route=feature(0.87) probe=pass gates=pass judge=revise->accept(4.17) rule=P8->P7 rounds=1 cost=$0.21 time=25s",
      gatesPassed: true,
      gateReport: {
        overallPass: true,
        checks: [
          { name: "nop", status: "pass", detail: "reward=0.0" },
          { name: "oracle", status: "pass", detail: "reward=1.0 (6/6 F2P)" },
          { name: "p2p", status: "pass", detail: "100% SHA-256 verified" },
          { name: "mutants", status: "pass", detail: "4/6 killed" },
          { name: "leak", status: "pass", detail: "0 shared windows" },
        ],
      },
      spans: [
        {
          seq: 1,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-router",
          parentSpanId: null,
          name: "invoke_agent router",
          agent: "router",
          stage: "Router",
          round: 0,
          startTime: "2026-12-04T00:01:00Z",
          endTime: "2026-12-04T00:01:01Z",
          latencyMs: 850,
          costUsd: 0.004,
          provider: "gemini",
          model: "gemini-flash",
          verdict: "feature",
        },
        {
          seq: 2,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-spec",
          parentSpanId: "sp-02-router",
          name: "chat MiniMax-M3 (Head 0 + Head A || Head B)",
          agent: "headA",
          stage: "Specialist",
          round: 0,
          startTime: "2026-12-04T00:01:01Z",
          endTime: "2026-12-04T00:01:12Z",
          latencyMs: 10900,
          costUsd: 0.118,
          provider: "minimax",
          model: "MiniMax-M3",
          verdict: "candidate_built",
        },
        {
          seq: 3,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-gates-0",
          parentSpanId: "sp-02-spec",
          name: "execute_tool harbor_gates (round 0)",
          agent: "gates",
          stage: "Gates",
          round: 0,
          startTime: "2026-12-04T00:01:12Z",
          endTime: "2026-12-04T00:01:16Z",
          latencyMs: 3600,
          costUsd: 0,
          provider: "deterministic",
          model: "docker-harbor",
          verdict: "all_pass",
        },
        {
          seq: 4,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-judge-0",
          parentSpanId: "sp-02-gates-0",
          name: "invoke_agent judge (round 0)",
          agent: "judge",
          stage: "Judge",
          round: 0,
          startTime: "2026-12-04T00:01:16Z",
          endTime: "2026-12-04T00:01:17Z",
          latencyMs: 1150,
          costUsd: 0.011,
          provider: "gemini",
          model: "gemini-flash",
          policyRule: "P8",
          mode: "enforce",
          verdict: "revise",
          decision: "revise",
          explanation: "Traceability score 2 on AC3: Head B missing explicit test for nested RAISE override.",
        },
        {
          seq: 5,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-revise-1",
          parentSpanId: "sp-02-judge-0",
          name: "chat MiniMax-M3 (Head B revise round 1)",
          agent: "headB",
          stage: "Revise",
          round: 1,
          startTime: "2026-12-04T00:01:17Z",
          endTime: "2026-12-04T00:01:22Z",
          latencyMs: 4900,
          costUsd: 0.068,
          provider: "minimax",
          model: "MiniMax-M3",
          verdict: "revised",
          blindnessCheck: "pass",
        },
        {
          seq: 6,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-gates-1",
          parentSpanId: "sp-02-revise-1",
          name: "execute_tool harbor_gates (round 1)",
          agent: "gates",
          stage: "Gates",
          round: 1,
          startTime: "2026-12-04T00:01:22Z",
          endTime: "2026-12-04T00:01:24Z",
          latencyMs: 2400,
          costUsd: 0,
          provider: "deterministic",
          model: "docker-harbor",
          verdict: "all_pass",
        },
        {
          seq: 7,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-judge-1",
          parentSpanId: "sp-02-gates-1",
          name: "invoke_agent judge (round 1)",
          agent: "judge",
          stage: "Judge",
          round: 1,
          startTime: "2026-12-04T00:01:24Z",
          endTime: "2026-12-04T00:01:25Z",
          latencyMs: 1080,
          costUsd: 0.013,
          provider: "gemini",
          model: "gemini-flash",
          verdict: "accept",
        },
        {
          seq: 8,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-02-policy",
          parentSpanId: "sp-02-judge-1",
          name: "decide P7",
          agent: "orchestrator",
          stage: "Policy",
          round: 1,
          startTime: "2026-12-04T00:01:25Z",
          endTime: "2026-12-04T00:01:25Z",
          latencyMs: 20,
          costUsd: 0,
          provider: "deterministic",
          model: "policy.py",
          policyRule: "P7",
          mode: "enforce",
          decision: "accept",
          explanation: "Round 1 closed AC3 traceability gap; gates pass and Judge accepted (mean 4.17).",
        },
      ],
    },
    {
      itemId: "sim-req-03",
      slug: null,
      title: "Prompted deprecation warning vs error on legacy Envvar split",
      repo: "pallets/click",
      requestText:
        "When an envvar value contains path separators on Windows, clarify whether Click should warn or raise BadParameter.",
      routedType: "unclear",
      routeConfidence: 0.51,
      status: "escalated",
      policyRule: "P3",
      policyMode: "enforce",
      decision: "escalate",
      explanation:
        "Router confidence (0.51) is below 0.60 and top-two type margin is 0.08 (< 0.20), so P3 routes to human clarification.",
      inputsUsed: {
        topType: "unclear",
        confidence: 0.51,
        margin: 0.08,
        reason: "needs_clarification",
      },
      rounds: 0,
      totalCostUsd: 0.005,
      totalLatencyMs: 960,
      journeyLine:
        "item=sim-req-03 route=unclear(0.51) probe=skip gates=skip judge=skip rule=P3(human:needs_clarification) cost=$0.01 time=1s",
      gatesPassed: null,
      gateReport: null,
      spans: [
        {
          seq: 1,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-03-router",
          parentSpanId: null,
          name: "invoke_agent router",
          agent: "router",
          stage: "Router",
          round: 0,
          startTime: "2026-12-04T00:02:00Z",
          endTime: "2026-12-04T00:02:01Z",
          latencyMs: 940,
          costUsd: 0.005,
          provider: "gemini",
          model: "gemini-flash",
          verdict: "unclear",
        },
        {
          seq: 2,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-03-policy",
          parentSpanId: "sp-03-router",
          name: "decide P3",
          agent: "orchestrator",
          stage: "Policy",
          round: 0,
          startTime: "2026-12-04T00:02:01Z",
          endTime: "2026-12-04T00:02:01Z",
          latencyMs: 15,
          costUsd: 0,
          provider: "deterministic",
          model: "policy.py",
          policyRule: "P3",
          mode: "enforce",
          decision: "escalate",
          explanation:
            "Router confidence (0.51) is below 0.60 and top-two margin is 0.08 (< 0.20); escalated to human queue.",
        },
        {
          seq: 3,
          traceId: "sim-replay-v2-demo",
          spanId: "sp-03-human",
          parentSpanId: "sp-03-policy",
          name: "await_human needs_clarification",
          agent: "human",
          stage: "Human",
          round: 0,
          startTime: "2026-12-04T00:02:01Z",
          endTime: "2026-12-04T00:02:01Z",
          latencyMs: 5,
          costUsd: 0,
          provider: "human",
          model: "local-review-queue",
          policyRule: "P3",
          decision: "pending",
        },
      ],
    },
  ],
};
