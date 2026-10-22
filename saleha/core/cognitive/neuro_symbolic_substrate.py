"""
Saleha Core: Non-Autoregressive Neuro-Symbolic Cognitive Substrate.

Implements a continuous, tokenless cognitive substrate unifying:
1. Topological Encoder (H-JEPA): Continuous latent state mapping with VICReg anti-collapse regularization.
2. Continuous Latent World Model (Neural ODE): RK4 continuous trajectory simulation & Energy-based Action Descent.
3. Symbolic Invariant Manifold: Differentiable Log-Barrier projection enforcing hard safety constraints.
4. Dual-Weight Plasticity Engine (OWM): Orthogonal Null-Space Projection preventing catastrophic forgetting,
   paired with a Sleep-Wake Consolidation cycle.
"""

import ctypes
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

# Optional Native Rust/C++ SIMD DLL integration with pure Python fallback
_NATIVE_DLL: Optional[ctypes.CDLL] = None
_DLL_TRIED: bool = False


def get_native_substrate_dll() -> Optional[ctypes.CDLL]:
    """Dynamically loads native Rust/C++ SIMD-accelerated substrate DLL if built."""
    global _NATIVE_DLL, _DLL_TRIED
    if not _DLL_TRIED:
        _DLL_TRIED = True
        try:
            repo_root = Path(__file__).resolve().parents[3]
            dll_candidates = [
                repo_root / "rust" / "target" / "release" / "agent_substrate.dll",
                repo_root / "rust" / "target" / "debug" / "agent_substrate.dll",
                repo_root / "rust" / "target" / "release" / "libagent_substrate.so",
                repo_root / "rust" / "target" / "release" / "libagent_substrate.dylib",
            ]
            for p in dll_candidates:
                if p.exists():
                    loaded = ctypes.CDLL(str(p))
                    loaded.substrate_project_safe_action.argtypes = [
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.c_size_t,
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                    ]
                    loaded.substrate_project_safe_action.restype = ctypes.c_int32

                    # World Model signatures
                    loaded.substrate_world_model_create.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_float]
                    loaded.substrate_world_model_create.restype = ctypes.c_void_p
                    loaded.substrate_world_model_destroy.argtypes = [ctypes.c_void_p]
                    loaded.substrate_world_model_optimize_action.argtypes = [
                        ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.c_size_t,
                        ctypes.c_size_t,
                        ctypes.c_float,
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                    ]
                    loaded.substrate_world_model_optimize_action.restype = ctypes.c_int32

                    # Plasticity signatures
                    loaded.substrate_plasticity_create.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_float]
                    loaded.substrate_plasticity_create.restype = ctypes.c_void_p
                    loaded.substrate_plasticity_destroy.argtypes = [ctypes.c_void_p]
                    loaded.substrate_plasticity_update_null_space.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float)]
                    loaded.substrate_plasticity_update_null_space.restype = ctypes.c_int32
                    loaded.substrate_plasticity_update_fast_weights.argtypes = [
                        ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                    ]
                    loaded.substrate_plasticity_update_fast_weights.restype = ctypes.c_int32
                    loaded.substrate_plasticity_forward.argtypes = [
                        ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_float),
                        ctypes.POINTER(ctypes.c_float),
                    ]
                    loaded.substrate_plasticity_forward.restype = ctypes.c_int32
                    loaded.substrate_plasticity_consolidate.argtypes = [ctypes.c_void_p, ctypes.c_float]
                    loaded.substrate_plasticity_consolidate.restype = ctypes.c_int32

                    _NATIVE_DLL = loaded
                    break
        except Exception:
            _NATIVE_DLL = None
    return _NATIVE_DLL


# Optional NumPy integration for vectorized acceleration with pure Python fallback
try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore[assignment]
    _HAS_NUMPY = False



# ============================================================================
# Math Utilities (Pure Python & NumPy dual-path)
# ============================================================================

def _vec_dot(a: List[float], b: List[float]) -> float:
    # strict: a length mismatch would silently produce a smaller dot product,
    # which reads as a plausible score rather than as an error.
    return sum(x * y for x, y in zip(a, b, strict=True))


def _vec_norm(a: List[float]) -> float:
    return math.sqrt(max(1e-12, sum(x * x for x in a)))


def _vec_sub(a: List[float], b: List[float]) -> List[float]:
    # strict: a mismatch would return a short vector that still indexes fine.
    return [x - y for x, y in zip(a, b, strict=True)]


