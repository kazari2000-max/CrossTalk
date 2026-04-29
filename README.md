# GPT x Gemini Crosstalk

`GPT Realtime` と `Gemini API` を2者会話させるための軽量プログラムです。
ESP32、COMポート、アバター制御、3人AI討論、マイク入力は使いません。

## セットアップ

このフォルダ内の `.env` だけを読みます。親ディレクトリの `.env` には依存しません。

```ini
OPENAI_API_KEY=sk-proj-xxxxxxxx
GEMINI_API_KEY=xxxxxxxx
```

## フォルダ構成

```text
gpt_gemini_crosstalk/
  crosstalk/           # 実装コード
  main.py              # python main.py 用の薄い入口
  sample_topics.yaml   # サンプルトピック
  .env                 # 実行用APIキー
  .env.example         # 設定例
  pyproject.toml       # uv用の依存定義
  README.md            # この説明
```

依存関係をインストールします。

```powershell
uv venv
uv pip install -r requirements.txt
```

`uv` を使わない場合は、通常の仮想環境で以下を実行してください。

```powershell
pip install -r requirements.txt
```

## 実行

```powershell
uv run python main.py --topic "AI同士が協力する未来" --turns 6
```

サンプルトピックを使う場合:

```powershell
uv run python main.py --topic-file sample_topics.yaml --topic-id festival_stage
```

最初に Gemini から話し始める場合:

```powershell
uv run python main.py --start gemini --topic "オンライン大学の未来" --turns 8
```

会話ログは既定で `transcripts/` に保存されます。保存しない場合:

```powershell
uv run python main.py --no-save --topic "短いテスト" --turns 2
```

## 設定

`.env` で以下を変更できます。

```ini
OPENAI_REALTIME_MODEL=gpt-realtime
GEMINI_MODE=live
GEMINI_MODEL=gemini-2.5-flash
GEMINI_LIVE_MODEL=gemini-3.1-flash-live-preview
GEMINI_LIVE_FALLBACK_MODEL=gemini-2.5-flash-live-preview
CROSSTALK_TOPIC=AI同士が協力する未来について
CROSSTALK_TURNS=6
CROSSTALK_RECENT_TURNS=8
CROSSTALK_PREFETCH_NEXT=true
CROSSTALK_START_BUFFER_TURNS=2
CROSSTALK_TIMEOUT_SECONDS=90
TARGET_SPEECH_SECONDS=10
GPT_AUDIO_ENABLED=true
GPT_VOICE=shimmer
GPT_AUDIO_SAMPLE_RATE=24000
GEMINI_AUDIO_ENABLED=true
GEMINI_VOICE_NAME=
GEMINI_SPEECH_RATE=0
GEMINI_SPEECH_VOLUME=100
GEMINI_FALLBACK_MODEL=gemini-2.5-flash-lite
GEMINI_RETRY_COUNT=3
GEMINI_RETRY_DELAY_SECONDS=2
GEMINI_LIVE_AUDIO_SAMPLE_RATE=24000
GEMINI_LIVE_VOICE_NAME=Kore
GEMINI_TEXT_FALLBACK_ENABLED=false
GEMINI_REQUIRE_LIVE_AUDIO=true
GEMINI_LIVE_DEBUG=false
GEMINI_TEMPERATURE=0.8
GEMINI_MAX_OUTPUT_TOKENS=400
```

`GEMINI_MODE=live` ではGemini Live APIの音声PCMを直接再生します。`GEMINI_MODE=text` にすると従来のテキスト生成 + Windows読み上げに戻せます。
`GEMINI_LIVE_VOICE_NAME` はGemini Live APIのネイティブ音声名です。空ならGemini側の既定音声を使います。
`GEMINI_VOICE_NAME` はテキストモード時のみ使います。空ならWindowsの既定音声を使います。
`GEMINI_TEXT_FALLBACK_ENABLED=false` では、Live API接続や応答が失敗してもWindows読み上げには戻りません。
`GEMINI_REQUIRE_LIVE_AUDIO=true` では、Gemini Liveから音声PCMが返らない場合にエラーとして停止します。
`CROSSTALK_PREFETCH_NEXT=true` では、現在の音声を再生している間に次のAI発言を先に生成し、会話の間を短くします。
`CROSSTALK_START_BUFFER_TURNS=2` では、開演前に最初の2発言を生成してから音声再生を始めます。

## 方針

GPT側はOpenAI Realtime、Gemini側は既定でGemini Live APIを使い、それぞれの音声PCMを再生します。
AI同士の受け渡しは、安定性のため文字起こしテキストを交互に渡します。
