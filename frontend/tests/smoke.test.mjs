import assert from "node:assert/strict";
import test from "node:test";
import { SEED_RECORDED_EVALS } from "../src/lib/seedSnapshot.ts";
import {
  ALL_DIMENSIONS,
  FALLBACK_TASK_DETAILS,
  PINNED_BASE_COMMIT,
  getFallbackEval,
  getFallbackTaskByDimension,
  getFallbackTasksResponse,
} from "../src/lib/fallbackData.ts";
import {
  REQUEST_TIMEOUT_MS,
  fetchHealth,
  fetchTasks,
  parseSseFrames,
  runEval,
  streamGenerateTask,
} from "../src/lib/api.ts";
import { buildSuiteZipBytes, buildTaskZipBytes } from "../src/lib/zipExport.ts";

test("fallback suite covers all 5 orthogonal click dimensions with Harbor 0.25.0 gates", () => {
  const res = getFallbackTasksResponse();
  assert.equal(res.fallbackUsed, true);
  assert.equal(res.tasks.length, 5);
  assert.deepEqual(
    res.variationMatrix.dimensionsCovered.slice().sort(),
    ALL_DIMENSIONS.slice().sort()
  );

  for (const summary of res.tasks) {
    assert.equal(summary.baseCommit, PINNED_BASE_COMMIT);
    assert.equal(summary.nopReward, 0);
    assert.equal(summary.oracleReward, 1);
    assert.ok(summary.mutantsKilled >= 3);
    assert.ok(summary.mutantsTotal >= summary.mutantsKilled);
    assert.ok(summary.noveltyScore >= 0.8);

    const detail = FALLBACK_TASK_DETAILS[summary.taskId];
    assert.ok(detail, `Missing detail for ${summary.taskId}`);
    assert.ok(detail.failToPass.length >= 4);
    assert.ok(detail.instructionMd.length > 50);
    assert.ok(detail.featurePatch.includes("diff --git"));
    assert.ok(detail.taskToml.includes('schema_version = "1.4"'));
  }
});

test("API client enforces 10000ms timeout constant and falls back cleanly offline", async () => {
  assert.equal(REQUEST_TIMEOUT_MS, 10_000);

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new Error("Simulated offline environment");
  };

  try {
    const healthRes = await fetchHealth();
    assert.equal(healthRes.fallbackUsed, true);
    assert.equal(healthRes.health.baseCommit, PINNED_BASE_COMMIT);

    const tasksRes = await fetchTasks();
    assert.equal(tasksRes.fallbackUsed, true);
    assert.equal(tasksRes.tasks.length, 5);

    const evalRes = await runEval({
      taskId: "click-mutex-option-groups-01",
      demoMode: true,
    });
    // Offline: only a real recorded MiniMax run may be replayed; otherwise null (no invented score).
    const recorded = SEED_RECORDED_EVALS["click-mutex-option-groups-01"];
    if (recorded) {
      assert.equal(evalRes.fallbackUsed, true);
      assert.equal(evalRes.reward, recorded.minimaxReward);
      assert.equal(evalRes.patchDiff, recorded.candidatePatch);
    } else {
      assert.equal(evalRes, null);
    }
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("SSE frame parser and streamGenerateTask emit immediate progressive stage feedback", async () => {
  const sampleSse =
    'event: stage\ndata: {"stageId":"ast_cartography","index":1,"status":"completed","elapsedMs":25}\n\n' +
    'event: result\ndata: {"task":{"taskId":"test"}}\n\n';
  const parsed = parseSseFrames(sampleSse);
  assert.equal(parsed.frames.length, 2);
  assert.equal(parsed.frames[0].event, "stage");
  assert.equal(parsed.frames[1].event, "result");
  assert.equal(parsed.rest, "");

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new Error("Simulated offline SSE fallback");
  };

  const stagesSeen = [];
  try {
    const result = await streamGenerateTask(
      { dimension: "param_types", demoMode: true },
      {
        onStage: (evt) => stagesSeen.push(evt),
      }
    );
    assert.equal(result.task.dimension, "param_types");
    assert.equal(result.fallbackUsed, true);
    assert.ok(stagesSeen.length >= 5);
    assert.equal(stagesSeen[0].index, 1);
    assert.ok(stagesSeen.some((s) => s.index === 5 && s.status === "completed"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("offline Harbor ZIP generator creates valid PKZIP archives for single task and suite", () => {
  const gen = getFallbackTaskByDimension("constraints");
  const singleZip = buildTaskZipBytes(gen.task);
  assert.equal(singleZip[0], 0x50);
  assert.equal(singleZip[1], 0x4b);
  assert.equal(singleZip[2], 0x03);
  assert.equal(singleZip[3], 0x04);

  const decodedSingle = new TextDecoder().decode(singleZip);
  assert.ok(decodedSingle.includes(`${gen.task.slug}/task.toml`));
  assert.ok(decodedSingle.includes(`${gen.task.slug}/solution/feature.patch`));
  assert.ok(decodedSingle.includes(`${gen.task.slug}/tests/fail_to_pass.json`));

  const suiteZip = buildSuiteZipBytes(Object.values(FALLBACK_TASK_DETAILS));
  const decodedSuite = new TextDecoder().decode(suiteZip);
  for (const task of Object.values(FALLBACK_TASK_DETAILS)) {
    assert.ok(decodedSuite.includes(`harbor_tasks/${task.slug}/instruction.md`));
  }

  const evalFallback = getFallbackEval("click-duration-paramtype-02");
  if (SEED_RECORDED_EVALS["click-duration-paramtype-02"]) {
    assert.equal(evalFallback.f2pTotal, 6);
  } else {
    assert.equal(evalFallback, null);
  }
});
