# PatchPilot

PatchPilot is a grounded bug-localization and auto-fix assistant. It indexes a repository, retrieves relevant code with stack-trace pinning plus BM25/RRF hybrid search, asks a local coding model for a minimal patch, and verifies that patch in a sandbox.

## Prerequisites

- Windows 10/11 with PowerShell
- Python 3.11
- Node.js 20+
- Git
- Docker Desktop (recommended)
- Ollama (for end-to-end model inference)

## Local development

Create environment variables from the template:

```powershell
Copy-Item .env.example .env
```

Install and run the backend:

```powershell
cd patchpilot\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH='.'
uvicorn app.main:app --reload --port 8000
```

In another terminal, run the frontend:

```powershell
cd patchpilot\frontend
npm install --legacy-peer-deps
npm run dev
```

Open `http://localhost:5173`.

## Docker

```powershell
docker compose -f patchpilot/docker-compose.yml up --build
```

After Ollama starts, install the model once:

```powershell
docker exec -it patchpilot-ollama-1 ollama pull qwen2.5-coder:3b
```

The web UI is available at `http://localhost:5173`.

## 5-minute demo

1. Start Ollama, the backend, and frontend.
2. Open the UI and choose **Add repo**.
3. Enter the absolute path to `patchpilot\examples\refund-service`.
4. Wait for indexing to finish.
5. In Chat, enter:

   ```text
   Refund API crashes when order id is null
   ```

6. Choose **Generate fix**. For stack-trace-guided localization, include the trace in the prompt:

   ```text
   Error: Order id is required
       at processRefund (...\src\services\payment.js:53:13)
   ```

7. Browse files in Explorer, inspect the proposed change in the side-by-side editor, then explicitly **Accept** or **Reject** it. Accept revalidates and applies the patch to the selected repository; Reject leaves repository files unchanged.
8. The sample intentionally has a failing null-order test. The baseline guard can therefore report `baseline_failing`; the UI will not claim the patch is verified unless verification succeeds. General questions use **Ask** instead of generating a patch.

Run the sample tests directly. One test is expected to fail until the bug is fixed:

```powershell
cd patchpilot\examples\refund-service
npm test
```

## Training

Mine commit pairs:

```powershell
python training/build_dataset.py https://github.com/example/repo1 https://github.com/example/repo2 --output training/dataset.jsonl --limit 400
python training/validate_dataset.py training/dataset.jsonl
```

Open `training/finetune_lora.ipynb` in Google Colab with a T4 GPU. It loads Qwen2.5-Coder-3B in 4-bit, trains LoRA r=16, and exports the merged model. Merge, convert to GGUF q4_k_m, and create an Ollama model with [export_to_ollama.md](training/export_to_ollama.md).

## API

- `POST /api/repos`
- `GET /api/repos`
- `GET /api/repos/{id}/status`
- `DELETE /api/repos/{id}`
- `GET /api/repos/{id}/files`
- `GET /api/repos/{id}/file?path=...`
- `POST /api/chat`
- `POST /api/analyze`
- `GET /api/analyze/{run_id}/preview`
- `POST /api/analyze/{run_id}/accept`
- `POST /api/analyze/{run_id}/reject`
- `POST /api/analyze/{run_id}/apply`
- `GET /api/health`

## End-to-end workflow

1. **Add a repository:** The API clones a GitHub URL or accepts a local path, filters source files, and starts a background index job.
2. **Ingest:** Ingestion ignores generated directories, lockfiles, binary files, and source files larger than 500 KB.
3. **Chunk:** Tree-sitter extracts functions, methods, classes, and routes. Every chunk includes repository ID, file, symbol, language, exact line range, and numbered source. Files without usable AST symbols use 60-line windows with 10-line overlap.
4. **Index:** Chunks are persisted in ChromaDB when available and indexed for BM25. Repository metadata and chunk data are persisted with pickle.
5. **Retrieve:** Stack traces are parsed and matching chunks are pinned first. Direct callees are added, then BM25 and lexical fallback rankings are fused with Reciprocal Rank Fusion (RRF).
6. **Prompt:** The highest-ranked chunks are rendered into a 3500-token context and sent with the exact debugging system prompt.
7. **Generate:** Ollama or vLLM returns the Location, Root Cause, and Patch sections. The parser validates evidence, line ranges, and `git apply --check`.
8. **Verify:** PatchPilot copies the repository, runs the baseline tests, applies the patch to a copy, runs tests, and permits one test-failure self-fix retry.
9. **Review and apply:** The VS Code-style UI has a repository Explorer, read-only Monaco editor, and multi-turn chat. Splitters resize the three panels, and each side panel can collapse. **Ask** answers questions with retrieved source references; **Generate fix** runs the bug-localization and verification pipeline.
10. **Accept or reject:** A patch preview is generated in a temporary copy. Accept applies the proposed single-file patch to the indexed repository only after another `git apply --check`; Reject records the decision without changing files. A green verification label is shown only when tests passed. The `/apply` route remains available for downloading a patch file.

