from typing import Optional

import httpx

from app.config import get_settings


class LLMClient:
    """Generate text through Ollama's native API or an OpenAI-compatible vLLM endpoint."""
    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None):
        settings = get_settings()
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.model = model or settings.llm_model

    async def generate(self, prompt: str, temperature: float = 0.1) -> str:
        if "/v1" in self.base_url:
            url = f"{self.base_url}/chat/completions"
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "seed": 42,
            }
            async with httpx.AsyncClient(timeout=600) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]

        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature, "seed": 42},
        }
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return response.json()["response"]