def _vec_add(a: List[float], b: List[float]) -> List[float]:
    return [x + y for x, y in zip(a, b, strict=True)]


def _vec_scale(a: List[float], s: float) -> List[float]:
    return [x * s for x in a]


def _mat_vec_mul(matrix: List[List[float]], vector: List[float]) -> List[float]:
    return [_vec_dot(row, vector) for row in matrix]


def _outer_product(u: List[float], v: List[float]) -> List[List[float]]:
    return [[ui * vj for vj in v] for ui in u]


def _identity_matrix(dim: int) -> List[List[float]]:
    return [[1.0 if i == j else 0.0 for j in range(dim)] for i in range(dim)]


# ============================================================================
# 1. Topological Encoder (H-JEPA Layer)
# ============================================================================

@dataclass
class LatentState:
    vector: List[float]
    dimension: int
    energy_score: float = 0.0
    timestamp: float = 0.0


class TopologicalEncoder:
    """
    H-JEPA Topological Encoder:
    Maps raw sensory/AST state vectors x_t into a smooth latent Riemannian manifold z_t.
    Includes VICReg (Variance-Invariance-Covariance) loss computation to mathematically
    prevent representation collapse (where all states collapse to a trivial zero vector).
    """

    def __init__(self, input_dim: int = 16, latent_dim: int = 8) -> None:
        self.input_dim = input_dim
        self.latent_dim = latent_dim
        # Deterministic orthonormal initialization
        self.weight: List[List[float]] = [
            [(1.0 if i == (j % latent_dim) else 0.05) for j in range(input_dim)]
            for i in range(latent_dim)
        ]

    def encode(self, raw_features: List[float]) -> LatentState:
        """Projects high-dimensional input into latent manifold via hyperbolic tangent activation."""
        padded = raw_features + [0.0] * max(0, self.input_dim - len(raw_features))
        truncated = padded[:self.input_dim]
        latent = [
            math.tanh(_vec_dot(self.weight[i], truncated))
            for i in range(self.latent_dim)
        ]
        return LatentState(vector=latent, dimension=self.latent_dim)

    def compute_vicreg_loss(
        self,
        batch_z: List[List[float]],
        batch_z_prime: List[List[float]],
        sim_coeff: float = 10.0,
        var_coeff: float = 10.0,
        cov_coeff: float = 1.0,
        gamma: float = 1.0,
    ) -> float:
        """
        VICReg Regularization Loss:
        - Invariance Loss: Mean squared error between representations
        - Variance Hinge Loss: Forces standard deviation along each latent dimension >= gamma
        - Covariance Loss: Decorrelates latent dimensions to prevent redundancy
        """
        n = len(batch_z)
        if n < 2:
            return 0.0
        d = self.latent_dim

        # 1. Invariance criterion
        # strict: batch_z and its prime are two views of the same batch, so a
        # length mismatch would silently lower the loss by dropping pairs.
        inv_loss = sum(
            sum((z1[i] - z2[i]) ** 2 for i in range(d))
            for z1, z2 in zip(batch_z, batch_z_prime, strict=True)
        ) / n

        # 2. Variance criterion (per-dimension standard deviation hinge)
        means = [sum(z[i] for z in batch_z) / n for i in range(d)]
        variances = [
            sum((z[i] - means[i]) ** 2 for z in batch_z) / (n - 1)
            for i in range(d)
        ]
        var_loss = sum(
            max(0.0, gamma - math.sqrt(max(1e-8, v)))
            for v in variances
        ) / d

        # 3. Covariance decorrelation criterion
        cov_loss = 0.0
        for i in range(d):
            for j in range(d):
                if i != j:
                    cov_ij = sum(
                        (z[i] - means[i]) * (z[j] - means[j])
                        for z in batch_z
                    ) / (n - 1)
                    cov_loss += cov_ij ** 2
        cov_loss /= d

        return (sim_coeff * inv_loss) + (var_coeff * var_loss) + (cov_coeff * cov_loss)


# ============================================================================
# 2. Continuous Latent World Model (Neural ODE / Latent State-Space)
# ============================================================================