## Algorithms and models

| Area | Implementation |
|---|---|
| AST parsing | Tree-sitter for Python, JavaScript, TypeScript, and Java |
| Tokenization | Lowercase identifiers plus snake_case and camelCase splitting |
| Sparse retrieval | `BM25Okapi` over normalized source, symbol, and file-path tokens |
| Lexical fallback | Normalized identifier overlap across source, symbol, and file path; zero-match chunks are excluded. Production semantic embeddings are not wired end-to-end |
| Rank fusion | Reciprocal Rank Fusion: `sum(1 / (60 + rank))` across rankings |
| Stack trace handling | Regex parsing plus file/symbol/line matching and direct-callee discovery |
| Prompt limit | Approximate 4-character-per-token budgeting capped at 3500 tokens |
| Structured generation | Ollama native `/api/generate` or vLLM OpenAI-compatible `/v1/chat/completions` |
| Determinism | Temperature `0.1`, seed `42`, fixed retry count, and 600-second request timeout |
| Patch validation | Section parsing, retrieved-file/line validation, and `git apply --check` |
| Verification | Baseline test run, isolated temp copy, Docker or subprocess fallback, 120-second timeout, one self-fix retry |

## What works

- Docker Desktop, Ollama, backend, frontend, and Compose containers run.
- Repository ingestion, file filtering, AST/window chunking, status polling, and repository listing work.
- BM25, token normalization, lexical fallback, RRF, direct-callee discovery, stack-trace pinning, and top-5 retrieval work.
- The refund sample is indexed in Docker and its `processRefund` chunk can be pinned by a matching stack trace.
- Ollama downloaded `qwen2.5-coder:3b` and answered a direct smoke prompt after CPU model loading.
- The UI builds, frontend tests pass, backend tests pass, and Docker health endpoints respond.
- SSE streams retrieval, generation, retry, verification, and terminal states.
- The resizable three-panel UI, repository file tree, read-only Monaco editor, multi-turn Q&A, grounded source references, side-by-side patch preview, and explicit accept/reject workflow are implemented.

## What is not working or incomplete

- The Docker Ollama model is loaded on CPU and cold model loading is slow; a GPU or faster CPU is needed for practical inference.
- The sample’s first end-to-end model patch did not apply cleanly, so it was marked `unverified` rather than verified.
- The sample has a failing null-order test, so baseline verification returns `baseline_failing` instead of claiming a passing patch.
- Chroma semantic embeddings are not fully configured in the live ranking path; the active fallback is lexical overlap.
- Re-index existing repositories to rebuild BM25 with symbol and file-path tokens; lexical fallback uses those fields immediately.
- The dataset miner, teacher root-cause generation, assistant-only training mask, and dataset re-application validation are incomplete.
- Notebook evaluation counters are placeholders rather than real format-compliance and patch-application metrics.
- Docker verification requires Docker Desktop plus sufficient memory; subprocess fallback is available.
- SSE reconnect is limited to UI offline state and does not replay missed packets.
- Chat, analysis runs, and accept/reject decisions are currently held in backend memory; they are not durable across backend restarts.
- Security controls such as full rate limiting and request-size middleware are not implemented despite settings.
- The fine-tuned LoRA adapter is not part of this running deployment.

## Assumptions & Known Limitations

- Ollama or vLLM must run and expose the configured model.
- Docker is preferred for verification; fallback mode executes tests in a temporary copy.
- Docker Desktop must be running for Docker sandbox mode on Windows.
- The dataset miner requires real public repositories and a functioning Git network connection.
- Teacher-root-cause generation is represented as a Colab/integration step and must be supplied before final dataset export.
- Chroma semantic embeddings currently fall back to exact/document scoring unless embedding collection support is configured.
- The frontend uses SSE through `fetch`; automatic reconnect is shown as an offline indicator rather than replaying a lost stream.
- Large monorepos may require additional memory and indexing time.
