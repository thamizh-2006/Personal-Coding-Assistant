import json
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, FileResponse

from app.indexing.indexer import store
from app.llm.client import LLMClient
from app.llm.parser import ParseError, parse_insufficient_context, validate_response
from app.retrieval.hybrid import retrieve
from app.retrieval.prompt_builder import build_prompt
from app.schemas import AnalyzeInput, AnalysisResult
from app.verify.loop import verify_patch

router = APIRouter(prefix="/api/analyze", tags=["analyze"])
runs: dict[str, AnalysisResult] = {}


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
