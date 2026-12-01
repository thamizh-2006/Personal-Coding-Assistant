import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.llm.client import LLMClient
from app.llm.parser import ParseError, validate_response
from app.verify.patch_apply import git_apply
from app.verify.sandbox import copy_repo, detect_test_command, run_tests


@dataclass
class VerificationResult:
    status: str
    test_output: str = ""
    diff: Optional[str] = None
    retried: bool = False
    reason: Optional[str] = None


async def verify_patch(
    repo_root: Path,
    diff: str,
    prompt: str,
    retrieved: list[dict],
) -> VerificationResult:
    """Run baseline tests, apply/execute the patch, then permit exactly one self-fix retry."""
    test_command = detect_test_command(repo_root)
    baseline_root = copy_repo(repo_root)
    try:
        if test_command is None:
            return VerificationResult(status="no_tests", diff=diff)

        baseline_code, baseline_output = run_tests(baseline_root, test_command)
        if baseline_code != 0:
            return VerificationResult(
                status="baseline_failing",
                test_output=baseline_output,
                diff=diff,
                reason="Repository test suite already fails before patch application",
            )

        patched_root = copy_repo(repo_root)
        applied, apply_error = git_apply(patched_root, diff)
        if not applied:
            return VerificationResult(
                status="unverified",
                diff=diff,
                test_output=apply_error,
                reason=f"Patch could not be applied: {apply_error}",
            )

        test_code, test_output = run_tests(patched_root, test_command)
        if test_code == 0:
            return VerificationResult(status="verified", test_output=test_output, diff=diff)

        retry_prompt = (
            f"{prompt}\n\n[TEST FAILURE - LAST 3000 CHARS]\n{test_output}\n"
            "Produce exactly one corrected minimal patch in the required format."
        )
        try:
            retry_response = await LLMClient().generate(retry_prompt)
            _, _, retry_diff = validate_response(retry_response, retrieved, patched_root)
        except Exception as exc:
            return VerificationResult(
                status="tests_failed",
                test_output=test_output,
                diff=diff,
                reason=f"Self-fix generation failed: {exc}",
            )

        retried_applied, retried_error = git_apply(patched_root, retry_diff)
        if not retried_applied:
            return VerificationResult(
                status="tests_failed",
                test_output=test_output,
                diff=diff,
                reason=f"Retry patch could not be applied: {retried_error}",
            )

        retry_code, retry_output = run_tests(patched_root, test_command)
        if retry_code == 0:
            return VerificationResult(
                status="verified",
                test_output=retry_output,
                diff=retry_diff,
                retried=True,
            )
        return VerificationResult(
            status="tests_failed",
            test_output=retry_output,
            diff=retry_diff,
            retried=True,
            reason="Tests still fail after one self-fix attempt",
        )
    finally:
        shutil.rmtree(baseline_root, ignore_errors=True)
