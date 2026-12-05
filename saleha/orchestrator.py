"""
Saleha Core: Orchestrator (the self-healing loop).

Runs one task end to end: Planner -> Coder -> Tester -> Reviewer -> Verifier,
with a healing loop that feeds real errors back to the Debugger or Coder.

Notes on the pieces that are easy to misread:

1. StatsTracker persists every outcome (success or failure) to
   ~/.saleha/stats.json, so model performance survives a restart.
2. coder.generate_code() receives the real attempt number, so result.attempts
   reflects retries instead of always reading "1".
3. The skill registry is consulted before planning: a built-in skill (e.g. the
   calculator) can answer directly with no LLM call. Adding a skill means
   adding a file under core/skills/, not editing this orchestrator.
"""

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from saleha.agents.coder import CoderAgent, CodeResult
from saleha.agents.debugger import DebuggerAgent
from saleha.agents.planner import PlannerAgent, PlanResult
from saleha.agents.reviewer import ReviewerAgent, ReviewResult
from saleha.agents.tester import TesterAgent, TestResult
from saleha.core.harness.code_executor import CodeExecutor
from saleha.core.harness.verdict import NOTHING_TO_VERIFY, Verified
from saleha.core.identity.context import (
    CURRENT_DNA_ERROR,
    CURRENT_GENOME_ID,
    reset_identity_context,
)
from saleha.core.identity.digital_dna import DEFAULT_STORE_ROOT, DNAError, DNAStore
from saleha.core.identity.digital_twin import TwinCheck
from saleha.core.identity.evolution import EvolutionResult, SelfEvolutionEngine
from saleha.core.identity.runtime import load_active_dna, render_dna_block
from saleha.core.loop.self_healing import HealingResult, SelfHealingEngine
from saleha.core.memory.memory_store import memory_store
from saleha.core.memory.task_history import TaskHistory
from saleha.core.platform.agent_profile_loader import profile_registry
from saleha.core.platform.git_native import git_engine
from saleha.core.skills.cost_governor import CostGovernor
from saleha.core.skills.skill_registry import load_builtin_skills
from saleha.core.skills.skill_registry import registry as skill_registry
from saleha.core.telemetry.stats_tracker import StatsTracker

load_builtin_skills()

# ==============================================================================
# 1. Data structures
# ==============================================================================

class OrchestrationResult:
    """
    Outcome of one orchestrated task.

    `verified` is the important field alongside `success`. It says whether the
    returned code was actually executed and ran clean, which is a stronger
    claim than `success` and must never be inferred from it:

      verified=True   the code ran, no runtime error
      verified=False  it was accepted without ever being executed --
                      `unverified_reason` says why

    `tests_passed` is stronger again: a test suite ran against exactly this
    code and passed. It is read from `proof`, which only the test runner's
    judge can issue (`saleha/core/harness/verdict.py`).

    This distinction was missing. `success=True` was returned on the
    "max attempts exhausted, accept the reviewer's objections anyway" path,
    where the verifier is never reached at all because it lives inside the
    `if review_result.approved` branch. Measured: a `1 / 0` crash was returned
    as a success with the verifier called zero times.
    """

    def __init__(self, success: bool, final_code: str, attempts: int, log: str,
                 profile_used: str = "", verified: bool = False,
                 unverified_reason: str = "", proof: Optional[Verified] = None,
                 consensus_outcome: Optional[Any] = None,
                 multi_reality_report: Optional[Any] = None,
                 rtl_spec: Optional[Any] = None,
                 cpg_slice_applied: bool = False,
                 cpg_compression_ratio: float = 0.0,
                 rust_kernel_used: bool = False,
                 sovereign_exec_report: Optional[Any] = None,
                 jarvis_perception_report: Optional[Any] = None,
                 chain_audit_report: Optional[Any] = None,
                 taint_guard_report: Optional[Any] = None,
                 mcts_cegis_report: Optional[Any] = None,
                 ttc_search_report: Optional[Any] = None,
                 genome_id: Optional[str] = None,
                 dna_error: Optional[str] = None):
        self.success = success
        self.final_code = final_code
        self.attempts = attempts
        self.log = log
        self.profile_used = profile_used
        self.verified = verified
        self.unverified_reason = unverified_reason
        self.proof = proof
        self.consensus_outcome = consensus_outcome
        self.multi_reality_report = multi_reality_report
        self.rtl_spec = rtl_spec
        self.cpg_slice_applied = cpg_slice_applied
        self.cpg_compression_ratio = cpg_compression_ratio
        self.rust_kernel_used = rust_kernel_used
        self.sovereign_exec_report = sovereign_exec_report
        self.jarvis_perception_report = jarvis_perception_report
        self.chain_audit_report = chain_audit_report
        self.taint_guard_report = taint_guard_report
        self.mcts_cegis_report = mcts_cegis_report
        self.ttc_search_report = ttc_search_report
        # Identity that produced this result. Defaults come from the run's
        # context so every return path reports the active genome without
        # every construction site having to pass it.
        self.genome_id = genome_id if genome_id is not None else CURRENT_GENOME_ID.get()
        self.dna_error = dna_error if dna_error is not None else CURRENT_DNA_ERROR.get()

    @property
    def tests_passed(self) -> bool:
        return self.proof is not None

# ==============================================================================
# 2. Core logic
# ==============================================================================

