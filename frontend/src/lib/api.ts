import type {
  EvalRunRequest,
  EvalRunResponse,
  GenerateTaskRequest,
  GenerateTaskResponse,
  HealthResponse,
  TaskPackageDetail,
  TasksListResponse,
} from "./contracts.ts";
import {
  ALL_DIMENSIONS,
  FALLBACK_HEALTH,
  FALLBACK_TASK_DETAILS,
  FALLBACK_TASK_SUMMARIES,
  PIPELINE_STAGES,
  buildVariationMetrics,
  getFallbackEval,
  getFallbackTaskByDimension,
  getFallbackTaskById,
  getFallbackTasksResponse,
} from "./fallbackData.ts";

function triggerBlobDownload(blob: Blob, filename: string): void {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const REQUEST_TIMEOUT_MS = 10_000;

export interface PipelineStageEvent {
  stageId: string;
  index: number;
  label: string;
  detail: string;
  status: "pending" | "active" | "completed";
  elapsedMs: number;
}

export interface StreamGenerateCallbacks {
  onStage: (event: PipelineStageEvent) => void;
  signal?: AbortSignal;
}

export interface SseFrame {
  event: string;
  data: string;
}

export function parseSseFrames(rawChunk: string): { frames: SseFrame[]; rest: string } {
  const normalized = rawChunk.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  const frames: SseFrame[] = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue;
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length > 0) {
      frames.push({ event: eventName, data: dataLines.join("\n") });
    }
  }
  return { frames, rest };
}

function linkAbortSignals(
  timeoutMs: number,
  externalSignal?: AbortSignal
): { signal: AbortSignal; cleanup: () => void } {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort(new DOMException("Request timed out after 10000ms", "TimeoutError"));
  }, timeoutMs);

  const onExternalAbort = () => {
    controller.abort(externalSignal?.reason);
  };
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort(externalSignal.reason);
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timer);
      externalSignal?.removeEventListener("abort", onExternalAbort);
    },
  };
}

