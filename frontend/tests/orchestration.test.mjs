import assert from "node:assert/strict";
import test from "node:test";
import {
  ESCALATION_STORAGE_KEY,
  MAX_CLARIFICATION_LENGTH,
  REVIEW_SCHEMA,
  buildReviewExport,
  canAcceptEscalation,
  clearEscalationDecision,
  isValidEscalationDecision,
  loadEscalationDecisions,
  recordDecision,
  recordEscalationDecision,
  saveEscalationDecisions,
} from "../src/lib/review.ts";
import {
  NOT_RECORDED_TEXT,
  SIMULATED_REPLAY_LEDGER,
  buildWaterfallRows,
  computeSimulationStepState,
  formatMetricDurationMs,
  formatMetricPercent,
  formatMetricUsd,
  formatScoreValue,
  getCalibrationTargetStatus,
  getExplainCardModel,
  hasFailedGate,
  summarizeSpend,
} from "../src/lib/orchestrationTypes.ts";
import {
  summarizeLedgerGovernance,
} from "../src/lib/agentsPolicy.ts";

function memoryStore() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    map,
  };
}

test("review.ts exports both decisions[] and escalations[] under forgebench.review/v1", () => {
  const now = new Date("2026-12-04T10:00:00Z");
  const reviews = recordDecision(
    {},
    {
      slug: "click-mutex-option-groups",
      taskId: "click-mutex-option-groups-01",
      decision: "accept",
      reasonCode: "meets_bar",
      note: "clean",
    },
    now
  );

  // Backwards-compatible 3-arg call omits escalations
  const legacyExport = buildReviewExport(
    reviews,
    "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    now
  );
  assert.equal(legacyExport.schema, REVIEW_SCHEMA);
  assert.equal(legacyExport.escalations, undefined);

  let escalations = recordEscalationDecision(
    {},
    {
      escalationId: "esc-02",
      itemId: "req-04",
      reason: "misroute",
      decision: "reroute",
      rerouteType: "bugfix",
      note: "actually a bugfix",
    },
    { now }
  );
  escalations = recordEscalationDecision(
    escalations,
    {
      escalationId: "esc-01",
      itemId: "req-03",
      reason: "needs_clarification",
      decision: "clarify",
      clarification: "Raise UsageError with conflicting flag names.",
      note: "",
    },
    { now }
  );

  const combined = buildReviewExport(
    reviews,
    "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    now,
    escalations
  );
  assert.equal(combined.schema, REVIEW_SCHEMA);
  assert.equal(combined.decisions.length, 1);
  assert.equal(combined.escalations?.length, 2);
  assert.deepEqual(
    combined.escalations?.map((e) => e.escalationId),
    ["esc-01", "esc-02"]
  );
  assert.equal(combined.escalations?.[0].decision, "clarify");
  assert.equal(combined.escalations?.[1].rerouteType, "bugfix");
});

test("review.ts enforces <= 280 char clarification limit and rerouteType", () => {
  const now = new Date("2026-12-04T10:05:00Z");
  const exact280 = "x".repeat(MAX_CLARIFICATION_LENGTH);
  const ok = recordEscalationDecision(
    {},
    {
      escalationId: "esc-280",
      itemId: "req-10",
      reason: "needs_clarification",
      decision: "clarify",
      clarification: `  ${exact280}  `,
      note: "ok",
    },
    { now }
  );
  assert.equal(ok["esc-280"].clarification?.length, 280);

  assert.throws(
    () =>
      recordEscalationDecision(
        {},
        {
          escalationId: "esc-281",
          itemId: "req-10",
          reason: "needs_clarification",
          decision: "clarify",
          clarification: "x".repeat(281),
          note: "",
        },
        { now }
      ),
    /280/
  );

  assert.throws(
    () =>
      recordEscalationDecision(
        {},
        {
          escalationId: "esc-empty",
          itemId: "req-10",
          reason: "needs_clarification",
          decision: "clarify",
          clarification: "   ",
          note: "",
        },
        { now }
      ),
    /clarification is required/
  );

  assert.throws(
    () =>
      recordEscalationDecision(
        {},
        {
          escalationId: "esc-reroute-missing",
          itemId: "req-11",
          reason: "misroute",
          decision: "reroute",
          note: "",
        },
        { now }
      ),
    /rerouteType/
  );
});

