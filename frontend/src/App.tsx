import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AgentTimeline } from "./components/AgentTimeline.tsx";
import { AgentsPolicyPanel } from "./components/AgentsPolicyPanel.tsx";
import { BeforeAfterInspector } from "./components/BeforeAfterInspector.tsx";
import { EvalArena } from "./components/EvalArena.tsx";
import { EvidenceCard } from "./components/EvidenceCard.tsx";
import { FactoryRunLedger } from "./components/FactoryRunLedger.tsx";
import { HeroHeader } from "./components/HeroHeader.tsx";
import { KpiStrip } from "./components/KpiStrip.tsx";
import { OrthogonalityGrid } from "./components/OrthogonalityGrid.tsx";
import { PipelineStageBar } from "./components/PipelineStageBar.tsx";
import { ReviewQueue } from "./components/ReviewQueue.tsx";
import { ScorecardPanel } from "./components/ScorecardPanel.tsx";
import { ValidationEvidencePanel } from "./components/ValidationEvidencePanel.tsx";
import { VariationMatrix } from "./components/VariationMatrix.tsx";
import type {
  EscalationItem,
} from "./lib/orchestrationTypes.ts";
import {
  AGENT_CARDS,
  FACTORY_SCORECARD,
  JUDGE_CALIBRATION,
  ORCHESTRATED_LEDGERS,
  ROUTER_CALIBRATION,
} from "./lib/evidenceSnapshot.ts";
import {
  exportSuitePackages,
  exportTaskPackage,
  fetchHealth,
  fetchTaskDetail,
  fetchTasks,
  runEval,
  streamGenerateTask,
  type PipelineStageEvent,
} from "./lib/api.ts";
import type {
  EvalRunResponse,
  HealthResponse,
  TaskPackageDetail,
  TaskPackageSummary,
  VariationDimension,
} from "./lib/contracts.ts";
import {
  FALLBACK_HEALTH,
  FALLBACK_TASK_DETAILS,
  FALLBACK_TASK_SUMMARIES,
  PIPELINE_STAGES,
  buildVariationMetrics,
  getFallbackEval,
  getFallbackTaskById,
  isGeneratedTaskId,
  taskReleaseLabel,
  toTaskSummary,
} from "./lib/fallbackData.ts";

function createInitialStages(completed = false): PipelineStageEvent[] {
  return PIPELINE_STAGES.map((stage) => ({
    stageId: stage.id,
    index: stage.index,
    label: stage.label,
    detail: stage.detail,
    status: completed ? "completed" : "pending",
    elapsedMs: completed ? stage.index * 45 : 0,
  }));
}

