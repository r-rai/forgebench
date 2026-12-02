// Human review queue (add-on #8): accept/reject decisions with a reason code.
// Decisions live in the browser only (localStorage) and are exported as review.json,
// so this works on the hosted replay with no server writes. Schema: docs/REVIEW-SCHEMA.md.

export const REVIEW_SCHEMA = "forgebench.review/v1";
export const REVIEW_STORAGE_KEY = "forgebench.review.v1";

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

export interface ReviewExport {
  schema: typeof REVIEW_SCHEMA;
  exportedAt: string;
  baseCommit: string;
  decisions: ReviewDecision[];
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
  now: Date = new Date()
): ReviewExport {
  return {
    schema: REVIEW_SCHEMA,
    exportedAt: now.toISOString(),
    baseCommit,
    decisions: Object.values(reviews).sort((a, b) => a.slug.localeCompare(b.slug)),
  };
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
