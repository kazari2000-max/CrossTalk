from __future__ import annotations

import argparse
import asyncio
import contextlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Tuple

from .audio_player import AudioPlayer
from .config import APP_DIR, AppConfig
from .conversation import AgentResponse, ConversationHistory
from .prompts import (
    GEMINI_NAME,
    GEMINI_SYSTEM_PROMPT,
    GPT_NAME,
    GPT_SYSTEM_PROMPT,
    closing_prompt,
    opening_prompt,
    reply_prompt,
)


@dataclass(frozen=True)
class PendingTurn:
    index: int
    speaker_name: str
    partner_name: str
    agent: Any
    next_current: str
    task: asyncio.Task


@dataclass(frozen=True)
class GeneratedTurn:
    index: int
    speaker_name: str
    agent: Any
    response: AgentResponse


def import_runtime_agents():
    try:
        from .gemini_live_agent import GeminiLiveAgent
        from .gemini_agent import GeminiTextAgent
        from .gpt_realtime_agent import GPTRealtimeAgent
    except ModuleNotFoundError as exc:
        missing = exc.name or "runtime dependency"
        raise RuntimeError(
            f"Missing dependency: {missing}. Run `pip install -r requirements.txt` "
            "inside gpt_gemini_crosstalk."
        ) from exc
    return GeminiLiveAgent, GeminiTextAgent, GPTRealtimeAgent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GPT Realtime x Gemini crosstalk runner")
    parser.add_argument("--topic", help="会話テーマ。未指定なら .env または既定値を使います。")
    parser.add_argument("--turns", type=int, help="合計発話数。例: 6")
    parser.add_argument(
        "--start",
        choices=("gpt", "gemini"),
        default="gpt",
        help="最初に話すAI。既定値: gpt",
    )
    parser.add_argument(
        "--topic-file",
        type=Path,
        help="sample_topics.yaml のようなトピック定義ファイル。",
    )
    parser.add_argument(
        "--topic-id",
        default="default",
        help="--topic-file 使用時のトピックID。既定値: default",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="会話ログを transcripts/ に保存しません。",
    )
    return parser.parse_args()


def load_topic_from_file(path: Path, topic_id: str) -> Tuple[Optional[str], Optional[int]]:
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    topics = data.get("topics", {})
    item = topics.get(topic_id)
    if not item:
        available = ", ".join(topics.keys()) or "none"
        raise RuntimeError(f"Topic id '{topic_id}' was not found. Available: {available}")
    return item.get("topic"), item.get("turns")


