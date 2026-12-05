import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Bot,
  ChevronDown,
  ChevronUp,
  EyeOff,
  FileLock2,
  Gavel,
  GitBranch,
  Lock,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  NOT_RECORDED_TEXT,
  SIMULATED_REPLAY_LEDGER,
  type EnforcementMode,
  type OrchestratedLedger,
} from "../lib/orchestrationTypes.ts";
import {
  summarizeLedgerGovernance,
  type AgentCardSummary,
  type RunGovernanceSummary,
} from "../lib/agentsPolicy.ts";

interface AgentsPolicyPanelProps {
  ledgers: OrchestratedLedger[];
  cards: AgentCardSummary[];
}

type CardRoleFilter = "all" | "router" | "specialist" | "judge" | "eval";

function pickDefaultRunId(ledgers: OrchestratedLedger[]): string {
  if (ledgers.length === 0) return SIMULATED_REPLAY_LEDGER.runId;
  const clickLedgers = ledgers.filter(
    (l) =>
      (l.profile ?? "").toLowerCase() === "click" ||
      (l.repo ?? "").toLowerCase() === "pallets/click"
  );
  const pool = clickLedgers.length > 0 ? clickLedgers : ledgers;
  let best = pool[pool.length - 1];
  let bestTime = best.recordedAt ? Date.parse(best.recordedAt) : Number.NEGATIVE_INFINITY;
  for (const ledger of pool) {
    const t = ledger.recordedAt ? Date.parse(ledger.recordedAt) : Number.NEGATIVE_INFINITY;
    if (!Number.isNaN(t) && t >= bestTime) {
      best = ledger;
      bestTime = t;
    }
  }
  return best.runId;
}

function sortPolicyRules(entries: Array<[string, EnforcementMode]>): Array<[string, EnforcementMode]> {
  return [...entries].sort(([a], [b]) => {
    const numA = Number.parseInt(a.replace(/\D+/g, ""), 10);
    const numB = Number.parseInt(b.replace(/\D+/g, ""), 10);
    if (!Number.isNaN(numA) && !Number.isNaN(numB) && numA !== numB) {
      return numA - numB;
    }
    return a.localeCompare(b);
  });
}

function modeBadgeClass(mode: EnforcementMode): string {
  if (mode === "enforce") {
    return "border-emerald-500/35 bg-emerald-500/10 text-emerald-200";
  }
  if (mode === "advisory") {
    return "border-amber-500/35 bg-amber-500/10 text-amber-200";
  }
  return "border-slate-700 bg-slate-900 text-slate-400";
}

function decisionBadgeClass(decision: string): string {
  const d = decision.toLowerCase();
  if (d === "accept" || d === "accepted" || d === "allow") {
    return "border-emerald-500/40 bg-emerald-500/15 text-emerald-200";
  }
  if (d === "reject" || d === "rejected" || d === "block") {
    return "border-rose-500/40 bg-rose-500/15 text-rose-200";
  }
  if (d === "escalate" || d === "panel" || d === "revise" || d === "reroute") {
    return "border-amber-500/40 bg-amber-500/15 text-amber-200";
  }
  return "border-slate-700 bg-slate-900 text-slate-300";
}

function cardMatchesRole(card: AgentCardSummary, role: CardRoleFilter): boolean {
  if (role === "all") return true;
  const n = card.name.toLowerCase();
  if (role === "router") return n.startsWith("router");
  if (role === "judge") return n.startsWith("judge") || n === "grounding_check";
  if (role === "specialist") {
    return n.startsWith("head") || n === "bugsmith";
  }
  return n === "candidate" || n.includes("solver");
}

function hashStatusText(summary: Pick<RunGovernanceSummary, "hashChainOk">): {
  label: string;
  toneClass: string;
} {
  if (summary.hashChainOk === true) {
    return {
      label: "chain ok",
      toneClass: "border-emerald-500/35 bg-emerald-500/10 text-emerald-200",
    };
  }
  if (summary.hashChainOk === false) {
    return {
      label: "chain failed",
      toneClass: "border-rose-500/35 bg-rose-500/10 text-rose-200",
    };
  }
  return {
    label: "unverified",
    toneClass: "border-amber-500/35 bg-amber-500/10 text-amber-200",
  };
}