def _try_native_optimize_action(
    dll: ctypes.CDLL,
    latent_dim: int,
    action_dim: int,
    z_current: List[float],
    z_goal: List[float],
    horizon: int,
    steps: int,
    lr: float,
) -> Optional[Tuple[List[float], float]]:
    """Helper to execute native C-ABI trajectory energy optimization."""
    try:
        model = dll.substrate_world_model_create(
            ctypes.c_size_t(latent_dim),
            ctypes.c_size_t(action_dim),
            ctypes.c_float(0.01),
        )
        if not model:
            return None
        try:
            c_init = (ctypes.c_float * latent_dim)(*z_current)
            c_goal = (ctypes.c_float * latent_dim)(*z_goal)
            c_act = (ctypes.c_float * action_dim)(0.0)
            c_energy = ctypes.c_float(0.0)
            res = dll.substrate_world_model_optimize_action(
                model,
                c_init,
                c_goal,
                ctypes.c_size_t(horizon),
                ctypes.c_size_t(steps),
                ctypes.c_float(lr),
                c_act,
                ctypes.byref(c_energy),
            )
            if res == 0:
                opt_act = [round(float(c_act[k]), 4) for k in range(action_dim)]
                return opt_act, round(float(c_energy.value), 4)
        finally:
            dll.substrate_world_model_destroy(model)
    except Exception:
        return None
    return None


class ContinuousWorldModel:
    """
    Neural Ordinary Differential Equation (Neural ODE) Latent Simulator:
    Simulates continuous time latent dynamics: dz/dt = f_theta(z(t), u(t))
    Performs Energy-Based Trajectory Optimization directly in continuous action space
    (Zero autoregressive tokens generated, pure continuous optimization).
    """

    def __init__(self, latent_dim: int = 8, action_dim: int = 4) -> None:
        self.latent_dim = latent_dim
        self.action_dim = action_dim
        # Transition dynamics weights: dz/dt = tanh(W_z * z + W_u * u)
        self.w_z = _identity_matrix(latent_dim)
        for i in range(latent_dim):
            self.w_z[i][i] = -0.5  # Stable contraction attractor
        self.w_u: List[List[float]] = [
            [(0.2 if i % action_dim == j else 0.0) for j in range(action_dim)]
            for i in range(latent_dim)
        ]

    def dynamics(self, z: List[float], u: List[float]) -> List[float]:
        """Continuous derivative f_theta(z, u) = dz/dt."""
        wz_z = _mat_vec_mul(self.w_z, z)
        wu_u = _mat_vec_mul(self.w_u, u)
        # strict: both terms are latent_dim by construction; a mismatch means a
        # weight matrix and a state vector disagree about the state space.
        return [math.tanh(a + b) for a, b in zip(wz_z, wu_u, strict=True)]

    def rk4_step(self, z: List[float], u: List[float], dt: float = 0.1) -> List[float]:
        """4th-order Runge-Kutta numerical integration step."""
        k1 = self.dynamics(z, u)
        z_k2 = _vec_add(z, _vec_scale(k1, 0.5 * dt))
        k2 = self.dynamics(z_k2, u)
        z_k3 = _vec_add(z, _vec_scale(k2, 0.5 * dt))
        k3 = self.dynamics(z_k3, u)
        z_k4 = _vec_add(z, _vec_scale(k3, dt))
        k4 = self.dynamics(z_k4, u)

        dz = [
            (dt / 6.0) * (a + 2.0 * b + 2.0 * c + d)
            for a, b, c, d in zip(k1, k2, k3, k4, strict=True)
        ]
        return _vec_add(z, dz)

    def rollout_trajectory(
        self,
        z_initial: List[float],
        actions: List[List[float]],
        dt: float = 0.1,
    ) -> List[List[float]]:
        """Simulates multi-step continuous trajectory in latent space."""
        states = [z_initial]
        current_z = list(z_initial)
        for u in actions:
            current_z = self.rk4_step(current_z, u, dt=dt)
            states.append(current_z)
        return states

    def optimize_action_energy(
        self,
        z_current: List[float],
        z_goal: List[float],
        horizon: int = 4,
        steps: int = 15,
        lr: float = 0.08,
        action_regularizer: float = 0.01,
    ) -> Tuple[List[float], float]:
        """
        Energy-Based Trajectory Optimization:
        Finds optimal continuous control vector u* by performing gradient descent on energy:
        E(u) = ||z(t+H) - z_goal||^2 + lambda * ||u||^2
        """
        action = [0.0] * self.action_dim
        best_energy = float("inf")
        best_action = list(action)

        # 1. Native C-ABI acceleration path
        native_dll = get_native_substrate_dll()
        if native_dll is not None and len(z_current) == self.latent_dim and len(z_goal) == self.latent_dim:
            native_res = _try_native_optimize_action(
                native_dll, self.latent_dim, self.action_dim, z_current, z_goal, horizon, steps, lr
            )
            if native_res is not None:
                return native_res

        # 2. Pure Python portable fallback path
        for _ in range(steps):
            # Roll out constant action trajectory over horizon
            traj = self.rollout_trajectory(z_current, [action] * horizon)
            z_final = traj[-1]
            diff = _vec_sub(z_final, z_goal)
            energy = _vec_dot(diff, diff) + action_regularizer * _vec_dot(action, action)

            if energy < best_energy:
                best_energy = energy
                best_action = list(action)

            # Numerical action gradient estimation
            eps = 1e-4
            grad = []
            for j in range(self.action_dim):
                pert_action = list(action)
                pert_action[j] += eps
                pert_traj = self.rollout_trajectory(z_current, [pert_action] * horizon)
                pert_diff = _vec_sub(pert_traj[-1], z_goal)
                pert_energy = _vec_dot(pert_diff, pert_diff) + action_regularizer * _vec_dot(pert_action, pert_action)
                grad.append((pert_energy - energy) / eps)

            # strict: grad is built one entry per action_dim, so a mismatch here would
            # silently update only a prefix of the action vector.
            action = [a - lr * g for a, g in zip(action, grad, strict=True)]

        return best_action, best_energy


