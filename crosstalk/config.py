from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent.parent


def load_environment() -> None:
    """Load only the .env file that lives next to this program."""
    try:
        from dotenv import load_dotenv
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "python-dotenv is not installed. Run `pip install -r requirements.txt` "
            "inside gpt_gemini_crosstalk."
        ) from exc

    load_dotenv(APP_DIR / ".env", override=True)


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if not value:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class AppConfig:
    openai_api_key: str
    gemini_api_key: str
    openai_model: str = "gpt-realtime"
    gemini_mode: str = "live"
    gemini_model: str = "gemini-2.5-flash"
    gemini_live_model: str = "gemini-3.1-flash-live-preview"
    gemini_live_fallback_model: str = "gemini-2.5-flash-live-preview"
    default_topic: str = "AI同士が協力する未来について"
    default_turns: int = 6
    max_recent_turns: int = 8
    prefetch_next_turn: bool = True
    start_buffer_turns: int = 2
    response_timeout_seconds: int = 90
    target_speech_seconds: int = 10
    gpt_voice: str = "shimmer"
    gpt_audio_enabled: bool = True
    gpt_audio_sample_rate: int = 24000
    gemini_audio_enabled: bool = True
    gemini_voice_name: str = ""
    gemini_speech_rate: int = 0
    gemini_speech_volume: int = 100
    gemini_fallback_model: str = "gemini-2.5-flash-lite"
    gemini_retry_count: int = 3
    gemini_retry_delay_seconds: float = 2.0
    gemini_live_audio_sample_rate: int = 24000
    gemini_live_voice_name: str = "Kore"
    gemini_text_fallback_enabled: bool = False
    gemini_require_live_audio: bool = True
    gemini_live_debug: bool = False
    gemini_temperature: float = 0.8
    gemini_max_output_tokens: int = 400

    @property
    def openai_realtime_url(self) -> str:
        return f"wss://api.openai.com/v1/realtime?model={self.openai_model}"

    @classmethod
    def from_env(cls) -> "AppConfig":
        load_environment()
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime").strip(),
            gemini_mode=os.getenv("GEMINI_MODE", "live").strip().lower(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            gemini_live_model=os.getenv("GEMINI_LIVE_MODEL", "gemini-3.1-flash-live-preview").strip(),
            gemini_live_fallback_model=os.getenv(
                "GEMINI_LIVE_FALLBACK_MODEL",
                "gemini-2.5-flash-live-preview",
            ).strip(),
            default_topic=os.getenv("CROSSTALK_TOPIC", "AI同士が協力する未来について").strip(),
            default_turns=_env_int("CROSSTALK_TURNS", 6),
            max_recent_turns=_env_int("CROSSTALK_RECENT_TURNS", 8),
            prefetch_next_turn=_env_bool("CROSSTALK_PREFETCH_NEXT", True),
            start_buffer_turns=_env_int("CROSSTALK_START_BUFFER_TURNS", 2),
            response_timeout_seconds=_env_int("CROSSTALK_TIMEOUT_SECONDS", 90),
            target_speech_seconds=_env_int("TARGET_SPEECH_SECONDS", 10),
            gpt_voice=os.getenv("GPT_VOICE", "shimmer").strip(),
            gpt_audio_enabled=_env_bool("GPT_AUDIO_ENABLED", True),
            gpt_audio_sample_rate=_env_int("GPT_AUDIO_SAMPLE_RATE", 24000),
            gemini_audio_enabled=_env_bool("GEMINI_AUDIO_ENABLED", True),
            gemini_voice_name=os.getenv("GEMINI_VOICE_NAME", "").strip(),
            gemini_speech_rate=_env_int("GEMINI_SPEECH_RATE", 0),
            gemini_speech_volume=_env_int("GEMINI_SPEECH_VOLUME", 100),
            gemini_fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash-lite").strip(),
            gemini_retry_count=_env_int("GEMINI_RETRY_COUNT", 3),
            gemini_retry_delay_seconds=_env_float("GEMINI_RETRY_DELAY_SECONDS", 2.0),
            gemini_live_audio_sample_rate=_env_int("GEMINI_LIVE_AUDIO_SAMPLE_RATE", 24000),
            gemini_live_voice_name=os.getenv("GEMINI_LIVE_VOICE_NAME", "Kore").strip(),
            gemini_text_fallback_enabled=_env_bool("GEMINI_TEXT_FALLBACK_ENABLED", False),
            gemini_require_live_audio=_env_bool("GEMINI_REQUIRE_LIVE_AUDIO", True),
            gemini_live_debug=_env_bool("GEMINI_LIVE_DEBUG", False),
            gemini_temperature=_env_float("GEMINI_TEMPERATURE", 0.8),
            gemini_max_output_tokens=_env_int("GEMINI_MAX_OUTPUT_TOKENS", 400),
        )

    def validate(self) -> None:
        missing = []
        if not self.openai_api_key:
            missing.append("OPENAI_API_KEY")
        if not self.gemini_api_key:
            missing.append("GEMINI_API_KEY")
        if missing:
            joined = ", ".join(missing)
            raise RuntimeError(f"Missing required environment variable(s): {joined}")
        if self.gemini_mode not in ("live", "text"):
            raise RuntimeError("GEMINI_MODE must be either 'live' or 'text'.")
