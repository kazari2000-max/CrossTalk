from __future__ import annotations

import asyncio
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional


class AudioPlayer:
    def __init__(
        self,
        gpt_enabled: bool = True,
        gemini_enabled: bool = True,
        gemini_voice_name: str = "",
        gemini_rate: int = 0,
        gemini_volume: int = 100,
    ) -> None:
        self.gpt_enabled = gpt_enabled
        self.gemini_enabled = gemini_enabled
        self.gemini_voice_name = gemini_voice_name
        self.gemini_rate = gemini_rate
        self.gemini_volume = gemini_volume

    async def play_pcm16(self, pcm: bytes, sample_rate: int, enabled: bool = True) -> None:
        if not enabled or not pcm:
            return
        await asyncio.to_thread(self._play_pcm16_sync, pcm, sample_rate)

    async def speak_text(self, text: str) -> None:
        if not self.gemini_enabled or not text.strip():
            return
        await asyncio.to_thread(self._speak_text_sync, text)

    @staticmethod
    def _play_pcm16_sync(pcm: bytes, sample_rate: int) -> None:
        try:
            import winsound
        except ModuleNotFoundError as exc:
            raise RuntimeError("PCM playback is only supported on Windows in this build.") from exc

        path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                path = Path(tmp.name)

            with wave.open(str(path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(pcm)

            winsound.PlaySound(str(path), winsound.SND_FILENAME)
        finally:
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _speak_text_sync(self, text: str) -> None:
        env = os.environ.copy()
        env["CROSSTALK_SPEAK_TEXT"] = text
        env["CROSSTALK_SPEAK_VOICE"] = self.gemini_voice_name
        env["CROSSTALK_SPEAK_RATE"] = str(self.gemini_rate)
        env["CROSSTALK_SPEAK_VOLUME"] = str(self.gemini_volume)

        script = r"""
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice = $env:CROSSTALK_SPEAK_VOICE
if ($voice) {
    try { $speaker.SelectVoice($voice) } catch {}
}
$speaker.Rate = [int]$env:CROSSTALK_SPEAK_RATE
$speaker.Volume = [int]$env:CROSSTALK_SPEAK_VOLUME
$speaker.Speak($env:CROSSTALK_SPEAK_TEXT)
$speaker.Dispose()
""".strip()

        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "Unknown speech synthesis error").strip()
            raise RuntimeError(f"Gemini speech playback failed: {message}")