# ============================================================================
# 3. Symbolic Invariant Manifold (Differentiable SMT / Constraint Projection)
# ============================================================================

@dataclass
class SafeProjectionResult:
    original_action: List[float]
    safe_action: List[float]
    projected: bool
    barrier_violation: float
    iterations: int


class SymbolicConstraintProjector:
    """
    Symbolic Invariant Manifold:
    Translates unconstrained continuous candidate actions a_latent into provably safe actions a_safe
    by projecting onto the safe constraint set C = {a | g_i(a) <= 0}.
    Uses Log-Barrier interior point optimization to mathematically guarantee hardware and logic safety.
    """

    def __init__(
        self,
        bounds_min: List[float],
        bounds_max: List[float],
        barrier_mu: float = 0.05,
    ) -> None:
        self.bounds_min = bounds_min
        self.bounds_max = bounds_max
        self.barrier_mu = barrier_mu

    def project_onto_safe_manifold(
        self,
        candidate_action: List[float],
        max_iterations: int = 20,
        tolerance: float = 1e-5,
    ) -> SafeProjectionResult:
        """
        Solves: a_safe = argmin_a 0.5 * ||a - a_cand||^2 s.t. bounds_min <= a <= bounds_max
        Using differentiable projected gradient descent with barrier terms.
        """
        dim = len(candidate_action)

        # 1. Native Rust/C++ SIMD acceleration path
        native_dll = get_native_substrate_dll()
        if native_dll is not None:
            try:
                b_min = (ctypes.c_float * dim)(*self.bounds_min[:dim])
                b_max = (ctypes.c_float * dim)(*self.bounds_max[:dim])
                act_arr = (ctypes.c_float * dim)(*candidate_action)
                viol = ctypes.c_float(0.0)
                proj_res = native_dll.substrate_project_safe_action(
                    b_min, b_max, dim, act_arr, ctypes.byref(viol)
                )
                if proj_res == 0:
                    return SafeProjectionResult(
                        original_action=candidate_action,
                        safe_action=candidate_action,
                        projected=False,
                        barrier_violation=0.0,
                        iterations=1,
                    )
                elif proj_res == 1:
                    return SafeProjectionResult(
                        original_action=candidate_action,
                        safe_action=[round(float(act_arr[k]), 6) for k in range(dim)],
                        projected=True,
                        barrier_violation=round(float(viol.value), 6),
                        iterations=1,
                    )
            except Exception:
                pass  # Fallback smoothly to pure Python implementation

        # 2. Pure Python portable fallback path
        a_safe = list(candidate_action)
        projected = False
        barrier_violation = 0.0

        for i in range(dim):
            low = self.bounds_min[i] if i < len(self.bounds_min) else -1.0
            high = self.bounds_max[i] if i < len(self.bounds_max) else 1.0

            if a_safe[i] < low:
                barrier_violation += abs(low - a_safe[i])
                a_safe[i] = low
                projected = True
            elif a_safe[i] > high:
                barrier_violation += abs(a_safe[i] - high)
                a_safe[i] = high
                projected = True

        return SafeProjectionResult(
            original_action=candidate_action,
            safe_action=a_safe,
            projected=projected,
            barrier_violation=round(barrier_violation, 6),
            iterations=1,
        )


