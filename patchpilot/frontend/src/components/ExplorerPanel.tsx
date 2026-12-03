import { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, FileCode2, Folder, FolderOpen } from "lucide-react";

interface FileNode {
  name: string;
  path: string;
  directory: boolean;
  children: FileNode[];
}

interface Props {
  repoName: string;
  files: string[];
  selectedFile: string;
  loading: boolean;
  onSelect: (path: string) => void;
  onCollapse: () => void;
}

function makeTree(paths: string[]): FileNode[] {
  const roots: FileNode[] = [];
  for (const path of paths) {
    let level = roots;
    const parts = path.split("/");
    parts.forEach((part, index) => {
      const currentPath = parts.slice(0, index + 1).join("/");
      let node = level.find((item) => item.name === part);
      if (!node) {
        node = { name: part, path: currentPath, directory: index < parts.length - 1, children: [] };
        level.push(node);
      }
      level = node.children;
    });
  }
  const sort = (nodes: FileNode[]) => {
    nodes.sort((a, b) => Number(b.directory) - Number(a.directory) || a.name.localeCompare(b.name));
    nodes.forEach((node) => sort(node.children));
  };
  sort(roots);
  return roots;
}

function TreeNode({ node, depth, selectedFile, expanded, toggle, onSelect }: {
  node: FileNode;
  depth: number;
  selectedFile: string;
  expanded: Set<string>;
  toggle: (path: string) => void;
  onSelect: (path: string) => void;
}) {
  const isExpanded = expanded.has(node.path);
  return (
    <>
      <button
        className={`tree-row ${selectedFile === node.path ? "active" : ""}`}
        style={{ paddingLeft: `${8 + depth * 14}px` }}
        onClick={() => node.directory ? toggle(node.path) : onSelect(node.path)}
        title={node.path}
      >
        {node.directory ? (isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />) : <span className="tree-spacer" />}
        {node.directory
          ? (isExpanded ? <FolderOpen size={15} /> : <Folder size={15} />)
          : <FileCode2 size={14} />}
        <span>{node.name}</span>
      </button>
      {node.directory && isExpanded && node.children.map((child) => (
        <TreeNode key={child.path} node={child} depth={depth + 1} selectedFile={selectedFile} expanded={expanded} toggle={toggle} onSelect={onSelect} />
      ))}
    </>
  );
}

export function ExplorerPanel({ repoName, files, selectedFile, loading, onSelect, onCollapse }: Props) {
  const tree = useMemo(() => makeTree(files), [files]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  useEffect(() => {
    setExpanded(new Set(tree.filter((node) => node.directory).map((node) => node.path)));
  }, [tree]);

  const toggle = (path: string) => setExpanded((current) => {
    const next = new Set(current);
    if (next.has(path)) next.delete(path);
    else next.add(path);
    return next;
  });

  return (
    <aside className="explorer-panel panel">
      <div className="panel-heading">
        <span>Explorer</span>
        <button className="quiet-button" aria-label="Collapse Explorer" title="Collapse Explorer" onClick={onCollapse}>×</button>
      </div>
      <div className="tree-repo-title"><FolderOpen size={15} /><span>{repoName || "Select a repository"}</span></div>
      <div className="file-tree">
        {loading && <div className="empty-small">Loading files…</div>}
        {!loading && files.length === 0 && <div className="empty-small">No supported source files found</div>}
        {tree.map((node) => <TreeNode key={node.path} node={node} depth={0} selectedFile={selectedFile} expanded={expanded} toggle={toggle} onSelect={onSelect} />)}
      </div>
    </aside>
  );
}
