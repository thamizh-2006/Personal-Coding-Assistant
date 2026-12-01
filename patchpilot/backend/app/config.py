from functools import lru_cache
import os
from pathlib import Path
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_model: str
    emb_model: str
    chroma_dir: Path
    sandbox_mode: str
    test_timeout: int
    max_request_bytes: int
    rate_limit_requests: int
    rate_limit_window_seconds: int

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434"),
            llm_model=os.getenv("LLM_MODEL", "qwen2.5-coder:3b"),
            emb_model=os.getenv("EMB_MODEL", "BAAI/bge-small-en-v1.5"),
            chroma_dir=Path(os.getenv("CHROMA_DIR", "data/chroma")),
            sandbox_mode=os.getenv("SANDBOX_MODE", "docker"),
            test_timeout=int(os.getenv("TEST_TIMEOUT", "120")),
            max_request_bytes=int(os.getenv("MAX_REQUEST_BYTES", "1000000")),
            rate_limit_requests=int(os.getenv("RATE_LIMIT_REQUESTS", "60")),
            rate_limit_window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_environment()
