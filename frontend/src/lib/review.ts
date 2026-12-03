// Human review queue (add-on #8): accept/reject decisions with a reason code.
// Decisions live in the browser only (localStorage) and are exported as review.json,
// so this works on the hosted replay with no server writes. Schema: docs/REVIEW-SCHEMA.md.

import type { DeterministicGateReport } from "./orchestrationTypes.ts";

export const REVIEW_SCHEMA = "forgebench.review/v1";
export const REVIEW_STORAGE_KEY = "forgebench.review.v1";
export const ESCALATION_STORAGE_KEY = "forgebench.review.escalations.v1";
export const MAX_CLARIFICATION_LENGTH = 280;

export const ESCALATION_DECISIONS = ["accept", "reject", "reroute", "clarify"] as const;
export type EscalationDecisionKind = (typeof ESCALATION_DECISIONS)[number];

export const REROUTE_TYPES = ["feature", "bugfix", "refactor"] as const;
export type RerouteType = (typeof REROUTE_TYPES)[number];

export type ReviewDecisionKind = "accept" | "reject";

export const ACCEPT_REASONS = ["meets_bar", "accept_with_edits"] as const;
export const REJECT_REASONS = [
  "underspecified",
  "too_easy",
  "too_hard_format_only",
  "duplicate_behavior",
  "leaks_solution",
  "flaky_or_brittle_tests",
  "upstream_contaminated",
  "other",
] as const;

export type ReasonCode = (typeof ACCEPT_REASONS)[number] | (typeof REJECT_REASONS)[number];

export const REASON_LABELS: Record<ReasonCode, string> = {
  meets_bar: "Meets the bar",
  accept_with_edits: "Accept with minor edits",
  underspecified: "Instruction underspecified",
  too_easy: "Too easy",
  too_hard_format_only: "Hard only because of format",
  duplicate_behavior: "Duplicates another task",
  leaks_solution: "Instruction leaks the solution",
  flaky_or_brittle_tests: "Flaky or brittle tests",
  upstream_contaminated: "Already discussed upstream",
  other: "Other (see note)",
};

export interface ReviewDecision {
  slug: string;
  taskId: string;
  decision: ReviewDecisionKind;
  reasonCode: ReasonCode;
  note: string;
  decidedAt: string;
}

export interface EscalationDecision {
  escalationId: string;
  itemId: string;
  reason: string;
  decision: EscalationDecisionKind;
  rerouteType?: RerouteType;
  clarification?: string;
  note: string;
  decidedAt: string;
}

export interface ReviewExport {
  schema: typeof REVIEW_SCHEMA;
  exportedAt: string;
  baseCommit: string;
  decisions: ReviewDecision[];
  escalations?: EscalationDecision[];
}

/** The subset of the Web Storage API we use (lets tests pass an in-memory store). */
export interface KeyValueStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export function reasonsFor(decision: ReviewDecisionKind): readonly ReasonCode[] {
  return decision === "accept" ? ACCEPT_REASONS : REJECT_REASONS;
}

export function isValidDecision(value: unknown): value is ReviewDecision {
  if (!value || typeof value !== "object") return false;
  const d = value as Record<string, unknown>;
  if (d.decision !== "accept" && d.decision !== "reject") return false;
  return (
    typeof d.slug === "string" &&
    d.slug.length > 0 &&
    typeof d.taskId === "string" &&
    typeof d.note === "string" &&
    typeof d.decidedAt === "string" &&
    (reasonsFor(d.decision) as readonly unknown[]).includes(d.reasonCode)
  );
}

