from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from app.llm.parser import ParseError, parse_diff, parse_insufficient_context, validate_response


VALID = """## Location
src/services/payment.js (Line 52)

## Root Cause
The refund function dereferences a missing order identifier.

## Patch
```diff
--- a/src/services/payment.js
+++ b/src/services/payment.js
@@ -52,1 +52,1 @@
-  return order.id;
+  return order && order.id;
```
"""


def test_insufficient_context_exact_shape():
    assert parse_insufficient_context("INSUFFICIENT_CONTEXT: missing stack trace") == "missing stack trace"
    assert parse_insufficient_context("some other text") is None


def test_parser_extracts_diff():
    diff = parse_diff(VALID)
    assert diff.startswith("--- a/")
    assert "@@" in diff


def test_parser_rejects_file_outside_retrieved_chunks():
    retrieved = [{
        "chunk": {
            "repo_id": "repo",
            "file_path": "src/other.js",
            "symbol_name": "other",
            "symbol_type": "function",
            "language": "javascript",
            "start_line": 1,
            "end_line": 20,
            "code": "1| function other() {}",
        }
    }]
    with TemporaryDirectory() as directory:
        with pytest.raises(ParseError):
            validate_response(VALID, retrieved, Path(directory))
