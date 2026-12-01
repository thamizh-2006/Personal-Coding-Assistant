import re
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class StackFrame:
    file: str
    line: int
    function: str


PYTHON_RE = re.compile(
    r'^\s*File\s+"([^"]+)".*?,\s*line\s+(\d+)(?:,\s*in\s+([^\n]+))?',
    re.MULTILINE,
)
NODE_RE = re.compile(
    r"^\s*at\s+(?:(.*?)\s+\()?(.+):(\d+):(\d+)\)?$",
    re.MULTILINE,
)
JAVA_RE = re.compile(r"\bat\s+([A-Za-z_$][\w$.]*)\.([A-Za-z_$][\w$]*)\(([^:]+\.java):(\d+)\)")


def parse_stacktrace(text: str) -> list[StackFrame]:
    """Extract file, line, and function tuples from Python, JavaScript, and Java traces."""
    frames: list[StackFrame] = []
    for match in PYTHON_RE.finditer(text):
        path = PurePosixPath(match.group(1).replace("\\", "/")).as_posix()
        frames.append(StackFrame(path, int(match.group(2)), (match.group(3) or "").strip()))

    for match in JAVA_RE.finditer(text):
        cls, function, path, line = match.groups()
        frames.append(StackFrame(path, int(line), function))

    for match in NODE_RE.finditer(text):
        function = (match.group(1) or "").strip()
        path = match.group(2).strip()
        line = int(match.group(3))
        if not re.search(r"\.(?:[cm]?js|tsx?|jsx)$", path):
            continue
        path = PurePosixPath(path.replace("\\", "/")).as_posix()
        frames.append(StackFrame(path, line, function or "<anonymous>"))
    return frames
