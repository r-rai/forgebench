import type { FactoryRunEntry, FactoryStage } from "./evidenceSnapshot.ts";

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
