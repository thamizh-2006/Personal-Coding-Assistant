import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Clipboard, Download, FileCode2 } from "lucide-react";
import type { AnalysisResult } from "../types";

interface Props {
  result: AnalysisResult | null;
  onLocation: (file: string, line: number) => void;
}

export function ResultCard({ result, onLocation }: Props) {
  const [logsOpen, setLogsOpen] = useState(false);
  const [diffMode, setDiffMode] = useState<"unified" | "side">("unified");
  if (!result) return <div className="no-result"><FileCode2 size={28} /><span>Run an analysis to see a grounded patch.</span></div>;

  const badge = {
    verified: ["Verified Patch (Tests Passed)", "verified"],
    self_fixed: ["Self-fix applied after retry", "self-fixed"],
    no_tests: ["Patch generated, no tests found", "no-tests"],
    tests_failed: ["Tests failed", "failed"],
    baseline_failing: ["Baseline tests were already failing", "baseline"],
    insufficient_context: ["Insufficient context", "insufficient"],
    unverified: ["Patch could not be verified", "failed"],
  }[result.status] || ["Analysis complete", "neutral"];

  const copyPatch = async () => {
    if (result.diff) await navigator.clipboard.writeText(result.diff);
  };
  const downloadPatch = () => {
    if (!result.diff) return;
    const blob = new Blob([result.diff], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${result.run_id}.patch`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <article className="result-card">
      <div className={`status-badge ${badge[1]}`}><CheckCircle2 size={15} /> {badge[0]}</div>
      {result.location?.file && (
        <section>
          <h3>Location</h3>
          <button className="location-chip" onClick={() => onLocation(result.location!.file, result.location!.line)}>
            {result.location.file} <span>Line {result.location.line}</span>
          </button>
        </section>
      )}
      {result.reason && <section><h3>Reason</h3><p>{result.reason}</p></section>}
      {result.root_cause && <section><h3>Root Cause</h3><p>{result.root_cause}</p></section>}
      {result.diff && (
        <section>
          <div className="patch-header">
            <h3>Patch</h3>
            <div className="segmented">
              <button className={diffMode === "unified" ? "active" : ""} onClick={() => setDiffMode("unified")}>Unified</button>
              <button className={diffMode === "side" ? "active" : ""} onClick={() => setDiffMode("side")}>Side-by-side</button>
            </div>
            <button className="text-button" onClick={copyPatch}><Clipboard size={14} /> Copy patch</button>
            <button className="text-button" onClick={downloadPatch}><Download size={14} /> Download</button>
          </div>
          <pre className={`diff-view ${diffMode === "side" ? "side-by-side" : ""}`}>{result.diff}</pre>
        </section>
      )}
      {result.test_output && (
        <section className="test-output">
          <button className="collapse-button" onClick={() => setLogsOpen((open) => !open)}>
            {logsOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />} Test output
          </button>
          {logsOpen && <pre>{result.test_output}</pre>}
        </section>
      )}
    </article>
  );
}