test("P1 gate veto disables and blocks human accept whenever any gate fails", () => {
  const failingGateReport = {
    overallPass: false,
    checks: [
      { name: "nop", status: "pass" },
      { name: "mutants", status: "fail", detail: "1/6 killed (<3)" },
    ],
  };
  const inconsistentGateReport = {
    overallPass: true,
    checks: [
      { name: "nop", status: "pass" },
      { name: "leak", status: "fail", detail: "shared 120-char window" },
    ],
  };
  const passingGateReport = {
    overallPass: true,
    checks: [
      { name: "nop", status: "pass" },
      { name: "oracle", status: "pass" },
      { name: "mutants", status: "skip" },
    ],
  };

  assert.equal(canAcceptEscalation(null), false);
  assert.equal(canAcceptEscalation(failingGateReport), false);
  assert.equal(canAcceptEscalation(inconsistentGateReport), false);
  assert.equal(canAcceptEscalation(passingGateReport), true);
  assert.equal(hasFailedGate(failingGateReport), true);
  assert.equal(hasFailedGate(passingGateReport), false);

  assert.throws(
    () =>
      recordEscalationDecision(
        {},
        {
          escalationId: "esc-veto",
          itemId: "req-12",
          reason: "advisory_reject",
          decision: "accept",
          note: "trying to override failed gate",
        },
        { gateReport: failingGateReport }
      ),
    /P1 gate veto/
  );

  // Reject is still permitted when gates failed
  const rejected = recordEscalationDecision(
    {},
    {
      escalationId: "esc-veto",
      itemId: "req-12",
      reason: "advisory_reject",
      decision: "reject",
      note: "confirmed gate failure",
    },
    { gateReport: failingGateReport }
  );
  assert.equal(rejected["esc-veto"].decision, "reject");

  // Accept succeeds when all deterministic gates pass
  const accepted = recordEscalationDecision(
    {},
    {
      escalationId: "esc-ok",
      itemId: "req-13",
      reason: "judge_split",
      decision: "accept",
      note: "gates green, tie-break accept",
    },
    { gateReport: passingGateReport }
  );
  assert.equal(accepted["esc-ok"].decision, "accept");
});

test("escalation storage persistence ignores malformed payloads and clears cleanly", () => {
  const store = memoryStore();
  assert.deepEqual(loadEscalationDecisions(store), {});
  store.setItem(ESCALATION_STORAGE_KEY, "{bad json");
  assert.deepEqual(loadEscalationDecisions(store), {});

  store.setItem(
    ESCALATION_STORAGE_KEY,
    JSON.stringify({
      bad: { escalationId: "x", itemId: "y", reason: "r", decision: "clarify", clarification: "" },
    })
  );
  assert.deepEqual(loadEscalationDecisions(store), {});
  assert.equal(isValidEscalationDecision({ escalationId: "a", decision: "accept" }), false);

  const saved = recordEscalationDecision(
    {},
    {
      escalationId: "esc-store",
      itemId: "req-01",
      reason: "judge_split",
      decision: "reject",
      note: "underspecified",
    },
    { now: new Date("2026-12-04T11:00:00Z") }
  );
  saveEscalationDecisions(store, saved);
  assert.deepEqual(loadEscalationDecisions(store), saved);
  assert.deepEqual(clearEscalationDecision(saved, "esc-store"), {});
});

test("scorecard null-handling, spend summary, and calibration target helpers", () => {
  assert.equal(formatMetricPercent(null), NOT_RECORDED_TEXT);
  assert.equal(formatMetricPercent(0.625), "62.5%");
  assert.equal(formatMetricUsd(undefined), NOT_RECORDED_TEXT);
  assert.equal(formatMetricUsd(0.72), "$0.72");
  assert.equal(formatMetricDurationMs(null), NOT_RECORDED_TEXT);
  assert.equal(formatMetricDurationMs(18400), "18.4s");
  assert.equal(formatScoreValue(null), NOT_RECORDED_TEXT);
  assert.equal(formatScoreValue(0.8123), "0.81");

  const emptySpend = summarizeSpend(null);
  assert.equal(emptySpend.hasAnySpend, false);
  assert.equal(emptySpend.totalUsd, 0);

  const spend = summarizeSpend({ minimaxUsd: 3.0, geminiUsd: 1.0, groqUsd: 0 });
  assert.equal(spend.hasAnySpend, true);
  assert.equal(spend.totalUsd, 4.0);
  assert.equal(spend.minimaxSharePct, 75);
  assert.equal(spend.geminiSharePct, 25);

  const calPass = getCalibrationTargetStatus({
    provider: "gemini",
    model: "gemini-flash",
    recall: 0.85,
    cleanAcceptRate: 0.75,
    precision: 0.88,
    cohensKappa: 0.72,
    mode: "enforce",
    sampleCount: 20,
  });
  assert.equal(calPass.targetMet, true);

  const calMiss = getCalibrationTargetStatus({
    provider: "groq",
    model: "openai/gpt-oss-120b",
    recall: 0.65,
    cleanAcceptRate: 0.8,
    precision: 0.75,
    cohensKappa: 0.5,
    mode: "advisory",
    sampleCount: 20,
  });
  assert.equal(calMiss.targetMet, false);
});

