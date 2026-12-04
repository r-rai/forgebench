import type { FactoryRun, FactoryRunEntry, FactoryStage } from "./evidenceSnapshot.ts";
import type { FactoryScorecard } from "./orchestrationTypes.ts";

export const STAGE_LABEL: Record<FactoryStage, string> = {
  contract: "Rejected at Head 0 contract gate",
  synthesis: "Rejected: a blind head failed",
  agreement: "Rejected: heads disagreed",
  seal: "Rejected at seal gate",
  escalated: "Escalated / not completed",
  accepted: "Accepted · Docker-sealed",
};

const NON_TERMINAL_RE = /:\s*(revise|escalate)\b/i;

export function entryStageLabel(
  entry: Pick<FactoryRunEntry, "stage" | "accepted" | "rejectionReason">
): string {
  if (!entry.accepted) {
    if (entry.stage === "escalated" || NON_TERMINAL_RE.test(entry.rejectionReason ?? "")) {
      return STAGE_LABEL.escalated;
    }
  }
  return STAGE_LABEL[entry.stage];
}

export interface LedgerHeadlineSummary {
  totalRuns: number;
  detailedRuns: number;
  proposedCount: number;
  acceptedCount: number;
  yieldRate: number;
  yieldPct: string;
  costPerAccepted: number;
  totalCostUsd: number;
}

export function computeLedgerHeadline(
  scorecard: FactoryScorecard | null,
  runs: FactoryRun[]
): LedgerHeadlineSummary {
  const detailedRuns = runs.length;
  const fallbackProposed = runs.reduce((s, r) => s + r.proposedCount, 0);
  const fallbackAccepted = runs.reduce((s, r) => s + r.acceptedCount, 0);
  const fallbackTotalCost = runs.reduce((s, r) => s + r.totalCostUsd, 0);

  const totalRuns = scorecard?.runCount ?? scorecard?.byRun?.length ?? detailedRuns;
  const proposedCount = scorecard?.proposedCount ?? fallbackProposed;
  const acceptedCount = scorecard?.acceptedCount ?? fallbackAccepted;
  const yieldRate =
    scorecard?.yield ?? (proposedCount > 0 ? acceptedCount / proposedCount : 0);
  const yieldPct = `${(yieldRate * 100).toFixed(2)}%`;
  const totalCostUsd = scorecard?.spendByProvider?.totalUsd ?? fallbackTotalCost;
  const costPerAccepted =
    scorecard?.costPerAccepted ??
    (acceptedCount > 0 ? totalCostUsd / acceptedCount : 0);

  return {
    totalRuns,
    detailedRuns,
    proposedCount,
    acceptedCount,
    yieldRate,
    yieldPct,
    costPerAccepted,
    totalCostUsd,
  };
}