export function AgentsPolicyPanel({ ledgers, cards }: AgentsPolicyPanelProps) {
  const ledgerOptions = useMemo<OrchestratedLedger[]>(() => {
    if (ledgers.length === 0) return [SIMULATED_REPLAY_LEDGER];
    const hasSim = ledgers.some((l) => l.runId === SIMULATED_REPLAY_LEDGER.runId);
    return hasSim ? ledgers : [...ledgers, SIMULATED_REPLAY_LEDGER];
  }, [ledgers]);

  const defaultRunId = useMemo(() => pickDefaultRunId(ledgers), [ledgers]);
  const [selectedRunId, setSelectedRunId] = useState<string>(defaultRunId);

  useEffect(() => {
    setSelectedRunId((curr) => {
      if (ledgerOptions.some((l) => l.runId === curr)) {
        if (ledgers.length > 0 && curr === SIMULATED_REPLAY_LEDGER.runId) {
          return defaultRunId;
        }
        return curr;
      }
      return defaultRunId;
    });
  }, [defaultRunId, ledgerOptions, ledgers.length]);

  const activeLedger = useMemo(
    () =>
      ledgerOptions.find((l) => l.runId === selectedRunId) ??
      ledgerOptions[0] ??
      SIMULATED_REPLAY_LEDGER,
    [ledgerOptions, selectedRunId]
  );

  const governanceRows = useMemo(
    () => summarizeLedgerGovernance(activeLedger, cards),
    [activeLedger, cards]
  );

  const modeEntries = useMemo(
    () =>
      activeLedger.modes
        ? sortPolicyRules(Object.entries(activeLedger.modes) as Array<[string, EnforcementMode]>)
        : [],
    [activeLedger.modes]
  );

  const [cardsExpanded, setCardsExpanded] = useState<boolean>(true);
  const [roleFilter, setRoleFilter] = useState<CardRoleFilter>("all");
  const [cardQuery, setCardQuery] = useState<string>("");

  const filteredCards = useMemo(() => {
    const q = cardQuery.trim().toLowerCase();
    return cards.filter((card) => {
      if (!cardMatchesRole(card, roleFilter)) return false;
      if (!q) return true;
      const haystack = [
        card.name,
        card.model,
        card.purpose,
        card.outOfScope,
        ...card.inputs,
        ...card.forbiddenInputs,
        ...card.writeScope,
        ...card.guards,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [cards, roleFilter, cardQuery]);

  const headerHashStatus = hashStatusText({
    hashChainOk: activeLedger.hashVerified ?? null,
  });

  return (
    <section
      aria-label="Agents and Policy Governance"
      className="rounded-2xl border border-indigo-500/25 bg-[#0b111d] p-4 sm:p-5"
    >
      {/* Panel Header + Ledger Selector + G11 Hash-Chain Badge */}
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
              <Scale className="h-4 w-4 shrink-0 text-indigo-400" />
              <span>Agents &amp; Policy Governance</span>
            </h2>
            {activeLedger.isSimulated ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-200">
                <Sparkles className="h-3 w-3" /> Simulated (--simulate)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-200">
                <ShieldCheck className="h-3 w-3" /> {activeLedger.profile ?? activeLedger.repo ?? "Recorded"}
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${headerHashStatus.toneClass}`}
            >
              <Lock className="h-3 w-3" />
              <span>
                G11 head {activeLedger.headHash ? activeLedger.headHash.slice(0, 12) : "none"} ·{" "}
                {headerHashStatus.label}
              </span>
            </span>
            {activeLedger.modesSha256 && (
              <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 font-mono text-[11px] text-slate-300">
                modes {activeLedger.modesSha256.slice(0, 12)}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400">
            Read-only G2 blindness boundaries, G7 write scopes, G8/G9 policy verdicts (P1–P15), and
            G11 hash-chain provenance across {cards.length} agent cards.
          </p>
        </div>

        <div className="flex flex-col gap-1 sm:flex-row sm:items-center">
          <label
            htmlFor="agents-policy-ledger-select"
            className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Ledger
          </label>
          <select
            id="agents-policy-ledger-select"
            value={activeLedger.runId}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="cursor-pointer rounded-lg border border-slate-700 bg-[#080d16] px-2.5 py-1.5 font-mono text-xs text-slate-200 focus:border-indigo-400 focus:outline-none"
          >
            {ledgerOptions.map((ledger) => (
              <option key={ledger.runId} value={ledger.runId}>
                {ledger.runId} · {ledger.profile ?? ledger.repo ?? "unknown"} (
                {ledger.items.length} items)
                {ledger.isSimulated ? " [simulate]" : ""}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* P1-P15 Active Enforcement Modes Strip */}
      <div className="mt-3 rounded-xl border border-slate-800/90 bg-[#080d16] p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Active Policy Modes (P1–P15)
          </span>
          <span className="font-mono text-[11px] text-slate-500">
            {activeLedger.recordedAt
              ? `recorded ${activeLedger.recordedAt}`
              : `recordedAt: ${NOT_RECORDED_TEXT}`}
          </span>
        </div>
        {modeEntries.length === 0 ? (
          <p className="font-mono text-xs text-slate-500">
            Policy mode map ({NOT_RECORDED_TEXT} on this ledger).
          </p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {modeEntries.map(([rule, mode]) => (
              <span
                key={rule}
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[11px] ${modeBadgeClass(
                  mode
                )}`}
              >
                <span className="font-bold">{rule}</span>
                <span className="opacity-85">{mode}</span>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Per-Item Run Governance Summary */}
      <div className="mt-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
            <Gavel className="h-3.5 w-3.5 text-indigo-400" />
            <span>Per-Item Governance Decisions ({governanceRows.length})</span>
          </h3>
          <span className="font-mono text-[11px] text-slate-500">
            run {activeLedger.runId}
          </span>
        </div>

        {governanceRows.length === 0 ? (
          <p className="rounded-xl border border-slate-800 bg-[#080d16] p-3 text-xs text-slate-400">
            No items recorded in this ledger ({NOT_RECORDED_TEXT}).
          </p>
        ) : (
          <div className="space-y-3">
            {governanceRows.map((row) => {
              const rowHash = hashStatusText(row);
              return (
                <article
                  key={`${row.runId}:${row.itemId}`}
                  className="rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 text-xs"
                >
                  {/* Item Headline */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-indigo-200">
                          {row.itemId}
                        </span>
                        {row.slug && (
                          <span className="truncate font-mono text-[11px] text-cyan-300">
                            {row.slug}
                          </span>
                        )}
                        <span className="rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                          {row.eventCount} spans
                        </span>
                      </div>
                      {row.title && (
                        <p className="mt-0.5 break-words text-xs font-medium text-slate-200">
                          {row.title}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {row.policyRule && (
                        <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-0.5 font-mono text-[11px] font-bold text-indigo-200">
                          {row.policyRule}
                          {row.policyMode ? ` · ${row.policyMode}` : ""}
                        </span>
                      )}
                      <span
                        className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${decisionBadgeClass(
                          row.policyDecision
                        )}`}
                      >
                        {row.policyDecision}
                      </span>
                    </div>
                  </div>

                  {/* 6 Required Governance Fields */}
                  <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                    {/* 1. Router decision */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Router Decision
                      </div>
                      <p className="mt-1 break-words font-mono text-[11px] text-cyan-200">
                        {row.routerDecision}
                      </p>
                    </div>

                    {/* 2. Specialist cards used */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Specialist Cards Used
                      </div>
                      {row.specialistCardsUsed.length === 0 ? (
                        <p className="mt-1 font-mono text-[11px] text-slate-500">none</p>
                      ) : (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {row.specialistCardsUsed.map((cardName) => (
                            <span
                              key={cardName}
                              className="rounded border border-violet-500/35 bg-violet-500/10 px-1.5 py-0.5 font-mono text-[10px] text-violet-200"
                            >
                              {cardName}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* 3. Gate vetoes */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Gate Vetoes
                      </div>
                      {row.gateVetoes.length === 0 ? (
                        <p className="mt-1 inline-flex items-center gap-1 font-mono text-[11px] text-emerald-300">
                          <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                          <span>None (gates clear)</span>
                        </p>
                      ) : (
                        <ul className="mt-1 space-y-1">
                          {row.gateVetoes.map((veto) => (
                            <li
                              key={veto}
                              className="flex items-start gap-1 break-words font-mono text-[11px] text-rose-200"
                            >
                              <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0 text-rose-400" />
                              <span>{veto}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    {/* 4. Judge verdict */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Judge Verdict
                      </div>
                      <p className="mt-1 break-words font-mono text-[11px] text-amber-200">
                        {row.judgeVerdict}
                      </p>
                    </div>

                    {/* 5. Policy rule fired + explanation + wouldHave */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Policy Rule &amp; Explanation
                      </div>
                      <p className="mt-1 break-words text-[11px] leading-relaxed text-slate-200">
                        <span className="mr-1.5 font-mono font-bold text-indigo-300">
                          [{row.policyRule ?? "n/a"}]
                        </span>
                        {row.policyExplanation}
                      </p>
                      {row.wouldHave && (
                        <p className="mt-1.5 inline-flex items-start gap-1 rounded border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-200">
                          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                          <span>wouldHave: {row.wouldHave}</span>
                        </p>
                      )}
                    </div>

                    {/* 6. Ledger hash-chain status */}
                    <div className="rounded-lg border border-slate-800/80 bg-[#0b111d] p-2.5">
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Ledger Hash-Chain (G11)
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
                        <span className={`rounded border px-1.5 py-0.5 ${rowHash.toneClass}`}>
                          {rowHash.label}
                        </span>
                        <span className="text-slate-300">
                          head {row.headHash ? row.headHash.slice(0, 12) : "none"}
                        </span>
                        {row.modesSha256 && (
                          <span className="text-slate-400">
                            modes {row.modesSha256.slice(0, 8)}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Collapsible / Filterable 12 Agent Cards Grid */}
      <div className="mt-5 border-t border-slate-800/80 pt-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <button
            type="button"
            onClick={() => setCardsExpanded((v) => !v)}
            aria-expanded={cardsExpanded}
            className="flex cursor-pointer items-center gap-2 text-left text-xs font-semibold uppercase tracking-wider text-slate-200 hover:text-indigo-200"
          >
            <Bot className="h-4 w-4 text-indigo-400" />
            <span>
              Agent Cards ({filteredCards.length}/{cards.length}) — G2 Blindness &amp; G7 Write
              Scopes
            </span>
            {cardsExpanded ? (
              <ChevronUp className="h-4 w-4 text-slate-400" />
            ) : (
              <ChevronDown className="h-4 w-4 text-slate-400" />
            )}
          </button>

          {cardsExpanded && (
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap items-center gap-1">
                {(["all", "router", "specialist", "judge", "eval"] as const).map((role) => (
                  <button
                    key={role}
                    type="button"
                    onClick={() => setRoleFilter(role)}
                    className={`cursor-pointer rounded-lg border px-2 py-1 font-mono text-[11px] capitalize transition ${
                      roleFilter === role
                        ? "border-indigo-500/60 bg-indigo-500/15 font-semibold text-indigo-200"
                        : "border-slate-800 bg-slate-900/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                    }`}
                  >
                    {role}
                  </button>
                ))}
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
                <input
                  type="search"
                  value={cardQuery}
                  onChange={(e) => setCardQuery(e.target.value)}
                  placeholder="Filter cards..."
                  aria-label="Filter agent cards"
                  className="w-44 rounded-lg border border-slate-800 bg-[#080d16] py-1 pl-8 pr-2.5 font-mono text-[11px] text-slate-200 placeholder:text-slate-500 focus:border-indigo-400 focus:outline-none"
                />
              </div>
            </div>
          )}
        </div>

        {cardsExpanded && (
          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {filteredCards.length === 0 ? (
              <p className="col-span-full rounded-xl border border-slate-800 bg-[#080d16] p-3 text-xs text-slate-400">
                No agent cards match the current filter.
              </p>
            ) : (
              filteredCards.map((card) => {
                const limitEntries = Object.entries(card.limits ?? {});
                return (
                  <article
                    key={card.name}
                    className="flex flex-col rounded-xl border border-slate-800/90 bg-[#080d16] p-3.5 text-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800/80 pb-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-slate-100">
                            {card.name}
                          </span>
                          <span className="font-mono text-[10px] text-slate-500">
                            v{card.version}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                          <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-1.5 py-0.5 text-cyan-200">
                            {card.model}
                          </span>
                          {card.temperature !== null && (
                            <span className="rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 text-slate-400">
                              temp={card.temperature}
                            </span>
                          )}
                          {card.reasoningEffort && (
                            <span className="rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 text-slate-400">
                              effort={card.reasoningEffort}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <p className="mt-2 break-words text-[11px] leading-relaxed text-slate-200">
                      {card.purpose}
                    </p>
                    {card.outOfScope && (
                      <p className="mt-1 break-words text-[10px] text-slate-400">
                        <span className="font-semibold text-slate-300">Out of scope: </span>
                        {card.outOfScope}
                      </p>
                    )}

                    {/* G2 Inputs vs Forbidden Inputs */}
                    <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-2.5">
                      <div>
                        <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-300/90">
                          Allowed Inputs ({card.inputs.length})
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {card.inputs.map((inp) => (
                            <span
                              key={inp}
                              className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200"
                            >
                              {inp}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div>
                        <div className="flex items-center gap-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-rose-300/90">
                          <EyeOff className="h-3 w-3 shrink-0" />
                          <span>G2 Forbidden Inputs ({card.forbiddenInputs.length})</span>
                        </div>
                        {card.forbiddenInputs.length === 0 ? (
                          <span className="mt-1 inline-block font-mono text-[10px] text-slate-500">
                            none
                          </span>
                        ) : (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {card.forbiddenInputs.map((f) => (
                              <span
                                key={f}
                                className="rounded border border-rose-500/30 bg-rose-500/10 px-1.5 py-0.5 font-mono text-[10px] text-rose-200"
                              >
                                {f}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* G7 Write Scope + Guards + Limits */}
                    <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-2.5">
                      <div>
                        <div className="flex items-center gap-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                          <FileLock2 className="h-3 w-3 shrink-0 text-violet-400" />
                          <span>G7 Write Scope</span>
                        </div>
                        {card.writeScope.length === 0 ? (
                          <span className="mt-1 inline-block rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                            read-only (no writes)
                          </span>
                        ) : (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {card.writeScope.map((scope) => (
                              <span
                                key={scope}
                                className="rounded border border-violet-500/35 bg-violet-500/10 px-1.5 py-0.5 font-mono text-[10px] text-violet-200"
                              >
                                {scope}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1">
                          {card.guards.map((g) => (
                            <span
                              key={g}
                              className="rounded border border-indigo-500/35 bg-indigo-500/10 px-1.5 py-0.5 font-mono text-[10px] text-indigo-200"
                            >
                              {g}
                            </span>
                          ))}
                        </div>
                        {limitEntries.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 font-mono text-[10px] text-slate-400">
                            <GitBranch className="h-3 w-3 text-slate-500" />
                            {limitEntries.map(([k, v]) => (
                              <span key={k}>
                                {k}={String(v)}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        )}
      </div>
    </section>
  );
}
