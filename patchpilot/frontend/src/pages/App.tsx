import { useEffect, useState } from "react";
import { AlertCircle, Send, Square } from "lucide-react";
import { TopBar } from "../components/TopBar";
import { LeftPanel } from "../components/LeftPanel";
import { EvidencePanel } from "../components/EvidencePanel";
import { ResultCard } from "../components/ResultCard";
import { getHealth, getRepos, addRepo, getRepoFile } from "../lib/api";
import { useAnalyzeStream } from "../hooks/useAnalyzeStream";
import { useStore } from "../store/useStore";

export default function App() {
  const [tab, setTab] = useState<"question" | "stack">("question");
  const [question, setQuestion] = useState("");
  const [stackTrace, setStackTrace] = useState("");
  const [backendOnline, setBackendOnline] = useState(true);
  const [addMode, setAddMode] = useState(false);
  const [repoSource, setRepoSource] = useState("");
  const { repos, selectedRepoId, theme, setRepos, selectRepo, toggleTheme, setRetrieved, setResult, setFileContent, addHistory } = useStore();
  const stream = useAnalyzeStream();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    const refresh = async () => {
      try {
        await getHealth();
        setBackendOnline(true);
        setRepos(await getRepos());
      } catch {
        setBackendOnline(false);
      }
    };
    refresh();
    const timer = window.setInterval(refresh, 10000);
    return () => window.clearInterval(timer);
  }, [setRepos]);

  useEffect(() => { setRetrieved(stream.retrieved); }, [stream.retrieved, setRetrieved]);
  useEffect(() => { setResult(stream.result); if (stream.result) addHistory({ run_id: stream.result.run_id, query: question, status: stream.result.status, created_at: new Date().toISOString() }); }, [stream.result, setResult, addHistory, question]);

  const submit = () => {
    if (!selectedRepoId || (!question.trim() && !stackTrace.trim())) return;
    stream.analyze(selectedRepoId, question, stackTrace);
  };

  const openLocation = async (file: string, line: number) => {
    if (!selectedRepoId) return;
    try {
      const data = await getRepoFile(selectedRepoId, file);
      setFileContent(data.content);
      const editor = document.querySelector(".right-panel");
      editor?.scrollIntoView({ block: "nearest" });
    } catch (error) {
      setFileContent(`Unable to load ${file}: ${(error as Error).message}`);
    }
  };

  const steps = [
    { id: "retrieving", label: "Retrieve" },
    { id: "generating", label: "Generate" },
    { id: "verifying", label: "Verify" },
  ];

  return (
    <div className="app-shell">
      <TopBar repos={repos} selectedRepoId={selectedRepoId} theme={theme} onSelect={selectRepo} onAdd={() => setAddMode(true)} onTheme={toggleTheme} backendOnline={backendOnline} />
      {!backendOnline && <div className="offline-banner"><AlertCircle size={15} /> Backend offline. Reconnecting…</div>}
      {addMode && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Add repository">
          <div className="modal">
            <h2>Add repository</h2>
            <input aria-label="Repository URL or local path" value={repoSource} onChange={(event) => setRepoSource(event.target.value)} placeholder="https://github.com/org/repo or /path/to/repo" />
            <div className="modal-actions"><button onClick={() => setAddMode(false)}>Cancel</button><button className="primary" onClick={async () => { if (!repoSource.trim()) return; await addRepo(repoSource, repoSource); setRepoSource(""); setAddMode(false); setRepos(await getRepos()); }}>Add</button></div>
          </div>
        </div>
      )}
      <main className="workspace">
        <LeftPanel />
        <section className="center-panel panel">
          <div className="ask-tabs">
            <button className={tab === "question" ? "active" : ""} onClick={() => setTab("question")}>Question</button>
            <button className={tab === "stack" ? "active" : ""} onClick={() => setTab("stack")}>Stack trace</button>
          </div>
          {tab === "question" ? (
            <textarea aria-label="Bug question" value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if ((event.ctrlKey || event.metaKey) && event.key === "Enter") submit(); }} placeholder="Describe the bug or paste a stack trace summary…" />
          ) : (
            <textarea className="mono" aria-label="Stack trace" value={stackTrace} onChange={(event) => setStackTrace(event.target.value)} onKeyDown={(event) => { if ((event.ctrlKey || event.metaKey) && event.key === "Enter") submit(); }} placeholder={"Error: ...\n    at processRefund (...js:52:13)"} />
          )}
          <div className="chips">
            {["Refund API crashes when order id is null", "Fix TypeError in processRefund", "Why does the payment route return 500?"].map((chip) => <button key={chip} onClick={() => { setTab("question"); setQuestion(chip); }}>{chip}</button>)}
          </div>
          <div className="actions">
            {stream.running ? <button className="cancel-button" onClick={stream.cancel}><Square size={14} /> Cancel</button> : <button className="analyze-button" disabled={!selectedRepoId} onClick={submit}><Send size={15} /> Analyze</button>}
          </div>
          {stream.error && <div className="error-toast">{stream.error}</div>}
          {stream.running && (
            <div className="stepper">
              {steps.map((item) => <div key={item.id} className={stream.step === item.id ? "active" : ""}><span>{item.label}</span></div>)}
            </div>
          )}
          <ResultCard result={stream.result} onLocation={openLocation} />
        </section>
        <EvidencePanel />
      </main>
    </div>
  );
}
