import { MessageSquare, Moon, PanelLeft, Plus, Sun } from "lucide-react";
import type { RepoInfo } from "../types";

interface Props {
  repos: RepoInfo[];
  selectedRepoId: string;
  theme: "dark" | "light";
  onSelect: (repoId: string) => void;
  onAdd: () => void;
  onTheme: () => void;
  backendOnline: boolean;
  explorerOpen: boolean;
  chatOpen: boolean;
  onToggleExplorer: () => void;
  onToggleChat: () => void;
}

export function TopBar({ repos, selectedRepoId, theme, onSelect, onAdd, onTheme, backendOnline, explorerOpen, chatOpen, onToggleExplorer, onToggleChat }: Props) {
  return (
    <header className="topbar">
      <div className="brand"><span className="brand-mark">P</span><strong>PatchPilot</strong></div>
      <button className={`icon-button panel-toggle ${explorerOpen ? "selected" : ""}`} aria-label="Toggle Explorer" title="Toggle Explorer" onClick={onToggleExplorer}><PanelLeft size={17} /></button>
      <select aria-label="Repository" value={selectedRepoId} onChange={(event) => onSelect(event.target.value)}>
        <option value="">Select repository</option>
        {repos.map((repo) => <option key={repo.repo_id} value={repo.repo_id}>{repo.repo_id}</option>)}
      </select>
      <button className="add-button" onClick={onAdd}><Plus size={16} /> Add repo</button>
      <button className={`icon-button panel-toggle ${chatOpen ? "selected" : ""}`} aria-label="Toggle Chat" title="Toggle Chat" onClick={onToggleChat}><MessageSquare size={16} /></button>
      <div className="health" aria-label="System health">
        <span className={backendOnline ? "dot ok" : "dot bad"} title={backendOnline ? "Backend online" : "Backend offline"} />
        <span>Index</span>
        <span className="dot ok" title="Model configured" />
        <span>Model</span>
        <span className="dot ok" title="Sandbox configured" />
        <span>Sandbox</span>
      </div>
      <button className="icon-button" aria-label="Toggle theme" onClick={onTheme}>
        {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
      </button>
    </header>
  );
}