/** Decisions keyed by slug; malformed or foreign storage content is ignored. */
export function loadReviews(store: KeyValueStore | null): Record<string, ReviewDecision> {
  if (!store) return {};
  try {
    const raw = store.getItem(REVIEW_STORAGE_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return {};
    const out: Record<string, ReviewDecision> = {};
    for (const value of Object.values(parsed as Record<string, unknown>)) {
      if (isValidDecision(value)) out[value.slug] = value;
    }
    return out;
  } catch {
    return {};
  }
}

export function saveReviews(store: KeyValueStore | null, reviews: Record<string, ReviewDecision>): void {
  if (!store) return;
  try {
    store.setItem(REVIEW_STORAGE_KEY, JSON.stringify(reviews));
  } catch {
    // Quota or privacy mode: decisions stay in memory for this session.
  }
}

export function recordDecision(
  reviews: Record<string, ReviewDecision>,
  input: Omit<ReviewDecision, "decidedAt">,
  now: Date = new Date()
): Record<string, ReviewDecision> {
  const decision: ReviewDecision = { ...input, note: input.note.trim(), decidedAt: now.toISOString() };
  if (!isValidDecision(decision)) {
    throw new Error(`invalid review decision for ${input.slug}: ${input.decision}/${input.reasonCode}`);
  }
  return { ...reviews, [input.slug]: decision };
}

export function clearDecision(
  reviews: Record<string, ReviewDecision>,
  slug: string
): Record<string, ReviewDecision> {
  const next = { ...reviews };
  delete next[slug];
  return next;
}

export function buildReviewExport(
  reviews: Record<string, ReviewDecision>,
  baseCommit: string,
  now: Date = new Date(),
  escalations?: Record<string, EscalationDecision>
): ReviewExport {
  const payload: ReviewExport = {
    schema: REVIEW_SCHEMA,
    exportedAt: now.toISOString(),
    baseCommit,
    decisions: Object.values(reviews).sort((a, b) => a.slug.localeCompare(b.slug)),
  };
  if (escalations !== undefined) {
    payload.escalations = Object.values(escalations).sort((a, b) =>
      a.escalationId.localeCompare(b.escalationId)
    );
  }
  return payload;
}

export function canAcceptEscalation(
  gateReport: DeterministicGateReport | null | undefined
): boolean {
  if (!gateReport) return false;
  if (!gateReport.overallPass) return false;
  return !gateReport.checks.some((check) => check.status === "fail");
}

export function isValidEscalationDecision(value: unknown): value is EscalationDecision {
  if (!value || typeof value !== "object") return false;
  const d = value as Record<string, unknown>;
  if (typeof d.escalationId !== "string" || d.escalationId.length === 0) return false;
  if (typeof d.itemId !== "string" || d.itemId.length === 0) return false;
  if (typeof d.reason !== "string" || d.reason.length === 0) return false;
  if (!(ESCALATION_DECISIONS as readonly unknown[]).includes(d.decision)) return false;
  if (typeof d.note !== "string" || typeof d.decidedAt !== "string") return false;

  if (d.decision === "reroute") {
    if (!(REROUTE_TYPES as readonly unknown[]).includes(d.rerouteType)) return false;
  } else if (d.rerouteType !== undefined) {
    return false;
  }

  if (d.decision === "clarify") {
    if (
      typeof d.clarification !== "string" ||
      d.clarification.length === 0 ||
      d.clarification.length > MAX_CLARIFICATION_LENGTH
    ) {
      return false;
    }
  } else if (d.clarification !== undefined) {
    if (
      typeof d.clarification !== "string" ||
      d.clarification.length > MAX_CLARIFICATION_LENGTH
    ) {
      return false;
    }
  }

  return true;
}

export function loadEscalationDecisions(
  store: KeyValueStore | null
): Record<string, EscalationDecision> {
  if (!store) return {};
  try {
    const raw = store.getItem(ESCALATION_STORAGE_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return {};
    const out: Record<string, EscalationDecision> = {};
    for (const value of Object.values(parsed as Record<string, unknown>)) {
      if (isValidEscalationDecision(value)) out[value.escalationId] = value;
    }
    return out;
  } catch {
    return {};
  }
}

export function saveEscalationDecisions(
  store: KeyValueStore | null,
  escalations: Record<string, EscalationDecision>
): void {
  if (!store) return;
  try {
    store.setItem(ESCALATION_STORAGE_KEY, JSON.stringify(escalations));
  } catch {
    // Quota or privacy mode: escalation decisions stay in memory for this session.
  }
}

export interface RecordEscalationOptions {
  gateReport?: DeterministicGateReport | null;
  now?: Date;
}

export function recordEscalationDecision(
  escalations: Record<string, EscalationDecision>,
  input: Omit<EscalationDecision, "decidedAt">,
  options: RecordEscalationOptions = {}
): Record<string, EscalationDecision> {
  const now = options.now ?? new Date();
  if (input.decision === "accept" && options.gateReport !== undefined) {
    if (!canAcceptEscalation(options.gateReport)) {
      throw new Error(
        `P1 gate veto: cannot accept escalation ${input.escalationId} while a deterministic gate failed`
      );
    }
  }

  const trimmedClarification =
    input.clarification !== undefined ? input.clarification.trim() : undefined;

  if (
    trimmedClarification !== undefined &&
    trimmedClarification.length > MAX_CLARIFICATION_LENGTH
  ) {
    throw new Error(
      `clarification exceeds ${MAX_CLARIFICATION_LENGTH} characters (${trimmedClarification.length})`
    );
  }
  if (input.decision === "clarify" && (!trimmedClarification || trimmedClarification.length === 0)) {
    throw new Error("clarification is required when decision is clarify");
  }
  if (input.decision === "reroute" && !input.rerouteType) {
    throw new Error("rerouteType is required when decision is reroute");
  }

  const entry: EscalationDecision = {
    escalationId: input.escalationId,
    itemId: input.itemId,
    reason: input.reason,
    decision: input.decision,
    note: input.note.trim(),
    decidedAt: now.toISOString(),
    ...(input.decision === "reroute" ? { rerouteType: input.rerouteType } : {}),
    ...(input.decision === "clarify" ? { clarification: trimmedClarification } : {}),
  };

  if (!isValidEscalationDecision(entry)) {
    throw new Error(
      `invalid escalation decision for ${input.escalationId}: ${input.decision}`
    );
  }
  return { ...escalations, [entry.escalationId]: entry };
}

export function clearEscalationDecision(
  escalations: Record<string, EscalationDecision>,
  escalationId: string
): Record<string, EscalationDecision> {
  const next = { ...escalations };
  delete next[escalationId];
  return next;
}

export function downloadReviewJson(payload: ReviewExport, filename = "review.json"): void {
  const blob = new Blob([JSON.stringify(payload, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function browserStore(): KeyValueStore | null {
  try {
    return typeof window !== "undefined" && window.localStorage ? window.localStorage : null;
  } catch {
    return null;
  }
}
