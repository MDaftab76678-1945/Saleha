"""Saleha Platform: Unified Flash-KV, Compression, Radix Prefix & SSD Paging Engine.

Combines five verified KV-cache and inference-memory optimizations for running
large local models (such as 7B Q8_0) inside constrained laptop GPUs (6 GB VRAM):

1. QuantizedKVCache: KIVI-style per-group INT8 (2x vs FP16) and packed-nibble
   INT4 (4x vs FP16) asymmetric quantization with cosine fidelity checks.
2. LatentKVCompressor: DeepSeek MLA-style low-rank joint [K; V] projection
   via SVD basis, cutting per-token KV storage by 4x-16x.
3. RadixPrefixCache: SGLang-style 16-token block Radix Trie with LRU eviction
   so multi-turn agent conversations and repair loops preserve prefix KV hits.
4. MFlashKVPageStore: MiniMax MFlashKV-inspired 4 KiB sector/page-aligned NVMe
   backing store with exact-LRU hot RAM pooling and asynchronous 2-layer
   lookahead prefetching.
5. Runtime FlashAttention + KV quantization profile planner for Ollama and
   llama.cpp (`OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0/q4_0`).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import mmap
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional, Sequence, Tuple

import numpy as np

PAGE_SIZE_BYTES = 4096
DEFAULT_BLOCK_TOKENS = 16
LOOKAHEAD_DEPTH = 2


@dataclass(frozen=True)
class QuantizedKVPayload:
    """Packed INT8 or INT4 quantized tensor payload with per-group scale/zero."""

    bits: int
    group_size: int
    shape: Tuple[int, ...]
    padded_len: int
    data: bytes
    scales: np.ndarray
    zero_points: np.ndarray
    original_fp16_bytes: int

    @property
    def compressed_bytes(self) -> int:
        return len(self.data) + int(self.scales.nbytes) + int(self.zero_points.nbytes)

    @property
    def compression_ratio(self) -> float:
        denom = max(1, self.compressed_bytes)
        return round(self.original_fp16_bytes / denom, 3)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    af = a.astype(np.float64).ravel()
    bf = b.astype(np.float64).ravel()
    na = float(np.linalg.norm(af))
    nb = float(np.linalg.norm(bf))
    if na == 0.0 and nb == 0.0:
        return 1.0
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(af, bf) / (na * nb))


class QuantizedKVCache:
    """KIVI-style per-group INT8 and packed-nibble INT4 KV cache compressor."""

    @staticmethod
    def quantize(tensor: np.ndarray, bits: int = 8, group_size: int = 32) -> QuantizedKVPayload:
        if bits not in (4, 8):
            raise ValueError(f"Unsupported quantization bit-width {bits}; expected 4 or 8")
        if group_size < 1:
            raise ValueError("group_size must be >= 1")

        arr = np.asarray(tensor, dtype=np.float32)
        shape = tuple(int(d) for d in arr.shape)
        flat = arr.ravel()
        n = int(flat.size)
        orig_fp16_bytes = max(2, n * 2)

        rem = n % group_size
        pad = (group_size - rem) if rem else 0
        if bits == 4 and (n + pad) % 2 != 0:
            pad += group_size
        padded = np.pad(flat, (0, pad), mode="constant", constant_values=0.0) if pad else flat
        groups = padded.reshape(-1, group_size)

        g_min = groups.min(axis=1, keepdims=True)
        g_max = groups.max(axis=1, keepdims=True)
        qmax = float((1 << bits) - 1)
        span = np.where((g_max - g_min) > 1e-8, g_max - g_min, 1.0)
        scales = (span / qmax).astype(np.float16)
        zero_points = g_min.astype(np.float16)

        q = np.rint((groups - zero_points.astype(np.float32)) / scales.astype(np.float32))
        q = np.clip(q, 0, qmax).astype(np.uint8).ravel()

        if bits == 8:
            packed = q.tobytes()
        else:
            even = q[0::2]
            odd = q[1::2]
            packed = ((even & 0x0F) | ((odd & 0x0F) << 4)).astype(np.uint8).tobytes()

        return QuantizedKVPayload(
            bits=bits,
            group_size=group_size,
            shape=shape,
            padded_len=int(padded.size),
            data=packed,
            scales=scales.ravel(),
            zero_points=zero_points.ravel(),
            original_fp16_bytes=orig_fp16_bytes,
        )

    @staticmethod
    def dequantize(payload: QuantizedKVPayload) -> np.ndarray:
        if payload.bits not in (4, 8):
            raise ValueError(f"Unsupported quantization bit-width {payload.bits}; expected 4 or 8")
        if payload.group_size < 1:
            raise ValueError("group_size must be >= 1")
        raw = np.frombuffer(payload.data, dtype=np.uint8)
        if payload.bits == 8:
            q = raw.astype(np.float32)
        else:
            lo = (raw & 0x0F).astype(np.float32)
            hi = ((raw >> 4) & 0x0F).astype(np.float32)
            q = np.empty(raw.size * 2, dtype=np.float32)
            q[0::2] = lo
            q[1::2] = hi

        groups = q[: payload.padded_len].reshape(-1, payload.group_size)
        scales = payload.scales.astype(np.float32)[:, None]
        zp = payload.zero_points.astype(np.float32)[:, None]
        restored = (groups * scales + zp).ravel()
        total = int(np.prod(payload.shape)) if payload.shape else 0
        return restored[:total].reshape(payload.shape)

    @classmethod
    def fidelity_report(cls, tensor: np.ndarray, bits: int = 8, group_size: int = 32) -> Dict[str, Any]:
        arr = np.asarray(tensor, dtype=np.float32)
        payload = cls.quantize(arr, bits=bits, group_size=group_size)
        restored = cls.dequantize(payload)
        rmse = float(np.sqrt(np.mean((arr - restored) ** 2)))
        return {
            "bits": bits,
            "original_fp16_bytes": payload.original_fp16_bytes,
            "compressed_bytes": payload.compressed_bytes,
            "compression_ratio": payload.compression_ratio,
            "cosine_similarity": round(_cosine_similarity(arr, restored), 6),
            "rmse": round(rmse, 6),
        }


@dataclass
class LatentKVState:
    """MLA-style low-rank joint KV representation."""

    latent: np.ndarray
    w_uk: np.ndarray
    w_uv: np.ndarray
    mean_kv: np.ndarray
    k_dim: int
    v_dim: int
    original_fp16_bytes: int

    @property
    def latent_fp16_bytes(self) -> int:
        # Per-token inference cache only stores `latent` (weights are shared across sequence)
        return int(self.latent.size * 2)

    @property
    def sequence_compression_ratio(self) -> float:
        return round(self.original_fp16_bytes / max(1, self.latent_fp16_bytes), 3)


class LatentKVCompressor:
    """DeepSeek MLA-style low-rank joint projection for Key+Value caches."""

    @staticmethod
    def compress(k: np.ndarray, v: np.ndarray, latent_dim: int) -> LatentKVState:
        k_arr = np.asarray(k, dtype=np.float32)
        v_arr = np.asarray(v, dtype=np.float32)
        if k_arr.ndim != 2 or v_arr.ndim != 2 or k_arr.shape[0] != v_arr.shape[0]:
            raise ValueError("k and v must be 2D arrays with matching sequence length")
        if latent_dim < 1:
            raise ValueError("latent_dim must be >= 1")

        k_dim = int(k_arr.shape[1])
        v_dim = int(v_arr.shape[1])
        joint = np.concatenate([k_arr, v_arr], axis=1)
        mean_kv = joint.mean(axis=0, keepdims=True)
        centered = joint - mean_kv

        rank = min(latent_dim, centered.shape[0], centered.shape[1])
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        basis = vt[:rank, :]  # [rank, k_dim + v_dim]
        latent = centered @ basis.T  # [seq_len, rank]

        return LatentKVState(
            latent=latent.astype(np.float16),
            w_uk=basis[:, :k_dim].astype(np.float16),
            w_uv=basis[:, k_dim:].astype(np.float16),
            mean_kv=mean_kv.ravel().astype(np.float16),
            k_dim=k_dim,
            v_dim=v_dim,
            original_fp16_bytes=int((k_arr.size + v_arr.size) * 2),
        )

    @staticmethod
    def reconstruct(state: LatentKVState) -> Tuple[np.ndarray, np.ndarray]:
        lat = state.latent.astype(np.float32)
        mean_k = state.mean_kv[: state.k_dim].astype(np.float32)
        mean_v = state.mean_kv[state.k_dim :].astype(np.float32)
        k_hat = lat @ state.w_uk.astype(np.float32) + mean_k
        v_hat = lat @ state.w_uv.astype(np.float32) + mean_v
        return k_hat, v_hat


class _RadixNode:
    __slots__ = ("children", "page_ids", "last_used")

    def __init__(self) -> None:
        self.children: Dict[str, "_RadixNode"] = {}
        self.page_ids: Optional[List[int]] = None
        self.last_used: float = 0.0


class RadixPrefixCache:
    """SGLang-style Radix Tree prefix matcher over fixed 16-token prompt blocks."""

    def __init__(self, block_tokens: int = DEFAULT_BLOCK_TOKENS, capacity_blocks: int = 4096) -> None:
        self.block_tokens = max(4, int(block_tokens))
        self.capacity_blocks = max(1, int(capacity_blocks))
        self._root = _RadixNode()
        self._block_lru: OrderedDict[Tuple[str, ...], str] = OrderedDict()
        self._next_page_id = 0
        self.total_queries = 0
        self.total_tokens_queried = 0
        self.total_tokens_matched = 0

    def _chunk_keys(self, text_or_tokens: Sequence[Any]) -> List[str]:
        if isinstance(text_or_tokens, str):
            # Approximate deterministic word/subword slicing (4 chars ~ 1 token) when raw string given
            step = self.block_tokens * 4
            raw = [text_or_tokens[i : i + step] for i in range(0, len(text_or_tokens), step)]
            return [hashlib.blake2b(chunk.encode("utf-8"), digest_size=12).hexdigest() for chunk in raw]
        keys: List[str] = []
        seq = list(text_or_tokens)
        for i in range(0, len(seq), self.block_tokens):
            blk = ",".join(str(tok) for tok in seq[i : i + self.block_tokens])
            keys.append(hashlib.blake2b(blk.encode("utf-8"), digest_size=12).hexdigest())
        return keys

    def insert(self, text_or_tokens: Sequence[Any]) -> List[int]:
        block_keys = self._chunk_keys(text_or_tokens)
        node = self._root
        now = time.monotonic()
        allocated: List[int] = []
        prefix_path: List[str] = []
        for bkey in block_keys:
            prefix_path.append(bkey)
            if bkey not in node.children:
                node.children[bkey] = _RadixNode()
            node = node.children[bkey]
            node.last_used = now
            if node.page_ids is None:
                pid = self._next_page_id
                self._next_page_id += 1
                node.page_ids = [pid]
            allocated.extend(node.page_ids)
            path_key = tuple(prefix_path)
            self._block_lru[path_key] = bkey
            self._block_lru.move_to_end(path_key)
        self._evict_if_needed()
        return allocated

    def match_prefix(self, text_or_tokens: Sequence[Any]) -> Dict[str, Any]:
        block_keys = self._chunk_keys(text_or_tokens)
        total_blocks = len(block_keys)
        node = self._root
        now = time.monotonic()
        matched_pages: List[int] = []
        matched_blocks = 0
        prefix_path: List[str] = []

        for bkey in block_keys:
            if bkey not in node.children:
                break
            node = node.children[bkey]
            node.last_used = now
            matched_blocks += 1
            if node.page_ids:
                matched_pages.extend(node.page_ids)
            prefix_path.append(bkey)
            path_key = tuple(prefix_path)
            if path_key in self._block_lru:
                self._block_lru.move_to_end(path_key)

        self.total_queries += 1
        token_est = len(text_or_tokens) // 4 if isinstance(text_or_tokens, str) else len(text_or_tokens)
        matched_token_est = int(token_est * (matched_blocks / total_blocks)) if total_blocks > 0 else 0
        self.total_tokens_queried += max(0, token_est)
        self.total_tokens_matched += max(0, matched_token_est)
        hit_ratio = round(matched_blocks / total_blocks, 4) if total_blocks > 0 else 0.0

        return {
            "total_blocks": total_blocks,
            "matched_blocks": matched_blocks,
            "matched_pages": matched_pages,
            "hit_ratio": hit_ratio,
            "unmatched_blocks": total_blocks - matched_blocks,
        }

    def _evict_if_needed(self) -> None:
        while len(self._block_lru) > self.capacity_blocks:
            old_path, _ = self._block_lru.popitem(last=False)
            cur = self._root
            for seg in old_path[:-1]:
                cur = cur.children.get(seg)  # type: ignore[assignment]
                if cur is None:
                    break
            if cur is not None:
                leaf = cur.children.get(old_path[-1])
                if leaf is not None and not leaf.children:
                    del cur.children[old_path[-1]]


class MFlashKVPageStore:
    """MiniMax MFlashKV-inspired 4 KiB page-aligned NVMe store + 2-layer lookahead."""

    def __init__(
        self,
        store_path: str | Path,
        hot_capacity_pages: int = 256,
        page_size: int = PAGE_SIZE_BYTES,
    ) -> None:
        if page_size <= 0 or page_size % PAGE_SIZE_BYTES != 0:
            raise ValueError("page_size must be a positive multiple of 4096 bytes")
        self.path = Path(store_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._index_path = Path(str(self.path) + ".index.json")
        self.page_size = page_size
        self.hot_capacity_pages = max(4, int(hot_capacity_pages))

        self._lock = threading.Lock()
        self._hot_pool: OrderedDict[str, bytes] = OrderedDict()
        self._page_table: Dict[str, Tuple[int, int]] = {}  # key -> (page_id, payload_len)
        self._next_page_id = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mflashkv-io")
        self._inflight: Dict[str, Future[bytes]] = {}
        self._fh: Optional[BinaryIO] = None
        self._mm: Optional[mmap.mmap] = None

        self.hot_hits = 0
        self.prefetch_hits = 0
        self.ssd_reads = 0
        self.ssd_bytes_read = 0

    def __enter__(self) -> "MFlashKVPageStore":
        existed = self.path.exists()
        if not existed:
            with open(self.path, "wb") as f:
                f.write(b"\x00" * self.page_size)
        self._load_index(existed)
        self._fh = open(self.path, "r+b")
        return self

    def _load_index(self, existed: bool) -> None:
        if not existed:
            if self._index_path.exists():
                with contextlib.suppress(OSError):
                    self._index_path.unlink()
            return
        if self._index_path.exists():
            try:
                data = json.loads(self._index_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Corrupt KV store index at {self._index_path}: {exc}") from exc
            if int(data.get("page_size", 0)) != self.page_size:
                raise ValueError("KV store index page_size does not match this store")
            self._page_table = {
                str(k): (int(v[0]), int(v[1])) for k, v in dict(data.get("pages", {})).items()
            }
            self._next_page_id = int(data.get("next_page_id", 0))
            if self._page_table:
                self._next_page_id = max(self._next_page_id, max(pid for pid, _ in self._page_table.values()) + 1)
            return
        # Existing data file without an index: append after it instead of
        # overwriting earlier pages with page id 0.
        if self.path.exists():
            size = self.path.stat().st_size
            self._next_page_id = max(0, size // self.page_size)

    def _save_index_locked(self) -> None:
        payload = {
            "page_size": self.page_size,
            "next_page_id": self._next_page_id,
            "pages": {k: [pid, length] for k, (pid, length) in self._page_table.items()},
        }
        tmp_path = Path(str(self._index_path) + ".tmp")
        try:
            tmp_path.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp_path, self._index_path)
        except OSError:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    def __exit__(self, *_args: object) -> None:
        self.close()

    def close(self) -> None:
        for fut in list(self._inflight.values()):
            with contextlib.suppress(Exception):
                fut.result(timeout=2.0)
        self._inflight.clear()
        self._executor.shutdown(wait=True)
        if self._mm is not None:
            self._mm.close()
            self._mm = None
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def _remap(self) -> None:
        if self._fh is None:
            raise RuntimeError("MFlashKVPageStore is not open")
        if self._mm is not None:
            self._mm.close()
            self._mm = None
        self._fh.flush()
        size = self.path.stat().st_size
        if size > 0:
            self._mm = mmap.mmap(self._fh.fileno(), size, access=mmap.ACCESS_READ)

    def write_block(self, key: str, payload: bytes, warm_hot_pool: bool = False) -> int:
        """Write one 4 KiB-aligned KV block to SSD backing store."""
        if len(payload) > self.page_size:
            raise ValueError(f"Payload ({len(payload)} B) exceeds single {self.page_size} B SSD page")
        if self._fh is None:
            raise RuntimeError("MFlashKVPageStore must be entered as a context manager")

        padded = payload.ljust(self.page_size, b"\x00")
        with self._lock:
            if key in self._page_table:
                page_id, _ = self._page_table[key]
            else:
                page_id = self._next_page_id
                self._next_page_id += 1
            offset = page_id * self.page_size
            self._fh.seek(offset)
            self._fh.write(padded)
            self._fh.flush()
            self._page_table[key] = (page_id, len(payload))
            if self._mm is not None:
                self._mm.close()
                self._mm = None
            if warm_hot_pool:
                self._insert_hot_locked(key, payload)
            self._save_index_locked()
        return page_id

    def _insert_hot_locked(self, key: str, data: bytes) -> None:
        self._hot_pool[key] = data
        self._hot_pool.move_to_end(key)
        while len(self._hot_pool) > self.hot_capacity_pages:
            self._hot_pool.popitem(last=False)

    def _read_page_from_ssd(self, key: str) -> bytes:
        with self._lock:
            if key in self._hot_pool:
                self._hot_pool.move_to_end(key)
                return self._hot_pool[key]
            if key not in self._page_table:
                raise KeyError(f"KV block '{key}' not in SSD page table")
            page_id, length = self._page_table[key]
            if self._mm is None:
                self._remap()
            assert self._mm is not None
            offset = page_id * self.page_size
            raw = self._mm[offset : offset + self.page_size]
            data = bytes(raw[:length])
            self.ssd_reads += 1
            self.ssd_bytes_read += self.page_size
            self._insert_hot_locked(key, data)
            return data

    @staticmethod
    def _layer_tag(key: str) -> Optional[int]:
        match = re.match(r"^L(\d+):", key)
        return int(match.group(1)) if match else None

    def schedule_lookahead(self, current_layer: int, predicted_blocks: Sequence[str], depth: int = LOOKAHEAD_DEPTH) -> int:
        """Schedule asynchronous SSD prefetch for lookahead blocks.

        Keys tagged `L<layer>:...` are filtered to the target layer
        `current_layer + max(1, depth)`; untagged keys are prefetched as given.
        """
        target_layer = int(current_layer) + max(1, int(depth))
        tagged = [(key, self._layer_tag(key)) for key in predicted_blocks]
        if any(layer is not None for _, layer in tagged):
            candidates = [key for key, layer in tagged if layer == target_layer]
        else:
            candidates = [key for key, _ in tagged]
        scheduled = 0
        for key in candidates:
            with self._lock:
                if key in self._hot_pool or key in self._inflight or key not in self._page_table:
                    continue
                self._inflight[key] = self._executor.submit(self._read_page_from_ssd, key)
                scheduled += 1
        return scheduled

    def read_block(self, key: str) -> bytes:
        """Read KV block, hitting Hot Pool or awaiting in-flight lookahead prefetch."""
        fut: Optional[Future[bytes]] = None
        with self._lock:
            if key in self._hot_pool:
                self.hot_hits += 1
                self._hot_pool.move_to_end(key)
                return self._hot_pool[key]
            fut = self._inflight.pop(key, None)

        if fut is not None:
            data = fut.result(timeout=10.0)
            with self._lock:
                self.prefetch_hits += 1
                self._insert_hot_locked(key, data)
            return data

        return self._read_page_from_ssd(key)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self.hot_hits + self.prefetch_hits + self.ssd_reads
            cache_hit_rate = round((self.hot_hits + self.prefetch_hits) / total, 4) if total > 0 else 0.0
            return {
                "page_size_bytes": self.page_size,
                "stored_blocks": len(self._page_table),
                "hot_pool_blocks": len(self._hot_pool),
                "hot_hits": self.hot_hits,
                "prefetch_hits": self.prefetch_hits,
                "ssd_reads": self.ssd_reads,
                "ssd_bytes_read": self.ssd_bytes_read,
                "cache_hit_rate": cache_hit_rate,
            }


def recommend_ollama_flash_profile(vram_mb: Optional[int] = None, model_size_gb: float = 8.1) -> Dict[str, Any]:
    """Compute Ollama FlashAttention + KV quantization + GPU offload settings."""
    detected_mb = vram_mb
    if detected_mb is None:
        from saleha.core.platform.local_backends import probe_gpu_vram

        gpu = probe_gpu_vram()
        if gpu.get("available") and gpu.get("gpus"):
            parts = [p.strip() for p in str(gpu["gpus"][0]).split(",")]
            if len(parts) >= 2 and "MiB" in parts[1]:
                try:
                    detected_mb = int(float(parts[1].replace("MiB", "").strip()))
                except ValueError:
                    detected_mb = 0
    vram_total_mb = max(0, int(detected_mb or 0))

    if vram_total_mb <= 0:
        kv_type = "q8_0"
        ctx_len = 8192
        flash_attn = False
    elif vram_total_mb <= 6500 and model_size_gb >= 6.5:
        # 6 GB RTX 3050 + 7B Q8_0: FlashAttention + q8_0 KV cache keeps ctx=8192 compact
        # so Ollama offloads maximum layers onto GPU instead of falling back to 100% CPU.
        kv_type = "q8_0"
        ctx_len = 8192
        flash_attn = True
    elif vram_total_mb <= 6500:
        kv_type = "q8_0"
        ctx_len = 16384
        flash_attn = True
    else:
        kv_type = "q8_0"
        ctx_len = 32768
        flash_attn = True

    return {
        "vram_total_mb": vram_total_mb,
        "env": {
            "OLLAMA_FLASH_ATTENTION": "1" if flash_attn else "0",
            "OLLAMA_KV_CACHE_TYPE": kv_type,
            "OLLAMA_CONTEXT_LENGTH": str(ctx_len),
        },
        "options": {
            "num_ctx": ctx_len,
            "use_mmap": True,
        },
    }


def apply_ollama_flash_env(profile: Optional[Dict[str, Any]] = None, persist_windows_user: bool = False) -> Dict[str, str]:
    """Set Ollama FlashAttention + KV quantization environment variables cleanly."""
    prof = profile or recommend_ollama_flash_profile()
    env_map: Dict[str, str] = dict(prof.get("env", {}))
    for k, v in env_map.items():
        os.environ[k] = str(v)
        if persist_windows_user and os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, k, 0, winreg.REG_SZ, str(v))
            except OSError:
                pass
    return env_map
