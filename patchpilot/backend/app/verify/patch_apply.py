import subprocess
from pathlib import Path


def git_apply_check(repo_root: Path, diff: str) -> tuple[bool, str]:
    patch_path = repo_root / "patchpilot_verify.patch"
    patch_path.write_text(diff, encoding="utf-8", newline="\n")
    try:
        result = subprocess.run(
            ["git", "apply", "--check", "--recount", str(patch_path)],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode == 0, result.stderr.strip()
    finally:
        patch_path.unlink(missing_ok=True)


def git_apply(repo_root: Path, diff: str) -> tuple[bool, str]:
    check_ok, check_error = git_apply_check(repo_root, diff)
    if not check_ok:
        return False, check_error
    patch_path = repo_root / "patchpilot_verify.patch"
    patch_path.write_text(diff, encoding="utf-8", newline="\n")
    try:
        result = subprocess.run(
            ["git", "apply", "--recount", str(patch_path)],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode == 0, result.stderr.strip()
    finally:
        patch_path.unlink(missing_ok=True)
