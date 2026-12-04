import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { SEED_RECORDED_EVALS } from "../src/lib/seedSnapshot.ts";
import {
  ALL_DIMENSIONS,
  FALLBACK_TASK_DETAILS,
  PINNED_BASE_COMMIT,
  getFallbackEval,
  getFallbackTaskByDimension,
  getFallbackTasksResponse,
  isGeneratedTask,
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
  assert.ok(res.tasks.length >= 5);
  assert.deepEqual(
    res.variationMatrix.dimensionsCovered.slice().sort(),
    ALL_DIMENSIONS.slice().sort()
  );

  for (const summary of res.tasks) {
    const isFeature = (summary.taskType ?? "feature") === "feature";
    assert.equal(summary.baseCommit.length, 40);
    assert.equal(summary.nopReward, 0);
    assert.equal(summary.oracleReward, 1);
    assert.ok(summary.mutantsKilled >= (isFeature ? 3 : 0));
    assert.ok(summary.mutantsTotal >= summary.mutantsKilled);
    assert.ok(summary.noveltyScore >= 0.5);

    const detail = FALLBACK_TASK_DETAILS[summary.taskId];
    assert.ok(detail, `Missing detail for ${summary.taskId}`);
    assert.ok(detail.failToPass.length >= (isFeature ? 4 : 2));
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
    assert.ok(tasksRes.tasks.length >= 5);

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

test("offline demo replay prefers the factory-generated task for a dimension", () => {
  for (const dim of ALL_DIMENSIONS) {
    const inDim = Object.values(FALLBACK_TASK_DETAILS).filter((t) => t.dimension === dim);
    const generated = inDim.find(isGeneratedTask);
    const res = getFallbackTaskByDimension(dim);
    assert.equal(res.fallbackUsed, true);
    if (generated) {
      assert.equal(res.task.slug, generated.slug);
      assert.notEqual(res.modelUsed, "curated-blueprint");
    } else {
      assert.equal(res.modelUsed, "curated-blueprint");
    }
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
    assert.ok(decodedSuite.includes(`${task.slug}/instruction.md`));
  }

  const evalFallback = getFallbackEval("click-duration-paramtype-02");
  if (SEED_RECORDED_EVALS["click-duration-paramtype-02"]) {
    assert.equal(evalFallback.f2pTotal, 6);
  } else {
    assert.equal(evalFallback, null);
  }
});

// --- Offline ZIP must equal the on-disk harbor_tasks/<slug>/ package (not just the seed map) ---
const HARBOR_TASKS_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
  "..",
  "harbor_tasks"
);
// Same skip rules as backend/app/main.py::_add_task_dir_to_zip.
const SKIP_PARTS = new Set(["__pycache__", ".pytest_cache", ".venv", "node_modules"]);

function walkPackage(dir, rel = "") {
  const out = new Map();
  for (const name of readdirSync(path.join(dir, rel))) {
    if (SKIP_PARTS.has(name) || name.endsWith(".pyc")) continue;
    const relPath = rel ? `${rel}/${name}` : name;
    const st = statSync(path.join(dir, relPath));
    if (st.isDirectory()) {
      for (const [k, v] of walkPackage(dir, relPath)) out.set(k, v);
    } else if (st.isFile()) {
      out.set(relPath, {
        bytes: readFileSync(path.join(dir, relPath)),
        executable: (st.mode & 0o111) !== 0,
      });
    }
  }
  return out;
}

/** Minimal reader for the STORE-only archives buildZipArchive writes. */
function readStoredZip(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const eocd = bytes.length - 22;
  assert.equal(view.getUint32(eocd, true), 0x06054b50, "missing EOCD");
  const count = view.getUint16(eocd + 10, true);
  let cursor = view.getUint32(eocd + 16, true);
  const entries = new Map();
  for (let i = 0; i < count; i++) {
    assert.equal(view.getUint32(cursor, true), 0x02014b50, "bad central header");
    const method = view.getUint16(cursor + 10, true);
    const size = view.getUint32(cursor + 20, true);
    const nameLen = view.getUint16(cursor + 28, true);
    const extraLen = view.getUint16(cursor + 30, true);
    const commentLen = view.getUint16(cursor + 32, true);
    const mode = view.getUint32(cursor + 38, true) >>> 16;
    const localOffset = view.getUint32(cursor + 42, true);
    const name = new TextDecoder().decode(bytes.subarray(cursor + 46, cursor + 46 + nameLen));
    assert.equal(method, 0);
    assert.equal(view.getUint32(localOffset, true), 0x04034b50, "bad local header");
    const dataStart =
      localOffset + 30 + view.getUint16(localOffset + 26, true) + view.getUint16(localOffset + 28, true);
    entries.set(name, { bytes: bytes.subarray(dataStart, dataStart + size), mode });
    cursor += 46 + nameLen + extraLen + commentLen;
  }
  return entries;
}

function assertZipMatchesDisk(entries, prefix, slug) {
  const disk = walkPackage(path.join(HARBOR_TASKS_DIR, slug));
  assert.ok(disk.has("tests/grade.py") && disk.has("tests/integrity.json"), `${slug} package incomplete on disk`);
  const zipped = [...entries.keys()]
    .filter((n) => n.startsWith(`${prefix}/`))
    .map((n) => n.slice(prefix.length + 1))
    .sort();
  assert.deepEqual(zipped, [...disk.keys()].sort(), `${slug}: offline ZIP file list differs from disk`);
  for (const [rel, file] of disk) {
    const entry = entries.get(`${prefix}/${rel}`);
    assert.ok(Buffer.from(entry.bytes).equals(file.bytes), `${slug}/${rel}: content differs from disk`);
    assert.equal(entry.mode, file.executable ? 0o100755 : 0o100644, `${slug}/${rel}: mode differs`);
  }
}

test("offline Harbor ZIP for every task is byte-identical to the on-disk harbor_tasks/<slug>/ package", () => {
  const tasks = Object.values(FALLBACK_TASK_DETAILS);
  assert.ok(tasks.length >= 5);
  for (const task of tasks) {
    assertZipMatchesDisk(readStoredZip(buildTaskZipBytes(task)), task.slug, task.slug);
  }
  const suite = readStoredZip(buildSuiteZipBytes(tasks));
  for (const task of tasks) {
    assertZipMatchesDisk(suite, task.slug, task.slug);
  }
  const p2p = JSON.parse(
    new TextDecoder().decode(
      readStoredZip(buildTaskZipBytes(tasks[0])).get(`${tasks[0].slug}/tests/pass_to_pass.json`).bytes
    )
  );
  assert.ok(Array.isArray(p2p) && p2p.length > 0, "pass_to_pass.json must be the list of P2P test files");
});

test("offline export refuses tasks without a bundled verified package", () => {
  const task = { ...Object.values(FALLBACK_TASK_DETAILS)[0], slug: "click-not-bundled" };
  assert.throws(() => buildTaskZipBytes(task), /No verified Harbor package/);
});
