export interface RepoInfo {
  repo_id: string;
  source: string;
  status: "queued" | "indexing" | "ready" | "failed";
  files: number;
  chunks: number;
  indexed_at?: string;
  progress: number;
  error?: string;
}

export interface Chunk {
  repo_id: string;
  file_path: string;
  symbol_name: string;
  symbol_type: string;
  language: string;
  start_line: number;
  end_line: number;
  code: string;
}

export interface RetrievedChunk {
  rank: number;
  score: number;
  sources: string[];
  chunk: Chunk;
}

export interface AnalysisResult {
  run_id: string;
  status: string;
  location?: { file: string; line: number };
  root_cause?: string;
  diff?: string;
  test_output?: string;
  reason?: string;
  retrieved: RetrievedChunk[];
}

export interface ChatResponse {
  answer: string;
  retrieved: RetrievedChunk[];
}

export interface PatchPreview {
  file: string;
  original: string;
  modified: string;
}

export interface HistoryItem {
  run_id: string;
  query: string;
  status: string;
  created_at: string;
}
