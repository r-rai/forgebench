import { useState } from "react";
import {
  ArrowRight,
  Check,
  Code2,
  Copy,
  Download,
  FileCode,
  FileText,
  GitBranch,
  Lock,
  Terminal,
} from "lucide-react";
import type { TaskPackageDetail } from "../lib/contracts.ts";
import { taskReleaseLabel, taskRepoSlug } from "../lib/fallbackData.ts";
import { DiffCodeView } from "./DiffCodeView.tsx";

type ArtifactTabId =
  | "instruction"
  | "basepatch"
  | "patch"
  | "tests"
  | "f2p"
  | "toml"
  | "dockerfile"
  | "solve"
  | "testsh";

interface BeforeAfterInspectorProps {
  task: TaskPackageDetail;
  isExportingTask: boolean;
  onExportTask: (task: TaskPackageDetail) => void;
}

const BASE_ARTIFACT_TABS: { id: ArtifactTabId; label: string; shortLabel: string }[] = [
  { id: "instruction", label: "instruction.md", shortLabel: "instruction.md" },
  { id: "basepatch", label: "environment/base.patch", shortLabel: "base.patch" },
  { id: "patch", label: "solution/feature.patch", shortLabel: "feature.patch" },
  { id: "tests", label: "tests/test_feature.py", shortLabel: "test_feature.py" },
  { id: "f2p", label: "tests/fail_to_pass.json", shortLabel: "fail_to_pass.json" },
  { id: "toml", label: "task.toml", shortLabel: "task.toml" },
  { id: "dockerfile", label: "environment/Dockerfile", shortLabel: "Dockerfile" },
  { id: "solve", label: "solution/solve.sh", shortLabel: "solve.sh" },
  { id: "testsh", label: "tests/test.sh", shortLabel: "test.sh" },
];

