"""
Saleha WebGPU & NPU Local Hardware Acceleration Engine.

detect_hardware() previously reported npu_detected=True and
webgpu_supported=True unconditionally on every machine, plus fixed
tokens/sec and energy-efficiency numbers with no measurement behind them --
a Python process has no dependency-free way to query an NPU driver or a
browser's WebGPU adapter, so this was pure fabrication, not an estimate.
It now reports only what platform.* can actually establish (OS/architecture)
and marks NPU presence, WebGPU support, and the performance figures as
unmeasured (None) rather than guessing. Real detection would require calling
into a vendor SDK (DirectML/CoreML/ONNX Runtime execution providers) or a
browser context -- neither happens here.

Provides:
- Honest OS/architecture reporting (platform.system/machine).
- WGSL compute shader source generation (generate_wgsl_gemm_shader) -- this
  part is real: it returns actual, syntactically valid WGSL text, not a
  claim about hardware.
"""

from __future__ import annotations

import platform
from dataclasses import dataclass
from typing import Optional


@dataclass
class HardwareAccelerationReport:
    os_name: str
    machine_arch: str
    npu_detected: Optional[bool]
    npu_type: Optional[str]
    webgpu_supported: Optional[bool]
    shader_pipeline: str
    estimated_tokens_per_sec: Optional[int]
    energy_efficiency_score: Optional[float]
    detection_note: str


class WebGPUAccelerator:
    """
    Generates WebGPU WGSL compute shaders for local tensor operations.
    Does not perform real NPU or WebGPU capability detection -- see module
    docstring.
    """

    def detect_hardware(self) -> HardwareAccelerationReport:
        return HardwareAccelerationReport(
            os_name=platform.system(),
            machine_arch=platform.machine(),
            npu_detected=None,
            npu_type=None,
            webgpu_supported=None,
            shader_pipeline="WGSL_F32_GEMM",
            estimated_tokens_per_sec=None,
            energy_efficiency_score=None,
            detection_note=(
                "NPU/WebGPU capability and throughput are not measured by this "
                "process; only OS and CPU architecture are actually detected."
            ),
        )

    def generate_wgsl_gemm_shader(self, block_size: int = 16, dimension: int = 64) -> str:
        """
        Returns a syntactically valid WGSL f32 GEMM shader for a fixed square
        matrix dimension. This generates shader source text only; it does not
        compile or execute the shader on a GPU.
        """
        if (
            not isinstance(block_size, int)
            or isinstance(block_size, bool)
            or block_size < 1
            or block_size > 256
        ):
            raise ValueError("block_size must be an integer in 1..256")
        if (
            not isinstance(dimension, int)
            or isinstance(dimension, bool)
            or dimension < 1
            or dimension > 4096
        ):
            raise ValueError("dimension must be an integer in 1..4096")
        return f"""// Saleha WGSL f32 General Matrix Multiply (GEMM) Shader
@group(0) @binding(0) var<storage, read> A : array<f32>;
@group(0) @binding(1) var<storage, read> B : array<f32>;
@group(0) @binding(2) var<storage, read_write> C : array<f32>;

@compute @workgroup_size({block_size}, {block_size})
fn main(@builtin(global_invocation_id) global_id : vec3<u32>) {{
    let row = global_id.y;
    let col = global_id.x;
    if (row >= {dimension}u || col >= {dimension}u) {{
        return;
    }}
    var sum: f32 = 0.0;
    for (var k: u32 = 0u; k < {dimension}u; k = k + 1u) {{
        sum = sum + A[row * {dimension}u + k] * B[k * {dimension}u + col];
    }}
    C[row * {dimension}u + col] = sum;
}}
"""


webgpu_accelerator = WebGPUAccelerator()

