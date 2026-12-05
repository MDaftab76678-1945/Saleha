"""
Saleha Full-Duplex Neural Voice & Audio Semaphore Engine.
Provides:
- Audio Semaphore Flag (is_speaking) to eliminate Echo Chamber Loops
- Barge-In Interruption Handler for instantaneous cancellation
- Low-Latency Offline Speech Processing via real WhisperSTT backend
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Optional

from saleha.core.voice.speech import WhisperSTT


@dataclass
class VoiceInteractionState:
    is_speaking: bool
    is_listening: bool
    barge_in_triggered: bool
    active_utterance: Optional[str]
    latency_ms: float


class FullDuplexVoiceEngine:
    """
    Manages non-blocking full-duplex speech synthesis and recognition.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.is_speaking = False
        self.is_listening = True
        self.barge_in_count = 0
        self.active_utterance: Optional[str] = None
        self.last_latency_ms: float = 0.0
        self._stt: Optional[WhisperSTT] = None

    def start_speaking(self, text: str) -> None:
        with self._lock:
            self.is_speaking = True
            self.active_utterance = text

    def stop_speaking(self) -> None:
        with self._lock:
            self.is_speaking = False
            self.active_utterance = None

    def handle_user_barge_in(self, user_audio_energy: float, threshold: float = 0.6) -> bool:
        """
        If user starts speaking while AI is currently outputting speech,
        trigger immediate audio cancellation.
        """
        with self._lock:
            if self.is_speaking and user_audio_energy > threshold:
                self.is_speaking = False
                self.active_utterance = None
                self.barge_in_count += 1
                return True
            return False

    def process_offline_transcript(self, raw_audio_data: bytes) -> str:
        """
        Transcribes raw audio data via the genuine WhisperSTT engine if available.
        Returns empty string if audio is empty or backend is unavailable.
        """
        if not raw_audio_data:
            return ""

        start = time.perf_counter()
        if not WhisperSTT.available():
            with self._lock:
                self.last_latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return ""

        if self._stt is None:
            self._stt = WhisperSTT(model_size="base")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(raw_audio_data)
            tmp_path = tmp.name

        try:
            res = self._stt.transcribe(tmp_path)
            transcript = res.text if res.success else ""
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        with self._lock:
            self.last_latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        return transcript

    def get_state(self) -> VoiceInteractionState:
        with self._lock:
            return VoiceInteractionState(
                is_speaking=self.is_speaking,
                is_listening=self.is_listening,
                barge_in_triggered=self.barge_in_count > 0,
                active_utterance=self.active_utterance,
                latency_ms=self.last_latency_ms,
            )


full_duplex_voice = FullDuplexVoiceEngine()

