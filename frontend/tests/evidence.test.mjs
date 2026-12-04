import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  CONTAMINATION,
  DIFFICULTY,
  FACTORY_RUN,
  FACTORY_RUNS,
  FACTORY_SCORECARD,
  ORTHOGONALITY,
  REPEATABILITY,
  VARIATION_MATRIX,
} from "../src/lib/evidenceSnapshot.ts";
import { FALLBACK_TASK_DETAILS, isGeneratedTask } from "../src/lib/fallbackData.ts";
import { computeLedgerHeadline, entryStageLabel } from "../src/lib/ledgerHeadline.ts";
import { SEED_TASK_FILES } from "../src/lib/seedFilesSnapshot.ts";
import {
  REVIEW_SCHEMA,
  REVIEW_STORAGE_KEY,
  buildReviewExport,
  clearDecision,
  loadReviews,
  reasonsFor,
  recordDecision,
  saveReviews,
} from "../src/lib/review.ts";

const SEED_SLUGS = Object.keys(SEED_TASK_FILES).sort();

function memoryStore() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    map,
  };
}

test("evidence snapshot covers every bundled seed task", () => {
  assert.ok(ORTHOGONALITY, "orthogonality evidence missing");
  assert.ok(DIFFICULTY, "difficulty evidence missing");
  assert.ok(CONTAMINATION, "contamination evidence missing");
  for (const slug of SEED_SLUGS) {
    assert.ok(ORTHOGONALITY.tasks.includes(slug), `orthogonality lacks ${slug}`);
    assert.ok(DIFFICULTY.bySlug[slug], `difficulty lacks ${slug}`);
    assert.ok(CONTAMINATION.bySlug[slug], `contamination lacks ${slug}`);
  }
});

test("orthogonality grid is N x (N+1) per repo with a fully passing diagonal", () => {
  const n = ORTHOGONALITY.tasks.length;
  const uniquePairs = new Set(ORTHOGONALITY.cells.map((c) => `${c.testsOf}::${c.patchOf ?? "base"}`));
  assert.equal(uniquePairs.size, ORTHOGONALITY.cells.length);
  assert.ok(ORTHOGONALITY.cells.length >= n * 2 && ORTHOGONALITY.cells.length <= n * (n + 1));
  for (const slug of ORTHOGONALITY.tasks) {
    const diag = ORTHOGONALITY.cells.find((c) => c.testsOf === slug && c.patchOf === slug);
    assert.ok(diag && diag.f2pTotal > 0 && diag.f2pPassed === diag.f2pTotal, `diagonal ${slug}`);
  }
  const off = ORTHOGONALITY.cells.filter((c) => c.patchOf !== null && c.patchOf !== c.testsOf);
  assert.equal(
    off.reduce((s, c) => s + c.f2pPassed, 0),
    ORTHOGONALITY.summary.offDiagonalTestsPassed
  );
});

test("difficulty labels carry the n=1 caveat", () => {
  assert.equal(DIFFICULTY.caveat, "indicative, n=1 per level");
  assert.ok(DIFFICULTY.byTaskType && DIFFICULTY.byTaskType.feature && DIFFICULTY.byTaskType.bugfix);
  assert.ok(VARIATION_MATRIX && VARIATION_MATRIX.totalTasks === SEED_SLUGS.length);
  for (const row of Object.values(DIFFICULTY.bySlug)) {
    assert.ok(row.label === null || ["reject", "hard", "medium", "easy"].includes(row.label));
  }
});

test("review queue persists valid decisions and ignores malformed storage", () => {
  const store = memoryStore();
  assert.deepEqual(loadReviews(store), {});
  store.setItem(REVIEW_STORAGE_KEY, "{not json");
  assert.deepEqual(loadReviews(store), {});
  store.setItem(REVIEW_STORAGE_KEY, JSON.stringify({ x: { slug: "x", decision: "maybe" } }));
  assert.deepEqual(loadReviews(store), {});

  const [first, second] = SEED_SLUGS;
  const now = new Date("2026-12-03T10:00:00Z");
  let reviews = recordDecision({}, { slug: first, taskId: `${first}-01`, decision: "accept", reasonCode: "meets_bar", note: "  clear spec " }, now);
  reviews = recordDecision(reviews, { slug: second, taskId: `${second}-01`, decision: "reject", reasonCode: "too_hard_format_only", note: "" }, now);
  saveReviews(store, reviews);
  const loaded = loadReviews(store);
  assert.deepEqual(loaded, reviews);
  assert.equal(loaded[first].note, "clear spec");
  assert.equal(loaded[first].decidedAt, now.toISOString());

  assert.throws(() =>
    recordDecision({}, { slug: first, taskId: "t", decision: "accept", reasonCode: "too_easy", note: "" })
  );
  assert.deepEqual(Object.keys(clearDecision(reviews, first)), [second]);
  assert.ok(reasonsFor("reject").includes("upstream_contaminated"));
});

