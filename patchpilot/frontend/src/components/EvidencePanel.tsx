import { useState } from "react";
import Editor from "@monaco-editor/react";
import { useStore } from "../store/useStore";

export function EvidencePanel() {
  const [tab, setTab] = useState<"evidence" | "file">("evidence");
  const { retrieved, selectedChunk, selectChunk, fileContent } = useStore();
  return (
    <aside className="right-panel panel">
      <div className="evidence-tabs">
        <button className={tab === "evidence" ? "active" : ""} onClick={() => setTab("evidence")}>Retrieved chunks</button>
        <button className={tab === "file" ? "active" : ""} onClick={() => setTab("file")}>File viewer</button>
      </div>
      {tab === "evidence" ? (
        <div className="chunk-list">
          {retrieved.map((item) => (
            <button key={`${item.chunk.file_path}-${item.chunk.start_line}`} className={`chunk-card ${selectedChunk?.chunk.file_path === item.chunk.file_path ? "active" : ""}`} onClick={() => { selectChunk(item); setTab("file"); }}>
              <div className="chunk-meta"><strong>{item.chunk.file_path}</strong><span>#{item.rank}</span></div>
              <small>{item.chunk.symbol_name} · Lines {item.chunk.start_line}-{item.chunk.end_line}</small>
              <div className="source-badges">{item.sources.map((source) => <span key={source}>{source}</span>)}</div>
              <div className="score-bar"><span style={{ width: `${Math.min(100, item.score * 300)}%` }} /></div>
            </button>
          ))}
          {retrieved.length === 0 && <div className="empty-small">No retrieved evidence yet</div>}
        </div>
      ) : (
        <Editor
          height="calc(100vh - 145px)"
          language={selectedChunk?.chunk.language || "plaintext"}
          value={fileContent || selectedChunk?.chunk.code || ""}
          theme="vs-dark"
          options={{ readOnly: true, minimap: { enabled: false }, lineNumbers: "on", scrollBeyondLastLine: false }}
        />
      )}
    </aside>
  );
}
