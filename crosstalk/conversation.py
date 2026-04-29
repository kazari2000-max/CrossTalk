from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional


@dataclass(frozen=True)
class AgentResponse:
    text: str
    audio_pcm16: Optional[bytes] = None
    audio_sample_rate: int = 24000


@dataclass(frozen=True)
class Turn:
    speaker: str
    text: str


class ConversationHistory:
    def __init__(self) -> None:
        self._turns: List[Turn] = []

    def add(self, speaker: str, text: str) -> None:
        clean_text = " ".join(text.split())
        self._turns.append(Turn(speaker=speaker, text=clean_text))

    @property
    def turns(self) -> List[Turn]:
        return list(self._turns)

    def recent_text(self, max_turns: int = 8) -> str:
        recent = self._turns[-max_turns:]
        return self._format_turns(recent) if recent else "まだ会話はありません。"

    def transcript_text(self, title: str, topic: str) -> str:
        lines = [
            title,
            f"Topic: {topic}",
            f"Created: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._format_turns(self._turns).splitlines())
        lines.append("")
        return "\n".join(lines)

    def save(self, directory: Path, topic: str) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = directory / f"transcript_{stamp}.txt"
        path.write_text(
            self.transcript_text("GPT x Gemini Crosstalk Transcript", topic),
            encoding="utf-8",
        )
        return path

    @staticmethod
    def _format_turns(turns: Iterable[Turn]) -> str:
        return "\n".join(f"{turn.speaker}: {turn.text}" for turn in turns)
