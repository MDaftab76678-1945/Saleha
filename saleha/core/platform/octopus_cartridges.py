"""Saleha Platform: Octopus 4 KiB SSD Neural Skill Cartridges.

Stores quantized domain-specialist LoRA weight cartridges inside 4096-byte
page-aligned NVMe blocks (`MFlashKVPageStore`) with 2-layer lookahead
prefetching, so a compact base model can swap domain deltas without
duplicating model blobs. First activation reads pages from the store and
reports the measured latency in `latency_ms`; repeat activation is an
in-memory check.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn

from saleha.core.platform.kv_flash_engine import (
    PAGE_SIZE_BYTES,
    MFlashKVPageStore,
    QuantizedKVCache,
    QuantizedKVPayload,
)

_CART_MAGIC = b"OCT1"

DEFAULT_DOMAIN_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "parser_compiler": ("eval", "parse", "ast", "token", "lexer", "grammar", "unary", "precedence"),
    "json_path": ("json", "path", "dict", "nested", "bracket", "key", "schema"),
    "rust_kernel": ("rust", "cargo", "unsafe", "borrow", "lifetime", "ffi", "crate", "mmap"),
    "sql_db": ("sql", "query", "index", "postgres", "sqlite", "join", "migration"),
}


@dataclass(frozen=True)
class CartridgeReceipt:
    """Telemetry returned after writing, loading, or swapping a skill cartridge."""

    cartridge_id: str
    domain: str
    page_ids: Tuple[int, ...]
    original_fp16_bytes: int
    stored_bytes: int
    compression_ratio: float
    latency_ms: float
    sha256: str


def _pack_quantized(payload: QuantizedKVPayload) -> bytes:
    """Serialize a QuantizedKVPayload cleanly into bytes."""
    shape_bytes = struct.pack(f"<I{len(payload.shape)}I", len(payload.shape), *payload.shape)
    scales_b = payload.scales.astype(np.float16).tobytes()
    zp_b = payload.zero_points.astype(np.float16).tobytes()
    meta = struct.pack(
        "<BIIIIII",
        int(payload.bits),
        int(payload.group_size),
        int(payload.padded_len),
        int(payload.original_fp16_bytes),
        len(payload.data),
        len(scales_b),
        len(zp_b),
    )
    return _CART_MAGIC + meta + shape_bytes + payload.data + scales_b + zp_b


def _unpack_quantized(blob: bytes) -> QuantizedKVPayload:
    if not blob.startswith(_CART_MAGIC):
        raise ValueError("Invalid Octopus cartridge payload magic")
    off = len(_CART_MAGIC)
    meta_size = struct.calcsize("<BIIIIII")
    if len(blob) < off + meta_size + 4:
        raise ValueError("Truncated Octopus cartridge payload header")
    bits, group_size, padded_len, orig_b, data_len, sc_len, zp_len = struct.unpack_from("<BIIIIII", blob, off)
    off += meta_size
    if bits not in (4, 8) or group_size < 1:
        raise ValueError(f"Invalid quantization metadata in cartridge: bits={bits}, group_size={group_size}")
    ndim = struct.unpack_from("<I", blob, off)[0]
    off += 4
    if ndim > 8:
        raise ValueError(f"Invalid cartridge tensor rank: {ndim}")
    if len(blob) < off + 4 * ndim:
        raise ValueError("Truncated Octopus cartridge shape header")
    shape = struct.unpack_from(f"<{ndim}I", blob, off)
    off += 4 * ndim
    if off + data_len + sc_len + zp_len > len(blob):
        raise ValueError("Truncated Octopus cartridge payload body")

    data = blob[off : off + data_len]
    off += data_len
    scales = np.frombuffer(blob[off : off + sc_len], dtype=np.float16).copy()
    off += sc_len
    zp = np.frombuffer(blob[off : off + zp_len], dtype=np.float16).copy()
    return QuantizedKVPayload(
        bits=bits,
        group_size=group_size,
        shape=tuple(int(x) for x in shape),
        padded_len=padded_len,
        data=data,
        scales=scales,
        zero_points=zp,
        original_fp16_bytes=orig_b,
    )


def select_cartridges_for_prompt(prompt: str, available_ids: Optional[Sequence[str]] = None) -> List[str]:
    """Select ranked specialist skill cartridges matching prompt domain cues."""
    lower = (prompt or "").lower()
    tokens = set(re.findall(r"[a-z0-9_]+", lower))
    scored: List[Tuple[int, str]] = []
    allowed = set(available_ids) if available_ids is not None else None
    for domain, kws in DEFAULT_DOMAIN_KEYWORDS.items():
        if allowed is not None and domain not in allowed:
            continue
        hits = sum(1 for kw in kws if kw in tokens)
        if hits > 0:
            scored.append((hits, domain))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [dom for _, dom in scored]


class OctopusCartridgeBank:
    """4 KiB SSD-paged neural cartridge bank with persisted manifests."""

    def __init__(self, store_path: str | Path, hot_capacity_pages: int = 128) -> None:
        self.store_path = Path(store_path)
        self._manifest_path = Path(str(self.store_path) + ".manifests.json")
        self._store = MFlashKVPageStore(self.store_path, hot_capacity_pages=hot_capacity_pages)
        self._manifests: Dict[str, Dict[str, Any]] = {}
        self._active_deltas: Dict[str, Dict[str, torch.Tensor]] = {}

    def __enter__(self) -> "OctopusCartridgeBank":
        self._store.__enter__()
        self._load_manifests()
        return self

    def __exit__(self, *_args: object) -> None:
        self._store.close()

    def close(self) -> None:
        self._store.close()

    def _load_manifests(self) -> None:
        if not self._manifest_path.exists():
            return
        try:
            data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Corrupt cartridge manifest file at {self._manifest_path}: {exc}") from exc
        if isinstance(data, dict):
            self._manifests = {str(k): v for k, v in data.items() if isinstance(v, dict)}

    def _save_manifests(self) -> None:
        tmp_path = Path(str(self._manifest_path) + ".tmp")
        try:
            tmp_path.write_text(json.dumps(self._manifests), encoding="utf-8")
            os.replace(tmp_path, self._manifest_path)
        except OSError:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    def list_cartridges(self) -> List[Dict[str, Any]]:
        """Return persisted cartridge summaries without loading tensor pages."""
        out: List[Dict[str, Any]] = []
        for cid in sorted(self._manifests):
            man = self._manifests[cid]
            out.append(
                {
                    "cartridge_id": cid,
                    "domain": man.get("domain", ""),
                    "bits": man.get("bits", 0),
                    "total_bytes": man.get("total_bytes", 0),
                    "pages": len(man.get("page_keys", [])),
                    "sha256": man.get("sha256", ""),
                }
            )
        return out

    def register_lora_cartridge(
        self,
        cartridge_id: str,
        domain: str,
        lora_pairs: Dict[str, Tuple[torch.Tensor, torch.Tensor]],
        alpha: float = 16.0,
        bits: int = 4,
    ) -> CartridgeReceipt:
        """Quantize LoRA (A, B) matrices and persist into 4 KiB SSD pages."""
        t0 = time.perf_counter()
        raw_blobs: List[bytes] = []
        tensor_index: List[Dict[str, Any]] = []
        orig_fp16 = 0

        for module_name, (mat_a, mat_b) in lora_pairs.items():
            a_np = mat_a.detach().cpu().to(torch.float32).numpy()
            b_np = mat_b.detach().cpu().to(torch.float32).numpy()
            pa = QuantizedKVCache.quantize(a_np, bits=bits, group_size=16)
            pb = QuantizedKVCache.quantize(b_np, bits=bits, group_size=16)
            orig_fp16 += pa.original_fp16_bytes + pb.original_fp16_bytes
            blob_a = _pack_quantized(pa)
            blob_b = _pack_quantized(pb)

            tensor_index.append(
                {
                    "module": module_name,
                    "rank": int(mat_a.shape[0]),
                    "a_len": len(blob_a),
                    "b_len": len(blob_b),
                }
            )
            raw_blobs.append(blob_a + blob_b)

        combined = b"".join(raw_blobs)
        digest = hashlib.sha256(combined).hexdigest()
        # Split cleanly into 4 KiB SSD pages so each read maps to one physical SSD page
        chunk_cap = PAGE_SIZE_BYTES
        page_keys: List[str] = []
        page_ids: List[int] = []
        for idx in range(0, max(1, len(combined)), chunk_cap):
            part = combined[idx : idx + chunk_cap]
            pkey = f"cart:{cartridge_id}:p{idx // chunk_cap}"
            pid = self._store.write_block(pkey, part, warm_hot_pool=False)
            page_keys.append(pkey)
            page_ids.append(pid)

        self._manifests[cartridge_id] = {
            "domain": domain,
            "alpha": float(alpha),
            "bits": int(bits),
            "sha256": digest,
            "total_bytes": len(combined),
            "page_keys": page_keys,
            "tensors": tensor_index,
        }
        self._save_manifests()
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        ratio = round(orig_fp16 / max(1, len(combined)), 3)

        return CartridgeReceipt(
            cartridge_id=cartridge_id,
            domain=domain,
            page_ids=tuple(page_ids),
            original_fp16_bytes=orig_fp16,
            stored_bytes=len(combined),
            compression_ratio=ratio,
            latency_ms=latency_ms,
            sha256=digest,
        )

    def schedule_prefetch(self, cartridge_id: str, current_layer: int = 0) -> int:
        """Schedule 2-layer lookahead NVMe prefetch for all pages of a cartridge."""
        man = self._manifests.get(cartridge_id)
        if not man:
            raise KeyError(f"Unknown cartridge '{cartridge_id}'")
        return self._store.schedule_lookahead(current_layer=current_layer, predicted_blocks=man["page_keys"], depth=2)

    def _load_deltas(self, cartridge_id: str) -> Dict[str, torch.Tensor]:
        man = self._manifests[cartridge_id]
        raw = b"".join(self._store.read_block(k) for k in man["page_keys"])[: man["total_bytes"]]
        if hashlib.sha256(raw).hexdigest() != man["sha256"]:
            raise RuntimeError(f"Checksum mismatch reading SSD cartridge '{cartridge_id}'")

        deltas: Dict[str, torch.Tensor] = {}
        off = 0
        alpha = float(man["alpha"])
        for tmeta in man["tensors"]:
            a_len = int(tmeta["a_len"])
            b_len = int(tmeta["b_len"])
            rank = max(1, int(tmeta["rank"]))
            pa = _unpack_quantized(raw[off : off + a_len])
            off += a_len
            pb = _unpack_quantized(raw[off : off + b_len])
            off += b_len

            a_t = torch.from_numpy(QuantizedKVCache.dequantize(pa))
            b_t = torch.from_numpy(QuantizedKVCache.dequantize(pb))
            deltas[str(tmeta["module"])] = (b_t @ a_t) * (alpha / float(rank))
        return deltas

    @torch.no_grad()
    def activate_cartridge(self, model: nn.Module, cartridge_id: str) -> Dict[str, Any]:
        """Inject cartridge LoRA deltas directly into matching `nn.Linear` weights."""
        if cartridge_id in self._active_deltas:
            return {"cartridge_id": cartridge_id, "already_active": True, "injected_layers": 0, "latency_ms": 0.0}
        if cartridge_id not in self._manifests:
            raise KeyError(f"Unknown cartridge '{cartridge_id}'")

        t0 = time.perf_counter()
        deltas = self._load_deltas(cartridge_id)
        named_mods = dict(model.named_modules())
        applied: Dict[str, torch.Tensor] = {}

        for mod_name, delta_cpu in deltas.items():
            mod = named_mods.get(mod_name)
            if isinstance(mod, nn.Linear) and mod.weight.shape == delta_cpu.shape:
                d_dev = delta_cpu.to(device=mod.weight.device, dtype=mod.weight.dtype)
                mod.weight.add_(d_dev)
                applied[mod_name] = d_dev

        self._active_deltas[cartridge_id] = applied
        return {
            "cartridge_id": cartridge_id,
            "already_active": False,
            "injected_layers": len(applied),
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "store_stats": self._store.stats(),
        }

    @torch.no_grad()
    def deactivate_cartridge(self, model: nn.Module, cartridge_id: str) -> bool:
        """Cleanly subtract an active cartridge delta for lossless weight restore."""
        applied = self._active_deltas.pop(cartridge_id, None)
        if not applied:
            return False
        named_mods = dict(model.named_modules())
        for mod_name, d_dev in applied.items():
            mod = named_mods.get(mod_name)
            if isinstance(mod, nn.Linear):
                mod.weight.sub_(d_dev)
        return True