test("review.json export matches docs/REVIEW-SCHEMA.md", () => {
  const now = new Date("2026-12-03T11:00:00Z");
  const [a, b] = SEED_SLUGS;
  let reviews = recordDecision({}, { slug: b, taskId: `${b}-01`, decision: "reject", reasonCode: "other", note: "n" }, now);
  reviews = recordDecision(reviews, { slug: a, taskId: `${a}-01`, decision: "accept", reasonCode: "meets_bar", note: "" }, now);
  const out = buildReviewExport(reviews, "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1", now);
  assert.equal(out.schema, REVIEW_SCHEMA);
  assert.equal(out.exportedAt, now.toISOString());
  assert.deepEqual(out.decisions.map((d) => d.slug), [a, b]);
  for (const d of out.decisions) {
    assert.deepEqual(Object.keys(d).sort(), ["decidedAt", "decision", "note", "reasonCode", "slug", "taskId"]);
  }
});

test("factory run ledger is consistent and every accepted task ships as a generated package", () => {
  assert.ok(FACTORY_RUN, "factoryRun ledger missing from seed/demo-data.json");
  assert.equal(FACTORY_RUN.entries.length, FACTORY_RUN.proposedCount);
  const accepted = FACTORY_RUN.entries.filter((e) => e.accepted);
  assert.equal(accepted.length, FACTORY_RUN.acceptedCount);
  for (const e of FACTORY_RUN.entries) {
    assert.equal(e.accepted, e.stage === "accepted");
    if (!e.accepted) assert.ok(e.rejectionReason, `entry #${e.index} has no rejection reason`);
  }
  for (const e of accepted) {
    assert.ok(SEED_TASK_FILES[e.slug], `accepted ${e.slug} missing from harbor_tasks/`);
    const detail = Object.values(FALLBACK_TASK_DETAILS).find((t) => t.slug === e.slug);
    assert.ok(detail && isGeneratedTask(detail), `${e.slug} is not tagged generated`);
    assert.equal(e.docker?.nopReward, 0);
    assert.equal(e.docker?.oracleReward, 1);
  }
});

test("multi-repo factory runs and repeatability snapshots are consistent", () => {
  assert.ok(FACTORY_RUNS.length >= 2, "expected multi-repo factoryRuns");
  for (const run of FACTORY_RUNS) {
    assert.equal(run.entries.length, run.proposedCount);
    const acc = run.entries.filter((e) => e.accepted);
    assert.equal(acc.length, run.acceptedCount);
    for (const e of acc) {
      assert.ok(SEED_TASK_FILES[e.slug], `accepted ${e.slug} missing from harbor_tasks/`);
      const detail = Object.values(FALLBACK_TASK_DETAILS).find((t) => t.slug === e.slug);
      assert.ok(detail && isGeneratedTask(detail), `${e.slug} is not tagged generated`);
    }
  }

  const droppedBugfixSlugs = [
    "click-context-object-propagation",
    "click-paragraph-wrap-indentation",
  ];
  for (const slug of droppedBugfixSlugs) {
    const entry = FACTORY_RUNS.flatMap((r) => r.entries).find((e) => e.slug === slug);
    assert.ok(entry, `expected ${slug} in FACTORY_RUNS`);
    assert.equal(entry.accepted, false);
    assert.equal(entry.stage, "escalated");
    assert.equal(entryStageLabel(entry), "Escalated / not completed");
  }

  assert.ok(REPEATABILITY, "repeatability snapshot missing");
  assert.equal(REPEATABILITY.summary.graderZeroVariance, true);
  assert.equal(REPEATABILITY.summary.packagingIdentical, true);
  assert.equal(REPEATABILITY.summary.matchesCommittedCurated, true);
  for (const slug of SEED_SLUGS) {
    assert.ok(REPEATABILITY.grader.bySlug[slug], `repeatability lacks ${slug}`);
  }
});

test("Factory Run Ledger headline matches factory-scorecard.json totals", () => {
  assert.ok(FACTORY_SCORECARD, "FACTORY_SCORECARD missing");
  const scorecardRaw = JSON.parse(
    fs.readFileSync(
      path.resolve(import.meta.dirname, "../../seed/evidence/factory-scorecard.json"),
      "utf-8"
    )
  );
  const headline = computeLedgerHeadline(FACTORY_SCORECARD, FACTORY_RUNS);
  assert.equal(headline.totalRuns, scorecardRaw.runCount);
  assert.equal(headline.totalRuns, 31);
  assert.equal(headline.detailedRuns, FACTORY_RUNS.length);
  assert.equal(headline.proposedCount, scorecardRaw.overall.counts.proposed);
  assert.equal(headline.acceptedCount, scorecardRaw.overall.counts.accepted);
  assert.equal(headline.yieldRate, scorecardRaw.overall.yield);
  assert.equal(headline.yieldPct, `${(scorecardRaw.overall.yield * 100).toFixed(2)}%`);
  assert.equal(headline.costPerAccepted, scorecardRaw.overall.costPerAccepted);
  assert.equal(headline.totalCostUsd, scorecardRaw.overall.spend.totalCostUsd);

  const ledgerTsx = fs.readFileSync(
    path.resolve(import.meta.dirname, "../src/components/FactoryRunLedger.tsx"),
    "utf-8"
  );
  assert.equal(ledgerTsx.includes("Every rejection is recorded across all"), false);
});
