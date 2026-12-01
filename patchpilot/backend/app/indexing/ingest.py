import re
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

LOCKFILES = {
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "poetry.lock", "Pipfile.lock", "Cargo.lock", "Gemfile.lock",
}
IGNORED_DIRS = {
    ".git", "node_modules", "dist", "build", "venv", ".venv",
    "__pycache__", ".tox", ".mypy_cache",
}
ALLOWED_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".java"}


def repo_id_for(source: str) -> str:
    clean = source.rstrip("/").lower()
    name = re.sub(r"[^a-z0-9]+", "-", clean).strip("-")
    return name[-80:] or "repo"


def clone_repo(url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "--depth", "1", url, str(destination)],
        check=True,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return destination


def safe_resolve_source(source: str, base: Path) -> Path:
    path = Path(source).expanduser()
    if not path.is_absolute():
        path = (base / path).resolve()
    return path.resolve()


def iter_source_files(root: Path) -> Iterable[Path]:
    """Yield only small, supported source files outside generated directories."""
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.name in LOCKFILES:
            continue
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        try:
            if path.stat().st_size > 500 * 1024:
                continue
        except OSError:
            continue
        yield path
