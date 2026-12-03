import { useEffect, useState } from "react";
import { Grid3x3 } from "lucide-react";
import { ORTHOGONALITY } from "../lib/evidenceSnapshot.ts";

interface OrthogonalityGridProps {
  selectedSlug: string;
  onSelectSlug?: (slug: string) => void;
}

const shortName = (slug: string) => slug.replace(/^(click|marshmallow)-/, "");

export function OrthogonalityGrid({ selectedSlug, onSelectSlug }: OrthogonalityGridProps) {
  const data = ORTHOGONALITY;
  const repoEntries = Object.entries(data?.repos ?? {});
  const slugRepo =
    repoEntries.find(([, grp]) => grp.tasks.includes(selectedSlug))?.[0] ??
    repoEntries[0]?.[0] ??
    "pallets/click";
  const [activeRepo, setActiveRepo] = useState<string>(slugRepo);

  useEffect(() => {
    setActiveRepo(slugRepo);
  }, [slugRepo]);

  const activeGroup = data?.repos?.[activeRepo] ?? null;
  const visibleTasks = activeGroup ? activeGroup.tasks : (data?.tasks ?? []);
  const visibleSummary = activeGroup ? activeGroup.summary : data?.summary;
  const visibleCommit = activeGroup?.baseCommit ?? data?.baseCommit ?? "";

  return (
    <section
      aria-label="Behavioral Orthogonality Matrix"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Grid3x3 className="h-4 w-4 text-cyan-400" />
            <span>
              Behavioral Orthogonality (
              {data ? `${visibleTasks.length}×${visibleTasks.length}` : "N×N"})
            </span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Within-repo F2P tests vs. oracle patch. Only the diagonal should pass.
          </p>
        </div>
        {data && (
          <span className="inline-flex items-center rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-cyan-300">
            off-diagonal {(data.summary.offDiagonalF2pPassRate * 100).toFixed(1)}% (
            {data.summary.offDiagonalTestsPassed}/{data.summary.offDiagonalTestsTotal}
            {repoEntries.length > 1 ? ` · ${repoEntries.length} repos` : ""})
          </span>
        )}
      </div>

      {!data ? (
        <p className="mt-4 text-xs text-slate-400">
          Not recorded yet. Run <code className="font-mono">python3 scripts/orthogonality.py</code>.
        </p>
      ) : (
        <>
          {repoEntries.length > 1 && (
            <div className="mt-3 flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-0.5 self-start">
              {repoEntries.map(([repo, grp]) => (
                <button
                  key={repo}
                  type="button"
                  onClick={() => setActiveRepo(repo)}
                  className={`cursor-pointer rounded-md px-2.5 py-1 font-mono text-[11px] transition ${
                    activeRepo === repo
                      ? "bg-cyan-500/20 font-semibold text-cyan-200"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {repo.split("/").pop()} ({grp.tasks.length}×{grp.tasks.length})
                </button>
              ))}
            </div>
          )}

          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-separate border-spacing-1 text-[11px]">
              <thead>
                <tr>
                  <th className="px-1 text-left font-semibold text-slate-500">tests ↓ · patch →</th>
                  {visibleTasks.map((slug) => (
                    <th key={slug} className="px-1 font-mono font-medium text-slate-400" title={slug}>
                      {shortName(slug)}
                    </th>
                  ))}
                  <th className="px-1 font-mono font-medium text-slate-500" title="No patch: base commit">
                    base
                  </th>
                </tr>
              </thead>
              <tbody>
                {visibleTasks.map((row) => (
                  <tr
                    key={row}
                    onClick={() => onSelectSlug?.(row)}
                    className={onSelectSlug ? "cursor-pointer" : undefined}
                  >
                    <th
                      className={`whitespace-nowrap px-1 text-left font-mono font-medium ${
                        row === selectedSlug ? "text-emerald-300" : "text-slate-300"
                      }`}
                      title={row}
                    >
                      {shortName(row)}
                    </th>
                    {[...visibleTasks, null].map((col) => {
                      const cell = data.cells.find((c) => c.testsOf === row && c.patchOf === col);
                      if (!cell) return <td key={col ?? "base"} />;
                      const diag = col === row;
                      const anyPass = cell.f2pPassed > 0;
                      const tone = diag
                        ? cell.f2pPassed === cell.f2pTotal
                          ? "border-emerald-500/50 bg-emerald-500/20 text-emerald-200"
                          : "border-rose-500/50 bg-rose-500/20 text-rose-200"
                        : anyPass
                          ? "border-amber-500/50 bg-amber-500/20 text-amber-200"
                          : "border-slate-800 bg-slate-900/70 text-slate-500";
                      return (
                        <td
                          key={col ?? "base"}
                          className={`rounded-md border px-1 py-1.5 text-center font-mono tabular-nums ${tone}`}
                          title={`${row} tests on ${col ?? "base commit"}: ${cell.f2pPassed}/${cell.f2pTotal} F2P`}
                        >
                          {cell.f2pPassed}/{cell.f2pTotal}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {visibleSummary && (
            <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
              <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
                <div className="text-slate-500">Diagonal full pass</div>
                <div className="font-mono text-slate-100">
                  {visibleSummary.diagonalFullPass}/{visibleSummary.diagonalCells}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
                <div className="text-slate-500">Off-diagonal cells with any pass</div>
                <div className="font-mono text-slate-100">
                  {visibleSummary.offDiagonalCellsWithAnyPass}/{visibleSummary.offDiagonalCells}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
                <div className="text-slate-500">Base-commit control</div>
                <div className="font-mono text-slate-100">
                  {visibleSummary.controlTestsPassed}/{visibleSummary.controlTestsTotal}
                </div>
              </div>
            </div>
          )}
          <p className="mt-2 text-[11px] text-slate-500">
            Recorded {data.recordedAt.slice(0, 10)} at {visibleCommit.slice(0, 7)} ·
            scripts/orthogonality.py
          </p>
        </>
      )}
    </section>
  );
}
