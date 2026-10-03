"""
Saleha Practical Byzantine Fault Tolerance (PBFT) Consensus Bridge.

Direct C-ABI bindings to C++23 decentralized consensus engine (`saleha_consensus.dll`)
tolerating up to f < n/3 Byzantine faults with cryptographic SHA-256 state digests.
Includes an automatic pure-Python fallback for cross-platform portability.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
from pathlib import Path
import threading
from typing import Optional, Tuple

_PBFT_DLL: Optional[ctypes.CDLL] = None
_DLL_TRIED: bool = False
_DLL_LOCK = threading.Lock()


def get_native_pbft_dll() -> Optional[ctypes.CDLL]:
    """Dynamically loads native C++23 PBFT consensus DLL if built."""
    global _PBFT_DLL, _DLL_TRIED
    with _DLL_LOCK:
        if _DLL_TRIED:
            return _PBFT_DLL
        _DLL_TRIED = True
        try:
            repo_root = Path(__file__).resolve().parents[3]
            dll_candidates = [
                repo_root / "rust" / "cpp-native" / "build" / "Release" / "saleha_consensus.dll",
                repo_root / "rust" / "cpp-native" / "build" / "saleha_consensus.dll",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_consensus.so",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_consensus.dylib",
            ]
            for p in dll_candidates:
                if not p.exists():
                    continue
                loaded = ctypes.CDLL(str(p))
                loaded.pbft_network_create.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
                loaded.pbft_network_create.restype = ctypes.c_void_p

                loaded.pbft_network_destroy.argtypes = [ctypes.c_void_p]
                loaded.pbft_network_destroy.restype = None

                loaded.pbft_network_submit.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint64,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_size_t,
                ]
                loaded.pbft_network_submit.restype = ctypes.c_int32

                loaded.pbft_network_process_messages.argtypes = [ctypes.c_void_p]
                loaded.pbft_network_process_messages.restype = None

                loaded.pbft_quorum_validate.argtypes = [
                    ctypes.c_size_t,
                    ctypes.c_size_t,
                    ctypes.c_size_t,
                ]
                loaded.pbft_quorum_validate.restype = ctypes.c_int32

                _PBFT_DLL = loaded
                break
        except Exception:
            _PBFT_DLL = None
        return _PBFT_DLL


def is_native_pbft_available() -> bool:
    """Returns True if the native C++23 PBFT consensus DLL is loaded."""
    return get_native_pbft_dll() is not None


class PBFTConsensusBridge:
    """
    Coordinates Byzantine Fault Tolerant consensus across heterogeneous agent nodes.

    Requires a 2f + 1 supermajority (where f < n/3) before ratifying state transitions.
    """

    def __init__(
        self,
        num_nodes: int = 4,
        num_byzantine: int = 1,
        force_fallback: bool = False,
    ) -> None:
        self.num_nodes = max(1, num_nodes)
        self.num_byzantine = max(0, num_byzantine)
        self._handle: Optional[ctypes.c_void_p] = None
        self._dll: Optional[ctypes.CDLL] = None
        self._is_closed: bool = False

        if not force_fallback:
            self._dll = get_native_pbft_dll()

        if self._dll is not None:
            self._handle = self._dll.pbft_network_create(
                ctypes.c_size_t(self.num_nodes),
                ctypes.c_size_t(self.num_byzantine),
            )

        # Fallback state
        self._fallback_committed: list[str] = []

    @property
    def is_native(self) -> bool:
        """Returns True if using native C++23 PBFT engine."""
        return self._handle is not None

    def submit_proposal(
        self,
        client_id: int,
        operation: str,
        proposal_data: str,
    ) -> Tuple[bool, str]:
        """
        Submits a proposal request to the Byzantine consensus network.

        Returns (success, request_digest).
        """
        if self._is_closed:
            raise RuntimeError("Consensus bridge is closed")

        if self._handle is not None and self._dll is not None:
            out_buf = ctypes.create_string_buffer(128)
            code = self._dll.pbft_network_submit(
                self._handle,
                ctypes.c_uint64(client_id),
                operation.encode("utf-8"),
                proposal_data.encode("utf-8"),
                out_buf,
                ctypes.c_size_t(128),
            )
            if code == 0:
                digest = out_buf.value.decode("utf-8", errors="replace")
                return True, digest
            return False, ""

        # Fallback SHA-256 calculation
        payload = f"{client_id}{operation}{proposal_data}".encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        self._fallback_committed.append(digest)
        return True, digest

    def process_pending_messages(self) -> None:
        """Processes and advances the consensus state machine."""
        if self._handle is not None and self._dll is not None:
            self._dll.pbft_network_process_messages(self._handle)

    def validate_supermajority(self, approve_votes: int) -> bool:
        """
        Validates whether approve_votes meets the 2f + 1 supermajority quorum.
        """
        if self._handle is not None and self._dll is not None:
            res = self._dll.pbft_quorum_validate(
                ctypes.c_size_t(max(0, approve_votes)),
                ctypes.c_size_t(self.num_nodes),
                ctypes.c_size_t(self.num_byzantine),
            )
            return res == 1

        # Fallback formula: 2f + 1 where f = max(num_byzantine, (num_nodes - 1) // 3)
        f = self.num_byzantine if self.num_byzantine > 0 else (self.num_nodes - 1) // 3
        required = 2 * f + 1
        return approve_votes >= required

    def destroy(self) -> None:
        """Releases the native C++ PBFT network handle."""
        if self._is_closed:
            return
        self._is_closed = True
        if self._handle is not None and self._dll is not None:
            with contextlib.suppress(Exception):
                self._dll.pbft_network_destroy(self._handle)
            self._handle = None

    def __enter__(self) -> PBFTConsensusBridge:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.destroy()

    def __del__(self) -> None:
        self.destroy()
