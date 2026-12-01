import { CheckCircle2, Clock3, FolderGit2, XCircle } from "lucide-react";
import { useStore } from "../store/useStore";

export function LeftPanel() {
  const { repos, selectedRepoId, history, selectRepo } = useStore();
  return (
    <aside className="left-panel panel">
      <section>
        <div className="section-title">Repositories</div>
        {repos.map((repo) => (
          <button key={repo.repo_id} className={`repo-row ${repo.repo_id === selectedRepoId ? "active" : ""}`} onClick={() => selectRepo(repo.repo_id)}>
            <FolderGit2 size={15} />
            <div><strong>{repo.repo_id}</strong><small>{repo.files} files · {repo.chunks} chunks</small></div>
          </button>
        ))}
        {repos.length === 0 && <div className="empty-small">No indexed repositories</div>}
      </section>
      {repos.filter((repo) => repo.status === "indexing").map((repo) => (
        <div className="progress-card" key={repo.repo_id}>
          Indexing <div className="progress"><span style={{ width: `${repo.progress * 100}%` }} /></div>
        </div>
      ))}
      <section className="history">
        <div className="section-title">History</div>
        {history.map((item) => (
          <div className="history-row" key={item.run_id}>
            {item.status === "verified" ? <CheckCircle2 size={14} className="ok-text" /> : item.status === "failed" ? <XCircle size={14} className="bad-text" /> : <Clock3 size={14} />}
            <span title={item.query}>{item.query || "Stack trace analysis"}</span>
          </div>
        ))}
      </section>
    </aside>
  );
}
