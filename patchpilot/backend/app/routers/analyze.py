import json
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, FileResponse

from app.indexing.indexer import store
from app.llm.client import LLMClient
from app.llm.parser import ParseError, parse_insufficient_context, validate_response
from app.retrieval.hybrid import retrieve
from app.retrieval.prompt_builder import build_prompt
from app.schemas import AnalyzeInput, AnalysisResult, PatchActionResult, PatchPreview
from app.verify.loop import verify_patch
from app.verify.patch_apply import git_apply

router = APIRouter(prefix="/api/analyze", tags=["analyze"])
runs: dict[str, AnalysisResult] = {}
run_repos: dict[str, str] = {}
rejected_runs: set[str] = set()
accepted_runs: set[str] = set()


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("")
async def analyze(payload: AnalyzeInput):
    """Stream the five runtime phases: retrieve, generate, validate, verify, and finish."""
    repo = store.get(payload.repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    if repo.get("status") != "ready":
        raise HTTPException(409, "Repository is not ready")

    run_id = str(uuid.uuid4())
    run_repos[run_id] = payload.repo_id

    async def stream():
        yield sse("retrieving", {"run_id": run_id, "step": "retrieving"})
        retrieved = retrieve(repo, payload.query, payload.stack_trace or "", top_k=5)
        yield sse("retrieved", {"run_id": run_id, "count": len(retrieved), "chunks": retrieved})

        yield sse("generating", {"run_id": run_id, "step": "generating"})
        prompt = build_prompt(retrieved, payload.query or payload.stack_trace or "")
        try:
            response = await LLMClient().generate(prompt)
        except Exception as exc:
            result = AnalysisResult(run_id=run_id, status="failed", reason=f"LLM request failed: {exc}", retrieved=retrieved)
            runs[run_id] = result
            yield sse("failed", result.model_dump())
            return

        repo_root = Path(repo["source_root"]).resolve()
        insufficient = parse_insufficient_context(response)
        if insufficient:
            result = AnalysisResult(
                run_id=run_id,
                status="insufficient_context",
                reason=insufficient,
                retrieved=retrieved,
            )
            runs[run_id] = result
            yield sse("done", result.model_dump())
            return

        try:
            location, root_cause, diff = validate_response(response, retrieved, repo_root)
        except ParseError as exc:
            retry_prompt = f"{prompt}\n\n[REFORMAT ERROR]\n{exc}\nReturn only the exact required three-section format."
            try:
                retry_response = await LLMClient().generate(retry_prompt)
                location, root_cause, diff = validate_response(retry_response, retrieved, repo_root)
                yield sse("retrying", {"run_id": run_id, "reason": str(exc)})
            except (ParseError, Exception) as retry_exc:
                reason = str(retry_exc) if str(retry_exc) else "Malformed model output"
                result = AnalysisResult(
                    run_id=run_id,
                    status="unverified",
                    reason=reason,
                    retrieved=retrieved,
                )
                runs[run_id] = result
                yield sse("done", result.model_dump())
                return

        result = AnalysisResult(
            run_id=run_id,
            status="patch_ready",
            location=location,
            root_cause=root_cause,
            diff=diff,
            retrieved=retrieved,
        )
        runs[run_id] = result
        yield sse("patch_ready", result.model_dump())
        yield sse("verifying", {"run_id": run_id, "step": "verifying"})
        try:
            verification = await verify_patch(repo_root, diff, prompt, retrieved)
        except Exception as exc:
            verification_result = AnalysisResult(
                run_id=run_id,
                status="failed",
                location=location,
                root_cause=root_cause,
                diff=diff,
                test_output=str(exc),
                reason=f"Verification failed: {exc}",
                retrieved=retrieved,
            )
        else:
            status = verification.status
            if verification.status == "verified" and verification.retried:
                status = "self_fixed"
            verification_result = AnalysisResult(
                run_id=run_id,
                status=status,
                location=location,
                root_cause=root_cause,
                diff=verification.diff,
                test_output=verification.test_output,
                reason=verification.reason,
                retrieved=retrieved,
            )
        runs[run_id] = verification_result
        yield sse("done", verification_result.model_dump())

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{run_id}/apply")
async def apply_patch(run_id: str):
    result = runs.get(run_id)
    if not result or not result.diff:
        raise HTTPException(404, "Patch not found")
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8") as handle:
        handle.write(result.diff)
        path = handle.name
    return FileResponse(path, media_type="text/plain", filename=f"{run_id}.patch")


def _patch_target(diff: str) -> str:
    headers = list(re.finditer(r"^--- (?:a/)?(.+)\n\+\+\+ (?:b/)?(.+)$", diff, re.MULTILINE))
    if len(headers) != 1:
        raise HTTPException(422, "Patch file headers are malformed")
    old_path, new_path = (value.replace("\\", "/").strip() for value in headers[0].groups())
    target = PurePosixPath(new_path)
    if old_path != new_path or target.is_absolute() or ".." in target.parts:
        raise HTTPException(422, "Patch target path is invalid")
    return new_path


@router.get("/{run_id}/preview", response_model=PatchPreview)
def preview_patch(run_id: str) -> PatchPreview:
    result = runs.get(run_id)
    repo_id = run_repos.get(run_id)
    if not result or not result.diff or not repo_id:
        raise HTTPException(404, "Patch preview not found")
    repo = store.get(repo_id)
    if not repo:
        raise HTTPException(404, "Repository is no longer indexed")

    target = _patch_target(result.diff)
    if result.location and result.location.file.replace("\\", "/") != target:
        raise HTTPException(422, "Patch target does not match the analyzed file")
    original_root = Path(repo["source_root"]).resolve()
    original_path = (original_root / target).resolve()
    if original_root not in original_path.parents or not original_path.is_file():
        raise HTTPException(404, "Patch target file not found")
    original = original_path.read_text(encoding="utf-8", errors="replace")

    temporary_root = Path(tempfile.mkdtemp(prefix="patchpilot-preview-"))
    try:
        preview_root = temporary_root / "repo"
        shutil.copytree(
            original_root,
            preview_root,
            ignore=shutil.ignore_patterns(".git", "node_modules", "dist", "__pycache__", ".venv", "venv"),
        )
        subprocess.run(["git", "init", "--quiet"], cwd=preview_root, check=True, capture_output=True)
        applied, error = git_apply(preview_root, result.diff)
        if not applied:
            raise HTTPException(422, f"Patch preview could not be applied: {error}")
        modified = (preview_root / target).read_text(encoding="utf-8", errors="replace")
        return PatchPreview(file=target, original=original, modified=modified)
    finally:
        shutil.rmtree(temporary_root, ignore_errors=True)


@router.post("/{run_id}/accept", response_model=PatchActionResult)
def accept_patch(run_id: str) -> PatchActionResult:
    result = runs.get(run_id)
    repo_id = run_repos.get(run_id)
    if not result or not result.diff or not repo_id:
        raise HTTPException(404, "Patch not found")
    if run_id in accepted_runs:
        raise HTTPException(409, "This patch was already accepted")
    if run_id in rejected_runs:
        raise HTTPException(409, "This patch was already rejected")
    repo = store.get(repo_id)
    if not repo:
        raise HTTPException(404, "Repository is no longer indexed")

    target = _patch_target(result.diff)
    if result.location and result.location.file.replace("\\", "/") != target:
        raise HTTPException(422, "Patch target does not match the analyzed file")
    repo_root = Path(repo["source_root"]).resolve()
    target_path = (repo_root / target).resolve()
    if repo_root not in target_path.parents:
        raise HTTPException(422, "Patch target escapes the repository")
    applied, error = git_apply(repo_root, result.diff)
    if not applied:
        raise HTTPException(409, f"Patch was not applied: {error}")
    accepted_runs.add(run_id)
    return PatchActionResult(status="accepted", file=target, message="Patch applied to the repository.")


@router.post("/{run_id}/reject", response_model=PatchActionResult)
def reject_patch(run_id: str) -> PatchActionResult:
    result = runs.get(run_id)
    if not result or not result.diff:
        raise HTTPException(404, "Patch not found")
    if run_id in accepted_runs:
        raise HTTPException(409, "This patch was already accepted")
    rejected_runs.add(run_id)
    return PatchActionResult(status="rejected", message="Patch rejected. Repository files were not changed.")
