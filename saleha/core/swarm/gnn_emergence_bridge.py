"""
Saleha Graph Neural Network (GNN) Emergence Detector Native Bridge.

Direct C-ABI bindings to C++23 GraphSAGE emergence detector (`saleha_gnn.dll`)
for detecting swarm behavioral divergence, cascade failures, and Gini skew.
Includes an automatic pure-Python fallback for cross-platform portability.
"""

from __future__ import annotations

import contextlib
import ctypes
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_GNN_DLL: Optional[ctypes.CDLL] = None
_DLL_TRIED: bool = False
_DLL_LOCK = threading.Lock()

PATTERN_NAMES = {
    0: "CONSENSUS_CLUSTER",
    1: "BEHAVIORAL_DIVERGENCE",
    2: "CASCADE_FAILURE",
    3: "COLLECTIVE_INTELLIGENCE",
    4: "ANOMALOUS_SWARM",
}


def get_native_gnn_dll() -> Optional[ctypes.CDLL]:
    """Dynamically loads native C++23 GNN emergence detector DLL if built."""
    global _GNN_DLL, _DLL_TRIED
    with _DLL_LOCK:
        if _DLL_TRIED:
            return _GNN_DLL
        _DLL_TRIED = True
        try:
            repo_root = Path(__file__).resolve().parents[3]
            dll_candidates = [
                repo_root / "rust" / "cpp-native" / "build" / "Release" / "saleha_gnn.dll",
                repo_root / "rust" / "cpp-native" / "build" / "saleha_gnn.dll",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_gnn.so",
                repo_root / "rust" / "cpp-native" / "build" / "libsaleha_gnn.dylib",
            ]
            for p in dll_candidates:
                if not p.exists():
                    continue
                loaded = ctypes.CDLL(str(p))
                loaded.gnn_graph_create.argtypes = []
                loaded.gnn_graph_create.restype = ctypes.c_void_p

                loaded.gnn_graph_destroy.argtypes = [ctypes.c_void_p]
                loaded.gnn_graph_destroy.restype = None

                loaded.gnn_graph_add_node.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                ]
                loaded.gnn_graph_add_node.restype = ctypes.c_int32

                loaded.gnn_graph_add_edge.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_float,
                ]
                loaded.gnn_graph_add_edge.restype = ctypes.c_int32

                loaded.gnn_detector_create.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
                loaded.gnn_detector_create.restype = ctypes.c_void_p

                loaded.gnn_detector_destroy.argtypes = [ctypes.c_void_p]
                loaded.gnn_detector_destroy.restype = None

                loaded.gnn_detector_analyze.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_int32),
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_size_t),
                ]
                loaded.gnn_detector_analyze.restype = ctypes.c_int32

                loaded.gnn_compute_gini.argtypes = [
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                ]
                loaded.gnn_compute_gini.restype = ctypes.c_float

                _GNN_DLL = loaded
                break
        except Exception:
            _GNN_DLL = None
        return _GNN_DLL


def is_native_gnn_available() -> bool:
    """Returns True if the native C++23 GNN emergence detector DLL is loaded."""
    return get_native_gnn_dll() is not None