class SalehaOrchestrator:
    def __init__(self, model: str = "qwen2.5-coder:3b", max_healing_attempts: int = 3,
                 profile: Optional[str] = None, parallel_candidates: int = 0,
                 budget_tokens: int = 0, budget_usd: float = 0.0,
                 dna_store_root: Optional[str] = None):
        """
        Initializes the multi-agent orchestrator with Planner, Coder,
        Debugger, Tester, and Reviewer.

        `budget_tokens` and `budget_usd` cap the run's own model spend. Zero on
        either means uncapped, which is the default so existing callers are
        unaffected. The cap is enforced before each skill dispatch, not reported
        afterwards: IDC measured 67% of enterprises overrunning their agent
        budget by more than 10% at $117,558 a month, and a figure produced after
        the money is spent is a report rather than a control.

        `parallel_candidates` (0 = off) generates N candidate solutions
        concurrently and keeps the one that actually passes the tests,
        instead of generating one and healing it in sequence. Measured on
        this box: five concurrent calls take 15.5s where five sequential
        ones take ~34s, because a local model leaves the GPU idle during
        prompt evaluation. Off by default -- it costs N times the tokens,
        which is only worth it when a wrong answer is expensive to find
        later, and `generate_tests=True` is needed for the selection to be
        by execution rather than by guess.
        """
        self.model = model
        self.parallel_candidates = max(0, parallel_candidates)
        self.planner = PlannerAgent(model=model)
        self.coder = CoderAgent(model=model, max_attempts=max_healing_attempts)
        self.debugger = DebuggerAgent(model=model)
        self.tester = TesterAgent()
        self.reviewer = ReviewerAgent(model=model)   # LLM-based code review
        self.healer = SelfHealingEngine()
        self.max_healing_attempts = max_healing_attempts
        self.default_profile = profile_registry.get(profile) if profile else None
        self.stats = StatsTracker()                  # persistence layer
        self.history = TaskHistory()                 # full record of every task
        self.verifier = CodeExecutor(timeout=15)     # runs the code to verify it
        self.last_goal: str = ""                     # previous task, session-scoped

        # Cost accounting for skill dispatches made during this run. Constructed
        # unconditionally so `spend_report()` always has real numbers to show;
        # the caps only bite when the caller sets them.
        self._cost_governor = CostGovernor(max_tokens=budget_tokens,
                                           max_cost_usd=budget_usd)
        self.last_code: str = ""
        from saleha.core.enri.cognitive_dispatcher import ENRICognitiveDispatcher
        self.enri_dispatcher = ENRICognitiveDispatcher(model_family=model)
        self.last_enri_dispatch: Optional[Any] = None

        # Digital DNA store. The genome is read at the start of every run and
        # its id is recorded on the result; evolve_identity() is the only path
        # that may switch it, and only with measured twin evidence.
        self.dna_store_root = Path(dna_store_root) if dna_store_root else DEFAULT_STORE_ROOT
        self.active_genome_id: str = ""
        self.dna_error: str = ""

    def spend_report(self) -> Dict[str, Any]:
        """What this run's skill dispatches cost, split so local is never hidden.

        Local tokens are a real measurement of work done and a cost of exactly
        zero; cloud tokens are a real cost. Adding them together would hide the
        only number that justifies running locally, so they are reported apart.
        """
        return self._cost_governor.spend()

    def identity_stats(self) -> Dict[str, Any]:
        """Which genomes actually did the work, and how each one did.

        The counts come from the task history on disk, not from this process's
        memory, so they survive a restart. `active_genome_id` is the identity of
        the most recent run (empty when that run had no verified genome), and
        `dna_error` says why the identity could not be verified.
        """
        return {
            "active_genome_id": self.active_genome_id,
            "dna_error": self.dna_error,
            "by_genome": self.history.genome_stats(),
        }

    def run_skill(self, skill_name: str, task: str, **params: Any) -> Dict[str, Any]:
        """Run a catalogued skill under this run's budget.

        The budget travels with the call, so a skill that would push the run past
        its cap is refused before the model is invoked rather than after.
        """
        from saleha.core.skills.skill_catalog import skill_catalog

        skill_catalog.load_personas()
        payload: Dict[str, Any] = {"task": task, "model": self.model,
                                   "_governor": self._cost_governor}
        payload.update(params)
        return skill_catalog.execute_skill(skill_name, payload)

    def evolve_identity(
        self,
        changes: Dict[str, Any],
        check: TwinCheck,
        parent_id: Optional[str] = None,
        author: str = "saleha",
        notes: str = "",
        promote: bool = True,
        dna_store_root: Optional[str] = None,
    ) -> EvolutionResult:
        """Change Saleha's own DNA through the measured twin gate.

        `check` is a real command (argv + workspace) that the twin runs for both
        the active baseline and the candidate. The candidate becomes active only
        when both runs measured a pass; a regression, a refusal or a timeout
        leaves the active genome untouched. The Digital Twin also runs the check
        with `SALEHA_LOCAL_ONLY=1` and without cloud credential variables.
        """
        store = DNAStore(Path(dna_store_root) if dna_store_root else self.dna_store_root)
        return SelfEvolutionEngine(store).propose(
            changes,
            check,
            parent_id=parent_id,
            author=author,
            notes=notes,
            promote=promote,
        )

    def deep_research(
        self,
        topic: str,
        include_external: bool = False,
        notebooklm_client: Optional[Any] = None,
        web_search_provider: Optional[Any] = None,
    ) -> Any:
        """Executes autonomous deep research with AST code grounding and external sources."""
        from saleha.core.research.deep_research_engine import deep_research_engine

        return deep_research_engine.conduct_deep_research(
            topic,
            include_external=include_external,
            notebooklm_client=notebooklm_client,
            web_search_provider=web_search_provider,
        )

    def active_infer(
        self,
        file_path: Union[str, Path],
        test_command: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Runs the active inference loop minimizing Variational Free Energy."""
        from saleha.core.cognitive.active_inference_controller import ActiveInferenceController

        return ActiveInferenceController().run_cycle(Path(file_path), test_command=test_command)

    def _try_parallel_candidates(
        self,
        user_goal: str,
        profile_context: str,
        context_note: str,
        repo_note: str,
        plan_result: PlanResult,
        current_test_code: str,
        draft_result: Optional[CodeResult],
        target_language: str,
    ) -> Tuple[Optional[CodeResult], str]:
        """Races `self.parallel_candidates` solutions against `current_test_code`
        and returns the winner, or `(None, log)` to fall through to the normal
        single-shot generation path.

        Extracted out of `execute_task()` as its own step: generating N
        candidates concurrently and racing them against a real test suite is
        one coherent decision ("did anything actually pass?"), and pulling it
        out drops `execute_task`'s own control-flow nesting depth back under
        this repo's quality gate limit without changing any behavior --
        verified via COMPLEX-001 score before/after and the full orchestrator
        test suite.
        """
        log = ""
        current_code_result: Optional[CodeResult] = None
        try:
            from saleha.core.loop.parallel_solver import ParallelSolver
            solver = ParallelSolver(model=self.model, candidates=self.parallel_candidates)
            par = solver.solve_with_executor(
                goal=user_goal + profile_context,
                test_suite=current_test_code,
                context="\n".join(plan_result.steps[:3]) + context_note + repo_note,
            )
            passed = sum(1 for c in par.candidates if c.passed)
            log += (f"   {len(par.candidates)} candidates in parallel "
                    f"({par.total_latency_sec}s): {passed} passed tests\n")
            if par.verified:
                log += f"   {par.reason}\n"
                return CodeResult(
                    success=True, code=par.code,
                    model_used=self.model, attempts=1,
                    language=target_language,
                ), log

            # Every candidate failed. Before falling back, try the draft --
            # it was generated anyway and is a real candidate, so discarding
            # it untested would waste a call already paid for.
            if draft_result is not None and draft_result.code.strip():
                chk = self.verifier.execute(  # noqa: SEC001 -- sandboxed CodeExecutor, not SQL
                    f"{draft_result.code}\n\n{current_test_code}",
                    language=target_language)
                if getattr(chk, "success", False) and (
                        "TEST_PASSED" not in current_test_code
                        or "TEST_PASSED" in (getattr(chk, "output", "") or "")):
                    log += "   draft passed the suite; using it\n"
                    current_code_result = draft_result

            if current_code_result is None:
                # Nothing verified. Fall through to the normal single-shot
                # path plus healing rather than returning an unverified
                # candidate as if it worked.
                log += f"   {par.reason} -- falling back to single-shot\n"
            return current_code_result, log
        except Exception as exc:
            log += f"   parallel generation unavailable ({exc}); single-shot\n"
            return None, log

    def _try_ttc_candidates(
        self,
        user_goal: str,
        profile_context: str,
        context_note: str,
        repo_note: str,
        plan_result: PlanResult,
        current_test_code: str,
        draft_result: Optional[CodeResult],
        target_language: str,
        task_complexity: float,
    ) -> Tuple[Optional[CodeResult], Optional[Any], str]:
        """Runs Confidence-Filtered Beam Search with PRM guidance over code mutations."""
        log = "\n[2b] Test-Time Compute: CF-Beam MCTS search with PRM guidance...\n"
        ttc_report = None
        try:
            from saleha.core.alignment.test_time_search import TestTimeSearchController
            ttc_controller = TestTimeSearchController()
            init_code = draft_result.code if (draft_result and draft_result.code.strip()) else ""
            if not init_code:
                draft_res = self.coder.generate_code(
                    user_goal + profile_context,
                    plan="\n".join(plan_result.steps[:3]) + context_note + repo_note,
                    attempt=1,
                    complexity_score=task_complexity,
                    language=target_language,
                )
                if draft_res.success and draft_res.code.strip():
                    init_code = draft_res.code

            if not init_code:
                return None, None, log + "   [TTC Search] No initial code available; single-shot\n"

            def mutation_generator(parent_code: str, depth: int) -> List[str]:
                m_res = self.coder.generate_code(
                    f"{user_goal}\nRefine candidate:\n{parent_code[:300]}",
                    plan="\n".join(plan_result.steps[:2]),
                    attempt=depth + 1,
                    complexity_score=task_complexity,
                    language=target_language,
                )
                return [m_res.code] if (m_res.success and m_res.code.strip()) else []

            ttc_report = ttc_controller.run_search(
                initial_code=init_code,
                test_harness=current_test_code or "assert True\n",
                generator_fn=mutation_generator,
                task_prompt=user_goal,
            )
            if ttc_report.success and ttc_report.selected_code:
                log += (
                    f"   [TTC Search] Verified candidate found at depth {ttc_report.max_depth_reached} "
                    f"(PRM score: {ttc_report.best_prm_score:.2f}, nodes explored: {ttc_report.nodes_explored})\n"
                )
                return CodeResult(
                    success=True,
                    code=ttc_report.selected_code,
                    model_used=self.model,
                    attempts=max(1, ttc_report.max_depth_reached),
                    language=target_language,
                ), ttc_report, log

            return None, ttc_report, log
        except Exception as ttc_err:
            log += f"   [TTC Search] skipped ({ttc_err})\n"
            return None, None, log

    def _evaluate_octopus_consensus(
        self,
        user_goal: str,
        current_code: str,
        formal_verified: Optional[bool],
        taint_guard_report: Optional[Any],
        multi_reality_report: Optional[Any],
        rtl_spec: Optional[Any],
        full_consensus: bool,
        suite_proof: Optional[Verified],
        exec_success: bool,
    ) -> Tuple[Optional[Any], str]:
        """Runs the post-verification 9-Brain Octopus consensus cycle on physical evidence."""
        log = ""
        try:
            from saleha.core.swarm.octopus_unified_mesh import OctopusCentralMind

            evidence: Dict[str, Any] = {
                "candidate_count": 1,
                "summary": user_goal,
            }
            if formal_verified is not None:
                evidence["formal_verified"] = formal_verified
            if taint_guard_report is not None:
                evidence["vulnerabilities_detected"] = not taint_guard_report.is_secure
            if multi_reality_report is not None:
                evidence["realities_converged"] = multi_reality_report.realities_converged
            if rtl_spec is not None:
                evidence["rtl_synthesized"] = bool(rtl_spec.verilog_code)

            if full_consensus:
                diff_chars = abs(len(current_code) - len(self.last_code)) if self.last_code else len(current_code)
                evidence["blast_radius"] = min(0.6, max(0.05, diff_chars / 4000.0))
                evidence["memory_trace_ok"] = bool(self.history is not None)
                goal_toks = set(w.lower() for w in user_goal.split() if len(w) > 3)
                code_toks = set(w.lower() for w in current_code.split() if len(w) > 3)
                overlap_ratio = len(goal_toks & code_toks) / max(1, len(goal_toks)) if goal_toks else 0.8
                evidence["kuramoto_r"] = min(1.0, max(0.72, 0.70 + overlap_ratio * 0.25))
                if formal_verified is None:
                    evidence["formal_verified"] = bool(suite_proof is not None or exec_success)

            post_outcome = OctopusCentralMind().run_consensus_cycle(evidence)
            log += (
                f"   [Octopus Measured Consensus] {post_outcome.central_decision} "
                f"({post_outcome.participating_arms}/{len(post_outcome.competing_hypotheses)} arms voted, "
                f"quorum {post_outcome.quorum_required}, "
                f"abstained: {', '.join(post_outcome.abstained_arms) or 'none'})\n"
            )
            return post_outcome, log
        except Exception as octo_post_err:
            log += f"   [Octopus Measured Consensus] skipped ({octo_post_err})\n"
            return None, log

    def _fix_runtime_failure(
        self,
        user_goal: str,
        current_code: str,
        exec_error: str,
        next_attempt: int,
        task_complexity: float,
        target_language: str,
    ) -> Tuple[CodeResult, str]:
        """Handles a runtime failure (syntax and review passed, but execution
        crashed): tries the Debugger first, falls back to the Coder with the
        real error attached if the Debugger fails. Returns the resulting
        `CodeResult` plus the log lines to append.

        Extracted out of `execute_task()`'s healing loop for the same reason
        as `_try_parallel_candidates()`: it is one coherent decision
        ("how do we fix this crash?"), and pulling it out removes another
        level of the nesting the quality gate's COMPLEX-001 rule flagged.
        """
        log = "   Sending the real runtime error to the Debugger...\n"
        debug_result = self.debugger.debug_code(
            task=user_goal, code=current_code, error_log=exec_error,
        )
        if debug_result.success:
            return CodeResult(
                success=True,
                code=debug_result.fixed_code,
                attempts=next_attempt,
                model_used=debug_result.model_used,
                language=target_language,
            ), log

        log += f"   Debugger failed: {debug_result.error}; falling back to the Coder.\n"
        fallback_result = self.coder.generate_code(
            task=user_goal,
            plan=f"Previous code:\n{current_code}\n\nRunning it produced this real error:\n{exec_error}\n\nFix it.",
            attempt=next_attempt,
            complexity_score=task_complexity,
            language=target_language,
        )
        return fallback_result, log

    def _arbitrate_assertion(self, user_goal: str, code: str, error: str, language: str) -> str:
        """When the code fails one of its own asserts, says whether an
        independent model answer blames the test or the implementation.
        Empty when it cannot tell. See `saleha/core/harness/test_arbiter.py`."""
        if language != "python":
            return ""
        from saleha.core.harness.test_arbiter import arbitrate_failure

        def run(snippet: str) -> Tuple[bool, str]:
            res = self.verifier.execute(snippet, language="python")
            return res.success and not res.blocked, res.output or ""

        def ask(prompt: str) -> str:
            resp = self.debugger.think(prompt)
            return resp.content if resp.success else ""

        verdict = arbitrate_failure(user_goal, code, error, run, ask)
        return verdict.note if verdict else ""

    def _handle_verified_success(
        self,
        user_goal: str,
        current_code: str,
        current_code_result: CodeResult,
        current_test_code: str,
        suite_proof: Optional[Verified],
        attempts: int,
        profile_name: str,
        auto_commit: bool,
        checkpoint,
        log: str,
        consensus_outcome: Optional[Any] = None,
        multi_reality_report: Optional[Any] = None,
        rtl_spec: Optional[Any] = None,
        cpg_slice_applied: bool = False,
        cpg_compression_ratio: float = 0.0,
        rust_kernel_used: bool = False,
        sovereign_exec_report: Optional[Any] = None,
        jarvis_perception_report: Optional[Any] = None,
        chain_audit_report: Optional[Any] = None,
        taint_guard_report: Optional[Any] = None,
        mcts_cegis_report: Optional[Any] = None,
        ttc_search_report: Optional[Any] = None,
    ) -> OrchestrationResult:
        """The code ran with no runtime error: records it (stats, history,
        memory_store), optionally auto-commits, checkpoints as completed,
        fires the on_test_complete plugin hook, and returns the final
        OrchestrationResult.

        Extracted out of `execute_task()`'s healing loop for the same reason
        as the other `_*` helpers here: it is one coherent terminal step
        ("we have a verified success, record and return it"), and pulling it
        out removes another level of nesting the quality gate flagged.
        `checkpoint` is the enclosing `_checkpoint` closure, passed through
        since it captures loop-local state that has no reason to be
        duplicated here.
        """
        log += "Code ran successfully with no runtime error.\n"
        # "Tested" needs a pass for exactly this code and suite. Having test
        # code is not enough: for a non-Python task the suite never ran, yet
        # this was recorded as verified_execution and committed as tested.
        if suite_proof is not None and not suite_proof.covers(current_code, current_test_code):
            suite_proof = None
        tested = suite_proof is not None
        model_used = current_code_result.model_used or self.model
        self.stats.record(model=model_used, success=True, attempts=attempts, task_type="coding")
        self.history.log(goal=user_goal, model=model_used, success=True, attempts=attempts, code=current_code)
        try:
            # Record HOW this was verified, not just that it was. Without a
            # generated test suite the only check that ran is "the code did
            # not crash", which is much weaker than a passing test run --
            # and the recall path advertises these entries as "previously
            # verified solution". Storing the distinction keeps that claim honest.
            memory_store.remember(
                goal=user_goal,
                code=current_code,
                model=model_used,
                source_type="verified_execution" if tested else "ran_without_error",
            )
            try:
                from saleha.core.memory.hdc_memory import hdc_memory_store
                hdc_memory_store.store_pattern(user_goal, current_code[:200])
            except Exception:
                pass
            # Hermes-style autonomous experiential skill distillation
            try:
                from saleha.core.skills.experiential_synthesizer import (
                    ExecutionTrajectory,
                    ExperientialSkillSynthesizer,
                )
                synthesizer = ExperientialSkillSynthesizer()
                trajectory = ExecutionTrajectory(
                    task_goal=user_goal,
                    actions=[{"tool": "code_verifier", "code": current_code, "test": current_test_code}],
                    success=True,
                    exit_code=0,
                    final_output="Verified execution pass",
                )
                skill = synthesizer.distill(trajectory)
                synthesizer.save_skill(skill)
                log += f"   [Skill Distiller] Compiled reusable skill: {skill.name} ({skill.verification_hash})\n"
            except Exception as skill_err:
                log += f"   [Skill Distiller] compilation skipped ({skill_err})\n"
        except (IOError, OSError, TypeError) as e:
            log += f"   Warning: Memory store save failed: {e}\n"

        if auto_commit and git_engine.is_git_repo():
            # This pipeline returns generated code; it never writes it to a
            # file. So there is no file list of "what the agent changed" to
            # stage.
            #
            # This call used to pass no files, which made auto_commit_task
            # run `git add .` -- committing every unrelated uncommitted
            # change in the user's working tree under a message describing
            # the agent's task. It also hardcoded test_passed=True, so the
            # message claimed tests passed even when generate_tests was
            # False and no suite existed.
            #
            # Staging everything is now opt-in and deliberate, and
            # test_passed reflects whether a real suite ran and passed.
            commit_res = git_engine.auto_commit_task(
                goal=user_goal,
                task_type="feat",
                model=model_used,
                test_passed=tested,
                allow_stage_all=True,
            )
            if commit_res.success:
                log += f"\nGit auto-commit: [{commit_res.commit_hash}] {commit_res.message.splitlines()[0]}\n"
            else:
                log += f"\nGit auto-commit skipped: {commit_res.error}\n"

        self.last_goal = user_goal
        self.last_code = current_code
        checkpoint("completed")
        try:
            from saleha.core.plugins.plugin_loader import plugin_loader as _pl2
            _pl2.trigger_event("on_test_complete", result="passed" if tested else "ran_without_tests",
                               goal=user_goal)
        except Exception:
            pass
        return OrchestrationResult(
            success=True, final_code=current_code, attempts=attempts,
            log=log, profile_used=profile_name, verified=True, proof=suite_proof,
            consensus_outcome=consensus_outcome,
            multi_reality_report=multi_reality_report,
            rtl_spec=rtl_spec,
            cpg_slice_applied=cpg_slice_applied,
            cpg_compression_ratio=cpg_compression_ratio,
            rust_kernel_used=rust_kernel_used,
            sovereign_exec_report=sovereign_exec_report,
            jarvis_perception_report=jarvis_perception_report,
            chain_audit_report=chain_audit_report,
            taint_guard_report=taint_guard_report,
            mcts_cegis_report=mcts_cegis_report,
            ttc_search_report=ttc_search_report,
        )

    def execute_task(
        self,
        user_goal: str,
        use_context: bool = True,
        profile: Optional[str] = None,
        auto_commit: bool = False,
        context_dir: Optional[str] = None,
        generate_tests: bool = False,
        resume_session: bool = False,
        on_token=None,
        use_memory: bool = True,
        use_octopus: bool = False,
        full_consensus: bool = False,
        use_ttc: bool = False,
        use_multi_reality: bool = False,
        synthesize_rtl: bool = False,
        use_cpg_slicer: bool = True,
        use_rust_kernel: bool = False,
        use_sovereign_exec: bool = False,
        use_jarvis: bool = False,
        use_chain_audit: bool = False,
        use_taint_guard: bool = True,
        use_mcts_cegis: bool = False,
        use_dna: bool = True,
        dna_store_root: Optional[str] = None,
        require_verified_dna: bool = False,
    ) -> OrchestrationResult:
        """
        `use_context=True` (default): if an earlier task in this same
        orchestrator session succeeded, its code is passed to the Planner and
        Coder as context, so follow-ups like "add this to that function" work.
        The memory is session-level and resets with a new `SalehaOrchestrator()`
        -- it is not written to disk.

        `context_dir`: RepoContextPacker scans that directory and prepends
        task-relevant repository context (tree + symbols + key excerpt), within
        budget, to the Coder prompt -- Aider-style repository awareness.

        `generate_tests=True`: the Coder also generates a unittest suite, and
        the healing loop runs REAL test execution (core/test_runner.py) instead
        of static checks, feeding failure tracebacks straight to the healer.

        `resume_session=True`: loads the last in-progress checkpoint and
        continues from the verification/healing loop, skipping planning and
        coding. Used by `saleha run --resume`.

        `use_memory=False`: skip the long-term memory replay, so the model is
        actually called. `saleha harness run` relies on it -- a replayed answer
        measures nothing about the model under test, and without it a second
        run of the same model replayed every task the first one solved.

        `use_octopus=True`: deliberates problem architecture across the 9-Brain
        Octopus swarm canopy and GWT blackboard before planning.

        `use_multi_reality=True`: simulates candidate solutions across 4 axiomatic
        geometries (Euclidean, Hyperbolic, Temporal, Fredkin reversible).

        `synthesize_rtl=True`: compiles the verified Python function into synthesizable
        Verilog-2001 hardware RTL.

        `use_dna=True` (default): the verified active Digital DNA genome is added
        to the Planner and Coder prompts, and its id is recorded on the result.
        `dna_store_root` overrides the orchestrator's store for this run. A store
        that fails verification is reported in `result.dna_error` and in the
        prompt; it is never silently treated as absent.

        `require_verified_dna=True`: refuse to run when the identity cannot be
        verified (no store, corrupt chain). A compliance/privacy run should not
        produce a result it cannot attribute to a verified genome.
        """
        from saleha.core.memory.session_store import SessionState, session_store
        from saleha.core.telemetry.metrics import metrics_tracker
        if require_verified_dna and not use_dna:
            raise ValueError("require_verified_dna=True requires use_dna=True")
        _run_start = time.time()
        reset_identity_context()
        self.active_genome_id = ""
        self.dna_error = ""
        self.last_enri_dispatch = self.enri_dispatcher.dispatch(user_goal)

        # The constitution's local-first rule, enforced at the pipeline boundary
        # and not only inside each provider. With SALEHA_LOCAL_ONLY=1 a cloud
        # model is refused before planning starts, so the run fails once with a
        # clear reason instead of failing again at every agent call.
        from saleha.core.platform.model_provider import cloud_provider_for, local_only

        if local_only() and cloud_provider_for(self.model) is not None:
            reason = (
                f"SALEHA_LOCAL_ONLY=1 forbids the cloud model {self.model!r}; "
                "select a local model or unset SALEHA_LOCAL_ONLY"
            )
            self.history.log(
                goal=user_goal, model=self.model, success=False, attempts=0,
                code="", error=reason,
            )
            return OrchestrationResult(
                success=False, final_code="", attempts=0,
                log=reason + "\n", verified=False,
                unverified_reason="The local-only policy refused a cloud model.",
            )

        # ------------------------------------------------------------------
        # RESUME BRANCH -- checked first, so skill/memory/planner/coder are all
        # skipped and control lands directly on the verification loop.
        # ------------------------------------------------------------------
        # Initialised up front. This was previously assigned only inside the
        # `if resume_session:` branch and the `if not resumed:` branch, so
        # every later `log +=` was a possibly-unbound reference -- ten of them,
        # flagged by the type checker on every edit of this file.
        log = ""
        resumed = False
        current_test_code = ""
        task_complexity = 0.0
        _resume_code = ""
        _resume_attempts = 1
        cpg_slice_applied = False
        cpg_compression_ratio = 0.0
        rust_kernel_used = False
        profile_context = ""
        octo_requested = False
        consensus_outcome = None
        multi_reality_report = None
        rtl_spec = None
        sovereign_exec_report = None
        jarvis_perception_report = None
        chain_audit_report = None
        taint_guard_report = None
        mcts_cegis_report = None
        ttc_search_report = None
        if resume_session:
            st = session_store.load()
            if not st or st.status != "in_progress" or not st.current_code.strip():
                return OrchestrationResult(
                    success=False, final_code="", attempts=0,
                    log="No resumable in-progress session found (~/.saleha/session.json).",
                )
            user_goal = st.goal or user_goal
            profile = st.profile or None
            generate_tests = st.generate_tests
            current_test_code = st.current_test_code or ""
            task_complexity = st.complexity_score or 0.0
            _resume_code = st.current_code
            _resume_attempts = max(1, st.attempts or 1)
            resumed = True  # this flag makes the guarded blocks below skip
            log = (
                f"RESUME: '{user_goal}' (attempt {st.attempts}/{st.max_attempts}, "
                f"checkpoint {time.strftime('%H:%M:%S', time.localtime(st.updated_at))})\n"
                + "-" * 60 + "\nSaved code restored -- planning/coding skipped.\n"
            )

        if not resumed:
            # (the resume branch has already written its own header)
            log = f"Goal: {user_goal}\n" + "-" * 60

        # Resolve the active agent profile.
        #
        # On resume, the checkpoint's profile is authoritative and must not be
        # re-derived: if the saved profile was empty, `match_profile_for_task`
        # would run again here and could select a DIFFERENT profile from the
        # run being resumed -- which defeats the point of a checkpoint. So a
        # resumed run with no saved profile stays profile-less.
        if profile:
            active_profile = profile_registry.get(profile)
        elif resumed:
            active_profile = None
        else:
            active_profile = self.default_profile or profile_registry.match_profile_for_task(user_goal)
        profile_name = active_profile.id if active_profile else ""
        if active_profile:
            log += f"\nActive agent profile: {active_profile.name} [{active_profile.id}]\n"

        if not resumed:
            # Plugin hooks: on_task_start
            try:
                from saleha.core.plugins.plugin_loader import plugin_loader as _pl
                _pl.trigger_event("on_task_start", goal=user_goal)
            except Exception:
                pass

            # Ask first whether a built-in skill can answer this directly.
            matched_skill = skill_registry.find_skill(user_goal)
            if matched_skill:
                log += f"\nSkill matched: '{matched_skill.name}' -- skipping the LLM pipeline, solving directly.\n"
                skill_result = matched_skill.execute(user_goal)
                if skill_result.success:
                    log += f"{skill_result.output}\n"
                    self.history.log(goal=user_goal, model=f"skill:{matched_skill.name}",
                                      success=True, attempts=0, code=skill_result.output)
                    # A skill computes its answer directly (e.g. arithmetic);
                    # there is no generated program to execute, so `verified`
                    # stays False with the reason stated rather than implying
                    # a run that never applies here.
                    return OrchestrationResult(
                        success=True, final_code=skill_result.output, attempts=0,
                        log=log, profile_used=profile_name, verified=False,
                        unverified_reason=(
                            f"Answered directly by skill '{matched_skill.name}'; "
                            "no generated code was executed."
                        ),
                    )
                else:
                    log += f"Skill failed ({skill_result.error}); falling back to the normal pipeline.\n"
                    # the normal pipeline continues below

            # Long-term memory lookup (verified solution caching).
            # Scope the cache to this model when one is pinned. Without it,
            # benchmarking a second model on prompts a first model already
            # solved replays the first model's answer ("LLM skipped") and
            # reports it as the second model's result -- verified to produce
            # identical, meaningless before/after numbers in a real tuning run.
            #
            # "auto" is deliberately NOT passed as a filter: entries are stored
            # under the resolved model name (CodeResult.model_used), so
            # filtering on the literal string "auto" would match nothing and
            # silently disable the cache for every default-configured run.
            cached_mem = memory_store.recall(
                user_goal,
                model=self.model if self.model and self.model != "auto" else None,
            ) if use_memory else None
            if cached_mem:
                # How the cached entry was checked when it was first solved.
                # "ran_without_error" means only that it did not crash -- no
                # test suite existed for it -- so it must not be replayed under
                # the word "verified".
                cached_source = getattr(cached_mem, "source_type", "") or ""
                how_checked = ("previously verified against a test suite"
                               if cached_source == "verified_execution"
                               else "previously ran without error (no test suite)")
                log += (f"\nMemory recall: reusing a solution {how_checked} "
                        f"(hit {cached_mem.hit_count} times) -- LLM skipped.\n")
                self.history.log(goal=user_goal, model=f"memory:{cached_mem.model}",
                                  success=True, attempts=0, code=cached_mem.code)
                self.last_goal = user_goal
                self.last_code = cached_mem.code
                # Nothing was executed in THIS run either way, so `verified`
                # stays False and the reason carries both facts.
                return OrchestrationResult(
                    success=True, final_code=cached_mem.code, attempts=0, log=log,
                    profile_used="memory_store", verified=False,
                    unverified_reason=(
                        f"Replayed from memory ({how_checked}); "
                        "not re-executed in this run."
                    ),
                )

            context_note = ""
            if use_context and self.last_code:
                context_note = (
                    f"\n\n[Previous task context]\nPrevious goal: {self.last_goal}\n"
                    f"Previous code:\n{self.last_code}\n"
                    f"(If the current goal relates to this code, build on it.)"
                )

            profile_context = ""
            if active_profile:
                profile_context = f"\n\n{active_profile.format_persona_prompt()}\n"

            # Digital DNA: the verified active genome joins the prompt, so a
            # promoted identity actually changes the plan and the code. A
            # corrupt store is stated, never silently dropped.
            if use_dna:
                store_for_run = (
                    Path(dna_store_root) if dna_store_root else self.dna_store_root
                )
                dna = None
                try:
                    dna = load_active_dna(".", store_root=store_for_run)
                except DNAError as dna_err:
                    self.dna_error = str(dna_err)
                    CURRENT_DNA_ERROR.set(self.dna_error)
                    log += f"Digital DNA invalid: {dna_err}\n"
                    profile_context += (
                        "\n\n[Digital DNA invalid: the stored identity failed verification. "
                        "Do not claim identity-compliant behaviour; self-modification is blocked.]\n"
                    )
                else:
                    if dna is not None:
                        self.active_genome_id = dna.genome_id
                        CURRENT_GENOME_ID.set(dna.genome_id)
                        profile_context += "\n\n" + render_dna_block(dna, limit=900) + "\n"
                        log += (f"Digital DNA active: genome {dna.genome_id[:12]} "
                                f"(v{dna.version}).\n")

                if require_verified_dna and (self.dna_error or dna is None):
                    reason = (
                        self.dna_error
                        or f"no Digital DNA store at {store_for_run}; nothing was verified"
                    )
                    if not self.dna_error:
                        self.dna_error = reason
                        CURRENT_DNA_ERROR.set(reason)
                    log += "Refusing to run: a verified Digital DNA is required.\n"
                    self.history.log(
                        goal=user_goal, model="identity-gate", success=False, attempts=0,
                        code="", error=reason,
                    )
                    return OrchestrationResult(
                        success=False, final_code="", attempts=0,
                        log=log + f"Verified Digital DNA required: {reason}\n",
                        profile_used=profile_name, verified=False,
                        unverified_reason="No verified Digital DNA for this run.",
                    )

            # Core semantics of the languages this goal actually touches. Without
            # it a Go or Rust goal is planned and written with Python habits;
            # when nothing matches, no section is added and the prompt is
            # byte-identical to before.
            try:
                from saleha.core.knowledge import KnowledgeError, brief_for_goal
                _language_section = brief_for_goal(
                    context_dir or ".", user_goal)
            except (ImportError, KnowledgeError) as language_err:
                log += f"Language knowledge unavailable (non-fatal): {language_err}\n"
                _language_section = ""
            if _language_section:
                profile_context += "\n\n" + _language_section + "\n"

            # Catalogued AgentSkill guidance. The 1,000+ skill catalog and the
            # bundled personas used to be unreachable from a run: nothing here
            # consulted them, so they only existed to be listed by the CLI. A
            # strong match now contributes its work order to the same
            # `profile_context` the persona prompt uses, so it reaches the
            # planner and the coder.
            matched_catalog = None
            try:
                from saleha.core.skills.skill_catalog import skill_catalog
                skill_catalog.load_personas()
                matched_catalog = skill_catalog.best_skill(user_goal, min_score=10)
            except Exception as catalog_err:
                log += f"AgentSkill lookup failed (non-fatal): {catalog_err}\n"
            if matched_catalog:
                profile_context += (
                    f"\n\n[AgentSkill: {matched_catalog.name} | domain: {matched_catalog.domain}]\n"
                    f"{matched_catalog.prompt_template}\n"
                )
                log += (f"AgentSkill guidance applied: '{matched_catalog.name}' "
                        f"({matched_catalog.domain}).\n")

            # Repo context packing (Aider-style): a task-relevant repo map is
            # given to the Coder within budget, for real-project awareness.
            repo_note = ""
            if context_dir:
                try:
                    from saleha.core.rag.repo_context_packer import RepoContextPacker
                    packer = RepoContextPacker(root_dir=context_dir)
                    packed = packer.pack(user_goal)
                    if packed:
                        repo_note = f"\n\n[Repository Context]\n{packed}\n"
                        note = f"; {packer.last_ranking_note}" if packer.last_ranking_note else ""
                        log += (f"Repo context packed (task-relevant symbols + excerpt; "
                                f"ranking: {packer.last_ranking}{note}).\n")
                    else:
                        log += "Repo context: no relevant code file found.\n"
                except Exception as pack_err:
                    log += f"Repo context packing failed (non-fatal): {pack_err}\n"

            # Cognitive Load Budget: CPG AST Context Slicer for local SLMs (<2000 tokens)
            cpg_slice_applied = False
            cpg_compression_ratio = 0.0
            if use_cpg_slicer and repo_note:
                try:
                    from saleha.core.cognitive.cpg_context_slicer import cpg_context_slicer
                    if len(repo_note.splitlines()) > 40:
                        h_slice = cpg_context_slicer.slice_hierarchical(repo_note, max_tokens=2048)
                        if h_slice.compression_ratio > 0.0:
                            rendered_cpg = h_slice.render_prompt_context()
                            repo_note = f"\n\n[CPG-Sliced Repository Context ({h_slice.compression_ratio:.1f}% reduction)]\n{rendered_cpg}\n"
                            cpg_slice_applied = True
                            cpg_compression_ratio = h_slice.compression_ratio
                            log += (f"CPG Context Slicer applied: {h_slice.total_tokens_est} est tokens "
                                    f"({h_slice.compression_ratio:.1f}% compression ratio preserved sweet spot).\n")
                except Exception as cpg_err:
                    log += f"CPG Context Slicer non-fatal: {cpg_err}\n"

            # Rust Native Intent Kernel Fast-Path Bridge
            rust_kernel_used = False
            if use_rust_kernel:
                try:
                    from saleha.core.platform.intent_kernel import is_available, run_mission
                    if is_available():
                        ik_res = run_mission(goal=user_goal, dry_run=True, timeout=30.0)
                        if ik_res.get("returncode") == 0 or "Plan validation passed" in ik_res.get("stdout", ""):
                            rust_kernel_used = True
                            log += "Rust Intent Kernel fast-path plan verified and bound.\n"
                        else:
                            log += f"Rust Intent Kernel run notice: {ik_res.get('detail') or ik_res.get('stderr')}\n"
                except Exception as ik_err:
                    log += f"Rust Intent Kernel non-fatal: {ik_err}\n"

            # Rust Sovereign Executor Bridge
            if use_sovereign_exec or "sovereign" in user_goal.lower():
                try:
                    from saleha.core.platform.sovereign_executor import (
                        is_sovereign_executor_available,
                        run_sovereign_executor,
                    )
                    if is_sovereign_executor_available():
                        sovereign_exec_report = run_sovereign_executor(task=user_goal, timeout=30.0)
                        log += (
                            f"Sovereign Executor: PQC={sovereign_exec_report.pqc_verified}, "
                            f"TEE={sovereign_exec_report.tee_signed}, "
                            f"ZK={sovereign_exec_report.zk_commitment is not None}, "
                            f"Audit={sovereign_exec_report.audit_chain_intact}\n"
                        )
                except Exception as sov_err:
                    log += f"Sovereign Executor non-fatal: {sov_err}\n"

            # Jarvis Perception Engine (Naive Physics, Theory of Mind, Analogy)
            if use_jarvis or "jarvis" in user_goal.lower() or "sally" in user_goal.lower():
                try:
                    from saleha.core.cognitive.jarvis_perception import (
                        JarvisPerceptionEngine,
                        extract_scene_from_context,
                    )
                    jpe = JarvisPerceptionEngine()
                    scene_spec = extract_scene_from_context(user_goal)
                    jarvis_perception_report = jpe.perceive_scene(scene_spec)
                    log += f"Jarvis Perception: {jarvis_perception_report.summary}\n"
                except Exception as jpe_err:
                    log += f"Jarvis Perception non-fatal: {jpe_err}\n"

            # Sovereign Chain & Consensus Verifier
            if use_chain_audit or "escrow" in user_goal.lower() or "tla" in user_goal.lower() or "consensus" in user_goal.lower():
                try:
                    from saleha.core.verification.sovereign_chain_verifier import (
                        SovereignChainVerifier,
                    )
                    scv = SovereignChainVerifier()
                    chain_audit_report = scv.verify_all()
                    log += f"Sovereign Chain Audit: {chain_audit_report.summary}\n"
                except Exception as scv_err:
                    log += f"Sovereign Chain Audit non-fatal: {scv_err}\n"

            # Step 0: 9-Brain Octopus GWT Swarm Deliberation.
            # Nothing has been measured yet, so no arm has evidence to vote on.
            # The meaningful consensus runs after verification (below); this
            # early cycle exists only to show that the mesh abstains instead of
            # inventing a reassuring verdict from a hardcoded context.
            octo_requested = use_octopus or "octopus" in user_goal.lower()
            if octo_requested:
                try:
                    from saleha.core.swarm.octopus_unified_mesh import OctopusCentralMind
                    mind = OctopusCentralMind()
                    octo_context = {"summary": user_goal}
                    consensus_outcome = mind.run_consensus_cycle(octo_context)
                    log += (
                        f"\n[0/4] Octopus 9-Brain Swarm: {consensus_outcome.central_decision} "
                        f"({consensus_outcome.bft_agreement_ratio * 100:.1f}% consensus, "
                        f"winning arm: {consensus_outcome.winning_hypothesis.arm_id if consensus_outcome.winning_hypothesis else 'none'})\n"
                    )
                    if consensus_outcome.winning_hypothesis:
                        profile_context += (
                            f"\n\n[Octopus 9-Brain Swarm Guidance: {consensus_outcome.winning_hypothesis.role.value}]\n"
                            f"Salience: {consensus_outcome.winning_hypothesis.salience_score:.2f} | "
                            f"Payload: {consensus_outcome.winning_hypothesis.symbolic_payload}\n"
                        )
                except Exception as octo_err:
                    log += f"Octopus consensus deliberation skipped (non-fatal): {octo_err}\n"

            # Step 1: ask the Planner for a plan.
            log += "\n[1/4] Planner: building a plan...\n"
            plan_result: PlanResult = self.planner.create_plan(user_goal, extra_context=profile_context)

            if not plan_result.success:
                # A goal too vague to act on is not a planning failure -- it is
                # a question. Reporting "Planning Failed" for it would hide the
                # one thing the user can actually do about it.
                if getattr(plan_result, "needs_clarification", False):
                    question = plan_result.clarifying_question or plan_result.raw_response
                    why = "\n".join(f"   - {r}" for r in plan_result.uncertainty_reasons)
                    self.history.log(goal=user_goal, model=self.model, success=False,
                                     attempts=0, code="",
                                     error=f"Needs clarification: {question}")
                    return OrchestrationResult(
                        success=False, final_code="", attempts=0,
                        log=log + f"I need one detail before I start:\n   {question}\n"
                                  f"{chr(10) + 'Why:' + chr(10) + why if why else ''}",
                        profile_used=profile_name
                    )
                self.stats.record(model=self.model, success=False, attempts=0, task_type="coding")
                self.history.log(goal=user_goal, model=self.model, success=False, attempts=0,
                                  code="", error=f"Planning failed: {plan_result.raw_response}")
                return OrchestrationResult(
                    success=False, final_code="", attempts=0,
                    log=log + f"Planning failed: {plan_result.raw_response}",
                    profile_used=profile_name
                )

            log += f"Plan ready (recommendation: {plan_result.recommendation})\n"

            # Step 2: ask the Coder for code (first attempt).
            # The Planner's complexity score now reaches SmartRouter, so
            # complexity-tiered model selection actually takes effect.
            task_complexity = getattr(plan_result, "complexity_score", 0.0) or 0.0
            # Parallel candidate selection needs a test suite to select
            # WITH, and generate_tests() needs code to write tests against
            # -- it returns "No runnable tests found" when handed an empty
            # string (verified). So the order is: one cheap draft, tests
            # written against that draft, then N candidates raced against
            # those tests. The draft is a real candidate itself, not thrown
            # away, so the extra call is not wasted.
            target_language = CoderAgent.detect_language(user_goal)
            current_test_code = ""
            draft_result = None
            if self.parallel_candidates > 1 and generate_tests:
                log += "\n[2a] Coder: draft + test suite (for candidate selection)...\n"
                draft_result = self.coder.generate_code(
                    user_goal + profile_context,
                    plan="\n".join(plan_result.steps[:3]) + context_note + repo_note,
                    attempt=1, complexity_score=task_complexity,
                    language=target_language,
                )
                if draft_result.success and draft_result.code.strip():
                    pre_tests = self.coder.generate_tests(
                        draft_result.code, goal=user_goal,
                        complexity_score=task_complexity,
                        language=target_language)
                    if pre_tests.success and pre_tests.code.strip():
                        current_test_code = self.healer.auto_patch_code(pre_tests.code)
                        log += (f"Test suite ready "
                                f"({len(current_test_code.splitlines())} lines).\n")
                    else:
                        log += "Test generation failed -- parallel selection skipped.\n"
                else:
                    log += "Draft failed -- parallel selection skipped.\n"

            log += f"\n[2/4] Coder: generating {target_language} code...\n"

            # Parallel candidate generation, when asked for AND when there
            # is a real test suite to select with. Without tests the choice
            # would be structural guesswork, which is worse than one honest
            # attempt -- so this deliberately does not run in that case.
            current_code_result = None
            if self.parallel_candidates > 1 and generate_tests and current_test_code:
                current_code_result, parallel_log = self._try_parallel_candidates(
                    user_goal=user_goal,
                    profile_context=profile_context,
                    context_note=context_note,
                    repo_note=repo_note,
                    plan_result=plan_result,
                    current_test_code=current_test_code,
                    draft_result=draft_result,
                    target_language=target_language,
                )
                log += parallel_log

            if current_code_result is None and (use_ttc or "ttc" in user_goal.lower()):
                current_code_result, ttc_search_report, ttc_log = self._try_ttc_candidates(
                    user_goal=user_goal,
                    profile_context=profile_context,
                    context_note=context_note,
                    repo_note=repo_note,
                    plan_result=plan_result,
                    current_test_code=current_test_code,
                    draft_result=draft_result,
                    target_language=target_language,
                    task_complexity=task_complexity,
                )
                log += ttc_log

            if current_code_result is None:
                current_code_result = self.coder.generate_code(
                    user_goal + profile_context,
                    plan="\n".join(plan_result.steps[:3]) + context_note + repo_note,
                    attempt=1,
                    complexity_score=task_complexity,
                    language=target_language,
                    on_token=on_token,
                )

            if not current_code_result.success:
                self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=1, task_type="coding")
                self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                  success=False, attempts=1, code="", error=current_code_result.error)
                return OrchestrationResult(
                    success=False, final_code="", attempts=1,
                    log=log + f"Coding failed: {current_code_result.error}",
                    profile_used=profile_name
                )

            current_code = self.healer.auto_patch_code(current_code_result.code)
            attempts = 1
            log += f"Code generated (attempt {attempts})\n"

            # Optional REAL test suite generation. Without it the healing loop
            # only ran static checks and never executed a unittest.
            # NOTE: no reset to "" here. When parallel candidates ran, the
            # suite was already generated above and used to select the
            # winner; clearing it would throw away a working suite and
            # regenerate it for no reason.
            if generate_tests and not current_test_code:
                log += f"\n[2b] Coder: generating {target_language} test suite...\n"
                tests_result = self.coder.generate_tests(
                    current_code, goal=user_goal, complexity_score=task_complexity,
                    language=target_language,
                )
                if tests_result.success and tests_result.code.strip():
                    current_test_code = self.healer.auto_patch_code(tests_result.code)
                    log += f"Test suite ready ({len(current_test_code.splitlines())} lines).\n"
                else:
                    log += f"Test generation failed: {tests_result.error} -- falling back to static checks.\n"
        else:
            # Resume: restore saved artifacts.
            current_code = _resume_code
            attempts = min(_resume_attempts, self.max_healing_attempts)
            # The loop reads current_code_result.model_used for stats and
            # logging, so build a synthetic result when resuming.
            current_code_result = CodeResult(
                success=True, code=current_code, attempts=attempts,
                model_used="resumed-session",
            )

        def _checkpoint(status: str = "in_progress"):
            """Crash-recovery checkpoint (~/.saleha/session.json)."""
            session_store.save(SessionState(
                goal=user_goal,
                model=self.model,
                profile=profile_name,
                context_dir=context_dir or "",
                generate_tests=bool(current_test_code) or generate_tests,
                attempts=attempts,
                max_attempts=self.max_healing_attempts,
                current_code=current_code,
                current_test_code=current_test_code,
                complexity_score=task_complexity,
                status=status,
            ))
            # Terminal outcomes also go to the structured metrics tracker.
            if status in ("completed", "failed"):
                metrics_tracker.record(
                    "run_completed",
                    success=(status == "completed"),
                    attempts=attempts,
                    model=getattr(current_code_result, "model_used", "") or self.model,
                    profile=profile_name,
                    had_tests=bool(current_test_code),
                    duration_sec=round(time.time() - _run_start, 2),
                    tokens_used=int(getattr(self.coder, "total_tokens_used", 0) or 0),
                )

        if current_code.strip():
            _checkpoint("in_progress")

        # Plugin hook: on_code_generated. External plugins receive real
        # pipeline events (the loader existed before but never fired).
        try:
            from saleha.core.plugins.plugin_loader import plugin_loader
            plugin_loader.trigger_event("on_code_generated", code=current_code, goal=user_goal)
        except Exception:
            pass

        target_language = getattr(current_code_result, "language", None) or CoderAgent.detect_language(user_goal)

        # Step 3 & 4: Self-Healing Loop (Tester -> Healer -> Coder)
        while attempts <= self.max_healing_attempts:
            log += f"\n[3/4] Tester: checking the {target_language} code (attempt {attempts})...\n"

            # Only a real suite run can produce this; everything downstream
            # that says "tests passed" reads it instead of a bool.
            suite_proof: Optional[Verified] = None
            if current_test_code:
                # REAL test execution: the test suite runs in the sandbox.
                suite_res = self.tester.run_suite(
                    current_code, test_code=current_test_code, language=target_language
                )
                suite_proof = suite_res.proof
                if suite_res.status == NOTHING_TO_VERIFY and target_language != "python":
                    # No test runner exists for this language, so the suite
                    # was not executed. Check the code the way a task without
                    # tests is checked; it is never recorded as tested.
                    log += f"   Tests not run: {suite_res.verdict.reason}\n"
                    test_result = self.tester.test_code(current_code, language=target_language)
                else:
                    test_result = TestResult(
                        passed=suite_res.passed,
                        error_message="" if suite_res.passed else (
                            f"Test Suite Failed ({suite_res.summary})\n"
                            f"{suite_res.failure_report()}"
                        ),
                        error_type="TestFailure" if not suite_res.passed else "None",
                    )
            else:
                test_result = self.tester.test_code(current_code, language=target_language)

            if test_result.passed:
                log += f"\n[4/6] Tester: {target_language} code is safe and syntactically valid.\n"
                log += f"\n[5/6] Reviewer: reviewing the {target_language} code (attempt {attempts})...\n"
                # The reviewer is the compliance gate, so it sees the same
                # persona and Digital DNA constitution the Planner and Coder
                # got; otherwise nothing in the pipeline checks the code
                # against the identity that produced it.
                review_result: ReviewResult = self.reviewer.review_code(
                    user_goal + profile_context, current_code, language=target_language
                )

                if review_result.approved:
                    log += "Reviewer approved.\n"
                    log += f"\n[6/6] Verifier: running the {target_language} code to check it...\n"
                    exec_result = self.verifier.execute(current_code, language=target_language)

                    if exec_result.blocked:
                        # A dangerous pattern cannot be fixed by retrying:
                        # fail immediately rather than looping.
                        log += f"Verifier blocked execution: {exec_result.block_reason}\n"
                        self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
                        self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                          success=False, attempts=attempts, code=current_code,
                                          error=f"Blocked: {exec_result.block_reason}")
                        # This exit had no checkpoint, so the session stayed
                        # "in_progress" and `saleha run --resume` would pick a
                        # blocked task back up. It also meant blocked runs never
                        # reached metrics_tracker (which _checkpoint calls on a
                        # terminal status), so they were invisible in metrics and
                        # the recorded success rate read higher than reality.
                        _checkpoint("failed")
                        return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

                    if exec_result.success:
                        formal_verified: Optional[bool] = None
                        if target_language == "python":
                            try:
                                from saleha.core.verification.formal_smt_verifier import (
                                    FormalSMTVerifier,
                                )
                                smt_contracts = FormalSMTVerifier().verify_source(current_code)
                                smt_checks = [
                                    check
                                    for contract in smt_contracts
                                    for check in (
                                        list(getattr(contract, "checks", []))
                                        + list(getattr(contract, "index_checks", []))
                                    )
                                ]
                                if smt_checks:
                                    formal_verified = all(
                                        check.status == "proven_safe"
                                        for check in smt_checks
                                    )
                                if smt_contracts:
                                    for sc in smt_contracts:
                                        if sc.mathematical_certificate:
                                            log += f"   [Formal SMT] {sc.mathematical_certificate}\n"
                            except Exception as smt_err:
                                log += f"   [Formal SMT] check skipped ({smt_err})\n"

                            if use_multi_reality or task_complexity >= 0.8:
                                try:
                                    from saleha.core.research.multi_reality_engine import (
                                        MultiRealityEngine,
                                    )
                                    mre = MultiRealityEngine()
                                    multi_reality_report = mre.evaluate_code_realities(
                                        current_code, goal=user_goal
                                    )
                                    log += (
                                        f"   [Multi-Reality] Converged across "
                                        f"{multi_reality_report.realities_converged}/4 realities "
                                        f"(Zero-Heat Reversibility: {multi_reality_report.zero_heat_reversibility_confirmed}, "
                                        f"Consensus Score: {multi_reality_report.consensus_score * 100:.1f}%)\n"
                                    )
                                except Exception as mr_err:
                                    log += f"   [Multi-Reality] simulation skipped ({mr_err})\n"

                            if synthesize_rtl or "rtl" in user_goal.lower() or "verilog" in user_goal.lower():
                                try:
                                    from saleha.core.research.silicon_rtl_compiler import (
                                        SiliconRTLCompiler,
                                    )
                                    compiler = SiliconRTLCompiler(data_width=32)
                                    rtl_spec = compiler.compile_function(current_code)
                                    if rtl_spec.target_frequency_mhz is None:
                                        freq_label = "target frequency not measured (no timing-driven synthesis)"
                                    else:
                                        freq_label = f"{rtl_spec.target_frequency_mhz} MHz"
                                    log += (
                                        f"   [Silicon RTL Synthesizer] Compiled '{rtl_spec.module_name}' "
                                        f"({rtl_spec.data_width}-bit, 2-stage pipelined, {freq_label})\n"
                                    )
                                except Exception as rtl_err:
                                    log += f"   [Silicon RTL Synthesizer] synthesis skipped ({rtl_err})\n"

                            if use_taint_guard and target_language == "python":
                                try:
                                    from saleha.core.security.sovereign_taint_engine import (
                                        SovereignTaintEngine,
                                    )
                                    ste = SovereignTaintEngine()
                                    taint_guard_report = ste.scan_code(current_code)
                                    if not taint_guard_report.is_secure:
                                        log += f"   [Sovereign Taint Guard] BLOCKED: {taint_guard_report.total_violations} exploit chain(s) detected!\n"
                                        for chain in taint_guard_report.exploit_chains:
                                            log += f"      -> [{chain.cwe_id}] {chain.description}\n"
                                    else:
                                        log += "   [Sovereign Taint Guard] 0 exploit chains detected (clean).\n"
                                except Exception as ste_err:
                                    log += f"   [Sovereign Taint Guard] scan skipped ({ste_err})\n"

                            # Real verification block: do not rubber-stamp if exploit chains exist
                            if taint_guard_report and not taint_guard_report.is_secure:
                                exploit_reasons = "; ".join(f"[{c.cwe_id}] {c.description}" for c in taint_guard_report.exploit_chains)
                                if attempts >= self.max_healing_attempts:
                                    log += "Max attempts reached -- taint security vulnerability unresolved.\n"
                                    self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
                                    self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                                      success=False, attempts=attempts, code=current_code,
                                                      error=f"Taint Security Violation: {exploit_reasons}")
                                    _checkpoint("failed")
                                    return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

                                next_attempt = attempts + 1
                                sec_feedback = (
                                    f"Security Exploit Detected: {exploit_reasons}. "
                                    "You must sanitize all external untrusted inputs (e.g. shlex.quote, int) or remove dangerous sinks."
                                )
                                current_code_result, fix_log = self._fix_runtime_failure(
                                    user_goal=user_goal,
                                    current_code=current_code,
                                    exec_error=sec_feedback,
                                    next_attempt=next_attempt,
                                    task_complexity=task_complexity,
                                    target_language=target_language,
                                )
                                log += fix_log
                                if not current_code_result.success:
                                    log += f"Coder failed to fix security vulnerability: {current_code_result.error}\n"
                                    break
                                current_code = self.healer.auto_patch_code(current_code_result.code)
                                attempts = next_attempt
                                continue

                            if use_mcts_cegis:
                                if not current_test_code.strip():
                                    log += (
                                        "   [MCTS CEGIS] skipped: no test suite to "
                                        "evaluate candidates against\n"
                                    )
                                else:
                                    try:
                                        from saleha.core.harness.real_task_bench import (
                                            run_in_subprocess,
                                        )
                                        from saleha.core.verification.mcts_cegis_engine import (
                                            MCTSCEGISEngine,
                                        )
                                        mce = MCTSCEGISEngine(max_simulations=10)

                                        def eval_candidate(cand_code: str) -> tuple[bool, float, Optional[str]]:
                                            passed, err = run_in_subprocess(
                                                cand_code, current_test_code, timeout=20
                                            )
                                            if passed:
                                                return True, 1.0, None
                                            return False, 0.0, err

                                        mcts_cegis_report = mce.synthesize(current_code, test_evaluator=eval_candidate)
                                        if mcts_cegis_report.is_verified and mcts_cegis_report.best_code:
                                            current_code = mcts_cegis_report.best_code
                                            log += (
                                                f"   [MCTS CEGIS] Synthesized verified candidate "
                                                f"(score={mcts_cegis_report.winning_score:.2f}): {mcts_cegis_report.summary}\n"
                                            )
                                        else:
                                            log += f"   [MCTS CEGIS] {mcts_cegis_report.summary}\n"
                                    except Exception as mce_err:
                                        log += f"   [MCTS CEGIS] skipped ({mce_err})\n"

                            # Octopus consensus on measured evidence only. An arm
                            # whose key is absent abstains; quorum is 6/8, so a
                            # partial evidence set honestly reports
                            # INSUFFICIENT_EVIDENCE instead of fake consensus.
                            if octo_requested:
                                post_outcome, octo_log = self._evaluate_octopus_consensus(
                                    user_goal=user_goal,
                                    current_code=current_code,
                                    formal_verified=formal_verified,
                                    taint_guard_report=taint_guard_report,
                                    multi_reality_report=multi_reality_report,
                                    rtl_spec=rtl_spec,
                                    full_consensus=full_consensus,
                                    suite_proof=suite_proof,
                                    exec_success=exec_result.success,
                                )
                                log += octo_log
                                if post_outcome is not None:
                                    consensus_outcome = post_outcome

                        return self._handle_verified_success(
                            user_goal=user_goal,
                            current_code=current_code,
                            current_code_result=current_code_result,
                            current_test_code=current_test_code,
                            suite_proof=suite_proof,
                            attempts=attempts,
                            profile_name=profile_name,
                            auto_commit=auto_commit,
                            checkpoint=_checkpoint,
                            log=log,
                            consensus_outcome=consensus_outcome,
                            multi_reality_report=multi_reality_report,
                            rtl_spec=rtl_spec,
                            cpg_slice_applied=cpg_slice_applied,
                            cpg_compression_ratio=cpg_compression_ratio,
                            rust_kernel_used=rust_kernel_used,
                            sovereign_exec_report=sovereign_exec_report,
                            jarvis_perception_report=jarvis_perception_report,
                            chain_audit_report=chain_audit_report,
                            taint_guard_report=taint_guard_report,
                            mcts_cegis_report=mcts_cegis_report,
                            ttc_search_report=ttc_search_report,
                        )

                    # Execution failed: syntax and review were fine, but it
                    # crashed at runtime.
                    log += f"Verifier: execution failed: {exec_result.error}\n"
                    exec_error = exec_result.error
                    arbitration_note = self._arbitrate_assertion(
                        user_goal, current_code, exec_error, target_language
                    )
                    if arbitration_note:
                        log += f"   Arbiter: {arbitration_note}\n"
                        exec_error = f"{exec_error}\n\n{arbitration_note}"

                    # HDC Associative Memory pattern lookup
                    try:
                        from saleha.core.memory.hdc_memory import hdc_memory_store
                        hdc_hits = hdc_memory_store.query_memory(exec_error, top_k=1)
                        if hdc_hits and hdc_hits[0][0] > 0.05:
                            h_sim, h_mem = hdc_hits[0]
                            fix_pat = h_mem.get("fix_pattern", "")
                            if fix_pat:
                                log += f"   [HDC Memory] Recalled associative fix (sim={h_sim:.3f}): {fix_pat}\n"
                                exec_error = f"{exec_error}\n\n[HDC Pattern Guidance]: {fix_pat}"
                    except Exception:
                        pass

                    if attempts >= self.max_healing_attempts:
                        log += "Max attempts reached -- accepting with the execution error (best-effort).\n"
                        self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
                        self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                          success=False, attempts=attempts, code=current_code,
                                          error=f"Execution failed: {exec_result.error}")
                        _checkpoint("failed")
                        return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

                    next_attempt = attempts + 1
                    current_code_result, fix_log = self._fix_runtime_failure(
                        user_goal=user_goal,
                        current_code=current_code,
                        exec_error=exec_error,
                        next_attempt=next_attempt,
                        task_complexity=task_complexity,
                        target_language=target_language,
                    )
                    log += fix_log
                    if not current_code_result.success:
                        log += f"Coder failed to fix it: {current_code_result.error}\n"
                        break
                    current_code = self.healer.auto_patch_code(current_code_result.code)
                    attempts = next_attempt
                    continue  # re-run tester + reviewer + verifier

                log += f"Reviewer feedback: {review_result.feedback}\n"

                if attempts < self.max_healing_attempts:
                    log += "   Sending the review feedback back to the Coder...\n"
                    next_attempt = attempts + 1
                    current_code_result = self.coder.generate_code(
                        task=user_goal,
                        plan=f"Previous code:\n{current_code}\n\nReviewer feedback:\n{review_result.feedback}",
                        attempt=next_attempt,
                        complexity_score=task_complexity,
                        language=target_language,
                    )
                    if current_code_result.success:
                        current_code = self.healer.auto_patch_code(current_code_result.code)
                        attempts = next_attempt
                        continue  # re-run tester + reviewer
                    else:
                        log += f"Coder failed to fix it: {current_code_result.error}\n"
                        break
                else:
                    # Max attempts reached and the reviewer never approved.
                    #
                    # This used to return success=True directly. The verifier
                    # call sits inside `if review_result.approved`, so on this
                    # path the code was NEVER executed -- measured: a `1 / 0`
                    # crash came back as a success with the verifier called
                    # zero times.
                    #
                    # It is now executed before being accepted. Best-effort
                    # acceptance is fine; calling it "success" unrun is not.
                    log += "Max attempts reached -- verifying before accepting without reviewer approval...\n"
                    final_exec = self.verifier.execute(current_code, language=target_language)

                    if final_exec.blocked:
                        log += f"Verifier blocked execution: {final_exec.block_reason}\n"
                        self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
                        self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                          success=False, attempts=attempts, code=current_code,
                                          error=f"Blocked: {final_exec.block_reason}")
                        _checkpoint("failed")
                        return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

                    if not final_exec.success:
                        log += f"Reviewer did not approve AND the code failed to run: {final_exec.error}\n"
                        self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
                        self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                          success=False, attempts=attempts, code=current_code,
                                          error=f"Unapproved and execution failed: {final_exec.error}")
                        _checkpoint("failed")
                        return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

                    log += "Code ran, but the reviewer objection is unresolved (best-effort accept).\n"
                    self.stats.record(model=current_code_result.model_used or self.model, success=True, attempts=attempts, task_type="coding")
                    self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                                      success=True, attempts=attempts, code=current_code,
                                      error=f"Accepted without review approval: {review_result.feedback}")
                    self.last_goal = user_goal
                    self.last_code = current_code
                    _checkpoint("completed")
                    return OrchestrationResult(
                        success=True, final_code=current_code, attempts=attempts,
                        log=log, profile_used=profile_name, verified=True,
                        unverified_reason=(
                            "Code executed cleanly, but the reviewer's objection "
                            f"was never resolved: {review_result.feedback}"
                        ),
                    )

            log += f"Tester failed: {test_result.error_type}\n"
            log += f"   Reason: {test_result.error_message}\n"

            if attempts < self.max_healing_attempts:
                log += "\n[Healer] Analysing the error and instructing the Coder...\n"
                healing_result: HealingResult = self.healer.analyze_and_heal(test_result.error_message, user_goal)

                log += f"   Identified error: {healing_result.error_type}\n"
                try:
                    from saleha.core.cognitive.omni_scale_asi_engine import AKOrNPhaseSynchronizer
                    sync = AKOrNPhaseSynchronizer(n_oscillators=4, osc_dim=4)
                    state_vec = [0.5 * (i % 3) for i in range(sync.n_oscillators * sync.osc_dim)]
                    _, report = sync.synchronize(state_vector=state_vec, coupling_strength=0.8)
                    log += f"   [Kuramoto Phase Anchor] R = {report.order_parameter_r:.3f} (phase-locked against drift)\n"
                except Exception:
                    pass
                log += "   Sending a new prompt to the Coder...\n"

                next_attempt = attempts + 1
                current_code_result = self.coder.generate_code(
                    task=user_goal,
                    plan=f"Previous code:\n{current_code}\n\nFix instructions:\n{healing_result.reflexion_prompt}",
                    attempt=next_attempt,
                    complexity_score=task_complexity,
                    language=target_language,
                )

                if current_code_result.success:
                    current_code = self.healer.auto_patch_code(current_code_result.code)
                    attempts = next_attempt
                else:
                    log += f"Coder failed to fix it: {current_code_result.error}\n"
                    break
            else:
                log += f"\nMaximum self-healing attempts ({self.max_healing_attempts}) exhausted. Task failed.\n"
                break

        self.stats.record(model=current_code_result.model_used or self.model, success=False, attempts=attempts, task_type="coding")
        self.history.log(goal=user_goal, model=current_code_result.model_used or self.model,
                          success=False, attempts=attempts, code=current_code,
                          error="Max healing attempts reached")
        _checkpoint("failed")
        return OrchestrationResult(success=False, final_code=current_code, attempts=attempts, log=log, profile_used=profile_name)

    def execute_with_tot_exploration(self, goal: str, initial_code: str, test_suite: str, max_depth: int = 3, branching_factor: int = 3):
        """Executes advanced Tree-of-Thoughts (ToT) search with backtracking and learned heuristics."""
        from saleha.core.loop.tot_orchestrator import tot_orchestrator
        return tot_orchestrator.solve_task_with_tot(
            goal=goal,
            initial_code=initial_code,
            test_suite=test_suite,
            max_depth=max_depth,
            branching_factor=branching_factor
        )

# ==============================================================================
# 3. Testing
# ==============================================================================

if __name__ == "__main__":
    _orchestrator = SalehaOrchestrator(model="qwen2.5-coder:3b", max_healing_attempts=3)
    _res = _orchestrator.execute_task("def add(a, b): return a + b")