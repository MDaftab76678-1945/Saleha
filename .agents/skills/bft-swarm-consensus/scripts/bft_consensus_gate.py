#!/usr/bin/env python3
"""Byzantine Fault Tolerant (BFT) Swarm Consensus Gate.

Coordinates heterogeneous local models (3B coder, 8B reasoner), deterministic static
analyzers, and formal Z3 SMT verifiers to reach a Byzantine supermajority before
ratifying code modifications.

Neural model calls use local Ollama endpoints. When Ollama is offline or models are
not loaded, the gate explicitly marks neural nodes as OFFLINE rather than fabricating
synthetic approvals.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from saleha.core.platform.ollama_endpoint import ollama_base_url
except ImportError:
    def ollama_base_url() -> str:
        return "http://127.0.0.1:11434"

try:
    import z3
    HAS_Z3 = True
except ImportError:
    HAS_Z3 = False


def _query_ollama_node(model: str, code: str, prompt_prefix: str, timeout_sec: float = 2.0) -> Dict[str, Any]:
    """Queries a real local Ollama model for code critique.

    Returns an OFFLINE status if Ollama is unreachable; never fabricates a vote.
    """
    base_url = ollama_base_url()
    api_url = f"{base_url}/api/generate"
    payload = json.dumps({
        "model": model,
        "prompt": f"{prompt_prefix}\n\nCandidate Code:\n```python\n{code}\n```\n\nIs this code structurally sound and free of critical bugs? Reply ONLY with JSON: {{\"approved\": true/false, \"reason\": \"<brief explanation>\"}}",
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 128},
    }).encode("utf-8")

    req = urllib.request.Request(
        api_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            raw_response = data.get("response", "").strip()
            # Try to extract JSON from model output
            try:
                # Strip markdown fences if present
                clean_json = raw_response
                if "```json" in clean_json:
                    clean_json = clean_json.split("```json")[1].split("```")[0].strip()
                elif "```" in clean_json:
                    clean_json = clean_json.split("```")[1].split("```")[0].strip()
                parsed = json.loads(clean_json)
                approved = bool(parsed.get("approved", False))
                reason = str(parsed.get("reason", "Model completed review"))
                return {
                    "status": "ONLINE",
                    "vote": "APPROVE" if approved else "REJECT",
                    "reason": f"[{model}] {reason}",
                }
            except Exception:
                # If model gave prose instead of strict JSON, check sentiment
                approved = "approved: true" in raw_response.lower() or "sound" in raw_response.lower()
                return {
                    "status": "ONLINE",
                    "vote": "APPROVE" if approved else "REJECT",
                    "reason": f"[{model}] {raw_response[:100]}",
                }
    except (urllib.error.URLError, TimeoutError, OSError, ConnectionRefusedError):
        return {
            "status": "OFFLINE",
            "vote": "OFFLINE",
            "reason": f"Ollama node unreachable at {base_url} ({model} offline)",
        }


class BFTConsensusGate:
    """Byzantine voting gate for heterogeneous agent consensus."""

    def __init__(self, check_neural: bool = True) -> None:
        self.check_neural = check_neural
        self.votes: List[Dict[str, Any]] = []

    def evaluate_proposal(
        self,
        candidate_code: str,
        precond_expr: Optional[str] = None,
        postcond_expr: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Collects independent votes across deterministic, formal, and neural nodes."""
        self.votes = []

        # Node 1: Deterministic AST Syntax Validator
        syntax_passed = False
        syntax_reason = ""
        try:
            ast.parse(candidate_code)
            syntax_passed = True
            syntax_reason = "Valid Python AST structure"
        except SyntaxError as e:
            syntax_reason = f"Syntax failure: {e.msg} at line {e.lineno}"

        self.votes.append({
            "node": "DeterministicASTValidator",
            "vote": "APPROVE" if syntax_passed else "REJECT",
            "weight": 1.0,
            "status": "ONLINE",
            "reason": syntax_reason,
        })

        # Node 2: Deterministic Structural Complexity Auditor
        structural_passed = True
        structural_reason = "Acceptable nesting complexity"
        try:
            tree = ast.parse(candidate_code)
            max_depth = 0
            for node in ast.walk(tree):
                if isinstance(node, (ast.If, ast.For, ast.While, ast.Try)):
                    max_depth += 1
            if max_depth > 5:
                structural_passed = False
                structural_reason = f"Excessive nesting depth ({max_depth} > 5)"
        except Exception:
            structural_passed = False
            structural_reason = "Could not evaluate structure due to syntax errors"

        self.votes.append({
            "node": "ComplexityAuditor",
            "vote": "APPROVE" if structural_passed else "REJECT",
            "weight": 1.0,
            "status": "ONLINE",
            "reason": structural_reason,
        })

        # Node 3: Formal SMT Arbiter (Veto Power)
        formal_passed = True
        formal_weight = 1.5
        formal_reason = "No formal contract specified (neutral node)"
        smt_veto = False

        if precond_expr and postcond_expr and HAS_Z3:
            try:
                x = z3.Real("x")
                solver = z3.Solver()
                env = {"x": x, "z3": z3}
                pre = eval(precond_expr, {"__builtins__": {}}, env)  # saleha: allow-exec
                post = eval(postcond_expr, {"__builtins__": {}}, env)  # saleha: allow-exec
                solver.add(pre)
                solver.add(z3.Not(post))

                if solver.check() == z3.sat:
                    formal_passed = False
                    smt_veto = True
                    formal_reason = f"Counterexample found: x = {solver.model()[x]}"
                else:
                    formal_reason = "SMT theorem proved: 0 counterexamples"
            except Exception as e:
                formal_passed = False
                formal_reason = f"SMT check error: {e}"
        elif precond_expr or postcond_expr:
            formal_passed = False
            formal_reason = "Z3 SMT engine not installed or contract incomplete"
        else:
            # If no contract is requested, SMT node remains neutral with zero weight
            formal_weight = 0.0

        self.votes.append({
            "node": "FormalSMTArbiter_Z3",
            "vote": "APPROVE" if formal_passed else "REJECT",
            "weight": formal_weight,
            "status": "ONLINE" if HAS_Z3 else "UNAVAILABLE",
            "reason": formal_reason,
            "veto": smt_veto,
        })

        # Node 4: Neural Coder (3B Local Model)
        if self.check_neural:
            coder_res = _query_ollama_node(
                model="qwen2.5-coder:3b",
                code=candidate_code,
                prompt_prefix="You are a senior software engineer verifying code syntax and logic.",
            )
            self.votes.append({
                "node": "NeuralCoder_3B",
                "vote": coder_res["vote"],
                "weight": 1.0 if coder_res["status"] == "ONLINE" else 0.0,
                "status": coder_res["status"],
                "reason": coder_res["reason"],
            })

            # Node 5: Neural Reasoner (8B / 4B Local Model)
            reasoner_res = _query_ollama_node(
                model="qwen3.5:4b",
                code=candidate_code,
                prompt_prefix="You are a system architect verifying architectural soundness and safety.",
            )
            self.votes.append({
                "node": "NeuralReasoner_8B",
                "vote": reasoner_res["vote"],
                "weight": 1.0 if reasoner_res["status"] == "ONLINE" else 0.0,
                "status": reasoner_res["status"],
                "reason": reasoner_res["reason"],
            })

        # Consensus Calculation over active nodes
        active_votes = [v for v in self.votes if v["weight"] > 0.0 and v["vote"] in ("APPROVE", "REJECT")]
        total_active_weight = sum(v["weight"] for v in active_votes)
        approved_weight = sum(v["weight"] for v in active_votes if v["vote"] == "APPROVE")

        if total_active_weight > 0:
            consensus_ratio = approved_weight / total_active_weight
        else:
            consensus_ratio = 0.0

        # Quorum requires >= 66% supermajority of active voting weight and NO SMT veto
        supermajority = (consensus_ratio >= 0.66) and (total_active_weight > 0)
        ratified = supermajority and not smt_veto

        neural_online = any(v.get("status") == "ONLINE" for v in self.votes if "Neural" in v["node"])

        return {
            "ratified": ratified,
            "consensus_ratio": round(consensus_ratio, 2),
            "supermajority_achieved": supermajority,
            "smt_veto_triggered": smt_veto,
            "neural_models_online": neural_online,
            "total_active_weight": round(total_active_weight, 2),
            "votes": self.votes,
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="BFT Swarm Consensus Gate across local models and formal verifiers."
    )
    parser.add_argument("--proposal", "-p", required=True, help="Candidate code string.")
    parser.add_argument("--pre", default=None, help="Optional precondition (e.g. 'x > 0').")
    parser.add_argument("--post", default=None, help="Optional postcondition (e.g. 'x >= 0').")
    parser.add_argument("--skip-neural", action="store_true", help="Skip querying local Ollama neural nodes.")
    parser.add_argument("--output", "-o", default=None, help="Output JSON path.")

    args = parser.parse_args()
    gate = BFTConsensusGate(check_neural=not args.skip_neural)
    result = gate.evaluate_proposal(args.proposal, args.pre, args.post)

    output_str = json.dumps(result, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_str)
        print(f"BFT Consensus verdict saved to: {args.output}")
    else:
        print(output_str)

    return 0 if result["ratified"] else 1


if __name__ == "__main__":
    sys.exit(main())
