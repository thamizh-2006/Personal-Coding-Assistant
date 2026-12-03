import type { ChatResponse, PatchPreview, RepoInfo } from "../types";

const API_BASE = "/api";

export async function getRepos(): Promise<RepoInfo[]> {
  const response = await fetch(`${API_BASE}/repos`);
  if (!response.ok) throw new Error(`Repository request failed (${response.status})`);
  return response.json();
}

export async function addRepo(url: string, path: string): Promise<{ repo_id: string }> {
  const source = (url || path).trim();
  const body = /^(https?:\/\/|git@)/i.test(source) ? { url: source } : { path: source };
  const response = await fetch(`${API_BASE}/repos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export async function getRepoFile(repoId: string, path: string): Promise<{ content: string }> {
  const response = await fetch(`${API_BASE}/repos/${encodeURIComponent(repoId)}/file?path=${encodeURIComponent(path)}`);
  if (!response.ok) throw new Error(`Could not load ${path}`);
  return response.json();
}

export async function getRepoFiles(repoId: string): Promise<string[]> {
  const response = await fetch(`${API_BASE}/repos/${encodeURIComponent(repoId)}/files`);
  if (!response.ok) throw new Error(`Could not list repository files (${response.status})`);
  return response.json();
}

export async function askChat(repoId: string, message: string, history: { role: string; text: string }[]): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_id: repoId, message, history }),
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export async function getPatchPreview(runId: string): Promise<PatchPreview> {
  const response = await fetch(`${API_BASE}/analyze/${encodeURIComponent(runId)}/preview`);
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export async function acceptPatch(runId: string): Promise<{ message: string; file?: string }> {
  const response = await fetch(`${API_BASE}/analyze/${encodeURIComponent(runId)}/accept`, { method: "POST" });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

export async function rejectPatch(runId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/analyze/${encodeURIComponent(runId)}/reject`, { method: "POST" });
  if (!response.ok) throw new Error(await response.text());
}

export async function getHealth(): Promise<Record<string, unknown>> {
  const response = await fetch(`${API_BASE}/health`);
  if (!response.ok) throw new Error("Backend offline");
  return response.json();
}
