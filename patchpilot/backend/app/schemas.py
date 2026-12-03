from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RepoInput(BaseModel):
    url: Optional[str] = None
    path: Optional[str] = None


class RepoStatus(str, Enum):
    queued = "queued"
    indexing = "indexing"
    ready = "ready"
    failed = "failed"


class RepoInfo(BaseModel):
    repo_id: str
    source: str
    status: RepoStatus
    files: int = 0
    chunks: int = 0
    indexed_at: Optional[datetime] = None
    progress: float = 0
    error: Optional[str] = None


class ChunkSchema(BaseModel):
    repo_id: str
    file_path: str
    symbol_name: str
    symbol_type: str
    language: str
    start_line: int
    end_line: int
    code: str


class IndexResult(BaseModel):
    repo_id: str
    files: int
    chunks: int
    duration: float


class AnalyzeInput(BaseModel):
    repo_id: str
    query: str = ""
    stack_trace: Optional[str] = None


class PatchLocation(BaseModel):
    file: str
    line: int


class AnalysisResult(BaseModel):
    run_id: str
    status: str
    location: Optional[PatchLocation] = None
    root_cause: Optional[str] = None
    diff: Optional[str] = None
    test_output: Optional[str] = None
    reason: Optional[str] = None
    retrieved: list[dict] = Field(default_factory=list)


class ChatInput(BaseModel):
    repo_id: str
    message: str = Field(min_length=1, max_length=8000)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=12)


class ChatResponse(BaseModel):
    answer: str
    retrieved: list[dict] = Field(default_factory=list)


class PatchPreview(BaseModel):
    file: str
    original: str
    modified: str


class PatchActionResult(BaseModel):
    status: str
    file: Optional[str] = None
    message: str