class GNNEmergenceBridge:
    """
    Graph Neural Network emergence analyzer for agent communication topology.
    """

    def __init__(self, embedding_dim: int = 64, force_fallback: bool = False) -> None:
        self.embedding_dim = max(8, embedding_dim)
        self._dll: Optional[ctypes.CDLL] = None
        self._detector_handle: Optional[ctypes.c_void_p] = None
        self._is_closed: bool = False

        if not force_fallback:
            self._dll = get_native_gnn_dll()

        if self._dll is not None:
            self._detector_handle = self._dll.gnn_detector_create(
                ctypes.c_size_t(self.embedding_dim),
                ctypes.c_size_t(2),
            )

    @property
    def is_native(self) -> bool:
        """Returns True if running via native C++23 GNN DLL."""
        return self._detector_handle is not None

    def calculate_gini(self, volumes: Sequence[float]) -> float:
        """Calculates Gini inequality coefficient across agent message volumes."""
        if not volumes:
            return 0.0
        n = len(volumes)
        if n < 2:
            return 0.0

        if self._dll is not None:
            c_arr = (ctypes.c_float * n)(*volumes)
            val = float(self._dll.gnn_compute_gini(c_arr, ctypes.c_size_t(n)))
            return max(0.0, min(1.0, round(val, 3)))

        # Python fallback calculation
        sorted_vals = sorted(float(v) for v in volumes)
        total = sum(sorted_vals)
        if total <= 0.0:
            return 0.0
        diff_sum = sum(abs(a - b) for a in sorted_vals for b in sorted_vals)
        gini = diff_sum / (2.0 * n * total)
        return max(0.0, min(1.0, round(gini, 3)))

    def _run_native_analyze(
        self,
        nodes: Sequence[Tuple[int, Sequence[float]]],
        edges: Sequence[Tuple[int, int, float]],
    ) -> Optional[List[Dict[str, Any]]]:
        """Executes native C++23 GraphSAGE graph convolution and emergence detection."""
        if self._detector_handle is None or self._dll is None:
            return None

        graph_handle = self._dll.gnn_graph_create()
        if not graph_handle:
            return None

        try:
            for nid, feats in nodes:
                dim = len(feats)
                f_arr = (ctypes.c_float * dim)(*feats) if dim > 0 else None
                self._dll.gnn_graph_add_node(
                    graph_handle,
                    ctypes.c_uint32(nid),
                    f_arr,
                    ctypes.c_size_t(dim),
                )
            for src, tgt, weight in edges:
                self._dll.gnn_graph_add_edge(
                    graph_handle,
                    ctypes.c_uint32(src),
                    ctypes.c_uint32(tgt),
                    ctypes.c_float(weight),
                )

            max_patterns = 16
            out_types = (ctypes.c_int32 * max_patterns)()
            out_conf = (ctypes.c_float * max_patterns)()
            out_count = ctypes.c_size_t(0)

            code = self._dll.gnn_detector_analyze(
                self._detector_handle,
                graph_handle,
                out_types,
                out_conf,
                ctypes.c_size_t(max_patterns),
                ctypes.byref(out_count),
            )
            if code != 0:
                return None

            patterns: List[Dict[str, Any]] = []
            count = min(out_count.value, max_patterns)
            for i in range(count):
                type_id = int(out_types[i])
                patterns.append({
                    "type": PATTERN_NAMES.get(type_id, f"UNKNOWN_{type_id}"),
                    "confidence": round(float(out_conf[i]), 3),
                })
            return patterns
        finally:
            self._dll.gnn_graph_destroy(graph_handle)

    def analyze_graph(
        self,
        nodes: Sequence[Tuple[int, Sequence[float]]],
        edges: Sequence[Tuple[int, int, float]],
    ) -> List[Dict[str, Any]]:
        """
        Builds interaction graph and runs GraphSAGE emergence analysis.
        """
        if self._is_closed:
            raise RuntimeError("GNN bridge is closed")

        native_res = self._run_native_analyze(nodes, edges)
        if native_res is not None:
            return native_res

        # Fallback heuristic: check if edges form circular deadlocks
        patterns: List[Dict[str, Any]] = []
        if len(edges) >= 2 and any(e1[0] == e2[1] and e1[1] == e2[0] for e1 in edges for e2 in edges):
            patterns.append({
                "type": "BEHAVIORAL_DIVERGENCE",
                "confidence": 0.85,
            })
        return patterns

    def destroy(self) -> None:
        """Releases the native C++ GNN detector handle."""
        if self._is_closed:
            return
        self._is_closed = True
        if self._detector_handle is not None and self._dll is not None:
            with contextlib.suppress(Exception):
                self._dll.gnn_detector_destroy(self._detector_handle)
            self._detector_handle = None

    def __enter__(self) -> GNNEmergenceBridge:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.destroy()

    def __del__(self) -> None:
        self.destroy()
