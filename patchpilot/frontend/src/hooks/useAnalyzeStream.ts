import { useCallback, useRef, useState } from "react";
import type { AnalysisResult, RetrievedChunk } from "../types";

export type PipelineStep = "retrieving" | "generating" | "verifying" | "retrying" | "done";

export function useAnalyzeStream() {
  // Parse FastAPI's SSE packets incrementally and expose UI state without blocking streams.
  const controller = useRef<AbortController | null>(null);
  const [running, setRunning] = useState(false);
  const [step, setStep] = useState<PipelineStep | null>(null);
  const [retrieved, setRetrieved] = useState<RetrievedChunk[]>([]);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState("");

  const cancel = useCallback(() => {
    controller.current?.abort();
    setRunning(false);
  }, []);

  const analyze = useCallback(async (repoId: string, query: string, stackTrace: string) => {
    controller.current?.abort();
    const abort = new AbortController();
    controller.current = abort;
    setRunning(true);
    setStep("retrieving");
    setRetrieved([]);
    setResult(null);
    setError("");

    try {
      const response = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_id: repoId, query, stack_trace: stackTrace }),
        signal: abort.signal,
      });
      if (!response.ok || !response.body) throw new Error(`Analyze request failed (${response.status})`);
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const packets = buffer.split("\n\n");
        buffer = packets.pop() || "";
        for (const packet of packets) {
          const eventLine = packet.split("\n").find((line) => line.startsWith("event: "));
          const dataLine = packet.split("\n").find((line) => line.startsWith("data: "));
          if (!eventLine || !dataLine) continue;
          const event = eventLine.slice(7);
          const data = JSON.parse(dataLine.slice(6));
          if (event === "retrieved") setRetrieved(data.chunks || []);
          if (event === "generating") setStep("generating");
          if (event === "retrieving") setStep("retrieving");
          if (event === "retrieving" || event === "retrieved") setStep("retrieving");
          if (event === "retrying") setStep("retrying");
          if (event === "verifying") setStep("verifying");
          if (event === "done" || event === "failed" || event === "patch_ready") {
            if (event !== "patch_ready") setStep("done");
            setResult(data as AnalysisResult);
          }
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  }, []);

  return { running, step, retrieved, result, error, analyze, cancel };
}
