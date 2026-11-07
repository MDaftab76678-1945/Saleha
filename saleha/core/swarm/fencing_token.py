"""
Saleha Core: Monotonic Fencing Tokens & Distributed Lease Safety (EGAR)

Implements Monotonic Fencing Tokens to eliminate race conditions, split-brain state mutations,
and stale worker overwrites in multi-agent asynchronous reasoning swarms.

Key Invariants:
1. Monotonicity: Every newly issued lease token for a resource or reasoning task has:
   Token_{N+1} > Token_N
2. Fail-Closed Validation: A worker (no matter how fast or slow) cannot commit modifications
   or verify evidence using an expired or superseded fencing token.
3. Thread-Safe Lease Management: Epochs and commit locks are mediated atomically.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple


class StaleFencingTokenError(Exception):
    """Raised when an operation attempts to commit state with an expired or superseded fencing token."""


@dataclass(frozen=True)
class FencingToken:
    """Immutable capability token granting permission to mutate a scoped resource."""

    resource_id: str
    worker_id: str
    epoch: int
    token_id: int
    issued_at: float
    expires_at: float

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at


class FencingTokenManager:
    """Manages epoch-based monotonic fencing tokens across multi-agent swarms."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._epochs: Dict[str, int] = {}
        self._last_token_id: Dict[str, int] = {}
        self._last_committed_token: Dict[str, int] = {}
        self._active_leases: Dict[str, FencingToken] = {}

    def acquire_lease(
        self,
        resource_id: str,
        worker_id: str,
        ttl_seconds: float = 30.0,
    ) -> FencingToken:
        """Issues a new strictly monotonically increasing fencing token for the given resource."""
        with self._lock:
            current_epoch = self._epochs.get(resource_id, 1)
            token_seq = self._last_token_id.get(resource_id, 0) + 1
            self._last_token_id[resource_id] = token_seq

            now = time.time()
            token = FencingToken(
                resource_id=resource_id,
                worker_id=worker_id,
                epoch=current_epoch,
                token_id=token_seq,
                issued_at=now,
                expires_at=now + ttl_seconds,
            )
            self._active_leases[resource_id] = token
            return token

    def renew_lease(self, token: FencingToken, extend_seconds: float = 30.0) -> FencingToken:
        """Extends the expiration time of an existing active lease if still valid."""
        with self._lock:
            resource_id = token.resource_id
            active = self._active_leases.get(resource_id)

            if not active or active.token_id != token.token_id or active.epoch != token.epoch:
                raise StaleFencingTokenError(
                    f"Cannot renew lease: token {token.token_id} for '{resource_id}' is no longer active."
                )

            now = time.time()
            if now > active.expires_at:
                raise StaleFencingTokenError(
                    f"Cannot renew lease: token {token.token_id} for '{resource_id}' has already expired."
                )

            new_token = FencingToken(
                resource_id=resource_id,
                worker_id=token.worker_id,
                epoch=token.epoch,
                token_id=token.token_id,
                issued_at=token.issued_at,
                expires_at=now + extend_seconds,
            )
            self._active_leases[resource_id] = new_token
            return new_token

    def validate_and_commit(
        self,
        token: FencingToken,
        commit_action: Optional[Callable[[], Any]] = None,
    ) -> Tuple[bool, Any]:
        """Validates that the token is monotonic, unexpired, and not superseded before committing.

        Returns:
            (success, result_of_action)
        """
        with self._lock:
            resource_id = token.resource_id
            current_epoch = self._epochs.get(resource_id, 1)
            last_committed = self._last_committed_token.get(resource_id, 0)

            # Check expiration
            if time.time() > token.expires_at:
                raise StaleFencingTokenError(
                    f"Commit rejected: Token {token.token_id} on '{resource_id}' has expired."
                )

            # Check epoch match
            if token.epoch < current_epoch:
                raise StaleFencingTokenError(
                    f"Commit rejected: Token epoch {token.epoch} is superseded by current epoch {current_epoch}."
                )

            # Check token sequence monotonicity
            if token.token_id <= last_committed:
                raise StaleFencingTokenError(
                    f"Commit rejected: Token {token.token_id} is <= last committed token {last_committed} on '{resource_id}'."
                )

            # Valid commit: update monotonic progress
            self._last_committed_token[resource_id] = token.token_id

            result = None
            if commit_action is not None:
                result = commit_action()

            return True, result

    def revoke_and_advance_epoch(self, resource_id: str, reason: str = "") -> int:
        """Forces an epoch advancement, instantly invalidating all outstanding tokens for the resource."""
        with self._lock:
            current_epoch = self._epochs.get(resource_id, 1)
            new_epoch = current_epoch + 1
            self._epochs[resource_id] = new_epoch
            self._active_leases.pop(resource_id, None)
            return new_epoch

    def get_resource_state(self, resource_id: str) -> Dict[str, Any]:
        """Returns the current epoch, last issued token ID, and last committed token ID."""
        with self._lock:
            return {
                "resource_id": resource_id,
                "current_epoch": self._epochs.get(resource_id, 1),
                "last_token_id": self._last_token_id.get(resource_id, 0),
                "last_committed_token": self._last_committed_token.get(resource_id, 0),
                "has_active_lease": resource_id in self._active_leases and not self._active_leases[resource_id].is_expired,
            }
