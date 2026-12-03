import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import Editor, { DiffEditor } from "@monaco-editor/react";
import { AlertCircle, Check, CheckCircle2, LoaderCircle, MessageSquare, Send, Sparkles, Square, X } from "lucide-react";
import { ExplorerPanel } from "../components/ExplorerPanel";
import { TopBar } from "../components/TopBar";
import { useAnalyzeStream } from "../hooks/useAnalyzeStream";
import { acceptPatch, addRepo, askChat, getHealth, getPatchPreview, getRepoFile, getRepoFiles, getRepos, rejectPatch } from "../lib/api";
import { useStore } from "../store/useStore";
import type { AnalysisResult, RetrievedChunk } from "../types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  analysis?: AnalysisResult;
  retrieved?: RetrievedChunk[];
}

type PatchState = "accepted" | "rejected";

function languageForPath(path: string): string {
  const extension = path.split(".").pop()?.toLowerCase();
  const languages: Record<string, string> = { py: "python", js: "javascript", jsx: "javascript", ts: "typescript", tsx: "typescript", java: "java" };
  return extension ? languages[extension] || "plaintext" : "plaintext";
}

export default function App() {
  const { repos, selectedRepoId, theme, setRepos, selectRepo, toggleTheme, addHistory } = useStore();
  const selectedRepo = repos.find((repo) => repo.repo_id === selectedRepoId);
  const stream = useAnalyzeStream();
  const [files, setFiles] = useState<string[]>([]);
  const [filesLoading, setFilesLoading] = useState(false);
  const [selectedFile, setSelectedFile] = useState("");
  const [fileContent, setFileContent] = useState("");
  const [fileError, setFileError] = useState("");
  const [preview, setPreview] = useState<{ file: string; original: string; modified: string } | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatError, setChatError] = useState("");
  const [patchStates, setPatchStates] = useState<Record<string, PatchState>>({});
  const [patchBusy, setPatchBusy] = useState("");
  const [backendOnline, setBackendOnline] = useState(true);
  const [addMode, setAddMode] = useState(false);
  const [repoSource, setRepoSource] = useState("");
  const [explorerOpen, setExplorerOpen] = useState(true);
  const [chatOpen, setChatOpen] = useState(true);
  const [leftWidth, setLeftWidth] = useState(250);
  const [rightWidth, setRightWidth] = useState(360);
  const [windowWidth, setWindowWidth] = useState(window.innerWidth);
  const resizeRef = useRef<{ side: "left" | "right"; x: number; width: number } | null>(null);
  const processedRunRef = useRef("");
  const activePromptRef = useRef("");
  const transcriptEndRef = useRef<HTMLDivElement>(null);
  const [editorInstance, setEditorInstance] = useState<{ revealLine: (line: number) => void } | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    const updateWidth = () => setWindowWidth(window.innerWidth);
    window.addEventListener("resize", updateWidth);
    return () => window.removeEventListener("resize", updateWidth);
  }, []);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        await getHealth();
        if (active) {
          setBackendOnline(true);
          setRepos(await getRepos());
        }
      } catch {
        if (active) setBackendOnline(false);
      }
    };
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, 10000);
    return () => { active = false; window.clearInterval(timer); };
  }, [setRepos]);

  useEffect(() => {
    let active = true;
    setFiles([]);
    setSelectedFile("");
    setFileContent("");
    setPreview(null);
    setFilesLoading(false);
    if (!selectedRepoId || selectedRepo?.status !== "ready") return;
    setFilesLoading(true);
    getRepoFiles(selectedRepoId).then((items) => {
      if (!active) return;
      setFiles(items);
      setSelectedFile(items[0] || "");
    }).catch((error: Error) => {
      if (active) setFileError(error.message);
    }).finally(() => {
      if (active) setFilesLoading(false);
    });
    return () => { active = false; };
  }, [selectedRepoId, selectedRepo?.status]);

  useEffect(() => {
    let active = true;
    if (!selectedRepoId || !selectedFile) return;
    setFileError("");
    getRepoFile(selectedRepoId, selectedFile).then((data) => {
      if (active) setFileContent(data.content);
    }).catch((error: Error) => {
      if (active) setFileError(error.message);
    });
    return () => { active = false; };
  }, [selectedRepoId, selectedFile]);

  useEffect(() => {
    const result = stream.result;
    if (stream.running || !result || processedRunRef.current === result.run_id) return;
    processedRunRef.current = result.run_id;
    addHistory({ run_id: result.run_id, query: activePromptRef.current, status: result.status, created_at: new Date().toISOString() });
    setMessages((current) => [...current, {
      id: `run-${result.run_id}`,
      role: "assistant",
      text: result.root_cause
        ? `${result.root_cause}${result.reason ? `\n\nVerification: ${result.reason}` : ""}`
        : result.reason || "Analysis finished without a patch.",
      analysis: result,
      retrieved: result.retrieved,
    }]);
    if (result.diff) {
      getPatchPreview(result.run_id).then((patch) => {
        setSelectedFile(patch.file);
        setPreview(patch);
      }).catch((error: Error) => setChatError(`Could not preview patch: ${error.message}`));
    }
  }, [stream.result, stream.running, addHistory]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, chatBusy]);

  const startResize = (side: "left" | "right", event: PointerEvent<HTMLDivElement>) => {
    const width = side === "left"
      ? Math.min(leftWidth, Math.max(150, windowWidth * 0.26))
      : Math.min(rightWidth, Math.max(220, windowWidth * 0.35));
    if (side === "left") setLeftWidth(width);
    else setRightWidth(width);
    resizeRef.current = { side, x: event.clientX, width };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const moveResize = (event: PointerEvent<HTMLDivElement>) => {
    if (!resizeRef.current) return;
    const { side, x, width } = resizeRef.current;
    const delta = event.clientX - x;
    if (side === "left") setLeftWidth(Math.max(150, Math.min(480, width + delta)));
    else setRightWidth(Math.max(220, Math.min(600, width - delta)));
  };

  const stopResize = () => { resizeRef.current = null; };

  const selectRepository = (repoId: string) => {
    selectRepo(repoId);
    setMessages([]);
    setPatchStates({});
    setChatError("");
    setPreview(null);
    setFileError("");
  };

  const selectFile = useCallback((path: string, line?: number) => {
    setSelectedFile(path);
    setPreview(null);
    if (line) window.setTimeout(() => editorInstance?.revealLine(line), 150);
  }, [editorInstance]);

  const sendQuestion = async () => {
    const message = draft.trim();
    if (!message || !selectedRepoId || chatBusy || stream.running) return;
    setDraft("");
    setChatError("");
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", text: message }]);
    setChatBusy(true);
    try {
      const history = messages.slice(-12).map(({ role, text }) => ({ role, text }));
      const response = await askChat(selectedRepoId, message, history);
      setMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: "assistant",
        text: response.answer,
        retrieved: response.retrieved,
      }]);
    } catch (error) {
      setChatError((error as Error).message);
    } finally {
      setChatBusy(false);
    }
  };

  const generateFix = async () => {
    const message = draft.trim();
    if (!message || !selectedRepoId || chatBusy || stream.running) return;
    setDraft("");
    setChatError("");
    activePromptRef.current = message;
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", text: message }]);
    await stream.analyze(selectedRepoId, message, "");
  };

  const handlePatchAction = async (result: AnalysisResult, action: "accept" | "reject") => {
    setPatchBusy(result.run_id);
    setChatError("");
    try {
      if (action === "accept") {
        const accepted = await acceptPatch(result.run_id);
        setPatchStates((current) => ({ ...current, [result.run_id]: "accepted" }));
        setMessages((current) => current.map((item) => item.analysis?.run_id === result.run_id
          ? { ...item, text: `${item.text}\n\n${accepted.message}${accepted.file ? ` (${accepted.file})` : ""}` }
          : item));
        if (accepted.file) {
          setSelectedFile(accepted.file);
          setPreview(null);
          const updated = await getRepoFile(selectedRepoId, accepted.file);
          setFileContent(updated.content);
        }
      } else {
        await rejectPatch(result.run_id);
        setPatchStates((current) => ({ ...current, [result.run_id]: "rejected" }));
      }
    } catch (error) {
      setChatError((error as Error).message);
    } finally {
      setPatchBusy("");
    }
  };

  const submitOnEnter = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendQuestion();
    }
  };

  const visibleLeftWidth = Math.min(leftWidth, Math.max(150, windowWidth * 0.26));
  const visibleRightWidth = Math.min(rightWidth, Math.max(220, windowWidth * 0.35));
  const workspaceColumns = `${explorerOpen ? `${visibleLeftWidth}px 5px` : "0px 0px"} minmax(0, 1fr) ${chatOpen ? `5px ${visibleRightWidth}px` : "0px 0px"}`;
  const editorLanguage = languageForPath(selectedFile);

  return (
    <div className="app-shell">
      <TopBar
        repos={repos}
        selectedRepoId={selectedRepoId}
        theme={theme}
        onSelect={selectRepository}
        onAdd={() => setAddMode(true)}
        onTheme={toggleTheme}
        backendOnline={backendOnline}
        explorerOpen={explorerOpen}
        chatOpen={chatOpen}
        onToggleExplorer={() => setExplorerOpen((open) => !open)}
        onToggleChat={() => setChatOpen((open) => !open)}
      />
      {!backendOnline && <div className="offline-banner"><AlertCircle size={15} /> Backend offline. Reconnecting…</div>}
      {addMode && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Add repository">
          <div className="modal">
            <h2>Add repository</h2>
            <input aria-label="Repository URL or local path" value={repoSource} onChange={(event) => setRepoSource(event.target.value)} placeholder="https://github.com/org/repo or C:\path\to\repo" />
            <div className="modal-actions">
              <button onClick={() => setAddMode(false)}>Cancel</button>
              <button className="primary" onClick={async () => {
                if (!repoSource.trim()) return;
                await addRepo(repoSource, repoSource);
                setRepoSource("");
                setAddMode(false);
                setRepos(await getRepos());
              }}>Add</button>
            </div>
          </div>
        </div>
      )}
      <main className="workspace" style={{ gridTemplateColumns: workspaceColumns }}>
        {explorerOpen && (
          <ExplorerPanel
            repoName={selectedRepo?.repo_id || ""}
            files={files}
            selectedFile={selectedFile}
            loading={filesLoading}
            onSelect={(path) => selectFile(path)}
            onCollapse={() => setExplorerOpen(false)}
          />
        )}
        {explorerOpen && <div className="splitter" role="separator" aria-label="Resize Explorer" onPointerDown={(event) => startResize("left", event)} onPointerMove={moveResize} onPointerUp={stopResize} onPointerCancel={stopResize} />}
        <section className="editor-panel panel">
          <div className="editor-toolbar">
            <div className="file-tab">{selectedFile ? <><span className="file-dot" />{selectedFile}</> : "No file selected"}</div>
            {preview && <span className="diff-label">Proposed changes</span>}
            {fileError && <span className="editor-error">{fileError}</span>}
          </div>
          {selectedFile ? preview?.file === selectedFile ? (
            <DiffEditor
              height="100%"
              language={editorLanguage}
              original={preview.original}
              modified={preview.modified}
              theme={theme === "dark" ? "vs-dark" : "light"}
              options={{ readOnly: true, minimap: { enabled: false }, renderSideBySide: true, scrollBeyondLastLine: false, automaticLayout: true }}
            />
          ) : (
            <Editor
              height="100%"
              language={editorLanguage}
              value={fileContent}
              theme={theme === "dark" ? "vs-dark" : "light"}
              onMount={(editor) => setEditorInstance({ revealLine: (line) => editor.revealLineInCenter(line) })}
              options={{ readOnly: true, minimap: { enabled: false }, lineNumbers: "on", scrollBeyondLastLine: false, automaticLayout: true, padding: { top: 12 } }}
            />
          ) : (
            <div className="editor-placeholder"><MessageSquare size={24} /><span>Choose a source file from Explorer</span><small>Ask questions or request a fix in Chat</small></div>
          )}
        </section>
        {chatOpen && <div className="splitter" role="separator" aria-label="Resize Chat" onPointerDown={(event) => startResize("right", event)} onPointerMove={moveResize} onPointerUp={stopResize} onPointerCancel={stopResize} />}
        {chatOpen && (
          <aside className="chat-panel panel">
            <div className="panel-heading"><span>Chat</span><button className="quiet-button" aria-label="Collapse Chat" title="Collapse Chat" onClick={() => setChatOpen(false)}>×</button></div>
            <div className="chat-transcript">
              {messages.length === 0 && (
                <div className="welcome-card">
                  <div className="welcome-icon"><Sparkles size={18} /></div>
                  <strong>Ask PatchPilot</strong>
                  <p>Ask about this repository, or describe a bug and choose <b>Generate fix</b> to review a proposed patch.</p>
                  <button onClick={() => setDraft("Explain the structure of this repository")}>Explain this repository</button>
                </div>
              )}
              {messages.map((message) => {
                const result = message.analysis;
                const patchState = result ? patchStates[result.run_id] : undefined;
                const verified = result?.status === "verified" || result?.status === "self_fixed";
                return (
                  <article className={`chat-message ${message.role}`} key={message.id}>
                    <div className="message-label">{message.role === "user" ? "You" : "PatchPilot"}</div>
                    <div className="message-text">{message.text}</div>
                    {message.retrieved && message.retrieved.length > 0 && (
                      <div className="message-sources">
                        <span>Sources</span>
                        {message.retrieved.slice(0, 3).map((item) => (
                          <button key={`${message.id}-${item.chunk.file_path}-${item.chunk.start_line}`} onClick={() => selectFile(item.chunk.file_path, item.chunk.start_line)}>
                            {item.chunk.file_path}:{item.chunk.start_line}
                          </button>
                        ))}
                      </div>
                    )}
                    {result?.diff && (
                      <div className="patch-review">
                        <div className="patch-review-header">
                          <strong>Proposed patch</strong>
                          <span className={`verification-tag ${verified ? "verified" : "unverified"}`}>
                            {verified ? <CheckCircle2 size={13} /> : <AlertCircle size={13} />}
                            {verified ? "Tests passed" : result.status === "no_tests" ? "No tests run" : "Not verified"}
                          </span>
                        </div>
                        <button className="patch-file-link" onClick={() => {
                          setSelectedFile(result.location?.file || selectedFile);
                          getPatchPreview(result.run_id).then(setPreview).catch((error: Error) => setChatError(error.message));
                        }}>{result.location?.file || "View diff in editor"}</button>
                        {patchState ? (
                          <div className={`patch-action-state ${patchState}`}><Check size={14} /> {patchState === "accepted" ? "Accepted and applied" : "Rejected — no files changed"}</div>
                        ) : (
                          <div className="patch-actions">
                            <button className="accept-button" disabled={patchBusy === result.run_id} onClick={() => void handlePatchAction(result, "accept")}>
                              {patchBusy === result.run_id ? <LoaderCircle size={14} className="spinning" /> : <Check size={14} />} Accept
                            </button>
                            <button className="reject-button" disabled={patchBusy === result.run_id} onClick={() => void handlePatchAction(result, "reject")}><X size={14} /> Reject</button>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
              {(chatBusy || stream.running) && <div className="thinking"><LoaderCircle size={15} className="spinning" /> {stream.running ? `Working: ${stream.step || "starting"}…` : "Thinking…"}</div>}
              {stream.error && <div className="chat-error">{stream.error}</div>}
              {chatError && <div className="chat-error">{chatError}</div>}
              <div ref={transcriptEndRef} />
            </div>
            <div className="composer">
              <textarea
                aria-label="Message PatchPilot"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={submitOnEnter}
                placeholder={selectedRepoId ? "Ask a question or describe a bug…" : "Select a repository first"}
                disabled={!selectedRepoId || chatBusy || stream.running}
                rows={3}
              />
              <div className="composer-footer">
                <span>Enter to ask · Shift+Enter for newline</span>
                {stream.running
                  ? <button className="cancel-button" onClick={stream.cancel}><Square size={13} /> Stop</button>
                  : <div className="composer-actions">
                    <button className="ask-button" disabled={!draft.trim() || !selectedRepoId || chatBusy} onClick={() => void sendQuestion()}><Send size={14} /> Ask</button>
                    <button className="fix-button" disabled={!draft.trim() || !selectedRepoId || chatBusy} onClick={() => void generateFix()}><Sparkles size={14} /> Generate fix</button>
                  </div>}
              </div>
            </div>
          </aside>
        )}
      </main>
      {!chatOpen && <button className="restore-chat" onClick={() => setChatOpen(true)}><MessageSquare size={16} /> Chat</button>}
    </div>
  );
}