test("timeline waterfall, --simulate step-through, and G8 explanation helpers", () => {
  assert.equal(SIMULATED_REPLAY_LEDGER.isSimulated, true);
  assert.equal(SIMULATED_REPLAY_LEDGER.items.length, 3);

  const reviseItem = SIMULATED_REPLAY_LEDGER.items[1];
  const rows = buildWaterfallRows(reviseItem.spans, reviseItem.totalLatencyMs);
  assert.equal(rows.length, reviseItem.spans.length);
  assert.equal(rows[0].stage, "Router");
  assert.ok(rows.some((r) => r.stage === "Revise"));
  for (const r of rows) {
    assert.ok(r.offsetPct >= 0 && r.offsetPct <= 98);
    assert.ok(r.widthPct >= 4 && r.offsetPct + r.widthPct <= 100.01);
  }

  const midStep = computeSimulationStepState(reviseItem, 4);
  assert.equal(midStep.stepIndex, 4);
  assert.equal(midStep.completed, false);
  assert.equal(midStep.currentRule, "P8");
  assert.deepEqual(midStep.reachedStages, ["Router", "Specialist", "Gates", "Judge"]);

  const fullStep = computeSimulationStepState(reviseItem, 999);
  assert.equal(fullStep.stepIndex, reviseItem.spans.length);
  assert.equal(fullStep.completed, true);
  assert.equal(fullStep.currentRule, "P7");

  const explainAccept = getExplainCardModel(SIMULATED_REPLAY_LEDGER.items[0]);
  assert.equal(explainAccept.heading, "Why accepted");
  assert.equal(explainAccept.policyRule, "P7");
  assert.ok(explainAccept.inputsUsed.length > 0);

  const explainEscalate = getExplainCardModel(SIMULATED_REPLAY_LEDGER.items[2]);
  assert.equal(explainEscalate.heading, "Why escalated");
  assert.equal(explainEscalate.policyRule, "P3");
});

const TEST_AGENT_CARDS = [
  "router",
  "router-gemini",
  "head0",
  "headA",
  "headB",
  "headR",
  "bugsmith",
  "judge",
  "judge-gemini",
  "judge-groq",
  "solver-gemini",
  "candidate",
].map((name) => ({
  name,
  version: "1.0.0",
  purpose: `${name} purpose`,
  outOfScope: `${name} out of scope`,
  model: name.includes("gemini") ? "GEMINI_MODEL_ID" : name.includes("groq") ? "openai/gpt-oss-120b" : "MiniMax-M3",
  temperature: 0.1,
  reasoningEffort: "medium",
  inputs: ["instruction"],
  forbiddenInputs: ["tests"],
  writeScope: [],
  guards: ["G1", "G2"],
  limits: { maxCalls: 3, timeoutSeconds: 120 },
  knownLimits: [],
  evaluation: null,
}));

test("summarizeLedgerGovernance covers router decision, card mapping, and hash-chain on SIMULATED_REPLAY_LEDGER", () => {
  const rows = summarizeLedgerGovernance(SIMULATED_REPLAY_LEDGER, TEST_AGENT_CARDS);
  assert.equal(rows.length, 3);

  const acceptRow = rows[0];
  assert.equal(acceptRow.runId, SIMULATED_REPLAY_LEDGER.runId);
  assert.equal(acceptRow.itemId, "sim-req-01");
  assert.equal(acceptRow.routerDecision, "feature (conf=0.91, provider=gemini)");
  assert.deepEqual(acceptRow.specialistCardsUsed, ["router", "headA", "judge-gemini"]);
  assert.deepEqual(acceptRow.gateVetoes, []);
  assert.equal(acceptRow.judgeVerdict, "accept (gemini · gemini-flash)");
  assert.equal(acceptRow.policyRule, "P7");
  assert.equal(acceptRow.policyMode, "enforce");
  assert.equal(acceptRow.policyDecision, "accept");
  assert.equal(acceptRow.wouldHave, null);
  assert.equal(acceptRow.hashChainOk, true);
  assert.equal(acceptRow.headHash, SIMULATED_REPLAY_LEDGER.headHash);
  assert.equal(acceptRow.eventCount, 6);

  const reviseRow = rows[1];
  assert.deepEqual(reviseRow.specialistCardsUsed, ["router", "headA", "judge-gemini", "headB"]);
  assert.equal(reviseRow.judgeVerdict, "accept (gemini · gemini-flash)");

  const escalatedRow = rows[2];
  assert.equal(escalatedRow.routerDecision, "unclear (conf=0.51, provider=gemini)");
  assert.deepEqual(escalatedRow.specialistCardsUsed, ["router"]);
  assert.equal(escalatedRow.judgeVerdict, "skipped");
  assert.equal(escalatedRow.policyRule, "P3");
  assert.equal(escalatedRow.policyDecision, "escalate");
});

