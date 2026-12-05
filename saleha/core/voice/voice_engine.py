"""
Saleha Core: Full-Duplex Streaming Voice Assistant Engine

Handles voice interaction loops: transcribes developer speech input,
routes commands to the Autonomous Agent loop, and synthesizes audio responses.
"""

from __future__ import annotations

import importlib.util
import math
import os
import struct
import tempfile
import time
from dataclasses import dataclass

from saleha.agents.base_agent import BaseAgent


@dataclass
class VoiceInteractionResult:
    recognized_transcript: str
    action_taken: str
    response_text: str
    duration_sec: float
    success: bool = True
    audio_output_path: str = ""


class VoiceAssistantEngine:
    """Provides speech-to-intent and text-to-speech hands-free coding assistant capabilities."""

    def __init__(self, model: str = "auto") -> None:
        self.model = model
        self.agent = BaseAgent(role="Voice Engineering Assistant", model=model)

    def process_voice_command(self, spoken_text: str, simulate_audio: bool = True) -> VoiceInteractionResult:
        """Processes a developer's voice transcript and generates concise, speakable response."""
        start_t = time.time()
        spoken_text = spoken_text.strip()
        if not spoken_text:
            return VoiceInteractionResult(
                recognized_transcript="",
                action_taken="none",
                response_text="I did not hear a command. Please repeat.",
                duration_sec=0.01,
                success=False
            )

        prompt = f"""You are Saleha Voice Assistant.
Developer Spoke: "{spoken_text}"

Respond in a very concise, punchy spoken style (1-2 sentences maximum).
Explain the action you will take to solve their request."""

        try:
            resp = self.agent.think(prompt, complexity_score=0.2)
        except Exception as exc:
            return VoiceInteractionResult(
                recognized_transcript=spoken_text,
                action_taken="failed",
                response_text=f"Voice agent execution error: {exc}",
                duration_sec=round(time.time() - start_t, 3),
                success=False,
                audio_output_path="",
            )

        if not resp or not resp.success:
            err_msg = getattr(resp, "error_message", "") or "Voice assistant reasoning failed."
            return VoiceInteractionResult(
                recognized_transcript=spoken_text,
                action_taken="failed",
                response_text=err_msg,
                duration_sec=round(time.time() - start_t, 3),
                success=False,
                audio_output_path="",
            )

        spoken_response = resp.content.strip()

        # Real audio synthesis via pyttsx3 when available; fallback to audible acoustic chime
        audio_path = ""
        if simulate_audio:
            audio_dir = os.environ.get("SALEHA_AUDIO_DIR")
            if not audio_dir:
                try:
                    candidate = os.path.join(os.path.expanduser("~"), ".saleha", "audio")
                    os.makedirs(candidate, exist_ok=True)
                    test_file = os.path.join(candidate, ".probe")
                    with open(test_file, "w") as fp:
                        fp.write("1")
                    os.remove(test_file)
                    audio_dir = candidate
                except OSError:
                    audio_dir = os.path.join(tempfile.gettempdir(), "saleha", "audio")
                    os.makedirs(audio_dir, exist_ok=True)
            audio_path = os.path.join(audio_dir, "response.wav")
            saved_tts = False
            try:
                if importlib.util.find_spec("pyttsx3") is not None:
                    pyttsx3_mod = importlib.import_module("pyttsx3")
                    tts_engine = pyttsx3_mod.init()
                    tts_engine.save_to_file(spoken_response[:200], audio_path)
                    tts_engine.runAndWait()
                    saved_tts = True
            except Exception:
                saved_tts = False

            if not saved_tts:
                # Audible 440 Hz confirmation tone (0.1s chime) instead of flatline silence
                try:
                    sample_rate = 8000
                    tone_freq = 440.0
                    num_samples = int(sample_rate * 0.1)
                    samples = [
                        struct.pack("<h", int(10000 * math.sin(2 * math.pi * tone_freq * (i / sample_rate))))
                        for i in range(num_samples)
                    ]
                    raw_data = b"".join(samples)
                    data_size = len(raw_data)
                    file_size = 36 + data_size
                    with open(audio_path, "wb") as fp:
                        fp.write(b"RIFF")
                        fp.write(struct.pack("<I", file_size))
                        fp.write(b"WAVEfmt ")
                        fp.write(struct.pack("<I", 16))         # PCM chunk size
                        fp.write(struct.pack("<H", 1))          # PCM format
                        fp.write(struct.pack("<H", 1))          # 1 channel (mono)
                        fp.write(struct.pack("<I", sample_rate))# 8000 Hz
                        fp.write(struct.pack("<I", sample_rate * 2)) # byte rate
                        fp.write(struct.pack("<H", 2))          # block align
                        fp.write(struct.pack("<H", 16))         # 16-bit depth
                        fp.write(b"data")
                        fp.write(struct.pack("<I", data_size))
                        fp.write(raw_data)
                except OSError:
                    pass

        elapsed = round(time.time() - start_t, 3)

        return VoiceInteractionResult(
            recognized_transcript=spoken_text,
            action_taken="agent_delegation",
            response_text=spoken_response,
            duration_sec=elapsed,
            success=True,
            audio_output_path=audio_path
        )


# Global instance
voice_engine = VoiceAssistantEngine()

