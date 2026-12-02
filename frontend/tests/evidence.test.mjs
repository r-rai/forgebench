import assert from "node:assert/strict";
import test from "node:test";
import { CONTAMINATION, DIFFICULTY, ORTHOGONALITY } from "../src/lib/evidenceSnapshot.ts";
import { SEED_TASK_FILES } from "../src/lib/seedSnapshot.ts";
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

test("orthogonality grid is N x (N+1) with a fully passing diagonal", () => {
  const n = ORTHOGONALITY.tasks.length;
  assert.equal(ORTHOGONALITY.cells.length, n * (n + 1));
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