test("summarizeLedgerGovernance handles mining mode, role aliases, gate vetoes, panel votes, and P12 advisory wouldHave", () => {
  const customLedger = {
    schemaVersion: 2,
    runId: "run-gov-test",
    recordedAt: "2026-12-04T12:00:00Z",
    profile: "click",
    repo: "pallets/click",
    headHash: "abcdef1234567890",
    hashVerified: false,
    modesSha256: "9988776655443322",
    modes: {
      P1: "enforce",
      P10: "enforce",
      P12: "advisory",
    },
    spendByProvider: null,
    items: [
      {
        itemId: "mine-01",
        slug: "click-mining-bugfix",
        title: "Fix click bug",
        routedType: "bugfix",
        routeConfidence: null,
        status: "rejected",
        policyRule: "P1",
        policyMode: "enforce",
        decision: "reject",
        explanation: "Deterministic gate nop failed and G4 guard blocked secret.",
        rounds: 0,
        totalCostUsd: 0.05,
        totalLatencyMs: 1200,
        gatesPassed: false,
        gateReport: {
          overallPass: false,
          checks: [{ name: "nop", status: "fail", detail: "reward=1.0" }],
        },
        spans: [
          {
            seq: 1,
            traceId: "t1",
            spanId: "s1",
            parentSpanId: null,
            name: "propose_and_synthesize",
            agent: "specialist",
            round: 1,
            startTime: "2026-12-04T12:00:00Z",
            endTime: "2026-12-04T12:00:01Z",
            latencyMs: 500,
            costUsd: 0.03,
            provider: "minimax",
            model: "MiniMax-M3",
          },
          {
            seq: 2,
            traceId: "t1",
            spanId: "s2",
            parentSpanId: null,
            name: "ambiguity_gate",
            agent: "ambiguity_solver",
            round: 1,
            startTime: "2026-12-04T12:00:01Z",
            endTime: "2026-12-04T12:00:02Z",
            latencyMs: 300,
            costUsd: 0.02,
            provider: "gemini",
            model: "gemini-flash",
            verdict: "pass",
          },
          {
            seq: 3,
            traceId: "t1",
            spanId: "s3",
            parentSpanId: null,
            name: "guard_input_secrets",
            agent: "guard_input",
            round: 1,
            startTime: "2026-12-04T12:00:02Z",
            endTime: "2026-12-04T12:00:02Z",
            latencyMs: 10,
            costUsd: 0,
            verdict: "block",
            explanation: "G4 secret pattern detected",
          },
          {
            seq: 4,
            traceId: "t1",
            spanId: "s4",
            parentSpanId: null,
            name: "deterministic_gates",
            agent: "gates",
            round: 1,
            startTime: "2026-12-04T12:00:02Z",
            endTime: "2026-12-04T12:00:03Z",
            latencyMs: 390,
            costUsd: 0,
            verdict: "fail",
            explanation: "nop reward=1.0",
          },
        ],
      },
      {
        itemId: "mine-02",
        slug: "click-panel-p12",
        title: "Advisory P12 + Panel",
        routedType: "refactor",
        routeConfidence: null,
        status: "accepted",
        policyRule: null,
        policyMode: null,
        decision: "",
        explanation: null,
        inputsUsed: {
          panel: ["uncertain", "accept", "accept"],
        },
        rounds: 1,
        totalCostUsd: 0.08,
        totalLatencyMs: 2000,
        gatesPassed: true,
        gateReport: {
          overallPass: true,
          checks: [{ name: "oracle", status: "pass" }],
        },
        spans: [
          {
            seq: 1,
            traceId: "t2",
            spanId: "s2-1",
            parentSpanId: null,
            name: "invoke_agent bugsmith",
            agent: "bugsmith",
            round: 1,
            startTime: "2026-12-04T12:01:00Z",
            endTime: "2026-12-04T12:01:01Z",
            latencyMs: 400,
            costUsd: 0.02,
            provider: "minimax",
            model: "MiniMax-M3",
          },
          {
            seq: 2,
            traceId: "t2",
            spanId: "s2-2",
            parentSpanId: null,
            name: "invoke_agent judge",
            agent: "judge",
            round: 1,
            startTime: "2026-12-04T12:01:01Z",
            endTime: "2026-12-04T12:01:02Z",
            latencyMs: 600,
            costUsd: 0.03,
            provider: "minimax",
            model: "MiniMax-M3",
            verdict: "uncertain",
          },
          {
            seq: 3,
            traceId: "t2",
            spanId: "s2-3",
            parentSpanId: null,
            name: "invoke_agent judge_panel",
            agent: "judge_panel_1",
            round: 1,
            startTime: "2026-12-04T12:01:02Z",
            endTime: "2026-12-04T12:01:02Z",
            latencyMs: 500,
            costUsd: 0.02,
            provider: "groq",
            model: "openai/gpt-oss-120b",
            verdict: "accept",
          },
          {
            seq: 4,
            traceId: "t2",
            spanId: "s2-4",
            parentSpanId: null,
            name: "invoke_agent judge_panel",
            agent: "judge_panel_2",
            round: 1,
            startTime: "2026-12-04T12:01:02Z",
            endTime: "2026-12-04T12:01:03Z",
            latencyMs: 500,
            costUsd: 0.01,
            provider: "gemini",
            model: "gemini-flash",
            verdict: "accept",
          },
          {
            seq: 5,
            traceId: "t2",
            spanId: "s2-5",
            parentSpanId: null,
            name: "decide P10_panel",
            agent: "panel",
            round: 1,
            startTime: "2026-12-04T12:01:03Z",
            endTime: "2026-12-04T12:01:03Z",
            latencyMs: 0,
            costUsd: 0,
          },
          {
            seq: 6,
            traceId: "t2",
            spanId: "s2-6",
            parentSpanId: null,
            name: "decide P12",
            agent: "orchestrator",
            round: 1,
            startTime: "2026-12-04T12:01:03Z",
            endTime: "2026-12-04T12:01:03Z",
            latencyMs: 0,
            costUsd: 0,
            policyRule: "P12",
            mode: "advisory",
            decision: "allow",
            explanation: "P12 advisory cap threshold reached (cost=$0.61 > $0.60).",
            wouldHave: "escalate (budget_cap_exceeded)",
          },
        ],
      },
    ],
  };

  const rows = summarizeLedgerGovernance(customLedger, TEST_AGENT_CARDS);
  assert.equal(rows.length, 2);

  const vetoRow = rows[0];
  assert.equal(vetoRow.routerDecision, "mining mode (preset bugfix)");
  assert.deepEqual(vetoRow.specialistCardsUsed, [
    "head0",
    "headA",
    "headB",
    "headR",
    "solver-gemini",
  ]);
  assert.ok(vetoRow.gateVetoes.some((v) => v.includes("guard_input_secrets")));
  assert.ok(vetoRow.gateVetoes.some((v) => v.includes("deterministic_gates")));
  assert.ok(vetoRow.gateVetoes.some((v) => v.includes("nop")));
  assert.ok(vetoRow.gateVetoes.some((v) => v.includes("P1")));
  assert.equal(vetoRow.hashChainOk, false);
  assert.equal(vetoRow.headHash, "abcdef1234567890");
  assert.equal(vetoRow.modesSha256, "9988776655443322");

  const p12Row = rows[1];
  assert.equal(p12Row.routerDecision, "mining mode (preset refactor)");
  assert.deepEqual(p12Row.specialistCardsUsed, [
    "bugsmith",
    "judge",
    "judge-groq",
    "judge-gemini",
  ]);
  assert.deepEqual(p12Row.gateVetoes, []);
  assert.equal(
    p12Row.judgeVerdict,
    "uncertain (minimax · MiniMax-M3) + panel [uncertain, accept, accept]"
  );
  assert.equal(p12Row.policyRule, "P12");
  assert.equal(p12Row.policyMode, "advisory");
  assert.equal(p12Row.policyDecision, "allow");
  assert.equal(p12Row.policyExplanation, "P12 advisory cap threshold reached (cost=$0.61 > $0.60).");
  assert.equal(p12Row.wouldHave, "escalate (budget_cap_exceeded)");
  assert.equal(p12Row.eventCount, 6);
});