async def run() -> None:
    args = parse_args()
    GeminiLiveAgent, GeminiTextAgent, GPTRealtimeAgent = import_runtime_agents()

    config = AppConfig.from_env()
    config.validate()

    file_topic = None
    file_turns = None
    if args.topic_file:
        topic_path = args.topic_file if args.topic_file.is_absolute() else APP_DIR / args.topic_file
        file_topic, file_turns = load_topic_from_file(topic_path, args.topic_id)

    topic = args.topic or file_topic or config.default_topic
    turns = args.turns or file_turns or config.default_turns
    if turns < 1:
        raise RuntimeError("--turns must be 1 or greater.")

    history = ConversationHistory()
    gpt = GPTRealtimeAgent(
        api_key=config.openai_api_key,
        url=config.openai_realtime_url,
        instructions=GPT_SYSTEM_PROMPT,
        timeout_seconds=config.response_timeout_seconds,
        voice=config.gpt_voice,
        play_audio=config.gpt_audio_enabled,
        audio_sample_rate=config.gpt_audio_sample_rate,
    )
    gemini_text = None
    if config.gemini_mode == "text" or config.gemini_text_fallback_enabled:
        gemini_text = GeminiTextAgent(
            api_key=config.gemini_api_key,
            model=config.gemini_model,
            instructions=GEMINI_SYSTEM_PROMPT,
            temperature=config.gemini_temperature,
            max_output_tokens=config.gemini_max_output_tokens,
            fallback_model=config.gemini_fallback_model,
            retry_count=config.gemini_retry_count,
            retry_delay_seconds=config.gemini_retry_delay_seconds,
        )
    gemini_live = None
    if config.gemini_mode == "live":
        gemini_live = GeminiLiveAgent(
            api_key=config.gemini_api_key,
            model=config.gemini_live_model,
            fallback_model=config.gemini_live_fallback_model,
            instructions=GEMINI_SYSTEM_PROMPT,
            timeout_seconds=config.response_timeout_seconds,
            audio_sample_rate=config.gemini_live_audio_sample_rate,
            require_audio=config.gemini_require_live_audio,
            voice_name=config.gemini_live_voice_name,
            debug=config.gemini_live_debug,
        )
        gemini = gemini_live
    else:
        if gemini_text is None:
            raise RuntimeError("Gemini text mode is not available.")
        gemini = gemini_text
    audio_player = AudioPlayer(
        gpt_enabled=config.gpt_audio_enabled,
        gemini_enabled=config.gemini_audio_enabled,
        gemini_voice_name=config.gemini_voice_name,
        gemini_rate=config.gemini_speech_rate,
        gemini_volume=config.gemini_speech_volume,
    )

    print(f"Topic: {topic}")
    print(f"Turns: {turns}")
    print(f"OpenAI model: {config.openai_model}")
    print(f"Gemini mode: {config.gemini_mode}")
    if config.gemini_mode == "live":
        print(f"Gemini Live model: {config.gemini_live_model}")
        print(f"Gemini Live fallback: {config.gemini_live_fallback_model or 'off'}")
        print(f"Gemini Live voice: {config.gemini_live_voice_name or 'default'}")
        print(f"Gemini text fallback: {'on' if config.gemini_text_fallback_enabled else 'off'}")
        print(f"Gemini require live audio: {'on' if config.gemini_require_live_audio else 'off'}")
    else:
        print(f"Gemini model: {config.gemini_model}")
        print(f"Gemini fallback: {config.gemini_fallback_model or 'off'}")
    print(f"Target speech: about {config.target_speech_seconds}s per turn")
    print(f"GPT audio: {'on' if config.gpt_audio_enabled else 'off'}")
    print(f"Gemini audio: {'on' if config.gemini_audio_enabled else 'off'}")
    print(f"Next-turn prefetch: {'on' if config.prefetch_next_turn else 'off'}")
    print(f"Opening buffer: {min(turns, max(0, config.start_buffer_turns))} turn(s)")
    print("")

    await gpt.connect()
    if gemini_live is not None:
        try:
            await gemini_live.connect()
        except Exception:
            if not config.gemini_text_fallback_enabled or gemini_text is None:
                raise
            print("Gemini Live connection failed. Falling back to Gemini text mode.")
            gemini = gemini_text

    async def ask_with_fallback(
        speaker_name: str,
        agent: Any,
        prompt: str,
    ) -> Tuple[Any, AgentResponse]:
        nonlocal gemini

        try:
            response = await agent.ask(prompt)
            return agent, response
        except RuntimeError as exc:
            if (
                speaker_name == GEMINI_NAME
                and gemini_live is not None
                and agent is gemini_live
                and config.gemini_text_fallback_enabled
                and gemini_text is not None
            ):
                print(f"Gemini Live failed. Falling back to text mode: {exc}")
                gemini = gemini_text
                response = await gemini_text.ask(prompt)
                return gemini_text, response
            raise

    def resolve_turn(current: str) -> Tuple[str, str, Any, str]:
        if current == "gpt":
            return GPT_NAME, GEMINI_NAME, gpt, "gemini"
        return GEMINI_NAME, GPT_NAME, gemini, "gpt"

    def build_prompt(
        index: int,
        speaker_name: str,
        partner_name: str,
        previous_speaker: Optional[str],
        previous_text: str,
    ) -> str:
        is_final_turn = index == turns - 1
        if previous_speaker is None:
            return opening_prompt(
                topic,
                speaker_name,
                partner_name,
                config.target_speech_seconds,
            )
        if is_final_turn:
            return closing_prompt(
                topic,
                speaker_name,
                history.recent_text(config.max_recent_turns),
                config.target_speech_seconds,
            )
        return reply_prompt(
            topic=topic,
            speaker_name=speaker_name,
            partner_name=previous_speaker,
            partner_text=previous_text,
            recent_history=history.recent_text(config.max_recent_turns),
            target_seconds=config.target_speech_seconds,
        )

    def schedule_turn(
        index: int,
        current: str,
        previous_speaker: Optional[str],
        previous_text: str,
    ) -> PendingTurn:
        speaker_name, partner_name, agent, next_current = resolve_turn(current)
        prompt = build_prompt(index, speaker_name, partner_name, previous_speaker, previous_text)
        task = asyncio.create_task(ask_with_fallback(speaker_name, agent, prompt))
        return PendingTurn(
            index=index,
            speaker_name=speaker_name,
            partner_name=partner_name,
            agent=agent,
            next_current=next_current,
            task=task,
        )

    async def play_response(
        speaker_name: str,
        agent: Any,
        response: AgentResponse,
    ) -> None:
        if speaker_name == GPT_NAME:
            await audio_player.play_pcm16(
                response.audio_pcm16 or b"",
                response.audio_sample_rate,
                enabled=config.gpt_audio_enabled,
            )
            return

        if speaker_name == GEMINI_NAME:
            if response.audio_pcm16:
                await audio_player.play_pcm16(
                    response.audio_pcm16,
                    response.audio_sample_rate,
                    enabled=config.gemini_audio_enabled,
                )
            elif gemini_text is not None and agent is gemini_text:
                await audio_player.speak_text(response.text)
            else:
                raise RuntimeError("Gemini Live response had no audio to play.")

    async def cancel_pending(turn: PendingTurn | None) -> None:
        if turn is None or turn.task.done():
            return
        turn.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await turn.task

    async def complete_turn(turn: PendingTurn) -> GeneratedTurn:
        agent, response = await turn.task
        history.add(turn.speaker_name, response.text)
        return GeneratedTurn(
            index=turn.index,
            speaker_name=turn.speaker_name,
            agent=agent,
            response=response,
        )

    async def announce_and_play(turn: GeneratedTurn) -> None:
        print(f"[{turn.index + 1}/{turns}] {turn.speaker_name}")
        print(turn.response.text)
        print("")
        await play_response(turn.speaker_name, turn.agent, turn.response)

    try:
        current = args.start
        previous_speaker = None
        previous_text = ""
        next_index = 0
        opening_buffer_target = min(turns, max(0, config.start_buffer_turns))
        buffered_turns: list[GeneratedTurn] = []
        pending_turn: PendingTurn | None = schedule_turn(
            next_index,
            current,
            previous_speaker,
            previous_text,
        )

        while pending_turn is not None and len(buffered_turns) < opening_buffer_target:
            turn = pending_turn
            pending_turn = None
            generated_turn = await complete_turn(turn)
            buffered_turns.append(generated_turn)

            next_index = turn.index + 1
            previous_speaker = turn.speaker_name
            previous_text = generated_turn.response.text
            current = turn.next_current

            should_schedule_next = (
                next_index < turns
                and (
                    len(buffered_turns) < opening_buffer_target
                    or config.prefetch_next_turn
                )
            )
            if should_schedule_next:
                pending_turn = schedule_turn(
                    next_index,
                    current,
                    previous_speaker,
                    previous_text,
                )

        while buffered_turns or pending_turn is not None or next_index < turns:
            if buffered_turns:
                generated_turn = buffered_turns.pop(0)
                await announce_and_play(generated_turn)

                if pending_turn is None and not buffered_turns and next_index < turns:
                    pending_turn = schedule_turn(
                        next_index,
                        current,
                        previous_speaker,
                        previous_text,
                    )
                continue

            if pending_turn is None:
                pending_turn = schedule_turn(
                    next_index,
                    current,
                    previous_speaker,
                    previous_text,
                )

            turn = pending_turn
            pending_turn = None
            generated_turn = await complete_turn(turn)

            next_index = turn.index + 1
            previous_speaker = turn.speaker_name
            previous_text = generated_turn.response.text
            current = turn.next_current

            if next_index < turns and config.prefetch_next_turn:
                pending_turn = schedule_turn(
                    next_index,
                    current,
                    previous_speaker,
                    previous_text,
                )

            await announce_and_play(generated_turn)

            if next_index < turns and not config.prefetch_next_turn:
                pending_turn = schedule_turn(
                    next_index,
                    current,
                    previous_speaker,
                    previous_text,
                )

    except Exception:
        await cancel_pending(locals().get("pending_turn"))
        raise
    finally:
        await gpt.close()
        if gemini_live is not None:
            await gemini_live.close()

    if not args.no_save:
        output_path = history.save(APP_DIR / "transcripts", topic)
        print(f"Transcript saved: {output_path}")


def main() -> None:
    try:
        asyncio.run(run())
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
