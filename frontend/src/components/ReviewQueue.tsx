import { useEffect, useState } from "react";
import { Check, ClipboardCheck, Download, X } from "lucide-react";
import type { TaskPackageSummary } from "../lib/contracts.ts";
import { CONTAMINATION, DIFFICULTY } from "../lib/evidenceSnapshot.ts";
import {
  REASON_LABELS,
  browserStore,
  buildReviewExport,
  clearDecision,
  downloadReviewJson,
  loadReviews,
  reasonsFor,
  recordDecision,
  saveReviews,
  type ReasonCode,
  type ReviewDecision,
  type ReviewDecisionKind,
} from "../lib/review.ts";

interface ReviewQueueProps {
  tasks: TaskPackageSummary[];
  baseCommit: string;
  selectedTaskId: string;
  onSelectTask?: (task: TaskPackageSummary) => void;
}

interface Draft {
  decision: ReviewDecisionKind;
  reasonCode: ReasonCode;
  note: string;
}

const defaultDraft = (decision: ReviewDecisionKind): Draft => ({
  decision,
  reasonCode: reasonsFor(decision)[0],
  note: "",
});

export function ReviewQueue({ tasks, baseCommit, selectedTaskId, onSelectTask }: ReviewQueueProps) {
  const [reviews, setReviews] = useState<Record<string, ReviewDecision>>(() => loadReviews(browserStore()));
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});

  useEffect(() => {
    saveReviews(browserStore(), reviews);
  }, [reviews]);

  const decided = tasks.filter((t) => reviews[t.slug]).length;

  const setDraft = (slug: string, patch: Partial<Draft>) =>
    setDrafts((prev) => {
      const base = prev[slug] ?? defaultDraft("accept");
      const next = { ...base, ...patch };
      if (patch.decision && patch.decision !== base.decision) {
        next.reasonCode = reasonsFor(patch.decision)[0];
      }
      return { ...prev, [slug]: next };
    });

  const save = (task: TaskPackageSummary) => {
    const draft = drafts[task.slug] ?? defaultDraft("accept");
    setReviews((prev) => recordDecision(prev, { slug: task.slug, taskId: task.taskId, ...draft }));
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[task.slug];
      return next;
    });
  };

  return (
    <section
      aria-label="Human Review Queue"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <ClipboardCheck className="h-4 w-4 text-emerald-400" />
            <span>Human Review Queue</span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Accept or reject each task with a reason code. Saved in this browser only; export as
            review.json.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-slate-400 tabular-nums">
            {decided}/{tasks.length} reviewed
          </span>
          <button
            type="button"
            disabled={decided === 0}
            onClick={() => downloadReviewJson(buildReviewExport(reviews, baseCommit))}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" /> review.json
          </button>
        </div>
      </div>

      <ul className="mt-3 divide-y divide-slate-800/70">
        {tasks.map((task) => {
          const saved = reviews[task.slug];
          const draft = drafts[task.slug] ?? (saved ? null : defaultDraft("accept"));
          const label = DIFFICULTY?.bySlug[task.slug]?.label ?? null;
          const hits = CONTAMINATION?.bySlug[task.slug]?.totalHits;
          return (
            <li
              key={task.taskId}
              className={`flex flex-col gap-2 py-3 lg:flex-row lg:items-center lg:justify-between ${
                task.taskId === selectedTaskId ? "bg-emerald-500/5" : ""
              }`}
            >
              <button
                type="button"
                onClick={() => onSelectTask?.(task)}
                className="min-w-0 text-left"
              >
                <div className="truncate text-sm font-semibold text-slate-100">{task.title}</div>
                <div className="mt-0.5 flex flex-wrap gap-2 font-mono text-[11px] text-slate-400">
                  <span>{task.slug}</span>
                  <span>difficulty: {label ?? "n/a"}</span>
                  <span>upstream hits: {hits ?? "n/a"}</span>
                </div>
              </button>

              {saved && !drafts[task.slug] ? (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono font-bold ${
                      saved.decision === "accept"
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                        : "border-rose-500/40 bg-rose-500/15 text-rose-200"
                    }`}
                  >
                    {saved.decision === "accept" ? <Check className="h-3 w-3" /> : <X className="h-3 w-3" />}
                    {saved.decision}
                  </span>
                  <span className="text-slate-300">{REASON_LABELS[saved.reasonCode]}</span>
                  {saved.note && <span className="max-w-[16rem] truncate text-slate-500">"{saved.note}"</span>}
                  <button
                    type="button"
                    onClick={() => setDraft(task.slug, { decision: saved.decision, reasonCode: saved.reasonCode, note: saved.note })}
                    className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 hover:border-slate-500"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setReviews((prev) => clearDecision(prev, task.slug))}
                    className="rounded border border-slate-700 px-2 py-0.5 text-slate-400 hover:border-slate-500"
                  >
                    Clear
                  </button>
                </div>
              ) : (
                draft && (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <div className="inline-flex overflow-hidden rounded-lg border border-slate-700">
                      {(["accept", "reject"] as const).map((kind) => (
                        <button
                          key={kind}
                          type="button"
                          aria-pressed={draft.decision === kind}
                          onClick={() => setDraft(task.slug, { decision: kind })}
                          className={`px-2.5 py-1 font-semibold ${
                            draft.decision === kind
                              ? kind === "accept"
                                ? "bg-emerald-500/20 text-emerald-200"
                                : "bg-rose-500/20 text-rose-200"
                              : "text-slate-400 hover:bg-slate-800"
                          }`}
                        >
                          {kind}
                        </button>
                      ))}
                    </div>
                    <select
                      aria-label={`Reason code for ${task.slug}`}
                      value={draft.reasonCode}
                      onChange={(e) => setDraft(task.slug, { reasonCode: e.target.value as ReasonCode })}
                      className="rounded-lg border border-slate-700 bg-[#080d16] px-2 py-1 text-slate-200"
                    >
                      {reasonsFor(draft.decision).map((code) => (
                        <option key={code} value={code}>
                          {REASON_LABELS[code]}
                        </option>
                      ))}
                    </select>
                    <input
                      aria-label={`Note for ${task.slug}`}
                      value={draft.note}
                      maxLength={280}
                      onChange={(e) => setDraft(task.slug, { note: e.target.value })}
                      placeholder="Optional note"
                      className="w-44 rounded-lg border border-slate-700 bg-[#080d16] px-2 py-1 text-slate-200 placeholder:text-slate-600"
                    />
                    <button
                      type="button"
                      onClick={() => save(task)}
                      className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 font-semibold text-cyan-200 hover:bg-cyan-500/20"
                    >
                      Save
                    </button>
                  </div>
                )
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