async function fetchJsonWithTimeout<T>(
  url: string,
  init: RequestInit = {},
  timeoutMs = REQUEST_TIMEOUT_MS
): Promise<T> {
  const { signal, cleanup } = linkAbortSignals(timeoutMs, init.signal ?? undefined);
  try {
    const res = await fetch(url, { ...init, signal });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} for ${url}`);
    }
    return (await res.json()) as T;
  } finally {
    cleanup();
  }
}

export async function fetchHealth(): Promise<{
  health: HealthResponse;
  fallbackUsed: boolean;
}> {
  try {
    const health = await fetchJsonWithTimeout<HealthResponse>("/api/health");
    return { health, fallbackUsed: false };
  } catch {
    return { health: FALLBACK_HEALTH, fallbackUsed: true };
  }
}

export async function fetchTasks(): Promise<TasksListResponse> {
  const t0 = performance.now();
  try {
    const data = await fetchJsonWithTimeout<TasksListResponse>("/api/tasks");
    if (data.tasks.length >= ALL_DIMENSIONS.length) {
      return data;
    }
    const existingDims = new Set(data.tasks.map((t) => t.dimension));
    const merged = [
      ...data.tasks,
      ...FALLBACK_TASK_SUMMARIES.filter((t) => !existingDims.has(t.dimension)),
    ];
    return {
      tasks: merged,
      variationMatrix: buildVariationMetrics(merged),
      fallbackUsed: true,
      latencyMs: Math.round(performance.now() - t0),
    };
  } catch {
    return getFallbackTasksResponse(Math.max(1, Math.round(performance.now() - t0)));
  }
}

export async function fetchTaskDetail(taskId: string): Promise<{
  detail: TaskPackageDetail;
  fallbackUsed: boolean;
}> {
  try {
    const detail = await fetchJsonWithTimeout<TaskPackageDetail>(
      `/api/tasks/${encodeURIComponent(taskId)}`
    );
    return { detail, fallbackUsed: false };
  } catch {
    return { detail: getFallbackTaskById(taskId), fallbackUsed: true };
  }
}

export async function generateTask(
  req: GenerateTaskRequest
): Promise<GenerateTaskResponse> {
  try {
    return await fetchJsonWithTimeout<GenerateTaskResponse>("/api/factory/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
    });
  } catch {
    return getFallbackTaskByDimension(req.dimension);
  }
}

function normalizeStageEvent(
  payload: Record<string, unknown>,
  fallbackElapsedMs: number
): PipelineStageEvent | null {
  const rawIndex =
    typeof payload.index === "number"
      ? payload.index
      : typeof payload.step === "number"
        ? payload.step
        : undefined;
  const rawId =
    typeof payload.stageId === "string"
      ? payload.stageId
      : typeof payload.stage === "string"
        ? payload.stage
        : undefined;

  const matched =
    PIPELINE_STAGES.find((s) => s.id === rawId) ??
    (rawIndex !== undefined ? PIPELINE_STAGES.find((s) => s.index === rawIndex) : undefined);

  if (!matched && !rawId) return null;

  const rawStatus = payload.status;
  const status: PipelineStageEvent["status"] =
    rawStatus === "completed" || rawStatus === "active" || rawStatus === "pending"
      ? rawStatus
      : "active";

  return {
    stageId: matched?.id ?? rawId ?? "ast_cartography",
    index: matched?.index ?? rawIndex ?? 1,
    label: typeof payload.label === "string" ? payload.label : (matched?.label ?? String(rawId)),
    detail:
      typeof payload.detail === "string"
        ? payload.detail
        : typeof payload.message === "string"
          ? payload.message
          : (matched?.detail ?? "Running stage"),
    status,
    elapsedMs:
      typeof payload.elapsedMs === "number" ? payload.elapsedMs : fallbackElapsedMs,
  };
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason);
      return;
    }
    const id = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(id);
      reject(signal?.reason);
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

async function replayRemainingStages(
  startFromIndex: number,
  t0: number,
  callbacks: StreamGenerateCallbacks
): Promise<void> {
  for (const stage of PIPELINE_STAGES) {
    if (stage.index < startFromIndex) continue;
    callbacks.onStage({
      stageId: stage.id,
      index: stage.index,
      label: stage.label,
      detail: stage.detail,
      status: "active",
      elapsedMs: Math.round(performance.now() - t0),
    });
    await sleep(65, callbacks.signal);
    callbacks.onStage({
      stageId: stage.id,
      index: stage.index,
      label: stage.label,
      detail: stage.detail,
      status: "completed",
      elapsedMs: Math.round(performance.now() - t0),
    });
  }
}

export async function streamGenerateTask(
  req: GenerateTaskRequest,
  callbacks: StreamGenerateCallbacks
): Promise<GenerateTaskResponse> {
  const t0 = performance.now();
  // Emit stage 1 immediately (<50ms) to guarantee <300ms progressive UI feedback.
  callbacks.onStage({
    stageId: PIPELINE_STAGES[0].id,
    index: 1,
    label: PIPELINE_STAGES[0].label,
    detail: PIPELINE_STAGES[0].detail,
    status: "active",
    elapsedMs: 1,
  });

  const { signal, cleanup } = linkAbortSignals(REQUEST_TIMEOUT_MS, callbacks.signal);
  let lastStageSeen = 1;

  try {
    const query = new URLSearchParams({
      dimension: req.dimension,
      demoMode: String(req.demoMode ?? true),
    });
    const res = await fetch(`/api/factory/generate/stream?${query.toString()}`, {
      method: "GET",
      headers: { Accept: "text/event-stream" },
      signal,
    });

    if (!res.ok || !res.body) {
      throw new Error(`SSE unavailable (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: GenerateTaskResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parsed = parseSseFrames(buffer);
      buffer = parsed.rest;

      for (const frame of parsed.frames) {
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(frame.data) as Record<string, unknown>;
        } catch {
          continue;
        }
        if (frame.event === "result" || "task" in payload) {
          finalResult = payload as unknown as GenerateTaskResponse;
        } else if (frame.event === "stage" || "stage" in payload || "stageId" in payload) {
          const evt = normalizeStageEvent(payload, Math.round(performance.now() - t0));
          if (evt) {
            lastStageSeen = Math.max(lastStageSeen, evt.index);
            callbacks.onStage(evt);
          }
        }
      }
    }

    if (finalResult) {
      if (lastStageSeen < PIPELINE_STAGES.length) {
        await replayRemainingStages(lastStageSeen + 1, t0, callbacks);
      } else {
        callbacks.onStage({
          stageId: PIPELINE_STAGES[4].id,
          index: 5,
          label: PIPELINE_STAGES[4].label,
          detail: PIPELINE_STAGES[4].detail,
          status: "completed",
          elapsedMs: Math.round(performance.now() - t0),
        });
      }
      return finalResult;
    }
    throw new Error("SSE stream ended without result frame");
  } catch (err) {
    if (callbacks.signal?.aborted) {
      throw err;
    }
    const generated = await generateTask(req);
    await replayRemainingStages(1, t0, callbacks);
    return generated;
  } finally {
    cleanup();
  }
}

