import type {
  EvalRunResponse,
  GenerateTaskResponse,
  HealthResponse,
  TaskPackageDetail,
  TaskPackageSummary,
  TasksListResponse,
  VariationDimension,
  VariationMetrics,
} from "./contracts.ts";
import { SEED_RECORDED_EVALS, SEED_TASK_DETAILS } from "./seedSnapshot.ts";

export const PINNED_REPO = "pallets/click";
export const PINNED_RELEASE = "8.5.1";
export const PINNED_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1";
export const PINNED_SHORT_COMMIT = "cf19179";
export const PINNED_HARBOR_VERSION = "0.25.0";

const REPO_RELEASES: Record<string, string> = {
  "pallets/click": "8.5.1",
  "marshmallow-code/marshmallow": "4.4.0",
};

const BASE_COMMIT_REPOS: Record<string, string> = {
  "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1": "pallets/click",
  "a38b7f6842042e65fd1a485ed152ca99f87880c0": "marshmallow-code/marshmallow",
};

export function taskRepoSlug(
  taskOrSlug: { slug: string; repo?: string; baseCommit?: string; taskToml?: string } | string
): string {
  if (typeof taskOrSlug === "string") {
    return taskOrSlug.startsWith("marshmallow-") ? "marshmallow-code/marshmallow" : "pallets/click";
  }
  if (taskOrSlug.repo) {
    return taskOrSlug.repo;
  }
  if (taskOrSlug.taskToml) {
    const m = /^repo\s*=\s*"([^"]+)"/m.exec(taskOrSlug.taskToml);
    if (m?.[1]) {
      const parts = m[1].replace(/\/+$/, "").replace(/\.git$/, "").split("/");
      if (parts.length >= 2) {
        return `${parts[parts.length - 2]}/${parts[parts.length - 1]}`;
      }
    }
  }
  if (taskOrSlug.baseCommit && BASE_COMMIT_REPOS[taskOrSlug.baseCommit]) {
    return BASE_COMMIT_REPOS[taskOrSlug.baseCommit];
  }
  return taskOrSlug.slug.startsWith("marshmallow-")
    ? "marshmallow-code/marshmallow"
    : "pallets/click";
}

export function taskRepoShort(
  taskOrSlug: { slug: string; repo?: string; taskToml?: string } | string
): string {
  const full = taskRepoSlug(taskOrSlug);
  const parts = full.split("/");
  return parts[parts.length - 1] || full;
}

export function taskReleaseLabel(repoSlug: string): string {
  const tag = REPO_RELEASES[repoSlug];
  return tag ? `${repoSlug}@${tag}` : repoSlug;
}

export interface DimensionMetadata {
  dimension: VariationDimension;
  label: string;
  subsystem: string;
  modules: string[];
  summary: string;
}

export const DIMENSION_META: Record<VariationDimension, DimensionMetadata> = {
  constraints: {
    dimension: "constraints",
    label: "Constraints",
    subsystem: "Core & Decorators",
    modules: ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    summary: "Option/argument relationship rules, value-source predicates and parse-time validation in Command/Context.",
  },
  param_types: {
    dimension: "param_types",
    label: "Param Types",
    subsystem: "Types & Shell Completion",
    modules: ["src/click/types.py", "src/click/__init__.py"],
    summary: "Custom ParamType conversion, normalization, metavars, self.fail() errors and shell completion.",
  },
  formatting: {
    dimension: "formatting",
    label: "Formatting",
    subsystem: "HelpFormatter & Options",
    modules: ["src/click/formatting.py", "src/click/core.py"],
    summary: "HelpFormatter primitives and option/command help layout: sections, wrapping, alignment.",
  },
  lifecycle: {
    dimension: "lifecycle",
    label: "Lifecycle",
    subsystem: "Command Invocation",
    modules: ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    summary: "Command invocation lifecycle: setup/teardown hooks, exception and exit interception.",
  },
  testing: {
    dimension: "testing",
    label: "Testing",
    subsystem: "CliRunner & Result",
    modules: ["src/click/testing.py"],
    summary: "CliRunner invocation utilities, Result inspection, environment/stream capture and recording.",
  },
};

