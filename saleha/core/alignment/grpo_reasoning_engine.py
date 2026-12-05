"""
Saleha Core: Group Relative Policy Optimization (GRPO) Reasoning Engine

Derived from the Frontier Reasoning Model Architecture & Training Blueprint (NotebookLM Source).
Provides reasoning-oriented reinforcement learning without a PPO critic model,
enabling cold-start long-Chain-of-Thought (Long-CoT) self-correction and verifiable
test-time compute scaling.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional


@dataclass
class GRPOConfig:
    """Configuration for Group Relative Policy Optimization."""
    group_size: int = 4
    clip_epsilon: float = 0.2
    kl_beta: float = 0.04
    temperature: float = 0.7
    max_tokens: int = 2048


@dataclass
class ReasoningCandidate:
    """One sampled reasoning candidate trajectory within a prompt group."""
    query: str
    thought_trace: str
    solution: str
    raw_completion: str
    format_reward: float = 0.0
    execution_reward: float = 0.0
    total_reward: float = 0.0
    group_advantage: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "thought_trace": self.thought_trace,
            "solution": self.solution,
            "format_reward": self.format_reward,
            "execution_reward": self.execution_reward,
            "total_reward": self.total_reward,
            "group_advantage": self.group_advantage,
        }


class GRPOReasoningEngine:
    """
    Implements Group Relative Policy Optimization (GRPO) for reasoning models.

    Key algorithmic advantages:
    1. Eliminates the Critic (Value) network, saving 50% of VRAM during RL training.
    2. Normalizes rewards relative to the group: A_i = (r_i - mean(r)) / (std(r) + 1e-6).
    3. Verifiable rule-based reward functions: strict format parsing and sandbox execution.
    """

    THINK_REGEX = re.compile(r"<think>(.*?)</think>(.*)", re.DOTALL)

    def __init__(self, config: Optional[GRPOConfig] = None) -> None:
        self.config = config or GRPOConfig()

    def parse_completion(self, query: str, raw_text: str) -> ReasoningCandidate:
        """Parses raw model output into structured thought trace and final solution."""
        match = self.THINK_REGEX.search(raw_text)
        if match:
            thought = match.group(1).strip()
            solution = match.group(2).strip()
            format_reward = 1.0
        else:
            thought = ""
            solution = raw_text.strip()
            format_reward = 0.0

        return ReasoningCandidate(
            query=query,
            thought_trace=thought,
            solution=solution,
            raw_completion=raw_text,
            format_reward=format_reward,
        )

    def compute_rewards_and_advantages(
        self,
        candidates: List[ReasoningCandidate],
        verifier_fn: Optional[Callable[[str, str], float]] = None
    ) -> List[ReasoningCandidate]:
        """
        Evaluates verifiable rewards and calculates Group Relative Advantages:
        A_i = (r_i - mean(R)) / (std(R) + 1e-6)
        """
        if not candidates:
            return []

        # 1. Compute individual rewards
        for cand in candidates:
            exec_reward = 0.0
            if verifier_fn is not None:
                try:
                    exec_reward = float(verifier_fn(cand.query, cand.solution))
                except Exception:
                    exec_reward = 0.0
            cand.execution_reward = exec_reward
            # Weighted total: accuracy primary (0.8), format compliance secondary (0.2)
            cand.total_reward = (0.8 * cand.execution_reward) + (0.2 * cand.format_reward)

        # 2. Compute group statistics
        rewards = [c.total_reward for c in candidates]
        mean_r = sum(rewards) / len(rewards)
        variance = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
        std_r = math.sqrt(variance)

        # 3. Compute group relative advantages
        eps = 1e-6
        for cand in candidates:
            if std_r > eps:
                cand.group_advantage = (cand.total_reward - mean_r) / (std_r + eps)
            else:
                cand.group_advantage = 0.0

        return candidates

    def compute_grpo_loss(
        self,
        advantages: List[float],
        policy_log_probs: List[float],
        old_policy_log_probs: List[float],
        ref_log_probs: List[float]
    ) -> float:
        """
        Computes GRPO surrogate objective with PPO-style ratio clipping and KL penalty:
        L_GRPO = - mean( min( r_i * A_i, clip(r_i, 1-eps, 1+eps) * A_i ) - beta * D_KL(pi || pi_ref) )
        """
        if not advantages or len(advantages) != len(policy_log_probs):
            return 0.0

        losses: List[float] = []
        for adv, lp, old_lp, ref_lp in zip(advantages, policy_log_probs, old_policy_log_probs, ref_log_probs, strict=False):
            # Ratio: r_i = exp(log_prob - old_log_prob)
            ratio = math.exp(max(-20.0, min(20.0, lp - old_lp)))
            surr1 = ratio * adv
            clipped_ratio = max(1.0 - self.config.clip_epsilon, min(1.0 + self.config.clip_epsilon, ratio))
            surr2 = clipped_ratio * adv
            surrogate = min(surr1, surr2)

            # KL divergence penalty: D_KL approx exp(ref_lp - lp) - (ref_lp - lp) - 1
            kl_div = max(0.0, lp - ref_lp)
            total_sample_loss = surrogate - (self.config.kl_beta * kl_div)
            losses.append(-total_sample_loss)

        return sum(losses) / len(losses)

    def format_cold_start_sft_prompt(self, instruction: str) -> str:
        """Formats long-Chain-of-Thought cold-start prompt."""
        return (
            f"<|im_start|>user\n{instruction}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n"
        )


grpo_reasoning_engine = GRPOReasoningEngine()
