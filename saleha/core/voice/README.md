# `saleha/core/voice`

Full-duplex real-time voice streaming, speech-to-text, and local audio assistant engines.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `full_duplex_voice.py`
Saleha Full-Duplex Neural Voice & Audio Semaphore Engine.

- **Classes**: `VoiceInteractionState`, `FullDuplexVoiceEngine`

### `speech.py`
Saleha Core: Speech Backends (Real Voice -- STT + TTS)

- **Classes**: `TranscriptionResult`, `WhisperSTT`, `PyttsxTTS`
- **Key Functions**: `get_status()`

### `voice_assistant.py`
Saleha Core: Jarvis Voice Assistant & Hands-Free Audio Engine

- **Classes**: `VoiceCommandResult`, `VoiceAssistant`

### `voice_engine.py`
Saleha Core: Full-Duplex Streaming Voice Assistant Engine

- **Classes**: `VoiceInteractionResult`, `VoiceAssistantEngine`

### `voice_live.py`
Saleha Core: Full-Duplex Real-Time Voice Terminal Assistant

- **Classes**: `VoiceCommand`, `VoiceLiveTurn`, `VoiceLiveAssistant`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.voice` and registered in the centralized lazy loader `saleha/core/__init__.py`.
