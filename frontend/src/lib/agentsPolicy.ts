import type {
  EnforcementMode,
  OrchestratedItem,
  OrchestratedLedger,
  TraceSpan,
} from "./orchestrationTypes.ts";
import { NOT_RECORDED_TEXT } from "./orchestrationTypes.ts";

export interface AgentCardSummary {
  name: string;
  version: string;
  purpose: string;
  outOfScope: string;
  model: string;
  temperature: number | null;
  reasoningEffort: string | null;
  inputs: string[];
  forbiddenInputs: string[];
  writeScope: string[];
  guards: string[];
  limits: Record<string, unknown>;
  knownLimits: string[];
  evaluation: Record<string, unknown> | null;
}

export interface RunGovernanceSummary {
  runId: string;
  itemId: string;
  slug: string | null;
  title: string | null;
  routerDecision: string;
  specialistCardsUsed: string[];
  gateVetoes: string[];
  judgeVerdict: string;
  policyRule: string | null;
  policyMode: EnforcementMode | null;
  policyDecision: string;
  policyExplanation: string;
  wouldHave: string | null;
  hashChainOk: boolean | null;
  headHash: string | null;
  modesSha256: string | null;
  eventCount: number;
}

const INFRA_AGENTS = new Set([
  "orchestrator",
  "gates",
  "probe",
  "human",
  "panel",
  "guard_input",
  "guard_output",
]);

const SPECIALIST_HEAD_CARDS = ["head0", "headA", "headB", "headR"] as const;

function resolveCardNamesForSpan(
  span: TraceSpan,
  cards: AgentCardSummary[],
  cardByLower: Map<string, string>
): string[] {
  const rawAgent = (span.agent ?? "").trim();
  if (!rawAgent) return [];
  const agentLower = rawAgent.toLowerCase();
  if (INFRA_AGENTS.has(agentLower)) return [];

  const provider = (span.provider ?? "").toLowerCase();
  const model = (span.model ?? "").toLowerCase();
  const spanNameLower = (span.name ?? "").toLowerCase();

  // Judge & judge panel variants: disambiguate provider-specific cards when present.
  if (
    agentLower === "judge" ||
    agentLower.startsWith("judge_panel") ||
    agentLower.startsWith("judge-")
  ) {
    if (agentLower !== "judge" && cardByLower.has(agentLower)) {
      return [cardByLower.get(agentLower)!];
    }
    if (
      (provider === "groq" || model.includes("gpt-oss") || model.includes("groq")) &&
      cardByLower.has("judge-groq")
    ) {
      return [cardByLower.get("judge-groq")!];
    }
    if (
      (provider === "gemini" || model.includes("gemini")) &&
      cardByLower.has("judge-gemini")
    ) {
      return [cardByLower.get("judge-gemini")!];
    }
    if (cardByLower.has("judge")) {
      return [cardByLower.get("judge")!];
    }
    const judgeFallback = cards.find((c) => c.name.toLowerCase().startsWith("judge"));
    return judgeFallback ? [judgeFallback.name] : [];
  }

  // Router variants
  if (agentLower === "router" || agentLower.startsWith("router-") || agentLower.startsWith("router_")) {
    if (agentLower !== "router" && cardByLower.has(agentLower)) {
      return [cardByLower.get(agentLower)!];
    }
    if (
      agentLower === "router" &&
      cardByLower.has("router")
    ) {
      if (
        (spanNameLower.includes("router-gemini") || !cardByLower.has("router")) &&
        cardByLower.has("router-gemini")
      ) {
        return [cardByLower.get("router-gemini")!];
      }
      return [cardByLower.get("router")!];
    }
    if (
      (provider === "gemini" || model.includes("gemini")) &&
      cardByLower.has("router-gemini")
    ) {
      return [cardByLower.get("router-gemini")!];
    }
    const routerFallback = cards.find((c) => c.name.toLowerCase().startsWith("router"));
    return routerFallback ? [routerFallback.name] : [];
  }

  // Exact or case-insensitive direct match (head0, headA, headB, headR, bugsmith, candidate, solver-gemini, etc.)
  const direct = cardByLower.get(agentLower);
  if (direct) {
    return [direct];
  }

  // Generic specialist span -> resolve named heads in span.name or default head0/headA/headB/headR
  if (agentLower === "specialist") {
    const matched: string[] = [];
    for (const headName of SPECIALIST_HEAD_CARDS) {
      const spaced = headName.replace("head", "head ").toLowerCase();
      if (
        (spanNameLower.includes(headName.toLowerCase()) || spanNameLower.includes(spaced)) &&
        cardByLower.has(headName.toLowerCase())
      ) {
        matched.push(cardByLower.get(headName.toLowerCase())!);
      }
    }
    if (matched.length > 0) return matched;
    return SPECIALIST_HEAD_CARDS.map((h) => cardByLower.get(h.toLowerCase())).filter(
      (v): v is string => Boolean(v)
    );
  }

  // Ambiguity solver -> solver-gemini
  if (agentLower === "ambiguity_solver" || agentLower.includes("solver")) {
    if (cardByLower.has("solver-gemini")) {
      return [cardByLower.get("solver-gemini")!];
    }
    const solverFallback = cards.find((c) => c.name.toLowerCase().includes("solver"));
    return solverFallback ? [solverFallback.name] : [];
  }

  // Prefix fallback against known card names
  const prefixMatch = cards.find(
    (c) =>
      c.name.toLowerCase().startsWith(agentLower) ||
      agentLower.startsWith(c.name.toLowerCase())
  );
  return prefixMatch ? [prefixMatch.name] : [];
}

