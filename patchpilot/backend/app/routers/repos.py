import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.indexing.indexer import index_repo, store
from app.indexing.ingest import clone_repo, iter_source_files, repo_id_for, safe_resolve_source
from app.schemas import RepoInfo, RepoInput, RepoStatus

router = APIRouter(prefix="/api/repos", tags=["repos"])
workers: dict[str, threading.Thread] = {}


@router.post("", status_code=202)
def add_repo(payload: RepoInput) -> dict:
    if not payload.url and not payload.path:
        raise HTTPException(422, "Provide either url or path")
    source = payload.url or payload.path
    repo_id = repo_id_for(source)
    root = Path("data/repos") / repo_id

    info = {
        "repo_id": repo_id,
        "source": source,
        "status": "indexing",
        "files": 0,
        "chunks": 0,
        "indexed_at": None,
        "progress": 0.0,
        "error": None,
    }
    store.save(info)

    def progress(value: float):
        current = store.get(repo_id) or info
        current["progress"] = value
        store.save(current)

    def worker():
        try:
            if payload.url:
                if urlparse(payload.url).scheme not in {"http", "https", "git", "ssh"}:
                    raise ValueError("Unsupported repository URL")
                if root.exists():
                    shutil.rmtree(root)
                repo_root = clone_repo(payload.url, root)
            else:
                repo_root = safe_resolve_source(payload.path, Path.cwd())
                if not repo_root.exists() or not repo_root.is_dir():
                    raise ValueError("Local repository path does not exist")
            result = index_repo(repo_id, repo_root, progress)
            current = store.get(repo_id) or info
            current.update(
                status="ready",
                files=result.files,
                chunks=result.chunks,
                progress=1.0,
                indexed_at=datetime.utcnow(),
            )
            store.save(current)
        except Exception as exc:
            current = store.get(repo_id) or info
            current.update(status="failed", progress=0.0, error=str(exc))
            store.save(current)

    thread = threading.Thread(target=worker, daemon=True)
    workers[repo_id] = thread
    thread.start()
    return {"repo_id": repo_id}


@router.get("")
def list_repos() -> list[RepoInfo]:
    return [RepoInfo(**item) for item in store.list()]


@router.get("/{repo_id}/status")
def repo_status(repo_id: str) -> RepoInfo:
    item = store.get(repo_id)
    if not item:
        raise HTTPException(404, "Repository not found")
    return RepoInfo(**item)


@router.delete("/{repo_id}", status_code=204)
def delete_repo(repo_id: str):
    item = store.get(repo_id)
    if not item:
        raise HTTPException(404, "Repository not found")
    root = Path(item.get("source_root", "")).resolve()
    managed_root = (Path("data/repos").resolve() / repo_id).resolve()
    if root == managed_root and root.exists() and root.is_dir():
        shutil.rmtree(root)
    payload = Path(store.data_dir) / f"{repo_id}.pickle"
    if payload.exists():
        payload.unlink()
    store.repos.pop(repo_id, None)


@router.get("/{repo_id}/file")
def get_file(repo_id: str, path: str):
    item = store.get(repo_id)
    if not item:
        raise HTTPException(404, "Repository not found")
    root = Path(item["source_root"])
    requested = (root / path).resolve()
    if root.resolve() not in requested.parents:
        raise HTTPException(400, "Invalid file path")
    if not requested.is_file():
        raise HTTPException(404, "File not found")
    if requested.stat().st_size > 500 * 1024:
        raise HTTPException(413, "File too large")
    return {"path": path, "content": requested.read_text(encoding="utf-8", errors="replace")}


@router.get("/{repo_id}/files")
def list_repo_files(repo_id: str) -> list[str]:
    item = store.get(repo_id)
    if not item:
        raise HTTPException(404, "Repository not found")
    if item.get("status") != "ready":
        raise HTTPException(409, "Repository is not ready")
    root = Path(item["source_root"]).resolve()
    return sorted(path.relative_to(root).as_posix() for path in iter_source_files(root))