export const ALL_DIMENSIONS: VariationDimension[] = [
  "constraints",
  "param_types",
  "formatting",
  "lifecycle",
  "testing",
];

export interface PipelineStageDefinition {
  id: string;
  index: number;
  label: string;
  detail: string;
}

export const PIPELINE_STAGES: PipelineStageDefinition[] = [
  {
    id: "ast_cartography",
    index: 1,
    label: "1. AST Cartography",
    detail: "Scanning click@8.5.1 AST extension points and upstream main non-existence.",
  },
  {
    id: "contract_novelty",
    index: 2,
    label: "2. Contract & Novelty Lock",
    detail: "Locking FeatureContract IR and pairwise AST Jaccard novelty threshold.",
  },
  {
    id: "dual_head_synthesis",
    index: 3,
    label: "3. Blind Dual-Head Synthesis",
    detail: "feature.patch (Head A) and F2P tests (Head B) kept decoupled; replay loads the recorded factory output.",
  },
  {
    id: "worktree_mutant_proof",
    index: 4,
    label: "4. Worktree + Mutation Score",
    detail: "Verifying P2P SHA-256 lock and scoring killed/total AST mutants of the oracle patch.",
  },
  {
    id: "harbor_seal",
    index: 5,
    label: "5. Harbor v0.25 Seal",
    detail: "Running harbor lint plus Docker -a nop (0.0) and -a oracle (1.0) seal.",
  },
];

// Task data and MiniMax scores come ONLY from the CLI-verified seed (see seedSnapshot.ts).
export const FALLBACK_TASK_DETAILS: Record<string, TaskPackageDetail> = SEED_TASK_DETAILS;

export function getRecordedMinimaxReward(taskId: string): number | null {
  return SEED_RECORDED_EVALS[taskId]?.minimaxReward ?? null;
}

export function toTaskSummary(
  detail: TaskPackageDetail,
  minimaxReward: number | null = getRecordedMinimaxReward(detail.taskId)
): TaskPackageSummary {
  return {
    taskId: detail.taskId,
    slug: detail.slug,
    title: detail.title,
    dimension: detail.dimension,
    targetModules: detail.targetModules,
    baseCommit: detail.baseCommit,
    nopReward: detail.validation.nopReward,
    oracleReward: detail.validation.oracleReward,
    mutantsKilled: detail.validation.mutantsKilled,
    mutantsTotal: detail.validation.mutantsTotal,
    noveltyScore: detail.validation.noveltyScore,
    minimaxReward,
    taskType: detail.taskType ?? null,
    instructionStyle: detail.instructionStyle ?? null,
  };
}

const DIMENSION_RANK: Record<VariationDimension, number> = {
  constraints: 0,
  param_types: 1,
  formatting: 2,
  lifecycle: 3,
  testing: 4,
};

export const FALLBACK_TASK_SUMMARIES: TaskPackageSummary[] = Object.values(FALLBACK_TASK_DETAILS)
  .sort(
    (a, b) =>
      (DIMENSION_RANK[a.dimension] ?? 99) - (DIMENSION_RANK[b.dimension] ?? 99) ||
      a.slug.localeCompare(b.slug)
  )
  .map((detail) => toTaskSummary(detail));

export function buildVariationMetrics(tasks: TaskPackageSummary[]): VariationMetrics {
  const seenDims = new Set<VariationDimension>();
  for (const t of tasks) {
    seenDims.add(t.dimension);
  }
  const n = Math.max(tasks.length, 1);
  const avgNoveltyScore = Number(
    (tasks.reduce((acc, t) => acc + t.noveltyScore, 0) / n).toFixed(3)
  );
  const avgMutantKillRate = Number(
    (
      tasks.reduce((acc, t) => acc + t.mutantsKilled / Math.max(t.mutantsTotal, 1), 0) / n
    ).toFixed(3)
  );
  const oraclePassRate = Number(
    (tasks.reduce((acc, t) => acc + t.oracleReward, 0) / n).toFixed(3)
  );
  return {
    dimensionsCovered: Array.from(seenDims),
    totalTasks: tasks.length,
    avgNoveltyScore,
    avgMutantKillRate,
    oraclePassRate,
  };
}