export function App() {
  const initialTask = FALLBACK_TASK_DETAILS["click-mutex-option-groups-01"];

  const [health, setHealth] = useState<HealthResponse>(FALLBACK_HEALTH);
  const [tasks, setTasks] = useState<TaskPackageSummary[]>(FALLBACK_TASK_SUMMARIES);
  const metrics = useMemo(() => buildVariationMetrics(tasks), [tasks]);
  const [taskDetailsMap, setTaskDetailsMap] = useState<Record<string, TaskPackageDetail>>(
    FALLBACK_TASK_DETAILS
  );
  const [selectedTask, setSelectedTask] = useState<TaskPackageDetail>(initialTask);
  const [selectedDimension, setSelectedDimension] =
    useState<VariationDimension>(initialTask.dimension);

  const [fallbackUsed, setFallbackUsed] = useState<boolean>(true);
  const [latencyMs, setLatencyMs] = useState<number>(18);

  const [stages, setStages] = useState<PipelineStageEvent[]>(() =>
    createInitialStages(true)
  );
  const [isRunningFactory, setIsRunningFactory] = useState<boolean>(false);
  const [factoryModelUsed, setFactoryModelUsed] = useState<string | null>("curated-blueprint");
  const [factoryLatencyMs, setFactoryLatencyMs] = useState<number | null>(225);
  const [factoryFallbackUsed, setFactoryFallbackUsed] = useState<boolean>(true);

  const [evalByTaskId, setEvalByTaskId] = useState<Record<string, EvalRunResponse | null>>(() => ({
    [initialTask.taskId]: getFallbackEval(initialTask.taskId),
  }));
  const [isEvaluating, setIsEvaluating] = useState<boolean>(false);

  const [isExportingTask, setIsExportingTask] = useState<boolean>(false);
  const [isExportingSuite, setIsExportingSuite] = useState<boolean>(false);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const streamAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let active = true;
    const hydrate = async () => {
      const [healthRes, tasksRes] = await Promise.all([fetchHealth(), fetchTasks()]);
      if (!active) return;
      setHealth(healthRes.health);
      setTasks(tasksRes.tasks);
      setFallbackUsed(healthRes.fallbackUsed || tasksRes.fallbackUsed);
      setLatencyMs(tasksRes.latencyMs);

      if (tasksRes.tasks.length > 0) {
        const firstId = tasksRes.tasks[0].taskId;
        const detailRes = await fetchTaskDetail(firstId);
        if (!active) return;
        setTaskDetailsMap((prev) => ({ ...prev, [detailRes.detail.taskId]: detailRes.detail }));
        setSelectedTask(detailRes.detail);
        setSelectedDimension(detailRes.detail.dimension);
      }
    };
    void hydrate();

    return () => {
      active = false;
      streamAbortRef.current?.abort();
    };
  }, []);

  const showNotice = useCallback((message: string) => {
    setExportNotice(message);
    setTimeout(() => {
      setExportNotice((curr) => (curr === message ? null : curr));
    }, 4500);
  }, []);

  const activateTaskById = useCallback(
    async (taskId: string, preferredDim?: VariationDimension) => {
      const cached = taskDetailsMap[taskId] ?? getFallbackTaskById(taskId);
      setSelectedTask(cached);
      setSelectedDimension(preferredDim ?? cached.dimension);

      const detailRes = await fetchTaskDetail(taskId);
      setTaskDetailsMap((prev) => ({ ...prev, [detailRes.detail.taskId]: detailRes.detail }));
      setSelectedTask(detailRes.detail);
      setSelectedDimension(detailRes.detail.dimension);

      setEvalByTaskId((prev) =>
        prev[detailRes.detail.taskId]
          ? prev
          : {
              ...prev,
              [detailRes.detail.taskId]: getFallbackEval(detailRes.detail.taskId),
            }
      );
    },
    [taskDetailsMap]
  );

  const handleSelectDimension = useCallback(
    (dim: VariationDimension) => {
      setSelectedDimension(dim);
      const summary =
        tasks.find((t) => t.dimension === dim && isGeneratedTaskId(t.taskId)) ??
        tasks.find((t) => t.dimension === dim);
      if (summary) {
        void activateTaskById(summary.taskId, dim);
      } else {
        const fallbackMatch =
          Object.values(FALLBACK_TASK_DETAILS).find(
            (t) => t.dimension === dim && isGeneratedTaskId(t.taskId)
          ) ?? Object.values(FALLBACK_TASK_DETAILS).find((t) => t.dimension === dim);
        if (fallbackMatch) {
          setSelectedTask(fallbackMatch);
        }
      }
    },
    [tasks, activateTaskById]
  );

  const handleSelectMatrixTask = useCallback(
    (summary: TaskPackageSummary) => {
      void activateTaskById(summary.taskId, summary.dimension);
    },
    [activateTaskById]
  );

  const handleRunDemoFactory = useCallback(async () => {
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;

    setIsRunningFactory(true);
    setStages(createInitialStages(false));

    try {
      const response = await streamGenerateTask(
        { dimension: selectedDimension, demoMode: true },
        {
          signal: controller.signal,
          onStage: (evt) => {
            setStages((prev) =>
              prev.map((item) => {
                if (item.index < evt.index) {
                  return { ...item, status: "completed" };
                }
                if (item.index === evt.index) {
                  return evt;
                }
                return item;
              })
            );
          },
        }
      );

      if (controller.signal.aborted) return;

      const generated = response.task;
      setTaskDetailsMap((prev) => ({ ...prev, [generated.taskId]: generated }));
      setSelectedTask(generated);
      setSelectedDimension(generated.dimension);
      setFactoryModelUsed(response.modelUsed);
      setFactoryLatencyMs(response.latencyMs);
      setFactoryFallbackUsed(response.fallbackUsed);
      setFallbackUsed(response.fallbackUsed);
      setLatencyMs(response.latencyMs);

      setTasks((prev) => {
        const existingIdx = prev.findIndex((t) => t.taskId === generated.taskId);
        const existingReward = existingIdx >= 0 ? prev[existingIdx].minimaxReward : null;
        const updatedSummary = toTaskSummary(generated, existingReward);
        return existingIdx >= 0
          ? prev.map((t, i) => (i === existingIdx ? updatedSummary : t))
          : [...prev, updatedSummary];
      });

      setEvalByTaskId((prev) =>
        prev[generated.taskId]
          ? prev
          : { ...prev, [generated.taskId]: getFallbackEval(generated.taskId) }
      );
    } finally {
      if (!controller.signal.aborted) {
        setIsRunningFactory(false);
      }
    }
  }, [selectedDimension]);

  const handleRunEval = useCallback(async (taskId: string) => {
    setIsEvaluating(true);
    try {
      const res = await runEval({
        taskId,
        candidateModel: "MiniMax-M3.1-Flash",
        demoMode: true,
      });
      if (!res) {
        showNotice(
          "No recorded MiniMax run for this task. Set MINIMAX_API_KEY and run `validate --eval` to record one."
        );
        return;
      }
      setEvalByTaskId((prev) => ({ ...prev, [taskId]: res }));
      setTasks((prev) =>
        prev.map((item) =>
          item.taskId === taskId ? { ...item, minimaxReward: res.reward } : item
        )
      );
    } finally {
      setIsEvaluating(false);
    }
  }, [showNotice]);

  const handleExportTask = useCallback(
    async (task: TaskPackageDetail) => {
      setIsExportingTask(true);
      try {
        const { filename } = await exportTaskPackage(task);
        showNotice(`Exported Harbor v0.25.0 package: ${filename}`);
      } catch (err) {
        showNotice(`Export failed: ${err instanceof Error ? err.message : String(err)}`);
      } finally {
        setIsExportingTask(false);
      }
    },
    [showNotice]
  );

  const handleExportTaskById = useCallback(
    async (taskId: string) => {
      const detail = taskDetailsMap[taskId] ?? getFallbackTaskById(taskId);
      await handleExportTask(detail);
    },
    [taskDetailsMap, handleExportTask]
  );

  const handleExportSuite = useCallback(async () => {
    setIsExportingSuite(true);
    try {
      const suiteDetails = tasks.map(
        (summary) => taskDetailsMap[summary.taskId] ?? getFallbackTaskById(summary.taskId)
      );
      const { filename } = await exportSuitePackages(suiteDetails);
      showNotice(
        `Exported ${suiteDetails.length}-task Harbor v0.25.0 suite: ${filename}`
      );
    } catch (err) {
      showNotice(`Suite export failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setIsExportingSuite(false);
    }
  }, [tasks, taskDetailsMap, showNotice]);

  const currentEval = evalByTaskId[selectedTask.taskId] ?? null;

  const orchestratedLedger = ORCHESTRATED_LEDGERS[0] ?? null;
  const factoryScorecard = FACTORY_SCORECARD;
  const judgeCalibration = JUDGE_CALIBRATION;
  const routerCalibration = ROUTER_CALIBRATION;
  const recordedEscalations: EscalationItem[] | null = null;

  return (
    <div className="min-h-screen bg-[#070b12] text-slate-100">
      <div className="mx-auto flex w-full max-w-[1400px] flex-col gap-5 px-3 py-4 sm:px-6 sm:py-6">
        <HeroHeader
          health={health}
          fallbackUsed={fallbackUsed}
          latencyMs={latencyMs}
          isRunningFactory={isRunningFactory}
          isExportingSuite={isExportingSuite}
          exportNotice={exportNotice}
          onRunDemoFactory={() => void handleRunDemoFactory()}
          onExportSuite={() => void handleExportSuite()}
        />

        <KpiStrip metrics={metrics} tasks={tasks} />

        <FactoryRunLedger
          selectedSlug={selectedTask.slug}
          onOpenSlug={(slug) => {
            const match = tasks.find((t) => t.slug === slug);
            if (match) handleSelectMatrixTask(match);
          }}
        />

        <PipelineStageBar
          selectedDimension={selectedDimension}
          stages={stages}
          isRunning={isRunningFactory}
          modelUsed={factoryModelUsed}
          factoryLatencyMs={factoryLatencyMs}
          factoryFallbackUsed={factoryFallbackUsed}
          onSelectDimension={handleSelectDimension}
        />

        <BeforeAfterInspector
          task={selectedTask}
          isExportingTask={isExportingTask}
          onExportTask={(t) => void handleExportTask(t)}
        />

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <ValidationEvidencePanel
            validation={selectedTask.validation}
            taskTitle={selectedTask.title}
            task={selectedTask}
          />
          <EvalArena
            task={selectedTask}
            evalResult={currentEval}
            isEvaluating={isEvaluating}
            onRunEval={(id) => void handleRunEval(id)}
          />
        </div>

        <VariationMatrix
          tasks={tasks}
          selectedTaskId={selectedTask.taskId}
          metrics={metrics}
          onSelectTask={handleSelectMatrixTask}
          onExportTaskById={(id) => void handleExportTaskById(id)}
        />

        {/* Orchestration timeline (--simulate replay + G8 trace) and H1 scorecard / calibration */}
        <AgentTimeline ledger={orchestratedLedger} />

        <AgentsPolicyPanel ledgers={ORCHESTRATED_LEDGERS} cards={AGENT_CARDS} />

        <ScorecardPanel
          scorecard={factoryScorecard}
          judgeCalibration={judgeCalibration}
          routerCalibration={routerCalibration}
        />

        {/* Add-on evidence (seed/evidence/ via evidenceSnapshot.ts) + human review queue */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <EvidenceCard slug={selectedTask.slug} taskTitle={selectedTask.title} />
          <OrthogonalityGrid
            selectedSlug={selectedTask.slug}
            onSelectSlug={(slug) => {
              const match = tasks.find((t) => t.slug === slug);
              if (match) handleSelectMatrixTask(match);
            }}
          />
        </div>
        <ReviewQueue
          tasks={tasks}
          baseCommit={health.baseCommit}
          selectedTaskId={selectedTask.taskId}
          onSelectTask={handleSelectMatrixTask}
          escalations={recordedEscalations}
        />

        <footer className="flex flex-col items-start justify-between gap-2 border-t border-slate-800/80 pt-4 text-xs text-slate-500 sm:flex-row sm:items-center">
          <div>
            ForgeBench · Foundations:{" "}
            <span className="font-mono text-slate-400">
              {(health.repos && health.repos.length > 0 ? health.repos : [health.repo])
                .map(taskReleaseLabel)
                .join(" · ")}
            </span>
          </div>
          <div>
            Synthesis: <span className="font-mono text-slate-400">MiniMax-M3</span> ·
            Candidate Eval:{" "}
            <span className="font-mono text-slate-400">MiniMax-M3.1-Flash</span> ·
            Grading: <span className="font-mono text-slate-400">Harbor v0.25.0</span>
          </div>
        </footer>
      </div>
    </div>
  );
}

export default App;
