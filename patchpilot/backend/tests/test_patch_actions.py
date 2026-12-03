import subprocess
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.routers import analyze
from app.schemas import AnalysisResult, PatchLocation


PATCH = """--- a/module.py
+++ b/module.py
@@ -1,2 +1,2 @@
 def value():
-    return 1
+    return 2
"""


@pytest.fixture
def patch_run(tmp_path: Path, monkeypatch):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    target = repo_root / "module.py"
    target.write_text("def value():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "--quiet"], cwd=repo_root, check=True)
    repo_id = "test-repo"
    run_id = "test-run"
    monkeypatch.setattr(analyze.store, "get", lambda requested: {
        "repo_id": repo_id,
        "source_root": str(repo_root),
        "status": "ready",
    } if requested == repo_id else None)
    analyze.runs[run_id] = AnalysisResult(
        run_id=run_id,
        status="unverified",
        location=PatchLocation(file="module.py", line=2),
        diff=PATCH,
    )
    analyze.run_repos[run_id] = repo_id
    analyze.accepted_runs.discard(run_id)
    analyze.rejected_runs.discard(run_id)
    yield run_id, repo_root, target
    analyze.runs.pop(run_id, None)
    analyze.run_repos.pop(run_id, None)
    analyze.accepted_runs.discard(run_id)
    analyze.rejected_runs.discard(run_id)


def test_preview_shows_changes_without_modifying_repository(patch_run):
    run_id, _, target = patch_run

    preview = analyze.preview_patch(run_id)

    assert preview.original == "def value():\n    return 1\n"
    assert preview.modified == "def value():\n    return 2\n"
    assert target.read_text(encoding="utf-8").endswith("return 1\n")


def test_accept_applies_patch_only_after_explicit_action(patch_run):
    run_id, _, target = patch_run

    accepted = analyze.accept_patch(run_id)

    assert accepted.status == "accepted"
    assert target.read_text(encoding="utf-8").endswith("return 2\n")
    with pytest.raises(HTTPException) as error:
        analyze.accept_patch(run_id)
    assert error.value.status_code == 409


def test_reject_keeps_repository_unchanged(patch_run):
    run_id, _, target = patch_run

    rejected = analyze.reject_patch(run_id)

    assert rejected.status == "rejected"
    assert target.read_text(encoding="utf-8").endswith("return 1\n")
    with pytest.raises(HTTPException) as error:
        analyze.accept_patch(run_id)
    assert error.value.status_code == 409


def test_patch_target_rejects_multiple_files_and_traversal():
    with pytest.raises(HTTPException):
        analyze._patch_target(PATCH + "\n--- a/second.py\n+++ b/second.py\n@@ -1 +1 @@\n-a\n+b\n")
    with pytest.raises(HTTPException):
        analyze._patch_target("--- a/../../outside.py\n+++ b/../../outside.py\n@@ -1 +1 @@\n-a\n+b\n")
