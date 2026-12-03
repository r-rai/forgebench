import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ClipboardCheck,
  Download,
  Lock,
  MessageSquarePlus,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import type { TaskPackageSummary } from "../lib/contracts.ts";
import { CONTAMINATION, DIFFICULTY } from "../lib/evidenceSnapshot.ts";
import { NOT_RECORDED_TEXT, type EscalationItem } from "../lib/orchestrationTypes.ts";
import {
  ESCALATION_DECISIONS,
  MAX_CLARIFICATION_LENGTH,
  REASON_LABELS,
  REROUTE_TYPES,
  browserStore,
  buildReviewExport,
  canAcceptEscalation,
  clearDecision,
  clearEscalationDecision,
  downloadReviewJson,
  loadEscalationDecisions,
  loadReviews,
  reasonsFor,
  recordDecision,
  recordEscalationDecision,
  saveEscalationDecisions,
  saveReviews,
  type EscalationDecision,
  type EscalationDecisionKind,
  type ReasonCode,
  type RerouteType,
  type ReviewDecision,
  type ReviewDecisionKind,
} from "../lib/review.ts";

interface ReviewQueueProps {
  tasks: TaskPackageSummary[];
  baseCommit: string;
  selectedTaskId: string;
  onSelectTask?: (task: TaskPackageSummary) => void;
  escalations?: EscalationItem[] | null;
}

interface Draft {
  decision: ReviewDecisionKind;
  reasonCode: ReasonCode;
  note: string;
}

interface EscalationDraft {
  decision: EscalationDecisionKind;
  rerouteType: RerouteType;
  clarification: string;
  note: string;
}

const defaultDraft = (decision: ReviewDecisionKind): Draft => ({
  decision,
  reasonCode: reasonsFor(decision)[0],
  note: "",
});

const defaultEscalationDraft = (canAccept: boolean): EscalationDraft => ({
  decision: canAccept ? "accept" : "reject",
  rerouteType: "feature",
  clarification: "",
  note: "",
});

