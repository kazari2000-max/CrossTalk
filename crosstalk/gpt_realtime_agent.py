from __future__ import annotations

import asyncio
import base64
import json
from typing import Any, Dict, List, Optional

import websockets

from .conversation import AgentResponse


class GPTRealtimeAgent:
    def __init__(
        self,
        api_key: str,
        url: str,
        instructions: str,
        timeout_seconds: int = 90,
        voice: str = "shimmer",
        play_audio: bool = True,
        audio_sample_rate: int = 24000,
    ) -> None:
        self.api_key = api_key
        self.url = url
        self.instructions = instructions
        self.timeout_seconds = timeout_seconds
        self.voice = voice
        self.play_audio = play_audio
        self.audio_sample_rate = audio_sample_rate
        self._ws: Optional[Any] = None

    async def connect(self) -> None:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "OpenAI-Beta": "realtime=v1",
        }
        self._ws = await self._connect(headers)
        await self._send(
            {
                "type": "session.update",
                "session": {
                    "modalities": ["text", "audio"] if self.play_audio else ["text"],
                    "voice": self.voice,
                    "output_audio_format": "pcm16",
                    "instructions": self.instructions,
                },
            }
        )

    async def ask(self, prompt: str) -> AgentResponse:
        if self._ws is None:
            raise RuntimeError("GPTRealtimeAgent is not connected.")

        await self._send(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": prompt}],
                },
            }
        )
        modalities = ["text", "audio"] if self.play_audio else ["text"]
        await self._send({"type": "response.create", "response": {"modalities": modalities}})
        return await self._receive_text_response()

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
            self._ws = None

    async def _connect(self, headers: Dict[str, str]) -> Any:
        try:
            return await websockets.connect(self.url, additional_headers=headers)
        except TypeError:
            return await websockets.connect(self.url, extra_headers=headers)

    async def _send(self, payload: Dict[str, Any]) -> None:
        if self._ws is None:
            raise RuntimeError("GPTRealtimeAgent is not connected.")
        await self._ws.send(json.dumps(payload, ensure_ascii=False))

    async def _receive_text_response(self) -> AgentResponse:
        if self._ws is None:
            raise RuntimeError("GPTRealtimeAgent is not connected.")

        text_chunks: List[str] = []
        transcript_chunks: List[str] = []
        audio_chunks: List[bytes] = []
        done_text = ""

        while True:
            raw = await asyncio.wait_for(self._ws.recv(), timeout=self.timeout_seconds)
            event = json.loads(raw)
            event_type = event.get("type", "")

            if event_type == "error":
                message = event.get("error", {}).get("message") or json.dumps(event, ensure_ascii=False)
                raise RuntimeError(f"OpenAI Realtime error: {message}")

            if event_type in ("response.text.delta", "response.output_text.delta"):
                text_chunks.append(event.get("delta", ""))
                continue

            if event_type == "response.audio.delta":
                audio_chunks.append(base64.b64decode(event.get("delta", "")))
                continue

            if event_type == "response.audio_transcript.delta":
                transcript_chunks.append(event.get("delta", ""))
                continue

            if event_type in ("response.text.done", "response.output_text.done"):
                done_text = event.get("text") or "".join(text_chunks)
                continue

            if event_type == "response.audio_transcript.done":
                done_text = event.get("transcript") or "".join(transcript_chunks)
                continue

            if event_type == "response.done":
                if not done_text:
                    done_text = self._extract_text_from_done_event(event)
                text = (done_text or "".join(text_chunks) or "".join(transcript_chunks)).strip()
                if not text:
                    raise RuntimeError("OpenAI Realtime returned an empty text response.")
                audio = b"".join(audio_chunks) if audio_chunks else None
                return AgentResponse(text=text, audio_pcm16=audio, audio_sample_rate=self.audio_sample_rate)

    @staticmethod
    def _extract_text_from_done_event(event: Dict[str, Any]) -> str:
        response = event.get("response", {})
        texts: List[str] = []

        for output_item in response.get("output", []) or []:
            for content in output_item.get("content", []) or []:
                text = content.get("text") or content.get("transcript")
                if text:
                    texts.append(text)

        return "\n".join(texts)