export const FALLBACK_HEALTH: HealthResponse = {
  status: "ok",
  repo: PINNED_REPO,
  baseCommit: PINNED_BASE_COMMIT,
  minimaxConfigured: false,
  harborVersion: PINNED_HARBOR_VERSION,
  repos: ["pallets/click", "marshmallow-code/marshmallow"],
};

export function getFallbackTasksResponse(latencyMs = 14): TasksListResponse {
  return {
    tasks: FALLBACK_TASK_SUMMARIES,
    variationMatrix: buildVariationMetrics(FALLBACK_TASK_SUMMARIES),
    fallbackUsed: true,
    latencyMs,
  };
}

export function getFallbackTaskById(taskId: string): TaskPackageDetail {
  if (FALLBACK_TASK_DETAILS[taskId]) {
    return FALLBACK_TASK_DETAILS[taskId];
  }
  const bySlug = Object.values(FALLBACK_TASK_DETAILS).find((t) => t.slug === taskId);
  return bySlug ?? Object.values(FALLBACK_TASK_DETAILS)[0];
}

/** True when the package came out of the Head 0 + blind dual-head factory (task.toml `generated` tag). */
export function isGeneratedTask(detail: TaskPackageDetail): boolean {
  return /^tags\s*=\s*\[[^\]]*"generated"/m.test(detail.taskToml);
}

/** Same check by task id, against the CLI-verified seed (summaries carry no task.toml). */
export function isGeneratedTaskId(taskId: string): boolean {
  const detail = FALLBACK_TASK_DETAILS[taskId];
  return detail ? isGeneratedTask(detail) : false;
}

/** Model credited for a package: task.toml `model_used` for generated tasks, else the curated label. */
export function taskModelUsed(detail: TaskPackageDetail): string {
  if (!isGeneratedTask(detail)) return "curated-blueprint";
  return /^model_used\s*=\s*"([^"]+)"/m.exec(detail.taskToml)?.[1] ?? "MiniMax-M3";
}

export function getFallbackTaskByDimension(
  dimension: VariationDimension
): GenerateTaskResponse {
  // Same choice as backend/app/main.py::_pick_replay_task: the factory's own output first.
  const inDim = Object.values(FALLBACK_TASK_DETAILS).filter((t) => t.dimension === dimension);
  const match =
    inDim.find(isGeneratedTask) ?? inDim[0] ?? Object.values(FALLBACK_TASK_DETAILS)[0];
  return {
    task: match,
    validation: match.validation,
    latencyMs: 240,
    modelUsed: taskModelUsed(match),
    fallbackUsed: true,
  };
}

/**
 * Offline replay of a REAL recorded MiniMax run. Returns null when no run was recorded
 * for this task, so the UI shows "not evaluated" instead of an invented score.
 */
export function getFallbackEval(
  taskId: string,
  candidateModel = "MiniMax-M3.1-Flash"
): EvalRunResponse | null {
  const detail = getFallbackTaskById(taskId);
  const recorded = SEED_RECORDED_EVALS[detail.taskId];
  if (!recorded) {
    return null;
  }
  const f2pTotal = detail.validation.f2pTotal;
  const f2pPassed = recorded.evalF2pPassed ?? Math.round(recorded.minimaxReward * f2pTotal);
  return {
    taskId: detail.taskId,
    reward: recorded.minimaxReward,
    f2pPassed,
    f2pTotal,
    p2pPassed: recorded.minimaxReward > 0 ? detail.validation.p2pPassed : 0,
    p2pTotal: detail.validation.p2pTotal,
    patchDiff: recorded.candidatePatch,
    latencyMs: recorded.evalLatencyMs ?? 0,
    modelUsed: recorded.evalModel ?? candidateModel,
    fallbackUsed: true,
  };
}
