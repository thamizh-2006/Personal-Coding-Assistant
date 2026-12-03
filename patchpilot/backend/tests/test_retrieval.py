from app.retrieval.hybrid import bm25_rank, reciprocal_rank_fusion, retrieve
from app.retrieval.stacktrace import parse_stacktrace
from app.schemas import ChunkSchema


def _chunk(file_path, symbol_name, code, start_line=1, end_line=3):
    return {
        "repo_id": "repo",
        "file_path": file_path,
        "symbol_name": symbol_name,
        "symbol_type": "function",
        "language": "javascript",
        "start_line": start_line,
        "end_line": end_line,
        "code": code,
    }


def test_rrf_combines_rankings():
    scores = reciprocal_rank_fusion([
        ["a", "b", "c"],
        ["b", "a", "d"],
    ], k=60)
    assert scores["a"] > scores["c"]
    assert scores["b"] > scores["d"]


def test_parse_javascript_stacktrace():
    trace = "Error: refund failed\n    at processRefund (/app/src/services/payment.js:52:13)"
    frames = parse_stacktrace(trace)
    assert frames
    assert frames[0].file.endswith("src/services/payment.js")
    assert frames[0].line == 52
    assert frames[0].function == "processRefund"


def test_parse_windows_stacktrace_path_with_spaces():
    trace = r"    at processRefund (C:\projects\Personal Coding Assistant\src\services\payment.js:52:13)"
    frames = parse_stacktrace(trace)
    assert len(frames) == 1
    assert frames[0].file.endswith("src/services/payment.js")
    assert frames[0].line == 52


def test_stacktrace_pins_matching_chunk_first():
    chunks = [
        {
            "repo_id": "repo",
            "file_path": "src/services/payment.js",
            "symbol_name": "processRefund",
            "symbol_type": "function",
            "language": "javascript",
            "start_line": 52,
            "end_line": 60,
            "code": "52| async function processRefund(order) {",
        },
        {
            "repo_id": "repo",
            "file_path": "src/services/other.js",
            "symbol_name": "other",
            "symbol_type": "function",
            "language": "javascript",
            "start_line": 1,
            "end_line": 10,
            "code": "1| function other() { return payment(); }",
        },
    ]
    results = retrieve(
        {"chunks": chunks, "bm25": None},
        "unrelated query",
        r"at processRefund (C:\projects\Personal Coding Assistant\src\services\payment.js:53:13)",
    )
    assert results[0]["chunk"]["symbol_name"] == "processRefund"
    assert "Stack trace" in results[0]["sources"]


def test_retrieve_handles_repo_status_chunk_count_with_separate_chunk_data():
    chunk = _chunk(
        "src/payment.js",
        "processRefund",
        "1| function processRefund() {}",
    )
    results = retrieve({"chunks": 1, "chunk_data": [chunk], "bm25": None}, "refund")
    assert results
    assert results[0]["chunk"]["symbol_name"] == "processRefund"


def test_retrieve_excludes_chunks_without_query_evidence():
    relevant = _chunk(
        "src/payment.js",
        "processRefund",
        "1| function processRefund() { return refund(order); }",
    )
    irrelevant = _chunk(
        "src/user.js",
        "loadUser",
        "1| function loadUser() { return database.getUser(); }",
    )

    results = retrieve(
        {"chunk_data": [relevant, irrelevant], "bm25": None},
        "refund",
    )

    assert [item["chunk"]["symbol_name"] for item in results] == ["processRefund"]


def test_retrieve_matches_symbol_and_path_tokens():
    chunk = _chunk(
        "src/payments/refund_service.js",
        "processRefund",
        "1| function process(order) {}",
    )

    results = retrieve({"chunk_data": [chunk], "bm25": None}, "refund service")

    assert len(results) == 1
    assert results[0]["chunk"]["symbol_name"] == "processRefund"


def test_bm25_rank_excludes_zero_score_chunks():
    chunks = [ChunkSchema(**chunk) for chunk in [
        _chunk("src/a.js", "unrelated", "1| function unrelated() {}"),
        _chunk("src/b.js", "processRefund", "1| function processRefund() {}"),
    ]]

    class FakeBM25:
        def get_scores(self, _query_tokens):
            return [0.0, 1.0]

    assert bm25_rank("refund", FakeBM25(), chunks, 10) == [
        "src/b.js:1-3:processRefund"
    ]
