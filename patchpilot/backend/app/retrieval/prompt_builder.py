from app.schemas import ChunkSchema
from app.llm.system_prompt import SYSTEM_PROMPT


def render_chunk(chunk: ChunkSchema) -> str:
    code = chunk.code
    return (
        f"### FILE: {chunk.file_path} | SYMBOL: {chunk.symbol_name} "
        f"| LINES {chunk.start_line}-{chunk.end_line}\n{code}"
    )


def build_prompt(retrieved: list[dict], question: str, token_budget: int = 3500) -> str:
    blocks: list[str] = []
    estimated_tokens = 0
    for result in retrieved:
        chunk = ChunkSchema(**result["chunk"])
        block = render_chunk(chunk)
        cost = max(1, len(block) // 4)
        if estimated_tokens + cost > token_budget:
            break
        blocks.append(block)
        estimated_tokens += cost
    context = "\n\n".join(blocks)
    return f"{SYSTEM_PROMPT}\n\n[CODE CONTEXT]\n{context}\n\n[USER QUESTION]\n{question}"
