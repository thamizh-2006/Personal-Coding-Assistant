import re
from collections import defaultdict
from typing import Iterable

from app.indexing.indexer import tokenize
from app.schemas import ChunkSchema
from app.retrieval.stacktrace import StackFrame, parse_stacktrace


def reciprocal_rank_fusion(
    ranked_lists: Iterable[list[str]],
    k: int = 60,
) -> dict[str, float]:
    # RRF rewards chunks that appear in multiple rankings without comparing raw score scales.
    scores: dict[str, float] = defaultdict(float)
    for ranked in ranked_lists:
        for rank, item in enumerate(ranked, start=1):
            scores[item] += 1.0 / (k + rank)
    return dict(scores)


def _ids_for_chunks(chunks: list[ChunkSchema]) -> dict[str, ChunkSchema]:
    return {
        f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}:{chunk.symbol_name}": chunk
        for chunk in chunks
    }


def _unique_chunks(chunks: list[ChunkSchema]) -> list[ChunkSchema]:
    unique: dict[str, ChunkSchema] = {}
    for chunk in chunks:
        key = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}:{chunk.symbol_name}"
        unique.setdefault(key, chunk)
    return list(unique.values())


def _lexical_rank(query: str, chunks: list[ChunkSchema], limit: int) -> list[str]:
    query_tokens = set(tokenize(query))
    if not query_tokens:
        return []
    scored: list[tuple[float, str]] = []
    by_id = _ids_for_chunks(chunks)
    for item_id, chunk in by_id.items():
        tokens = set(tokenize(
            f"{chunk.code} {chunk.symbol_name} {chunk.file_path}"
        ))
        overlap = len(query_tokens & tokens)
        if not overlap:
            continue
        score = overlap / max(len(query_tokens), 1)
        scored.append((score, item_id))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [item_id for _, item_id in scored[:limit]]


def bm25_rank(query: str, bm25, chunks: list[ChunkSchema], limit: int) -> list[str]:
    if bm25 is None or not chunks:
        return _lexical_rank(query, chunks, limit)
    scores = bm25.get_scores(tokenize(query))
    pairs = [
        (float(score), f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}:{chunk.symbol_name}")
        for chunk, score in zip(chunks, scores)
        if score > 0
    ]
    pairs.sort(key=lambda pair: (-pair[0], pair[1]))
    return [item_id for _, item_id in pairs[:limit]]


def direct_callees(pinned: list[ChunkSchema], all_chunks: list[ChunkSchema]) -> list[ChunkSchema]:
    names = {chunk.symbol_name for chunk in pinned}
    callees: list[ChunkSchema] = []
    name_re = re.compile(r"\b([A-Za-z_$][A-Za-z0-9_$]*)\s*\(")
    for chunk in pinned:
        found = set(name_re.findall(chunk.code))
        found -= names
        for candidate in all_chunks:
            if candidate.symbol_name in found and candidate not in pinned:
                callees.append(candidate)
    return _unique_chunks(callees)


def pinned_chunks(frames: list[StackFrame], chunks: list[ChunkSchema]) -> list[ChunkSchema]:
    pinned: list[ChunkSchema] = []
    for frame in frames:
        frame_path = frame.file.replace("\\", "/")
        candidates = [
            chunk for chunk in chunks
            if frame_path == chunk.file_path.replace("\\", "/")
            or frame_path.endswith("/" + chunk.file_path.replace("\\", "/"))
            or chunk.file_path.replace("\\", "/").endswith("/" + frame_path)
            and chunk.start_line <= frame.line <= chunk.end_line
        ]
        candidates = [
            chunk for chunk in candidates
            if chunk.start_line <= frame.line <= chunk.end_line
        ]
        if not candidates:
            candidates = [
                chunk for chunk in chunks
                if frame_path == chunk.file_path.replace("\\", "/")
                or frame_path.endswith("/" + chunk.file_path.replace("\\", "/"))
                or chunk.file_path.replace("\\", "/").endswith("/" + frame_path)
            ]
        if frame.function and frame.function not in {"<anonymous>", "<module>"}:
            function_name = frame.function.split()[-1].split(".")[-1]
            named = [chunk for chunk in candidates if chunk.symbol_name == function_name]
            if named:
                candidates = named
        if candidates:
            pinned.append(sorted(candidates, key=lambda chunk: abs(chunk.start_line - frame.line))[0])
    return _unique_chunks(pinned)


def retrieve(
    repo_payload: dict,
    query: str,
    stack_trace: str = "",
    top_k: int = 5,
) -> list[dict]:
    """Retrieve stack-pinned, direct-callee, semantic, and BM25 evidence for the prompt."""
    raw_chunks = repo_payload.get("chunk_data")
    if not isinstance(raw_chunks, list):
        raw_chunks = repo_payload.get("chunks", [])
    if not isinstance(raw_chunks, list):
        raw_chunks = []
    chunks = [ChunkSchema(**chunk) for chunk in raw_chunks]
    bm25 = repo_payload.get("bm25")
    frames = parse_stacktrace(stack_trace)
    pinned = pinned_chunks(frames, chunks)

    bm25_ids = bm25_rank(query or " ".join(frame.function for frame in frames), bm25, chunks, 10)
    semantic_ids = _lexical_rank(query or " ".join(frame.function for frame in frames), chunks, 10)
    rrf = reciprocal_rank_fusion([semantic_ids, bm25_ids])
    by_id = _ids_for_chunks(chunks)

    ranked = sorted(rrf, key=lambda item_id: (-rrf[item_id], item_id))
    final_ids: list[str] = []
    sources: dict[str, set[str]] = defaultdict(set)

    for chunk in pinned:
        item_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}:{chunk.symbol_name}"
        if item_id not in final_ids:
            final_ids.append(item_id)
            sources[item_id].add("Stack trace")
    for chunk in direct_callees(pinned, chunks):
        item_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}:{chunk.symbol_name}"
        if item_id not in final_ids:
            final_ids.append(item_id)

    for item_id in ranked:
        if item_id in final_ids:
            continue
        if item_id in semantic_ids:
            sources[item_id].add("Semantic")
        if item_id in bm25_ids:
            sources[item_id].add("BM25")
        final_ids.append(item_id)
        if len(final_ids) >= top_k:
            break

    output = []
    for index, item_id in enumerate(final_ids[:top_k]):
        chunk = by_id[item_id]
        output.append({
            "rank": index + 1,
            "score": rrf.get(item_id, 1.0),
            "sources": sorted(sources[item_id]) or ["RRF"],
            "chunk": chunk.model_dump(),
        })
    return output
