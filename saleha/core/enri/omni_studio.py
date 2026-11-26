"""Saleha Omni & Science Suite inside ENRI.

Unifies local multimodal synthesis and scientific computing engines without
fabricated results or cloud lock-in:
- Visual synthesis (PNG/SVG via SalehaImageGenerator + local vision probe)
- Audio / music synthesis (real multi-harmonic PCM .wav files via stdlib wave)
- 3D / Spatial scenes (Spatial3DCoder React Three Fiber + WebXR)
- Protein sequence biophysics (Kyte-Doolittle hydropathy, charge, MW)
- 2-DOF planar robotics inverse kinematics (exact trigonometry + reach check)
- Atmospheric physics (Magnus-Tetens dewpoint + wind-chill estimation)
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import struct
import urllib.request
import wave
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from saleha.core.research.spatial_coder import Spatial3DCoder, SpatialSceneResult
from saleha.core.vision.image_generator import ImageGenerationResult, SalehaImageGenerator
from saleha.core.vision.vision_backend import find_vision_model

_AA_MASS: dict[str, float] = {
    "A": 89.09,
    "R": 174.20,
    "N": 132.12,
    "D": 133.10,
    "C": 121.16,
    "E": 147.13,
    "Q": 146.15,
    "G": 75.07,
    "H": 155.16,
    "I": 131.17,
    "L": 131.17,
    "K": 146.19,
    "M": 149.21,
    "F": 165.19,
    "P": 115.13,
    "S": 105.09,
    "T": 119.12,
    "W": 204.23,
    "Y": 181.19,
    "V": 117.15,
}
_KYTE_DOOLITTLE: dict[str, float] = {
    "I": 4.5,
    "V": 4.2,
    "L": 3.8,
    "F": 2.8,
    "C": 2.5,
    "M": 1.9,
    "A": 1.8,
    "G": -0.4,
    "T": -0.7,
    "S": -0.8,
    "W": -0.9,
    "Y": -1.3,
    "P": -1.6,
    "H": -3.2,
    "E": -3.5,
    "Q": -3.5,
    "D": -3.5,
    "N": -3.5,
    "K": -3.9,
    "R": -4.5,
}


@dataclass(frozen=True)
class AudioSynthesisResult:
    """Outcome of synthesizing a real PCM .wav audio file."""

    output_path: Path
    duration_sec: float
    sample_rate: int
    bytes_written: int


@dataclass(frozen=True)
class ProteinProfile:
    """Biophysical properties computed from an amino-acid sequence."""

    length: int
    molecular_weight_da: float
    mean_hydropathy: float
    net_charge_ph7: float
    is_hydrophobic: bool


@dataclass(frozen=True)
class RoboticsIKSolution:
    """2-DOF planar arm inverse kinematics solution."""

    reachable: bool
    theta1_deg: float
    theta2_deg: float
    end_effector_error: float


@dataclass(frozen=True)
class WeatherPhysicsEstimate:
    """Deterministic atmospheric calculation from temp_c, humidity_pct, wind_kmh."""

    dewpoint_c: float
    wind_chill_c: float
    heat_index_c: float


@dataclass(frozen=True)
class VisionAnalysisResult:
    """Measured result from local Ollama multimodal vision inference."""

    ok: bool
    model: str
    description: str
    error: str = ""


@dataclass(frozen=True)
class ExternalScienceResult:
    """Result from AlphaFold DB or Open-Meteo API, respecting SALEHA_LOCAL_ONLY."""

    ok: bool
    source: str
    payload: dict[str, object]
    error: str = ""


class SalehaOmniStudio:
    """Unified local multimodal and scientific studio for ENRI."""

    def generate_image(
        self,
        prompt: str,
        output_path: Path,
        fmt: str = "png",
    ) -> ImageGenerationResult:
        """Synthesize a real PNG or SVG image via SalehaImageGenerator."""
        return SalehaImageGenerator().generate(
            prompt=prompt,
            output_path=str(output_path),
            format=fmt,
        )

    def detect_local_vision_model(self) -> str | None:
        """Return installed Ollama vision model name if available."""
        return find_vision_model()

    def synthesize_audio_wav(
        self,
        output_path: Path,
        frequencies_hz: Sequence[float] = (261.63, 329.63, 392.00),
        note_duration_sec: float = 0.25,
        sample_rate: int = 22050,
    ) -> AudioSynthesisResult:
        """Synthesize a real multi-tone harmonic WAV file using stdlib wave."""
        if not frequencies_hz or note_duration_sec <= 0:
            raise ValueError("frequencies_hz must be non-empty and note_duration_sec > 0")
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        frames = bytearray()
        n_per_note = max(1, int(sample_rate * note_duration_sec))
        for freq in frequencies_hz:
            for i in range(n_per_note):
                t = i / sample_rate
                env = min(1.0, i / 200.0, (n_per_note - i) / 200.0)
                val = 0.5 * math.sin(2.0 * math.pi * freq * t) + 0.2 * math.sin(
                    4.0 * math.pi * freq * t
                )
                sample = max(-32767, min(32767, int(val * env * 22000)))
                frames.extend(struct.pack("<h", sample))

        with wave.open(str(out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(frames))

        total_dur = len(frequencies_hz) * note_duration_sec
        return AudioSynthesisResult(
            output_path=out,
            duration_sec=round(total_dur, 4),
            sample_rate=sample_rate,
            bytes_written=out.stat().st_size,
        )

    def synthesize_3d_scene(self, prompt: str) -> SpatialSceneResult:
        """Synthesize a React Three Fiber + WebXR 3D scene."""
        return Spatial3DCoder().synthesize_spatial_ui(prompt=prompt)

    def analyze_protein_sequence(self, sequence: str) -> ProteinProfile:
        """Compute exact molecular weight, Kyte-Doolittle hydropathy, and pH 7 charge."""
        seq = (sequence or "").strip().upper()
        if not seq or any(aa not in _AA_MASS for aa in seq):
            raise ValueError("Invalid or empty amino-acid sequence")
        mw = sum(_AA_MASS[aa] for aa in seq) - 18.015 * (len(seq) - 1)
        kd = sum(_KYTE_DOOLITTLE[aa] for aa in seq) / len(seq)
        pos = seq.count("K") + seq.count("R") + 0.1 * seq.count("H")
        neg = seq.count("D") + seq.count("E")
        return ProteinProfile(
            length=len(seq),
            molecular_weight_da=round(mw, 3),
            mean_hydropathy=round(kd, 4),
            net_charge_ph7=round(pos - neg, 3),
            is_hydrophobic=kd > 0.0,
        )

    def solve_robotics_2dof_ik(
        self,
        target_x: float,
        target_y: float,
        link1: float = 1.0,
        link2: float = 1.0,
    ) -> RoboticsIKSolution:
        """Solve exact planar 2-DOF inverse kinematics with reachability verification."""
        if link1 <= 0 or link2 <= 0:
            raise ValueError("Link lengths must be positive")
        r2 = target_x * target_x + target_y * target_y
        dist = math.sqrt(r2)
        if dist > link1 + link2 + 1e-9 or dist < abs(link1 - link2) - 1e-9:
            return RoboticsIKSolution(False, 0.0, 0.0, round(dist, 6))

        cos_t2 = max(-1.0, min(1.0, (r2 - link1**2 - link2**2) / (2.0 * link1 * link2)))
        t2 = math.acos(cos_t2)
        k1 = link1 + link2 * math.cos(t2)
        k2 = link2 * math.sin(t2)
        t1 = math.atan2(target_y, target_x) - math.atan2(k2, k1)

        fk_x = link1 * math.cos(t1) + link2 * math.cos(t1 + t2)
        fk_y = link1 * math.sin(t1) + link2 * math.sin(t1 + t2)
        err = math.hypot(fk_x - target_x, fk_y - target_y)
        return RoboticsIKSolution(
            reachable=True,
            theta1_deg=round(math.degrees(t1), 4),
            theta2_deg=round(math.degrees(t2), 4),
            end_effector_error=round(err, 9),
        )

    def estimate_weather_physics(
        self,
        temp_c: float,
        humidity_pct: float,
        wind_kmh: float,
    ) -> WeatherPhysicsEstimate:
        """Compute Magnus-Tetens dewpoint, wind-chill, and heat-index physics."""
        rh = max(1.0, min(100.0, float(humidity_pct)))
        a, b = 17.625, 243.04
        gamma = math.log(rh / 100.0) + (a * temp_c) / (b + temp_c)
        dew = (b * gamma) / (a - gamma)
        if temp_c <= 10.0 and wind_kmh > 4.8:
            wc = (
                13.12
                + 0.6215 * temp_c
                - 11.37 * (wind_kmh**0.16)
                + 0.3965 * temp_c * (wind_kmh**0.16)
            )
        else:
            wc = temp_c
        vap = 6.11 * math.exp(5417.753 * ((1 / 273.16) - (1 / (dew + 273.15))))
        hi = temp_c + 0.5555 * (vap - 10.0) * 0.1
        return WeatherPhysicsEstimate(
            dewpoint_c=round(dew, 3),
            wind_chill_c=round(wc, 3),
            heat_index_c=round(hi, 3),
        )

    def synthesize_animated_svg(
        self,
        output_path: Path,
        prompt: str,
        width: int = 512,
        height: int = 256,
    ) -> Path:
        """Synthesize a deterministic animated vector SVG scene offline."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        c1 = f"#{digest[:6]}"
        c2 = f"#{digest[6:12]}"
        cx = width // 2
        cy = height // 2
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n'
            f'  <rect width="{width}" height="{height}" fill="#0b1020"/>\n'
            f'  <circle cx="{cx}" cy="{cy}" r="36" fill="{c1}">\n'
            '    <animate attributeName="r" values="24;54;24" '
            'dur="2.4s" repeatCount="indefinite"/>\n'
            "  </circle>\n"
            f'  <rect x="{cx - 20}" y="{cy - 20}" width="40" height="40" fill="none" '
            f'stroke="{c2}" stroke-width="3">\n'
            f'    <animateTransform attributeName="transform" type="rotate" '
            f'from="0 {cx} {cy}" to="360 {cx} {cy}" dur="4s" repeatCount="indefinite"/>\n'
            "  </rect>\n"
            "</svg>\n"
        )
        out.write_text(svg, encoding="utf-8")
        return out

    def analyze_image_with_vision(
        self,
        image_path: Path,
        prompt: str = "Describe what is visible in this image concisely.",
        model: str = "qwen2.5vl:3b",
        timeout_s: float = 120.0,
    ) -> VisionAnalysisResult:
        """Run real multimodal vision inference via local Ollama; fails closed on error."""
        img = Path(image_path)
        if not img.is_file():
            return VisionAnalysisResult(False, model, "", f"missing_image: {img}")
        b64 = base64.b64encode(img.read_bytes()).decode("ascii")
        host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434").strip()
        if host.startswith("0.0.0.0"):
            host = "127.0.0.1" + host[len("0.0.0.0") :]
        if not host.startswith(("http://", "https://")):
            host = "http://" + host
        req = urllib.request.Request(
            f"{host.rstrip('/')}/api/generate",
            data=json.dumps(
                {
                    "model": model,
                    "prompt": prompt,
                    "images": [b64],
                    "stream": False,
                    "options": {"temperature": 0.0, "num_predict": 150},
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = str(data.get("response", "")).strip()
            return VisionAnalysisResult(bool(text), model, text, "" if text else "empty_response")
        except Exception as exc:
            return VisionAnalysisResult(False, model, "", str(exc))

    def fetch_alphafold_prediction(self, uniprot_id: str) -> ExternalScienceResult:
        """Fetch AlphaFold DB metadata by UniProt ID; blocked if SALEHA_LOCAL_ONLY=1."""
        if os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1":
            return ExternalScienceResult(
                False, "alphafold_db", {}, "blocked_under_SALEHA_LOCAL_ONLY"
            )
        uid = (uniprot_id or "").strip().upper()
        if not uid:
            return ExternalScienceResult(False, "alphafold_db", {}, "empty_uniprot_id")
        url = f"https://alphafold.ebi.ac.uk/api/prediction/{uid}"
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            first = data[0] if isinstance(data, list) and data else {"raw": data}
            return ExternalScienceResult(True, "alphafold_db", dict(first))
        except Exception as exc:
            return ExternalScienceResult(False, "alphafold_db", {}, str(exc))

    def fetch_live_weather(self, lat: float, lon: float) -> ExternalScienceResult:
        """Fetch live Open-Meteo forecast; blocked if SALEHA_LOCAL_ONLY=1."""
        if os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1":
            return ExternalScienceResult(False, "open_meteo", {}, "blocked_under_SALEHA_LOCAL_ONLY")
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={float(lat)}&"
            f"longitude={float(lon)}&current=temperature_2m,wind_speed_10m"
        )
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return ExternalScienceResult(True, "open_meteo", dict(data))
        except Exception as exc:
            return ExternalScienceResult(False, "open_meteo", {}, str(exc))
