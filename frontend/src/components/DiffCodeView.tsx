interface DiffCodeViewProps {
  content: string;
  mode?: "diff" | "code";
  maxHeightClass?: string;
}

export function DiffCodeView({
  content,
  mode = "code",
  maxHeightClass = "max-h-[420px]",
}: DiffCodeViewProps) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");

  return (
    <div
      className={`fb-scroll overflow-auto rounded-lg border border-slate-800/90 bg-[#06090f] font-mono text-xs leading-5 ${maxHeightClass}`}
    >
      <table className="w-full border-collapse text-left">
        <tbody>
          {lines.map((line, idx) => {
            let rowClass = "text-slate-300";
            let gutterClass = "text-slate-600 select-none";

            if (mode === "diff") {
              if (line.startsWith("+++") || line.startsWith("---") || line.startsWith("diff --git") || line.startsWith("index ")) {
                rowClass = "bg-slate-900/90 text-slate-200 font-semibold";
                gutterClass = "bg-slate-900/90 text-slate-500 select-none";
              } else if (line.startsWith("@@")) {
                rowClass = "bg-cyan-950/40 text-cyan-300";
                gutterClass = "bg-cyan-950/40 text-cyan-500 select-none";
              } else if (line.startsWith("+")) {
                rowClass = "bg-emerald-950/45 text-emerald-300";
                gutterClass = "bg-emerald-950/60 text-emerald-500 select-none";
              } else if (line.startsWith("-")) {
                rowClass = "bg-rose-950/45 text-rose-300";
                gutterClass = "bg-rose-950/60 text-rose-500 select-none";
              }
            }

            return (
              <tr key={idx} className={rowClass}>
                <td
                  className={`w-10 border-r border-slate-800/70 px-2.5 py-0.5 text-right align-top tabular-nums ${gutterClass}`}
                >
                  {idx + 1}
                </td>
                <td className="whitespace-pre px-3 py-0.5 align-top">{line || " "}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
