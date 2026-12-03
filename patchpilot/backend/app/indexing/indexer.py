import pickle
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from app.config import get_settings
from app.indexing.chunker import chunk_file
from app.indexing.ingest import iter_source_files
from app.schemas import ChunkSchema, IndexResult

try:
    import chromadb
except Exception:  # pragma: no cover
    chromadb = None

try:
    from rank_bm25 import BM25Okapi
except Exception:  # pragma: no cover
    BM25Okapi = None


def tokenize(text: str) -> list[str]:
    # Normalize identifiers so queries such as processRefund and process_refund can match.
    import re
    pieces = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[A-Z]+(?=[A-Z][a-z]|[0-9]|\b)", text)
    tokens: list[str] = []
    for piece in pieces:
        tokens.append(piece.lower())
        tokens.extend(part.lower() for part in re.split(r"_+", piece) if part)
        tokens.extend(part.lower() for part in re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", piece).split())
    return list(dict.fromkeys(tokens))


class IndexStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.repos: dict[str, dict] = {}
        self.status_lock = threading.Lock()
        self._load()

    def _load(self):
        for path in self.data_dir.glob("*.pickle"):
            try:
                with path.open("rb") as handle:
                    payload = pickle.load(handle)
                self.repos[payload["repo_id"]] = payload
            except Exception:
                continue

    def get(self, repo_id: str) -> Optional[dict]:
        return self.repos.get(repo_id)

    def list(self) -> list[dict]:
        return list(self.repos.values())

    def save(self, payload: dict):
        repo_id = payload["repo_id"]
        payload_path = self.data_dir / f"{repo_id}.pickle"
        with payload_path.open("wb") as handle:
            pickle.dump(payload, handle)
        with self.status_lock:
            self.repos[repo_id] = payload


store = IndexStore(get_settings().chroma_dir)


def index_repo(repo_id: str, root: Path, progress: Callable[[float], None]) -> IndexResult:
    """Build per-repository AST chunks, Chroma metadata, and a persisted BM25 index."""
    started = time.monotonic()
    files = list(iter_source_files(root))
    chunks: list[ChunkSchema] = []
    for index, path in enumerate(files, start=1):
        chunks.extend(chunk_file(repo_id, root, path))
        progress(min(0.95, index / max(len(files), 1)))

    chroma_count = 0
    if chromadb is not None:
        try:
            settings = get_settings()
            client = chromadb.PersistentClient(path=str(settings.chroma_dir))
            collection = client.get_or_create_collection(
                name=f"repo_{repo_id}"[:63].replace("_", "-"),
                metadata={"repo_id": repo_id},
            )
            collection.delete(where={"repo_id": repo_id})
            if chunks:
                collection.add(
                    ids=[f"{repo_id}:{i}" for i in range(len(chunks))],
                    documents=[chunk.code for chunk in chunks],
                    metadatas=[chunk.model_dump(exclude={"code"}) for chunk in chunks],
                )
            chroma_count = collection.count()
        except Exception:
            chroma_count = 0

    bm25 = BM25Okapi([
        tokenize(f"{chunk.code} {chunk.symbol_name} {chunk.file_path}")
        for chunk in chunks
    ]) if BM25Okapi and chunks else None
    existing = store.get(repo_id) or {}
    payload = {
        **existing,
        "repo_id": repo_id,
        "source_root": str(root),
        "status": "ready",
        "files": len(files),
        "chunks": len(chunks),
        "chunk_data": [chunk.model_dump() for chunk in chunks],
        "bm25": bm25,
        "chroma_count": chroma_count,
        "progress": 1.0,
    }
    store.save(payload)
    progress(1.0)
    return IndexResult(
        repo_id=repo_id,
        files=len(files),
        chunks=len(chunks),
        duration=time.monotonic() - started,
    )
