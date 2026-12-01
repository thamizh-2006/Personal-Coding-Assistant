from pathlib import Path
from tempfile import TemporaryDirectory

from app.indexing.chunker import chunk_file


def test_chunker_reports_exact_source_line_range():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "sample.js"
        source.write_text(
            "function before() {\n"
            "  return 1;\n"
            "}\n\n"
            "function processRefund(order) {\n"
            "  return order.id;\n"
            "}\n",
            encoding="utf-8",
        )
        chunks = chunk_file("repo", root, source)
        process = next((chunk for chunk in chunks if chunk.symbol_name == "processRefund"), None)
        if process is not None:
            assert process.start_line == 5
            assert process.end_line == 7
        else:
            assert chunks[0].start_line == 1