export function BeforeAfterInspector({
  task,
  isExportingTask,
  onExportTask,
}: BeforeAfterInspectorProps) {
  const [activeTab, setActiveTab] = useState<ArtifactTabId>("patch");
  const [copiedTab, setCopiedTab] = useState<ArtifactTabId | null>(null);

  const shortCommit = task.baseCommit.slice(0, 7);
  const taskType = task.taskType || "feature";
  const instrStyle = task.instructionStyle || "technical";
  const isBugfix = taskType === "bugfix";
  const isRefactor = taskType === "refactor";
  const artifactTabs = BASE_ARTIFACT_TABS.filter(
    (tab) => tab.id !== "basepatch" || Boolean(task.basePatch)
  );
  const effectiveTab =
    activeTab === "basepatch" && !task.basePatch ? "patch" : activeTab;

  const getActiveContent = (): string => {
    switch (effectiveTab) {
      case "instruction":
        return task.instructionMd;
      case "basepatch":
        return task.basePatch ?? "";
      case "patch":
        return task.featurePatch;
      case "tests":
        return task.testFeaturePy;
      case "f2p":
        return JSON.stringify(
          {
            fail_to_pass: task.failToPass,
            pass_to_pass_count: task.passToPassCount,
            p2p_sha256_verified: task.validation.p2pSha256Verified,
          },
          null,
          2
        );
      case "toml":
        return task.taskToml;
      case "dockerfile":
        return task.dockerfile;
      case "solve":
        return task.solveSh;
      case "testsh":
        return task.testSh;
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(getActiveContent());
      setCopiedTab(effectiveTab);
      setTimeout(() => setCopiedTab(null), 1600);
    } catch {
      // Clipboard API unavailable in headless or non-HTTPS contexts.
    }
  };

  const activeMeta = artifactTabs.find((t) => t.id === effectiveTab) ?? artifactTabs[0];

  return (
    <section
      aria-label="Before and After Harbor Package Inspector"
      className="rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="mb-4 flex flex-col gap-3 border-b border-slate-800/80 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-300">
              {task.dimension}
            </span>
            <span
              className={`rounded-md border px-2 py-0.5 font-mono text-xs font-semibold ${
                isBugfix
                  ? "border-rose-500/40 bg-rose-500/15 text-rose-200"
                  : isRefactor
                    ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-200"
                    : "border-cyan-500/35 bg-cyan-500/10 text-cyan-200"
              }`}
            >
              {taskType}
            </span>
            <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-300">
              {instrStyle}
            </span>
            {isBugfix && task.bugSource && (
              <span className="rounded-md border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-xs text-amber-200">
                source: {task.bugSource}
              </span>
            )}
            {isBugfix && task.bugClass && (
              <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-300">
                {task.bugClass}
              </span>
            )}
            {isRefactor && task.refactorMetrics && (
              <span className="rounded-md border border-indigo-500/40 bg-indigo-500/10 px-2 py-0.5 font-mono text-xs text-indigo-200">
                ΔLOC {task.refactorMetrics.linesDelta >= 0 ? "+" : ""}
                {task.refactorMetrics.linesDelta} · Δbranches{" "}
                {task.refactorMetrics.branchesDelta >= 0 ? "+" : ""}
                {task.refactorMetrics.branchesDelta}
              </span>
            )}
            <span className="font-mono text-xs text-slate-400">{task.taskId}</span>
          </div>
          <h2 className="mt-1 truncate text-lg font-bold text-slate-50">
            {task.title}
          </h2>
        </div>

        <button
          type="button"
          onClick={() => onExportTask(task)}
          disabled={isExportingTask}
          className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20 focus:outline-none focus:ring-2 focus:ring-emerald-400 disabled:opacity-60"
        >
          <Download className="h-3.5 w-3.5" />
          <span>{isExportingTask ? "Exporting..." : "Export Task (.zip)"}</span>
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* BEFORE: Unmodified base_commit (or Buggy State with base.patch) */}
        <div className="min-w-0 rounded-xl border border-slate-800 bg-[#080d16] p-4 lg:col-span-4">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold uppercase tracking-wider text-slate-300">
              <GitBranch className="h-3.5 w-3.5 text-slate-400" />
              {isBugfix && task.basePatch
                ? "Before · Buggy State (base.patch)"
                : "Before · base_commit"}
            </span>
            <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300">
              {shortCommit}
            </span>
          </div>

          <div className="mt-3 space-y-3 text-xs">
            <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-3">
              <div className="text-slate-400">Foundation Commit</div>
              <div className="mt-1 font-mono font-semibold text-slate-100">
                {taskReleaseLabel(taskRepoSlug(task))}
              </div>
              <div className="mt-0.5 truncate font-mono text-[11px] text-slate-400">
                {task.baseCommit}
              </div>
              <div className="mt-2 inline-flex items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                <Lock className="h-3 w-3" />
                <span>
                  {isBugfix
                    ? "History-Scrubbed Buggy Base · Leak-Free Report"
                    : "Verified Absent on upstream main"}
                </span>
              </div>
            </div>

            {isBugfix && task.basePatch && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-950/15 p-3">
                <div className="mb-1.5 flex items-center justify-between font-mono text-[11px] text-rose-200">
                  <span>Injected Defect (base.patch)</span>
                  <button
                    type="button"
                    onClick={() => setActiveTab("basepatch")}
                    className="cursor-pointer underline hover:text-rose-100"
                  >
                    full diff
                  </button>
                </div>
                <pre className="fb-scroll max-h-36 overflow-auto whitespace-pre-wrap break-all rounded border border-slate-800 bg-[#06090f] p-2 font-mono text-[10px] leading-relaxed text-slate-300">
                  {task.basePatch}
                </pre>
              </div>
            )}

            <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-3">
              <div className="text-slate-400">Target Extension Modules</div>
              <ul className="mt-2 space-y-1.5">
                {task.targetModules.map((mod) => (
                  <li
                    key={mod}
                    className="flex items-center gap-2 rounded border border-slate-800 bg-[#06090f] px-2.5 py-1 font-mono text-[11px] text-cyan-300"
                  >
                    <FileCode className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                    <span className="truncate">{mod}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-3">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Baseline Regression Gate</span>
                <span className="font-mono font-semibold text-emerald-300 tabular-nums">
                  {task.passToPassCount}/{task.passToPassCount} PASS
                </span>
              </div>
              <p className="mt-1.5 leading-relaxed text-slate-400">
                All {task.passToPassCount} P2P tests pass unmodified at{" "}
                <code className="text-slate-200">{shortCommit}</code>; all{" "}
                <span className="font-mono text-slate-200">
                  {task.failToPass.length}
                </span>{" "}
                synthesized F2P checks fail (<code className="text-rose-300">NOP = 0.0</code>) until{" "}
                <code className="text-emerald-300">solution/feature.patch</code> is applied.
              </p>
              <div className="mt-2.5 flex items-center gap-2 font-mono text-[11px]">
                <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-300">
                  NOP: {task.validation.nopReward.toFixed(1)}
                </span>
                <ArrowRight className="h-3.5 w-3.5 text-emerald-400" />
                <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 font-semibold text-emerald-300">
                  ORACLE: {task.validation.oracleReward.toFixed(1)}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* AFTER: Generated Harbor v0.25.0 Package */}
        <div className="min-w-0 rounded-xl border border-slate-800 bg-[#080d16] p-4 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
            <span className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold uppercase tracking-wider text-emerald-300">
              <Code2 className="h-3.5 w-3.5" />
              After · Harbor v0.25.0 Package ({task.slug}/)
            </span>

            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 transition hover:border-slate-500"
            >
              {copiedTab === activeTab ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                  <span className="text-emerald-300">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-slate-400" />
                  <span>Copy {activeMeta.shortLabel}</span>
                </>
              )}
            </button>
          </div>

          {/* Artifact Tabs */}
          <div className="fb-scroll mb-3 flex gap-1.5 overflow-x-auto pb-1">
            {artifactTabs.map((tab) => {
              const selected = tab.id === effectiveTab;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`shrink-0 cursor-pointer rounded-lg border px-2.5 py-1.5 font-mono text-xs transition ${
                    selected
                      ? "border-cyan-500/60 bg-cyan-500/15 font-semibold text-cyan-200"
                      : "border-slate-800 bg-slate-900/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {tab.shortLabel}
                </button>
              );
            })}
          </div>

          {effectiveTab === "instruction" ? (
            <div className="fb-scroll max-h-[420px] overflow-auto rounded-lg border border-slate-800/90 bg-[#06090f] p-4">
              <div className="mb-2 flex items-center gap-2 border-b border-slate-800 pb-2 text-xs text-slate-400">
                <FileText className="h-3.5 w-3.5 text-cyan-400" />
                <span className="font-mono">instruction.md</span>
                <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-[11px] text-emerald-300">
                  {isBugfix ? "Symptom-Only Bug Report" : "Leak-Free Specification"}
                </span>
              </div>
              <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-200">
                {task.instructionMd}
              </pre>
            </div>
          ) : effectiveTab === "f2p" ? (
            <div className="fb-scroll max-h-[420px] space-y-2.5 overflow-auto rounded-lg border border-slate-800/90 bg-[#06090f] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-mono text-cyan-300">
                  <Terminal className="h-3.5 w-3.5" />
                  {task.failToPass.length} Fail-to-Pass Pytest Nodes
                </span>
                <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 font-mono text-emerald-300">
                  P2P SHA-256 Locked ({task.passToPassCount} tests)
                </span>
              </div>
              <ul className="space-y-1.5">
                {task.failToPass.map((node, i) => (
                  <li
                    key={node}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 font-mono text-xs"
                  >
                    <span className="min-w-0 truncate text-slate-200">
                      <span className="mr-2 text-slate-500">0{i + 1}.</span>
                      {node}
                    </span>
                    <span className="shrink-0 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                      1/{task.failToPass.length} reward
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <DiffCodeView
              content={getActiveContent()}
              mode={effectiveTab === "patch" || effectiveTab === "basepatch" ? "diff" : "code"}
            />
          )}
        </div>
      </div>
    </section>
  );
}