function formatRouterDecision(item: OrchestratedItem): string {
  const routerSpan = item.spans.find((s) => {
    const a = (s.agent ?? "").toLowerCase();
    return a === "router" || a.startsWith("router-") || a.startsWith("router_") || s.stage === "Router";
  });

  if (!routerSpan) {
    return `mining mode (preset ${item.routedType})`;
  }

  const routedType = item.routedType || routerSpan.verdict || "unknown";
  const conf =
    item.routeConfidence !== null && item.routeConfidence !== undefined && !Number.isNaN(item.routeConfidence)
      ? item.routeConfidence.toFixed(2)
      : "n/a";
  const provider = routerSpan.provider ?? item.routerSummary?.provider ?? "—";
  return `${routedType} (conf=${conf}, provider=${provider})`;
}

function collectGateVetoes(item: OrchestratedItem): string[] {
  const vetoes: string[] = [];
  const seen = new Set<string>();
  const addVeto = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || seen.has(trimmed)) return;
    seen.add(trimmed);
    vetoes.push(trimmed);
  };

  for (const span of item.spans) {
    const agentLower = (span.agent ?? "").toLowerCase();
    const verdictLower = (span.verdict ?? "").toLowerCase();
    const isGateAgent =
      agentLower === "gates" ||
      agentLower === "probe" ||
      agentLower === "guard_input" ||
      agentLower.startsWith("guard");

    if (isGateAgent && (verdictLower === "fail" || verdictLower === "block" || verdictLower === "reject")) {
      const detail = span.explanation ?? span.verdict ?? "fail";
      addVeto(`${span.name}: ${detail}`);
    }
    if (span.blindnessCheck === "fail") {
      addVeto(`G2 blindness (${span.agent}): fail`);
    }
  }

  if (item.gateReport) {
    for (const check of item.gateReport.checks) {
      if (check.status === "fail") {
        addVeto(`${check.name}: ${check.detail ?? "fail"}`);
      }
    }
  }

  if (item.gatesPassed === false && vetoes.length === 0) {
    addVeto(item.explanation ? `gates failed: ${item.explanation}` : "gatesPassed=false");
  }

  if (item.policyRule === "P1") {
    const hasP1Already = vetoes.some((v) => v.includes("P1"));
    if (!hasP1Already) {
      addVeto(`P1: ${item.explanation ?? "early contract/synthesis or gate veto"}`);
    }
  }

  return vetoes;
}

