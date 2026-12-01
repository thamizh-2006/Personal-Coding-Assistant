import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AnalysisResult, HistoryItem, RepoInfo, RetrievedChunk } from "../types";

interface Store {
  repos: RepoInfo[];
  selectedRepoId: string;
  history: HistoryItem[];
  result: AnalysisResult | null;
  retrieved: RetrievedChunk[];
  selectedChunk: RetrievedChunk | null;
  fileContent: string;
  theme: "dark" | "light";
  setRepos: (repos: RepoInfo[]) => void;
  selectRepo: (repoId: string) => void;
  setResult: (result: AnalysisResult | null) => void;
  setRetrieved: (chunks: RetrievedChunk[]) => void;
  selectChunk: (chunk: RetrievedChunk) => void;
  setFileContent: (content: string) => void;
  addHistory: (item: HistoryItem) => void;
  toggleTheme: () => void;
}

export const useStore = create<Store>()(
  persist(
    (set) => ({
      repos: [],
      selectedRepoId: "",
      history: [],
      result: null,
      retrieved: [],
      selectedChunk: null,
      fileContent: "",
      theme: "dark",
      setRepos: (repos) => set((state) => ({
        repos,
        selectedRepoId: state.selectedRepoId || repos[0]?.repo_id || "",
      })),
      selectRepo: (selectedRepoId) => set({ selectedRepoId, result: null, retrieved: [], selectedChunk: null }),
      setResult: (result) => set({ result }),
      setRetrieved: (retrieved) => set({ retrieved }),
      selectChunk: (selectedChunk) => set({ selectedChunk }),
      setFileContent: (fileContent) => set({ fileContent }),
      addHistory: (item) => set((state) => ({ history: [item, ...state.history].slice(0, 30) })),
      toggleTheme: () => set((state) => ({ theme: state.theme === "dark" ? "light" : "dark" })),
    }),
    { name: "patchpilot-history", partialize: (state) => ({ history: state.history, theme: state.theme }) },
  ),
);
