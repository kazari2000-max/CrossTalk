from __future__ import annotations

import asyncio
from typing import Any, List

from google import genai
from google.genai import types

from .conversation import AgentResponse


class GeminiTextAgent:
    def __init__(
        self,
        api_key: str,
        model: str,
        instructions: str,
        temperature: float = 0.8,
        max_output_tokens: int = 700,
        fallback_model: str = "",
        retry_count: int = 3,
        retry_delay_seconds: float = 2.0,
    ) -> None:
        self.model = model
        self.instructions = instructions
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.fallback_model = fallback_model
        self.retry_count = max(1, retry_count)
        self.retry_delay_seconds = max(0.0, retry_delay_seconds)
        self.client = genai.Client(api_key=api_key)

    async def ask(self, prompt: str) -> AgentResponse:
        config = types.GenerateContentConfig(
            system_instruction=self.instructions,
            temperature=self.temperature,
            max_output_tokens=self.max_output_tokens,
        )
        response = await self._generate_with_retries(prompt, config)
        text = self._extract_text(response).strip()
        if not text:
            raise RuntimeError("Gemini returned an empty text response.")
        return AgentResponse(text=text)

    async def _generate_with_retries(self, prompt: str, config: types.GenerateContentConfig) -> Any:
        models = [self.model]
        if self.fallback_model and self.fallback_model not in models:
            models.append(self.fallback_model)

        last_error: Exception | None = None
        for model in models:
            for attempt in range(1, self.retry_count + 1):
                try:
                    return await self.client.aio.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=config,
                    )
                except Exception as exc:
                    last_error = exc
                    if not self._is_retryable(exc):
                        break
                    if attempt < self.retry_count:
                        await asyncio.sleep(self.retry_delay_seconds * attempt)

        raise RuntimeError(f"Gemini API error: {last_error}") from last_error

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        text = str(exc).lower()
        return "503" in text or "unavailable" in text or "high demand" in text

    @staticmethod
    def _extract_text(response: Any) -> str:
        direct_text = getattr(response, "text", None)
        if direct_text:
            return direct_text

        texts: List[str] = []
        for candidate in getattr(response, "candidates", []) or []:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", []) or []:
                part_text = getattr(part, "text", None)
                if part_text:
                    texts.append(part_text)
        return "\n".join(texts)