/** Resolves to null when neither a live run nor a recorded real run is available. */
export async function runEval(req: EvalRunRequest): Promise<EvalRunResponse | null> {
  try {
    return await fetchJsonWithTimeout<EvalRunResponse>("/api/eval/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
    });
  } catch {
    return getFallbackEval(req.taskId, req.candidateModel ?? "MiniMax-M3.1-Flash");
  }
}

export async function exportTaskPackage(
  task: TaskPackageDetail
): Promise<{ filename: string; fallbackUsed: boolean }> {
  const filename = `${task.slug}-harbor-0.25.0.zip`;
  const { signal, cleanup } = linkAbortSignals(REQUEST_TIMEOUT_MS);
  try {
    const res = await fetch(`/api/tasks/${encodeURIComponent(task.taskId)}/export`, {
      signal,
    });
    if (!res.ok) {
      throw new Error(`Export returned ${res.status}`);
    }
    const blob = await res.blob();
    if (blob.size === 0) {
      throw new Error("Empty export archive");
    }
    triggerBlobDownload(blob, filename);
    return { filename, fallbackUsed: false };
  } catch {
    const { buildTaskZipBytes, toZipBlob } = await import("./zipExport.ts");
    const bytes = buildTaskZipBytes(task);
    triggerBlobDownload(toZipBlob(bytes), filename);
    return { filename, fallbackUsed: true };
  } finally {
    cleanup();
  }
}

export async function exportSuitePackages(
  tasks: TaskPackageDetail[]
): Promise<{ filename: string; fallbackUsed: boolean }> {
  const filename = "forgebench-click-8.5.1-harbor-suite.zip";
  const { signal, cleanup } = linkAbortSignals(REQUEST_TIMEOUT_MS);
  try {
    const res = await fetch("/api/tasks/export-suite", { signal });
    if (!res.ok) {
      throw new Error(`Suite export returned ${res.status}`);
    }
    const blob = await res.blob();
    if (blob.size === 0) {
      throw new Error("Empty suite export");
    }
    triggerBlobDownload(blob, filename);
    return { filename, fallbackUsed: false };
  } catch {
    const { buildSuiteZipBytes, toZipBlob } = await import("./zipExport.ts");
    const suiteTasks =
      tasks.length > 0 ? tasks : Object.values(FALLBACK_TASK_DETAILS);
    const bytes = buildSuiteZipBytes(suiteTasks);
    triggerBlobDownload(toZipBlob(bytes), filename);
    return { filename, fallbackUsed: true };
  } finally {
    cleanup();
  }
}
