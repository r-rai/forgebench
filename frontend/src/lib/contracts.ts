/** Frozen frontend-backend contracts matching backend/app/schemas.py. */

export type VariationDimension =
  | "constraints"
  | "param_types"
  | "formatting"
  | "lifecycle"
  | "testing";

export interface HealthResponse {
  status: "ok";
  repo: string;
  baseCommit: string;
  minimaxConfigured: boolean;
  harborVersion: string;
  repos?: string[];
}

export interface MutantCheckResult {
  mutantId: string;
  mutationType: string;
  description: string;
  reward: number;
  killed: boolean;
}

export interface ValidationEvidence {
  harborLintPassed: boolean;
  nopReward: number;
  oracleReward: number;
  f2pPassed: number;
  f2pTotal: number;
  p2pPassed: number;
  p2pTotal: number;
  p2pSha256Verified: boolean;
  mutantsKilled: number;
  mutantsTotal: number;
  mutants: MutantCheckResult[];
  noveltyScore: number;
}

export interface TaskPackageSummary {
  taskId: string;
  slug: string;
  title: string;
  dimension: VariationDimension;
  targetModules: string[];
  baseCommit: string;
  nopReward: number;
  oracleReward: number;
  mutantsKilled: number;
  mutantsTotal: number;
  noveltyScore: number;
  minimaxReward: number | null;
  taskType?: string | null;
  instructionStyle?: string | null;
}

export interface TaskPackageDetail {
  taskId: string;
  slug: string;
  title: string;
  dimension: VariationDimension;
  targetModules: string[];
  baseCommit: string;
  instructionMd: string;
  taskToml: string;
  dockerfile: string;
  featurePatch: string;
  solveSh: string;
  testFeaturePy: string;
  testSh: string;
  failToPass: string[];
  passToPassCount: number;
  validation: ValidationEvidence;
  taskType?: string | null;
  instructionStyle?: string | null;
  basePatch?: string | null;
  bugSource?: string | null;
  bugClass?: string | null;
  refactorMetrics?: Record<string, number> | null;
}

export interface VariationMetrics {
  dimensionsCovered: VariationDimension[];
  totalTasks: number;
  avgNoveltyScore: number;
  avgMutantKillRate: number;
  oraclePassRate: number;
}

export interface TasksListResponse {
  tasks: TaskPackageSummary[];
  variationMatrix: VariationMetrics;
  fallbackUsed: boolean;
  latencyMs: number;
}

export interface GenerateTaskRequest {
  dimension: VariationDimension;
  demoMode?: boolean;
}

export interface GenerateTaskResponse {
  task: TaskPackageDetail;
  validation: ValidationEvidence;
  latencyMs: number;
  modelUsed: string;
  fallbackUsed: boolean;
}

export interface EvalRunRequest {
  taskId: string;
  candidateModel?: string;
  demoMode?: boolean;
}

export interface EvalRunResponse {
  taskId: string;
  reward: number;
  f2pPassed: number;
  f2pTotal: number;
  p2pPassed: number;
  p2pTotal: number;
  patchDiff: string;
  latencyMs: number;
  modelUsed: string;
  fallbackUsed: boolean;
}