function formatJudgeVerdict(item: OrchestratedItem): string {
  const judgeSpans = item.spans.filter((s) => {
    const a = (s.agent ?? "").toLowerCase();
    return a === "judge" || (s.stage === "Judge" && !a.startsWith("judge_panel"));
  });
  const panelMemberSpans = item.spans.filter((s) =>
    (s.agent ?? "").toLowerCase().startsWith("judge_panel")
  );
  const panelSpan = item.spans.find((s) => (s.agent ?? "").toLowerCase() === "panel");

  const inputsVerdict =
    typeof item.inputsUsed?.verdict === "string"
      ? item.inputsUsed.verdict
      : typeof item.inputsUsed?.judgeVerdict === "string"
        ? item.inputsUsed.judgeVerdict
        : null;

  let base: string;
  if (judgeSpans.length > 0) {
    const lastJudge = judgeSpans[judgeSpans.length - 1];
    const verdict = lastJudge.verdict ?? item.judgeSummary?.verdict ?? inputsVerdict ?? "skipped";
    const provider = lastJudge.provider ?? item.judgeSummary?.provider ?? "—";
    const model = lastJudge.model ?? item.judgeSummary?.model ?? "—";
    base = `${verdict} (${provider} · ${model})`;
  } else if (item.judgeSummary) {
    base = `${item.judgeSummary.verdict} (${item.judgeSummary.provider ?? "—"} · ${item.judgeSummary.model ?? "—"})`;
  } else {
    base = "skipped";
  }

  if (panelSpan || panelMemberSpans.length > 0) {
    const rawVotes = Array.isArray(item.inputsUsed?.panel)
      ? item.inputsUsed.panel.map((v) => String(v))
      : Array.isArray(panelSpan?.inputsUsed?.panel)
        ? (panelSpan.inputsUsed.panel as unknown[]).map((v) => String(v))
        : panelMemberSpans.map((s) => s.verdict ?? "uncertain");

    if (rawVotes.length > 0) {
      return `${base} + panel [${rawVotes.join(", ")}]`;
    }
    return `${base} + panel`;
  }

  return base;
}

export function summarizeLedgerGovernance(
  ledger: OrchestratedLedger,
  cards: AgentCardSummary[]
): RunGovernanceSummary[] {
  const cardByLower = new Map<string, string>();
  for (const card of cards) {
    cardByLower.set(card.name.toLowerCase(), card.name);
  }

  return ledger.items.map((item) => {
    const usedCards: string[] = [];
    const seenCards = new Set<string>();
    for (const span of item.spans) {
      for (const cardName of resolveCardNamesForSpan(span, cards, cardByLower)) {
        if (!seenCards.has(cardName)) {
          seenCards.add(cardName);
          usedCards.push(cardName);
        }
      }
    }

    const lastOrchestrator = [...item.spans]
      .reverse()
      .find(
        (s) =>
          (s.agent ?? "").toLowerCase() === "orchestrator" || s.stage === "Policy"
      );

    const policyRule = item.policyRule ?? lastOrchestrator?.policyRule ?? null;
    const policyMode: EnforcementMode | null =
      item.policyMode ??
      lastOrchestrator?.mode ??
      (policyRule && ledger.modes?.[policyRule] ? ledger.modes[policyRule] : null);
    const policyDecision =
      item.decision || lastOrchestrator?.decision || lastOrchestrator?.verdict || item.status || "unknown";
    const policyExplanation =
      item.explanation ?? lastOrchestrator?.explanation ?? NOT_RECORDED_TEXT;
    const wouldHave = item.wouldHave ?? lastOrchestrator?.wouldHave ?? null;

    return {
      runId: ledger.runId,
      itemId: item.itemId,
      slug: item.slug ?? null,
      title: item.title ?? null,
      routerDecision: formatRouterDecision(item),
      specialistCardsUsed: usedCards,
      gateVetoes: collectGateVetoes(item),
      judgeVerdict: formatJudgeVerdict(item),
      policyRule,
      policyMode,
      policyDecision,
      policyExplanation,
      wouldHave,
      hashChainOk: ledger.hashVerified ?? null,
      headHash: ledger.headHash ?? null,
      modesSha256: ledger.modesSha256 ?? null,
      eventCount: item.spans.length,
    };
  });
}