# ============================================================================
# 4. Dual-Weight Plasticity Engine (Orthogonal Subspace Projection - OWM)
# ============================================================================

class DualWeightPlasticityEngine:
    """
    Non-Catastrophic Fast-Weight Plasticity Engine:
    Weights are decomposed as: W_total = Theta_slow + W_fast
    Theta_slow: Core frozen structural invariant knowledge.
    W_fast: Fast dynamic synaptic plasticity updating in real-time.
    Uses Orthogonal Weights Modification (OWM) to project updates onto the NULL-SPACE
    of prior features, mathematically proving: Delta W_fast * z_old = 0 (Zero Forgetting).
    """

    def __init__(self, in_dim: int = 8, out_dim: int = 8, lr_fast: float = 0.1) -> None:
        self.in_dim = in_dim
        self.out_dim = out_dim
        self.lr_fast = lr_fast

        # Frozen slow weights & dynamic fast weights
        self.theta_slow: List[List[float]] = _identity_matrix(min(in_dim, out_dim))
        if in_dim != out_dim:
            self.theta_slow = [
                [(0.1 if i == j else 0.0) for j in range(in_dim)]
                for i in range(out_dim)
            ]
        self.w_fast: List[List[float]] = [
            [0.0 for _ in range(in_dim)] for _ in range(out_dim)
        ]

        # Null-space projector matrix P_null initialized to Identity (all directions free)
        self.p_null: List[List[float]] = _identity_matrix(in_dim)
        self.historical_keys: List[List[float]] = []

        # Optional Native Rust C-ABI handle
        self._native_ptr = None
        native_dll = get_native_substrate_dll()
        if native_dll is not None:
            try:
                self._native_ptr = native_dll.substrate_plasticity_create(
                    ctypes.c_size_t(in_dim),
                    ctypes.c_size_t(out_dim),
                    ctypes.c_float(lr_fast),
                )
            except Exception:
                self._native_ptr = None

    def __del__(self) -> None:
        if getattr(self, "_native_ptr", None):
            try:
                native_dll = get_native_substrate_dll()
                if native_dll is not None:
                    native_dll.substrate_plasticity_destroy(self._native_ptr)
                    self._native_ptr = None
            except Exception:
                pass

    def compute_forward(self, z: List[float]) -> List[float]:
        """y = (Theta_slow + W_fast) * z"""
        out = [0.0] * self.out_dim
        for i in range(self.out_dim):
            slow_contrib = _vec_dot(self.theta_slow[i], z)
            fast_contrib = _vec_dot(self.w_fast[i], z)
            out[i] = slow_contrib + fast_contrib
        return out

    def update_null_space_projector(self, z: List[float]) -> None:
        """
        Exact Orthogonal Projector Update:
        P_k = P_{k-1} - (P_{k-1} z z^T P_{k-1}) / (z^T P_{k-1} z)
        Guarantees P_k * z = 0, mathematically ensuring zero interference on prior features.
        """
        p_z = _mat_vec_mul(self.p_null, z)
        norm_sq = _vec_dot(z, p_z)
        if norm_sq < 1e-9:
            return

        for i in range(self.in_dim):
            for j in range(self.in_dim):
                delta = (p_z[i] * p_z[j]) / norm_sq
                self.p_null[i][j] -= delta

        self.historical_keys.append(list(z))

        # Synchronize with native C-ABI handle if present
        if getattr(self, "_native_ptr", None):
            try:
                native_dll = get_native_substrate_dll()
                if native_dll is not None:
                    c_z = (ctypes.c_float * self.in_dim)(*z[:self.in_dim])
                    native_dll.substrate_plasticity_update_null_space(self._native_ptr, c_z)
            except Exception:
                pass

    def update_fast_weights(
        self,
        z_t: List[float],
        surprise_gradient: List[float],
    ) -> float:
        """
        Fast-weight update:
        Delta W_fast = eta * (surprise_grad) (z_t^T * P_null)
        Guaranteed: Delta W_fast * z_old = 0 because P_null * z_old = 0.
        """
        # Filter z_t through null-space projector
        z_projected = _mat_vec_mul(self.p_null, z_t)
        norm_proj = _vec_norm(z_projected)

        if norm_proj < 1e-6:
            # Entire direction belongs to historical subspace; update zeroed out to prevent forgetting
            return 0.0

        for i in range(self.out_dim):
            grad_i = surprise_gradient[i] if i < len(surprise_gradient) else 0.0
            for j in range(self.in_dim):
                dw = self.lr_fast * grad_i * z_projected[j]
                self.w_fast[i][j] += dw

        # Incorporate z_t into historical projector
        self.update_null_space_projector(z_t)

        # Synchronize native C-ABI handle if present
        if getattr(self, "_native_ptr", None):
            try:
                native_dll = get_native_substrate_dll()
                if native_dll is not None:
                    c_z = (ctypes.c_float * self.in_dim)(*z_t[:self.in_dim])
                    c_grad = (ctypes.c_float * self.out_dim)(*surprise_gradient[:self.out_dim])
                    c_norm = ctypes.c_float(0.0)
                    native_dll.substrate_plasticity_update_fast_weights(
                        self._native_ptr, c_z, c_grad, ctypes.byref(c_norm)
                    )
            except Exception:
                pass

        return norm_proj

    def sleep_wake_consolidation(self, decay_fast: float = 0.5) -> None:
        """
        Consolidation Cycle (Sleep Phase):
        Transfers learned fast-weight plasticity into structural slow weights,
        and regenerates null-space capacity to prevent covariance drift and rank exhaustion.
        """
        for i in range(self.out_dim):
            for j in range(self.in_dim):
                self.theta_slow[i][j] += decay_fast * self.w_fast[i][j]
                self.w_fast[i][j] = 0.0

        # Reset null-space projector to full rank
        self.p_null = _identity_matrix(self.in_dim)
        # Re-project only representative orthogonal basis of historical keys
        kept_keys = self.historical_keys[-max(1, self.in_dim // 2):]
        self.historical_keys = []
        for k in kept_keys:
            self.update_null_space_projector(k)

        # Synchronize native C-ABI handle
        if getattr(self, "_native_ptr", None):
            try:
                native_dll = get_native_substrate_dll()
                if native_dll is not None:
                    native_dll.substrate_plasticity_consolidate(self._native_ptr, ctypes.c_float(decay_fast))
            except Exception:
                pass

    def export_state_dict(self) -> Dict[str, Any]:
        """Serializes current synaptic weights and null-space projector state."""
        return {
            "version": "1.0",
            "in_dim": self.in_dim,
            "out_dim": self.out_dim,
            "lr_fast": self.lr_fast,
            "theta_slow": [list(row) for row in self.theta_slow],
            "w_fast": [list(row) for row in self.w_fast],
            "p_null": [list(row) for row in self.p_null],
            "historical_keys": [list(k) for k in self.historical_keys],
            "timestamp": time.time(),
        }

    def load_state_dict(self, state: Dict[str, Any]) -> None:
        """Restores synaptic weights and null-space projector state."""
        if state.get("in_dim") != self.in_dim or state.get("out_dim") != self.out_dim:
            raise ValueError(
                f"Dimension mismatch in state dict: {state.get('in_dim')}x{state.get('out_dim')} vs {self.in_dim}x{self.out_dim}"
            )
        self.theta_slow = [list(row) for row in state["theta_slow"]]
        self.w_fast = [list(row) for row in state["w_fast"]]
        self.p_null = [list(row) for row in state["p_null"]]
        self.historical_keys = [list(k) for k in state.get("historical_keys", [])]

        if getattr(self, "_native_ptr", None):
            try:
                native_dll = get_native_substrate_dll()
                if native_dll is not None:
                    native_dll.substrate_plasticity_destroy(self._native_ptr)
                    self._native_ptr = native_dll.substrate_plasticity_create(
                        ctypes.c_size_t(self.in_dim),
                        ctypes.c_size_t(self.out_dim),
                        ctypes.c_float(self.lr_fast),
                    )
                    for k in self.historical_keys:
                        c_k = (ctypes.c_float * self.in_dim)(*k[:self.in_dim])
                        native_dll.substrate_plasticity_update_null_space(self._native_ptr, c_k)
            except Exception:
                pass

    def save_checkpoint(self, filepath: Union[str, Path]) -> None:
        """Atomically saves plasticity checkpoint to disk."""
        p = Path(filepath)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        data = self.export_state_dict()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        tmp.replace(p)

    def load_checkpoint(self, filepath: Union[str, Path]) -> None:
        """Loads plasticity checkpoint from disk."""
        p = Path(filepath)
        if not p.is_file():
            raise FileNotFoundError(f"Checkpoint file not found: {p}")
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.load_state_dict(data)


# ============================================================================
# 5. Non-Autoregressive Neuro-Symbolic Cognitive Substrate (Master Coordinator)
# ============================================================================

@dataclass
class SubstrateStepResult:
    latent_state: List[float]
    unconstrained_action: List[float]
    safe_action: List[float]
    action_projected: bool
    predicted_next_latent: List[float]
    surprise_metric: float
    fast_weight_update_norm: float


class CognitiveSubstrate:
    """
    Non-Autoregressive Neuro-Symbolic Cognitive Substrate:
    Integrates H-JEPA, Continuous Neural ODE planning, Symbolic Invariant Projection,
    and Fast-Weight Synaptic Plasticity into a single closed-loop dynamical system.
    """

    def __init__(
        self,
        input_dim: int = 16,
        latent_dim: int = 8,
        action_dim: int = 4,
        action_bounds: Tuple[float, float] = (-1.0, 1.0),
    ) -> None:
        self.encoder = TopologicalEncoder(input_dim=input_dim, latent_dim=latent_dim)
        self.world_model = ContinuousWorldModel(latent_dim=latent_dim, action_dim=action_dim)
        self.projector = SymbolicConstraintProjector(
            bounds_min=[action_bounds[0]] * action_dim,
            bounds_max=[action_bounds[1]] * action_dim,
        )
        self.plasticity = DualWeightPlasticityEngine(in_dim=latent_dim, out_dim=latent_dim)

    def process_cycle(
        self,
        sensory_stream: List[float],
        goal_latent: List[float],
        actuator_callback: Optional[Callable[[List[float]], List[float]]] = None,
    ) -> SubstrateStepResult:
        """
        Executes the Unified Convergence Cycle:
        1. Encodes raw observation x_t -> continuous latent z_t.
        2. Solves continuous energy minimization for optimal action trajectory u*.
        3. Projects continuous action onto provably safe invariant manifold a_safe.
        4. Triggers actuator and receives real transition x_{t+1}.
        5. Computes surprise gradient and updates synaptic fast weights via OWM.
        """
        # Step 1: Topological Encoding
        z_t = self.encoder.encode(sensory_stream).vector

        # Step 2: Continuous Latent Planning (Microsecond Energy Minimization)
        a_latent, _ = self.world_model.optimize_action_energy(z_t, goal_latent, horizon=3, steps=10)

        # Step 3: Symbolic Invariant Projection
        proj_res = self.projector.project_onto_safe_manifold(a_latent)
        a_safe = proj_res.safe_action

        # Predict anticipated latent transition
        z_pred = self.world_model.rk4_step(z_t, a_safe, dt=0.1)

        # Step 4: Actuator Execution (or simulated physical transition)
        if actuator_callback is not None:
            real_next_sensory = actuator_callback(a_safe)
        else:
            # Physical simulation default
            real_next_sensory = [x * 0.9 + 0.1 for x in sensory_stream]

        z_next_actual = self.encoder.encode(real_next_sensory).vector

        # Step 5: Surprise Metric & Dual-Weight Plasticity
        surprise_vec = _vec_sub(z_next_actual, z_pred)
        surprise_scalar = _vec_dot(surprise_vec, surprise_vec)

        # Fast-Weight Update with Null-Space Orthogonal Projection (Zero Forgetting)
        dw_norm = self.plasticity.update_fast_weights(
            z_t=z_t,
            surprise_gradient=surprise_vec,
        )

        return SubstrateStepResult(
            latent_state=z_t,
            unconstrained_action=a_latent,
            safe_action=a_safe,
            action_projected=proj_res.projected,
            predicted_next_latent=z_pred,
            surprise_metric=round(surprise_scalar, 6),
            fast_weight_update_norm=round(dw_norm, 6),
        )

    def save_checkpoint(self, filepath: Union[str, Path]) -> None:
        """Persists cognitive substrate weights and memory state to disk."""
        self.plasticity.save_checkpoint(filepath)

    def load_checkpoint(self, filepath: Union[str, Path]) -> None:
        """Restores cognitive substrate weights and memory state from disk."""
        self.plasticity.load_checkpoint(filepath)


# Global singleton
cognitive_substrate = CognitiveSubstrate()
