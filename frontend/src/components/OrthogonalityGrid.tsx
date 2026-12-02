import { Grid3x3 } from "lucide-react";
import { ORTHOGONALITY } from "../lib/evidenceSnapshot.ts";

interface OrthogonalityGridProps {
  selectedSlug: string;
  onSelectSlug?: (slug: string) => void;
}

const shortName = (slug: string) => slug.replace(/^click-/, "");

export function OrthogonalityGrid({ selectedSlug, onSelectSlug }: OrthogonalityGridProps) {
  const data = ORTHOGONALITY;

  return (
    <section
      aria-label="Behavioral Orthogonality Matrix"
      className="flex flex-col rounded-2xl border border-slate-800/90 bg-[#0b111d] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Grid3x3 className="h-4 w-4 text-cyan-400" />
            <span>Behavioral Orthogonality ({data ? `${data.tasks.length}×${data.tasks.length}` : "N×N"})</span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Row task's F2P tests vs. column task's oracle patch. Only the diagonal should pass.
          </p>
        </div>
        {data && (
          <span className="inline-flex items-center rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-cyan-300">
            off-diagonal {(data.summary.offDiagonalF2pPassRate * 100).toFixed(1)}% (
            {data.summary.offDiagonalTestsPassed}/{data.summary.offDiagonalTestsTotal})
          </span>
        )}
      </div>

      {!data ? (
        <p className="mt-4 text-xs text-slate-400">
          Not recorded yet. Run <code className="font-mono">python3 scripts/orthogonality.py</code>.
        </p>
      ) : (
        <>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full border-separate border-spacing-1 text-[11px]">
              <thead>
                <tr>
                  <th className="px-1 text-left font-semibold text-slate-500">tests ↓ · patch →</th>
                  {data.tasks.map((slug) => (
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
                {data.tasks.map((row) => (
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
                    {[...data.tasks, null].map((col) => {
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
          <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
            <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
              <div className="text-slate-500">Diagonal full pass</div>
              <div className="font-mono text-slate-100">
                {data.summary.diagonalFullPass}/{data.summary.diagonalCells}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
              <div className="text-slate-500">Off-diagonal cells with any pass</div>
              <div className="font-mono text-slate-100">
                {data.summary.offDiagonalCellsWithAnyPass}/{data.summary.offDiagonalCells}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d16] px-2 py-1.5">
              <div className="text-slate-500">Base-commit control</div>
              <div className="font-mono text-slate-100">
                {data.summary.controlTestsPassed}/{data.summary.controlTestsTotal}
              </div>
            </div>
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            Recorded {data.recordedAt.slice(0, 10)} at {data.baseCommit.slice(0, 7)} ·
            scripts/orthogonality.py
          </p>
        </>
      )}
    </section>
  );
}
