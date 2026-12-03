from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.repos import router as repos_router
from app.routers.analyze import router as analyze_router
from app.routers.chat import router as chat_router

app = FastAPI(title="PatchPilot", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(repos_router)
app.include_router(analyze_router)
app.include_router(chat_router)


@app.get("/api/health")
def health():
    from app.config import get_settings

    settings = get_settings()
    return {
        "status": "ok",
        "chroma": str(settings.chroma_dir),
        "llm": settings.llm_base_url,
        "sandbox": settings.sandbox_mode,
    }
