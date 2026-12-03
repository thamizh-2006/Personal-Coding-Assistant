from fastapi import APIRouter, HTTPException

from app.indexing.indexer import store
from app.llm.client import LLMClient
from app.retrieval.hybrid import retrieve
from app.retrieval.prompt_builder import render_chunk
from app.schemas import ChunkSchema
from app.schemas import ChatInput, ChatResponse

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(payload: ChatInput) -> ChatResponse:
    repo = store.get(payload.repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    if repo.get("status") != "ready":
        raise HTTPException(409, "Repository is not ready")

    retrieved = retrieve(repo, payload.message, top_k=5)
    context_blocks: list[str] = []
    context_cost = 0
    for item in retrieved:
        block = render_chunk(ChunkSchema(**item["chunk"]))
        cost = max(1, len(block) // 4)
        if context_cost + cost > 3500:
            break
        context_blocks.append(block)
        context_cost += cost
    context_prompt = "\n\n".join(context_blocks)
    system = (
        "You are PatchPilot, a helpful coding assistant. Answer the user's actual question, "
        "including general programming questions. For repository-specific claims, use only "
        "the supplied CODE CONTEXT and cite files and line ranges when useful. If the context "
        "is insufficient, say what is missing instead of inventing details. Do not claim that "
        "you changed files or ran tests. When asked to implement a fix, explain the approach "
        "and tell the user to use Generate Fix for a validated diff."
    )
    history = "\n".join(
        f"{turn.get('role', 'user').upper()}: {turn.get('text', '')[:2000]}"
        for turn in payload.history[-12:]
        if turn.get("role") in {"user", "assistant"} and turn.get("text")
    )
    prompt = (
        f"{system}\n\n[CODE CONTEXT]\n{context_prompt or '(No matching source chunks were retrieved.)'}"
        f"\n\n[RECENT CONVERSATION]\n{history or '(No earlier messages.)'}"
        f"\n\n[USER QUESTION]\n{payload.message}"
    )
    try:
        answer = await LLMClient().generate(prompt)
    except Exception as exc:
        raise HTTPException(502, f"Chat model request failed: {exc}") from exc
    return ChatResponse(answer=answer.strip(), retrieved=retrieved)
