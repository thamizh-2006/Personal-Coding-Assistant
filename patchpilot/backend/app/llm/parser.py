import re
import subprocess
from pathlib import Path
from typing import Optional

from app.schemas import ChunkSchema, PatchLocation


class ParseError(ValueError):
    pass


def parse_insufficient_context(response: str) -> Optional[str]:
    match = re.match(r"^INSUFFICIENT_CONTEXT:\s*(.+)$", response.strip(), re.DOTALL)
    return match.group(1).strip() if match else None


def parse_location(response: str) -> tuple[str, int]:
    match = re.search(r"^## Location\s*\n(.+?)\s*\(Line\s+(\d+)\)\s*$", response, re.MULTILINE)
    if not match:
        raise ParseError("Missing or malformed ## Location section")
    return match.group(1).strip(), int(match.group(2))


def parse_root_cause(response: str) -> str:
    match = re.search(r"^## Root Cause\s*\n(.+?)(?=^## Patch\s*$)", response, re.MULTILINE | re.DOTALL)
    if not match:
        raise ParseError("Missing or malformed ## Root Cause section")
    return match.group(1).strip()


def parse_diff(response: str) -> str:
    match = re.search(r"```diff\s*(.*?)```", response, re.DOTALL)
    if not match:
        raise ParseError("Missing fenced unified diff")
    diff = match.group(1).strip()
    if "--- " not in diff or "+++ " not in diff or "@@" not in diff:
        raise ParseError("Patch is not a unified diff")
    return diff + "\n"


def validate_response(
    response: str,
    retrieved: list[dict],
    repo_root: Path,
) -> tuple[PatchLocation, str, str]:
    """Enforce the three-section format, retrieved evidence bounds, and git patch applicability."""
    insufficient = parse_insufficient_context(response)
    if insufficient:
        return PatchLocation(file="", line=0), insufficient, ""

    file_path, line = parse_location(response)
    root_cause = parse_root_cause(response)
    diff = parse_diff(response)

    chunks = [ChunkSchema(**item["chunk"]) for item in retrieved]
    valid_files = {chunk.file_path.replace("\\", "/") for chunk in chunks}
    normalized_file = file_path.replace("\\", "/")
    if normalized_file not in valid_files:
        raise ParseError(f"Location file '{file_path}' is not in the retrieved chunks")

    matching_chunks = [chunk for chunk in chunks if chunk.file_path.replace("\\", "/") == normalized_file]
    if not any(chunk.start_line <= line <= chunk.end_line for chunk in matching_chunks):
        raise ParseError(f"Location line {line} is outside retrieved ranges for '{file_path}'")

    diff_header = re.search(r"^--- (?:a/)?(.+)\n\+\+\+ (?:b/)?(.+)$", diff, re.MULTILINE)
    if not diff_header:
        raise ParseError("Diff paths are malformed")
    diff_file = diff_header.group(2).strip()
    if diff_file not in valid_files:
        raise ParseError(f"Diff file '{diff_file}' is not in the retrieved chunks")

    with (repo_root / "patchpilot_validation.patch").open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(diff)
    try:
        result = subprocess.run(
            ["git", "apply", "--check", "--recount", str(repo_root / "patchpilot_validation.patch")],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise ParseError(result.stderr.strip() or "git apply --check failed")
    finally:
        (repo_root / "patchpilot_validation.patch").unlink(missing_ok=True)

    return PatchLocation(file=file_path, line=line), root_cause, diff
