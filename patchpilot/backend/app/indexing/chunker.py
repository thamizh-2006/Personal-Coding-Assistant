from pathlib import Path
from typing import Iterator, Optional

from app.schemas import ChunkSchema

try:
    from tree_sitter import Language, Parser
    from tree_sitter_languages import get_language
except Exception:  # pragma: no cover - dependencies are optional at unit-import time
    Language = Parser = None
    get_language = None


LANGUAGE_NAMES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
}


def number_code(lines: list[str], start_line: int) -> str:
    return "\n".join(f"{start_line + i}| {line}" for i, line in enumerate(lines))


def split_windows(lines: list[str], window: int = 60, overlap: int = 10) -> Iterator[tuple[int, int, str]]:
    if not lines:
        return
    step = window - overlap
    for start in range(0, len(lines), step):
        end = min(len(lines), start + window)
        yield start + 1, end, number_code(lines[start:end], start + 1)
        if end == len(lines):
            break


def _node_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _symbol_name(node, source: bytes) -> str:
    for child in getattr(node, "children", []):
        if child.type in {
            "identifier", "property_identifier", "name",
            "function_declaration", "method_definition",
        }:
            return _node_text(child, source)
    return "<anonymous>"


def chunk_file(repo_id: str, root: Path, path: Path) -> list[ChunkSchema]:
    """Chunk one source file by AST symbols, with numbered lines and window fallback."""
    relative = path.relative_to(root).as_posix()
    source_bytes = path.read_bytes()
    try:
        source_text = source_bytes.decode("utf-8")
    except UnicodeDecodeError:
        source_text = source_bytes.decode("utf-8", errors="replace")
    lines = source_text.splitlines()
    suffix = path.suffix.lower()
    language = LANGUAGE_NAMES[suffix]

    chunks: list[ChunkSchema] = []
    if Parser is not None and get_language is not None:
        try:
            parser = Parser()
            parser.set_language(get_language(language))
            tree = parser.parse(source_bytes)
            target_types = {
                "function_definition", "function_declaration", "method_definition",
                "method_declaration", "class_definition", "class_declaration",
                "arrow_function", "generator_function_declaration",
            }

            def visit(node):
                if node.type in target_types:
                    text = _node_text(node, source_bytes)
                    start = node.start_point.row + 1
                    end = node.end_point.row + 1
                    symbol_type = "class" if "class" in node.type else "method" if "method" in node.type else "function"
                    chunks.append(ChunkSchema(
                        repo_id=repo_id,
                        file_path=relative,
                        symbol_name=_symbol_name(node, source_bytes),
                        symbol_type=symbol_type,
                        language=language,
                        start_line=start,
                        end_line=end,
                        code=number_code(text.splitlines(), start),
                    ))
                    if symbol_type != "class":
                        return
                for child in node.children:
                    visit(child)

            visit(tree.root_node)
        except Exception:
            chunks = []

    if not chunks:
        for start, end, code in split_windows(lines):
            chunks.append(ChunkSchema(
                repo_id=repo_id,
                file_path=relative,
                symbol_name="<window>",
                symbol_type="window",
                language=language,
                start_line=start,
                end_line=end,
                code=code,
            ))
    return chunks