export function ReviewQueue({
  tasks,
  baseCommit,
  selectedTaskId,
  onSelectTask,
  escalations,
}: ReviewQueueProps) {
  const [reviews, setReviews] = useState<Record<string, ReviewDecision>>(() =>
    loadReviews(browserStore())
  );
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});

  const [escalationDecisions, setEscalationDecisions] = useState<
    Record<string, EscalationDecision>
  >(() => loadEscalationDecisions(browserStore()));
  const [escalationDrafts, setEscalationDrafts] = useState<Record<string, EscalationDraft>>({});
  const [escalationErrors, setEscalationErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    saveReviews(browserStore(), reviews);
  }, [reviews]);

  useEffect(() => {
    saveEscalationDecisions(browserStore(), escalationDecisions);
  }, [escalationDecisions]);

  const activeEscalations = escalations ?? [];
  const decided = tasks.filter((t) => reviews[t.slug]).length;
  const escalationDecided = activeEscalations.filter(
    (item) => escalationDecisions[item.escalationId]
  ).length;
  const hasAnySavedExportable =
    decided > 0 || Object.keys(escalationDecisions).length > 0;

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
    setReviews((prev) =>
      recordDecision(prev, { slug: task.slug, taskId: task.taskId, ...draft })
    );
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[task.slug];
      return next;
    });
  };

  const setEscalationDraft = (
    escalationId: string,
    canAccept: boolean,
    patch: Partial<EscalationDraft>
  ) =>
    setEscalationDrafts((prev) => {
      const base = prev[escalationId] ?? defaultEscalationDraft(canAccept);
      return { ...prev, [escalationId]: { ...base, ...patch } };
    });

  const saveEscalation = (item: EscalationItem) => {
    const acceptAllowed = canAcceptEscalation(item.gateReport);
    const draft =
      escalationDrafts[item.escalationId] ?? defaultEscalationDraft(acceptAllowed);

    try {
      setEscalationDecisions((prev) =>
        recordEscalationDecision(
          prev,
          {
            escalationId: item.escalationId,
            itemId: item.itemId,
            reason: item.reason,
            decision: draft.decision,
            rerouteType: draft.decision === "reroute" ? draft.rerouteType : undefined,
            clarification:
              draft.decision === "clarify" ? draft.clarification : undefined,
            note: draft.note,
          },
          { gateReport: item.gateReport }
        )
      );
      setEscalationDrafts((prev) => {
        const next = { ...prev };
        delete next[item.escalationId];
        return next;
      });
      setEscalationErrors((prev) => {
        const next = { ...prev };
        delete next[item.escalationId];
        return next;
      });
    } catch (err) {
      setEscalationErrors((prev) => ({
        ...prev,
        [item.escalationId]: err instanceof Error ? err.message : String(err),
      }));
    }
  };

  return (
    <section
      aria-label="Human Review Queue"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="min-w-0">
          <h2 className="flex flex-wrap items-center gap-2 text-sm font-bold text-slate-100">
            <ClipboardCheck className="h-4 w-4 shrink-0 text-emerald-400" />
            <span>Human Review Queue</span>
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-200">
              <Lock className="h-2.5 w-2.5" /> Local mode · Hosted Space read-only
            </span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Human review runs in local mode (stored in browser localStorage; Hosted Space is
            read-only). Export both <code className="text-slate-300">decisions[]</code> and{" "}
            <code className="text-slate-300">escalations[]</code> as{" "}
            <code className="text-slate-300">review.json</code> for{" "}
            <code className="text-slate-300">resume --review</code>.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs text-slate-400 tabular-nums">
            {decided}/{tasks.length} tasks · {escalationDecided}/{activeEscalations.length}{" "}
            escalations
          </span>
          <button
            type="button"
            disabled={!hasAnySavedExportable}
            onClick={() =>
              downloadReviewJson(
                buildReviewExport(reviews, baseCommit, new Date(), escalationDecisions)
              )
            }
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" /> review.json
          </button>
        </div>
      </div>

      {/* Needs decision: Orchestrator / Router / Judge escalations */}
      <div className="mt-4 rounded-xl border border-amber-500/30 bg-[#080d16] p-3 sm:p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-amber-200">
              Needs decision
            </h3>
            <span className="rounded-full border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-200 tabular-nums">
              {activeEscalations.length}
            </span>
          </div>
          <span className="font-mono text-[11px] text-slate-400">
            P1 gate veto enforced · clarify ≤ {MAX_CLARIFICATION_LENGTH} chars
          </span>
        </div>

        {activeEscalations.length === 0 ? (
          <div className="mt-3 text-xs text-slate-400">
            <p className="font-medium text-slate-300">
              No recorded escalations ({NOT_RECORDED_TEXT}).
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Items escalated by Router (P3), Probe (P6), or Judge (P10/P12) appear here for
              human <code className="text-slate-300">accept</code> /{" "}
              <code className="text-slate-300">reject</code> /{" "}
              <code className="text-slate-300">reroute</code> /{" "}
              <code className="text-slate-300">clarify</code>.
            </p>
          </div>
        ) : (
          <ul className="mt-3 space-y-3">
            {activeEscalations.map((item) => {
              const acceptAllowed = canAcceptEscalation(item.gateReport);
              const saved = escalationDecisions[item.escalationId];
              const draft =
                escalationDrafts[item.escalationId] ??
                (saved ? null : defaultEscalationDraft(acceptAllowed));
              const errorMsg = escalationErrors[item.escalationId];

              return (
                <li
                  key={item.escalationId}
                  className="rounded-xl border border-slate-800 bg-[#0b111d] p-3 text-xs"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[11px] font-bold text-slate-200">
                          {item.itemId}
                        </span>
                        {item.repo && (
                          <span className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                            {item.repo}
                          </span>
                        )}
                        {item.policyRule && (
                          <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-violet-200">
                            {item.policyRule}
                          </span>
                        )}
                        <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-200">
                          {item.reason}
                        </span>
                      </div>
                      {item.title && (
                        <p className="mt-1 font-semibold text-slate-100">{item.title}</p>
                      )}
                      {item.requestText && (
                        <p className="mt-0.5 break-words text-[11px] text-slate-400">
                          {item.requestText}
                        </p>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                      {acceptAllowed ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[11px] font-bold text-emerald-200">
                          <ShieldCheck className="h-3.5 w-3.5" /> Gates: PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-0.5 font-mono text-[11px] font-bold text-rose-200">
                          <ShieldAlert className="h-3.5 w-3.5" /> Gates: FAIL (P1 veto)
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Gate checks */}
                  {item.gateReport.checks.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[10px]">
                      {item.gateReport.checks.map((chk) => (
                        <span
                          key={chk.name}
                          className={`rounded border px-1.5 py-0.5 ${
                            chk.status === "pass"
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : chk.status === "fail"
                                ? "border-rose-500/40 bg-rose-500/15 text-rose-200"
                                : "border-slate-700 bg-slate-900 text-slate-400"
                          }`}
                        >
                          {chk.name}: {chk.status}
                          {chk.detail ? ` (${chk.detail})` : ""}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Router & Judge rationales + citations */}
                  <div className="mt-3 grid grid-cols-1 gap-2.5 lg:grid-cols-2">
                    <div className="rounded-lg border border-slate-800/90 bg-[#080d16] p-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] font-semibold text-slate-300">
                        <span>Router rationale</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {item.routerType ?? "n/a"}
                          {item.routerConfidence !== null &&
                          item.routerConfidence !== undefined
                            ? ` (${item.routerConfidence.toFixed(2)})`
                            : ""}
                        </span>
                      </div>
                      <p className="mt-1 break-words text-[11px] text-slate-400">
                        {item.routerRationale ?? NOT_RECORDED_TEXT}
                      </p>
                      {item.clarifyingQuestions && item.clarifyingQuestions.length > 0 && (
                        <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px] text-amber-200/90">
                          {item.clarifyingQuestions.map((q, idx) => (
                            <li key={idx}>{q}</li>
                          ))}
                        </ul>
                      )}
                    </div>

                    <div className="rounded-lg border border-slate-800/90 bg-[#080d16] p-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] font-semibold text-slate-300">
                        <span>Judge rationale &amp; citations</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {item.judgeVerdict ?? "n/a"}
                          {item.judgeMeanScore !== null &&
                          item.judgeMeanScore !== undefined
                            ? ` (mean ${item.judgeMeanScore.toFixed(2)})`
                            : ""}
                        </span>
                      </div>
                      <p className="mt-1 break-words text-[11px] text-slate-400">
                        {item.judgeRationale ?? NOT_RECORDED_TEXT}
                      </p>
                      {item.judgeCitations.length > 0 && (
                        <ul className="mt-1.5 space-y-1 border-t border-slate-800/80 pt-1.5">
                          {item.judgeCitations.map((cit, idx) => (
                            <li key={idx} className="text-[11px] text-slate-300">
                              <span className="font-mono text-cyan-300">[{cit.criterion}]</span>{" "}
                              {cit.issue}
                              {cit.quote && (
                                <span className="ml-1 font-mono text-[10px] text-slate-400">
                                  "{cit.quote}"
                                </span>
                              )}
                              {cit.test && (
                                <span className="ml-1 font-mono text-[10px] text-violet-300">
                                  ({cit.test})
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>

                  {/* Human escalation action bar */}
                  {saved && !escalationDrafts[item.escalationId] ? (
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#080d16] px-3 py-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2 py-0.5 font-mono font-bold text-cyan-200">
                          {saved.decision}
                        </span>
                        {saved.rerouteType && (
                          <span className="font-mono text-slate-300">
                            → {saved.rerouteType}
                          </span>
                        )}
                        {saved.clarification && (
                          <span className="break-words text-amber-200">
                            "{saved.clarification}"
                          </span>
                        )}
                        {saved.note && (
                          <span className="text-slate-400">note: "{saved.note}"</span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            setEscalationDraft(item.escalationId, acceptAllowed, {
                              decision: saved.decision,
                              rerouteType: saved.rerouteType ?? "feature",
                              clarification: saved.clarification ?? "",
                              note: saved.note,
                            })
                          }
                          className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 hover:border-slate-500"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setEscalationDecisions((prev) =>
                              clearEscalationDecision(prev, item.escalationId)
                            )
                          }
                          className="rounded border border-slate-700 px-2 py-0.5 text-slate-400 hover:border-slate-500"
                        >
                          Clear
                        </button>
                      </div>
                    </div>
                  ) : (
                    draft && (
                      <div className="mt-3 space-y-2 rounded-lg border border-slate-800 bg-[#080d16] p-2.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="inline-flex flex-wrap overflow-hidden rounded-lg border border-slate-700">
                            {ESCALATION_DECISIONS.map((kind) => {
                              const isAcceptBlocked = kind === "accept" && !acceptAllowed;
                              const active = draft.decision === kind;
                              return (
                                <button
                                  key={kind}
                                  type="button"
                                  disabled={isAcceptBlocked}
                                  title={
                                    isAcceptBlocked
                                      ? "Disabled by P1 veto: a deterministic gate failed or did not pass"
                                      : `Choose ${kind}`
                                  }
                                  aria-pressed={active}
                                  onClick={() =>
                                    setEscalationDraft(item.escalationId, acceptAllowed, {
                                      decision: kind,
                                    })
                                  }
                                  className={`px-2.5 py-1 font-semibold transition ${
                                    isAcceptBlocked
                                      ? "cursor-not-allowed text-slate-600 line-through"
                                      : active
                                        ? kind === "accept"
                                          ? "bg-emerald-500/20 text-emerald-200"
                                          : kind === "reject"
                                            ? "bg-rose-500/20 text-rose-200"
                                            : kind === "reroute"
                                              ? "bg-cyan-500/20 text-cyan-200"
                                              : "bg-amber-500/20 text-amber-200"
                                        : "text-slate-400 hover:bg-slate-800"
                                  }`}
                                >
                                  {kind}
                                </button>
                              );
                            })}
                          </div>

                          {!acceptAllowed && (
                            <span className="font-mono text-[10px] text-rose-300">
                              accept disabled (P1 gate veto)
                            </span>
                          )}

                          {draft.decision === "reroute" && (
                            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300">
                              <RotateCcw className="h-3 w-3 text-cyan-400" />
                              <select
                                aria-label={`Reroute type for ${item.escalationId}`}
                                value={draft.rerouteType}
                                onChange={(e) =>
                                  setEscalationDraft(item.escalationId, acceptAllowed, {
                                    rerouteType: e.target.value as RerouteType,
                                  })
                                }
                                className="rounded-lg border border-slate-700 bg-[#0b111d] px-2 py-1 text-slate-200"
                              >
                                {REROUTE_TYPES.map((rt) => (
                                  <option key={rt} value={rt}>
                                    {rt}
                                  </option>
                                ))}
                              </select>
                            </label>
                          )}
                        </div>

                        {draft.decision === "clarify" && (
                          <div className="space-y-1">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="inline-flex items-center gap-1 text-amber-200">
                                <MessageSquarePlus className="h-3 w-3" /> Clarification for
                                Router
                              </span>
                              <span
                                className={`font-mono tabular-nums ${
                                  draft.clarification.length > MAX_CLARIFICATION_LENGTH
                                    ? "text-rose-300"
                                    : "text-slate-400"
                                }`}
                              >
                                {draft.clarification.length}/{MAX_CLARIFICATION_LENGTH}
                              </span>
                            </div>
                            <textarea
                              aria-label={`Clarification for ${item.escalationId}`}
                              rows={2}
                              maxLength={MAX_CLARIFICATION_LENGTH}
                              value={draft.clarification}
                              onChange={(e) =>
                                setEscalationDraft(item.escalationId, acceptAllowed, {
                                  clarification: e.target.value,
                                })
                              }
                              placeholder="Clarify expected behavior for Router (<= 280 chars)"
                              className="w-full rounded-lg border border-slate-700 bg-[#0b111d] px-2.5 py-1.5 text-slate-200 placeholder:text-slate-600"
                            />
                          </div>
                        )}

                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            aria-label={`Escalation note for ${item.escalationId}`}
                            value={draft.note}
                            maxLength={280}
                            onChange={(e) =>
                              setEscalationDraft(item.escalationId, acceptAllowed, {
                                note: e.target.value,
                              })
                            }
                            placeholder="Optional reviewer note"
                            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#0b111d] px-2.5 py-1 text-slate-200 placeholder:text-slate-600"
                          />
                          <button
                            type="button"
                            onClick={() => saveEscalation(item)}
                            className="cursor-pointer rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1 font-semibold text-cyan-200 hover:bg-cyan-500/20"
                          >
                            Save decision
                          </button>
                        </div>

                        {errorMsg && (
                          <p role="alert" className="font-mono text-[11px] text-rose-300">
                            {errorMsg}
                          </p>
                        )}
                      </div>
                    )
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Existing task-level Human Review decisions */}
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
                    {saved.decision === "accept" ? (
                      <Check className="h-3 w-3" />
                    ) : (
                      <X className="h-3 w-3" />
                    )}
                    {saved.decision}
                  </span>
                  <span className="text-slate-300">{REASON_LABELS[saved.reasonCode]}</span>
                  {saved.note && (
                    <span className="max-w-[16rem] truncate text-slate-500">"{saved.note}"</span>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      setDraft(task.slug, {
                        decision: saved.decision,
                        reasonCode: saved.reasonCode,
                        note: saved.note,
                      })
                    }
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
                      onChange={(e) =>
                        setDraft(task.slug, { reasonCode: e.target.value as ReasonCode })
                      }
                      className="max-w-full rounded-lg border border-slate-700 bg-[#080d16] px-2 py-1 text-slate-200"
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
                      className="w-full rounded-lg border border-slate-700 bg-[#080d16] px-2 py-1 text-slate-200 placeholder:text-slate-600 sm:w-44"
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
