from __future__ import annotations

import asyncio
from typing import Any, List, Optional

from google import genai

from .conversation import AgentResponse


class GeminiLiveNoAudioError(RuntimeError):
    pass


class GeminiLiveAgent:
    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_model: str,
        instructions: str,
        timeout_seconds: int = 90,
        audio_sample_rate: int = 24000,
        require_audio: bool = True,
        voice_name: str = "Kore",
        debug: bool = False,
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.fallback_model = fallback_model
        self.instructions = instructions
        self.timeout_seconds = timeout_seconds
        self.audio_sample_rate = audio_sample_rate
        self.require_audio = require_audio
        self.voice_name = voice_name
        self.debug = debug
        self._session_context: Optional[Any] = None
        self._session: Optional[Any] = None

    def _session_config(self) -> dict[str, Any]:
        config = {
            "response_modalities": ["AUDIO"],
            "output_audio_transcription": {},
            "system_instruction": self.instructions,
        }
        if self.voice_name:
            config["speech_config"] = {
                "voice_config": {
                    "prebuilt_voice_config": {
                        "voice_name": self.voice_name,
                    }
                }
            }
        return config

    async def connect(self) -> None:
        models = [self.model]
        if self.fallback_model and self.fallback_model not in models:
            models.append(self.fallback_model)

        last_error: Exception | None = None
        for model in models:
            try:
                await self._connect_model(model)
                return
            except Exception as exc:
                last_error = exc
                await self.close()

        raise RuntimeError(f"Gemini Live connection failed: {last_error}") from last_error

    async def _connect_model(self, model: str) -> None:
        await self.close()
        self._session_context = self.client.aio.live.connect(
            model=model,
            config=self._session_config(),
        )
        self._session = await self._session_context.__aenter__()
        self.model = model

    async def ask(self, prompt: str) -> AgentResponse:
        if self._session is None:
            raise RuntimeError("GeminiLiveAgent is not connected.")

        try:
            await self._send_text(prompt)
            return await asyncio.wait_for(
                self._receive_response(),
                timeout=self.timeout_seconds,
            )
        except GeminiLiveNoAudioError as exc:
            primary_model = self.model
            if self.fallback_model and primary_model != self.fallback_model:
                self._debug(
                    "Primary Live model returned no audio; retrying with "
                    f"{self.fallback_model}."
                )
                await self._connect_model(self.fallback_model)
                await self._send_text(prompt)
                try:
                    return await asyncio.wait_for(
                        self._receive_response(),
                        timeout=self.timeout_seconds,
                    )
                except GeminiLiveNoAudioError as retry_exc:
                    raise RuntimeError(
                        "Gemini Live did not return audio PCM from either "
                        f"{primary_model} or {self.fallback_model}."
                    ) from retry_exc
            raise RuntimeError(str(exc)) from exc
        except Exception as exc:
            raise RuntimeError(f"Gemini Live API error: {exc}") from exc

    async def close(self) -> None:
        if self._session_context is not None:
            await self._session_context.__aexit__(None, None, None)
            self._session_context = None
            self._session = None

    async def _send_text(self, prompt: str) -> None:
        if self._session is None:
            raise RuntimeError("GeminiLiveAgent is not connected.")

        if hasattr(self._session, "send_realtime_input"):
            await self._session.send_realtime_input(text=prompt)
        elif hasattr(self._session, "send_client_content"):
            await self._session.send_client_content(
                turns={"role": "user", "parts": [{"text": prompt}]},
                turn_complete=True,
            )
        else:
            await self._session.send(input=prompt, end_of_turn=True)

    async def _receive_response(self) -> AgentResponse:
        if self._session is None:
            raise RuntimeError("GeminiLiveAgent is not connected.")

        audio_chunks: List[bytes] = []
        text_chunks: List[str] = []
        sample_rate = self.audio_sample_rate

        async for response in self._session.receive():
            content = getattr(response, "server_content", None)
            if content is None:
                continue

            output_transcription = getattr(content, "output_transcription", None)
            if output_transcription is not None:
                text = getattr(output_transcription, "text", None)
                if text:
                    text_chunks.append(text)

            model_turn = getattr(content, "model_turn", None)
            parts = getattr(model_turn, "parts", None) if model_turn is not None else None
            for part in parts or []:
                part_text = getattr(part, "text", None)
                if part_text:
                    text_chunks.append(part_text)

                inline_data = getattr(part, "inline_data", None)
                audio_data = getattr(inline_data, "data", None) if inline_data is not None else None
                if isinstance(audio_data, (bytes, bytearray)):
                    audio_chunks.append(bytes(audio_data))
                    mime_type = getattr(inline_data, "mime_type", None)
                    sample_rate = self._sample_rate_from_mime(mime_type) or sample_rate

            if getattr(content, "turn_complete", False):
                break

        text = "".join(text_chunks).strip()
        if not text:
            text = "（Gemini Liveの音声応答を受信しましたが、文字起こしは取得できませんでした）"
        audio = b"".join(audio_chunks) if audio_chunks else None
        if self.require_audio and not self._has_audible_pcm(audio):
            raise GeminiLiveNoAudioError("Gemini Live did not return audio PCM.")

        return AgentResponse(
            text=text,
            audio_pcm16=audio,
            audio_sample_rate=sample_rate,
        )

    @staticmethod
    def _sample_rate_from_mime(mime_type: str | None) -> int | None:
        if not mime_type:
            return None
        for item in mime_type.split(";"):
            key, separator, value = item.partition("=")
            if separator and key.strip().lower() == "rate":
                try:
                    return int(value)
                except ValueError:
                    return None
        return None

    @staticmethod
    def _has_audible_pcm(audio: bytes | None) -> bool:
        if not audio:
            return False
        return any(byte != 0 for byte in audio)

    def _debug(self, message: str) -> None:
        if self.debug:
            print(f"[Gemini Live debug] {message}")
