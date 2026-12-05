"""v1.1 Agentic Loop tests -- scripted fake agents (deterministic)."""
import json
import os
import sys
import tempfile
import time
import unittest
from typing import Any, Optional
from unittest.mock import patch

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import (
    MAX_FILE_READ_CHARS,
    MAX_OBSERVATION_CHARS,
    AgentLoop,
    LoopResult,
)


class ScriptedAgent:
    """Returns the next scripted response on each think() call."""

    def __init__(self, responses: list) -> None:
        self.responses = list(responses)
        self.prompts: list = []
        self.disable_reasoning_calls: list = []

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Optional[str] = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> AgentResponse:
        self.prompts.append(prompt)
        self.disable_reasoning_calls.append(disable_reasoning)
        if isinstance(self.responses[0], Exception):
            raise self.responses.pop(0)
        content = self.responses.pop(0)
        return AgentResponse(success=True, content=content)


def _tool_call(__tool_name: str, **args: Any) -> str:
    return f'```tool_call\n{{"tool": "{__tool_name}", "args": {json.dumps(args)}}}\n```'


def _finish(summary: str = "done") -> str:
    return f'```json\n{{"finish": "{summary}"}}\n```'


class AgentLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        with open(os.path.join(self.root, "app.py"), "w") as f:
            f.write("def charge(amount):\n    return amount * 2\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_read_then_finish_success(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="app.py"),
            _finish("found charge function"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("understand billing")
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "found charge function")
        self.assertEqual(res.steps[0].action, "read_file")
        self.assertIn("def charge", res.steps[0].observation)

    def test_run_code_observation(self) -> None:
        agent = ScriptedAgent([
            _tool_call("run_code", code="print(6*7)"),
            _finish("computed"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("compute answer")
        self.assertTrue(res.success)
        self.assertIn("42", res.steps[0].observation)
        self.assertIn("exit=0", res.steps[0].observation)

    def test_search_repo_finds_match(self) -> None:
        agent = ScriptedAgent([
            _tool_call("search_repo", pattern="charge"),
            _finish("located"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("find charge")
        obs = res.steps[0].observation
        self.assertIn("app.py:1", obs)

    def test_max_steps_exhaustion_fails(self) -> None:
        agent = ScriptedAgent([_tool_call("list_dir", path=".")] * 5)
        res = AgentLoop(agent=agent, root_dir=self.root, max_steps=3).run("loop forever")
        self.assertFalse(res.success)
        self.assertIn("max_steps", res.error)
        self.assertEqual(len(res.steps), 3)

    def test_path_traversal_blocked(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="../../etc/passwd"),
            _finish("tried"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("escape")
        self.assertIn("no such file", res.steps[0].observation)

    def test_finish_is_not_offered_before_the_minimum_action_count(self) -> None:
        """Measured against a real repo bug: given a repair goal,
        qwen2.5-coder:3b emits finish() with a prose diagnosis on its very
        first turn, 100% of trials -- even when the prompt explicitly warns
        "finish() is not available until you have called patch_file". A
        text warning did not stop it; removing the finish option from the
        prompt outright did (probed directly: the identical goal, no
        finish() offered at all, got a correct tool call on turn one).
        The first prompt (successful_actions=0 < min_actions_before_finish)
        must not mention finish() as an option. (allow_write left at its
        default False here -- with it on, for a repair goal, a different,
        stricter rule applies; see the mutation-gated test below.)"""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("done"),
        ])
        AgentLoop(agent=agent, root_dir=self.root,
                 min_actions_before_finish=1, max_steps=2).run("fix the bug")
        self.assertNotIn('"finish"', agent.prompts[0])
        self.assertIn("no finish() action available", agent.prompts[0])
        # Once the minimum is met, the next prompt must offer it again.
        self.assertIn('"finish"', agent.prompts[1])

    def test_repair_goal_keeps_finish_hidden_until_a_mutation_is_attempted(self) -> None:
        """Measured live (pass 94): one successful list_dir re-armed
        finish() after a single step under the plain successful_actions
        count, and qwen2.5-coder:3b reached for it again immediately
        instead of continuing to patch_file -- min_actions_before_finish=1
        was satisfied by an action that cannot possibly fix anything. For
        a repair goal with allow_write on, "the minimum" must mean an
        attempted edit, not just any successful read."""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("done"),
            _finish("done again"),
        ])
        AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                 min_actions_before_finish=1, max_steps=3).run(
            "fix the bug in charge()")
        # list_dir succeeded, but it is not a mutation attempt -- finish()
        # must stay hidden across every prompt that follows it too.
        self.assertNotIn('"finish"', agent.prompts[0])
        self.assertNotIn('"finish"', agent.prompts[1])
        self.assertNotIn('"finish"', agent.prompts[2])

    def test_finish_is_offered_immediately_when_the_minimum_is_zero(self) -> None:
        """A caller that explicitly sets min_actions_before_finish=0 (an
        investigative run with no mandatory tool use) must see finish()
        from the very first prompt -- the gate above must not apply when
        there is nothing to wait for."""
        agent = ScriptedAgent([_finish("done")])
        AgentLoop(agent=agent, root_dir=self.root,
                 min_actions_before_finish=0, max_steps=1).run("look around")
        self.assertIn('"finish"', agent.prompts[0])

    def test_missing_file_names_a_next_action(self) -> None:
        """Measured against a real repo bug: the model guessed
        "utils/super_len.py" (function name, wrong directory) after already
        learning the real path via search_repo two turns earlier -- the old
        bare "no such file" message gave it nothing to connect the two."""
        agent = ScriptedAgent([
            _tool_call("read_file", path="utils/super_len.py"),
            _finish("gave up"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("find the bug")
        self.assertIn("no such file", res.steps[0].observation)
        self.assertIn("DO THIS NEXT", res.steps[0].observation)
        self.assertIn("search_repo", res.steps[0].observation)

    def test_unknown_tool_reported(self) -> None:
        # A third reply is needed because an unknown tool is a FAILED call and
        # no longer satisfies min_actions_before_finish -- the loop rejects the
        # finish and asks again, which is the intended behaviour.
        agent = ScriptedAgent([
            _tool_call("delete_everything"),
            _tool_call("read_file", path="app.py"),
            _finish("ok"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("chaos")
        self.assertIn("unknown tool", res.steps[0].observation)

    def test_failed_call_does_not_license_finish(self) -> None:
        # Measured against a real repo bug: find_symbols crashed with "bad
        # args", the model called finish() next turn, and the run reported
        # success -- because min_actions_before_finish counted appended steps
        # and a crashed call still appends. A call that errored proves nothing.
        agent = ScriptedAgent([
            _tool_call("find_symbols", file_path="app.py"),   # wrong arg name
            _finish("done"),
            _tool_call("read_file", path="app.py"),           # a real action
            _finish("now genuinely done"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("fix it")
        self.assertIn("bad args for find_symbols", res.steps[0].observation)
        # The rejection must name the correct arguments, not just complain.
        rejected = [s for s in res.steps if s.action == "read_file"]
        self.assertTrue(rejected, "the loop never recovered to a real call")
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "now genuinely done")

    def test_all_patches_failed_cannot_be_reported_as_done(self) -> None:
        # Measured against a real requests bug: patch_file returned "Could not
        # match search block", the next turn claimed "the patch was applied
        # successfully", and the CLI printed a green tick over an unchanged
        # file. Reads succeeding is not evidence that a write happened.
        agent = ScriptedAgent([
            _tool_call("read_file", path="app.py"),
            _tool_call("patch_file", path="app.py",
                       search="text that is not in the file", replace="x"),
            _finish("the patch was applied successfully"),
            # The loop rejects that finish; the model repeating the claim must
            # not get it accepted either.
            _finish("the patch was applied successfully"),
            _finish("the patch was applied successfully"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                         max_steps=5)
        with patch_gate(approve_result=True):
            res = loop.run("fix the bug")
        self.assertFalse(res.success,
                         "a run whose every patch failed must not report success")
        self.assertIn("patch failed", res.steps[1].observation)

    def test_successful_patch_still_finishes(self) -> None:
        # The guard above must not break the honest path.
        agent = ScriptedAgent([
            _tool_call("patch_file", path="app.py",
                       search="amount * 2", replace="amount * 10"),
            _finish("patched"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
        with patch_gate(approve_result=True):
            res = loop.run("patch charge")
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "patched")

    def test_timeout_is_honoured_and_reported(self) -> None:
        # `saleha agent` never passed timeout_sec, so every run silently took
        # the 300s default however large --max-steps was. A qwen3:8b control
        # run against a real repo bug was killed at step 5 by that ceiling
        # while still making genuine progress, so the experiment measured a
        # hardcoded limit rather than the model. This asserts the budget is
        # real and that exhausting it is reported honestly, not as success.
        agent = ScriptedAgent([_tool_call("list_dir", path=".")] * 6)
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=6,
                         timeout_sec=0.0)
        res = loop.run("take too long")
        self.assertFalse(res.success)
        self.assertIn("timed out", res.error)

    def test_a_zero_budget_times_out_even_when_the_clock_has_not_moved(self) -> None:
        # Windows CI, Python 3.12: time.time() ticks every ~15.6ms, six fast
        # steps read an elapsed 0.0, and `0.0 > 0.0` let a zero budget run them
        # all -- "max_steps (6) exhausted" instead of a timeout. A clock that
        # does not move makes that case happen every time.
        agent = ScriptedAgent([_tool_call("list_dir", path=".")] * 6)
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=6,
                         timeout_sec=0.0)
        with patch("saleha.core.loop.agentic_loop.time.time", return_value=1_000_000.0):
            res = loop.run("take too long")
        self.assertFalse(res.success)
        self.assertIn("timed out", res.error)

    def test_cli_agent_passes_timeout_through(self) -> None:
        # The parameter existed on AgentLoop and was simply never handed over
        # by the CLI -- a silent gap no test could see. This fails if the
        # argument is dropped again.
        import inspect

        from saleha.cli.commands import core_agentic

        # `agent` is a Click Command, not a function -- inspect needs the
        # underlying callback, which Click types as Optional.
        callback = core_agentic.agent.callback
        self.assertIsNotNone(callback, "saleha agent has no callback")
        assert callback is not None
        src = inspect.getsource(callback)
        self.assertIn("timeout_sec=", src)
        params = inspect.signature(callback).parameters
        self.assertIn("timeout", params)

    def test_unclosed_reasoning_tag_does_not_destroy_the_tool_call(self) -> None:
        # Measured: an unclosed <think> made strip_reasoning delete to
        # end-of-string, taking a perfectly valid tool_call with it, so the
        # loop saw an empty reply and burned a parse-retry. A reasoning model
        # that omits the closer is a normal occurrence, not an error.
        from saleha.core.loop.structured_reasoner import StructuredReasoner

        call = ('```tool_call\n{"tool": "read_file", "args": '
                '{"path": "x.py", "start_line": 160, "end_line": 228}}\n```')
        for opener in ("<think>", "<THINKING>", "<scratchpad>"):
            raw = f"{opener}reasoning that never closes\n{call}"
            clean = StructuredReasoner.strip_reasoning(raw)
            parsed = AgentLoop._parse_call(clean)
            self.assertIsNotNone(
                parsed, f"{opener} destroyed the tool_call: clean={clean!r}")
            self.assertEqual(parsed[0], "read_file")
            self.assertEqual(parsed[1]["start_line"], 160)
            # The reasoning trace itself must still be gone -- leaving it in
            # is what produced a SyntaxError in an earlier pass.
            self.assertNotIn("never closes", clean)

    def test_closed_reasoning_tag_still_strips_and_keeps_the_call(self) -> None:
        from saleha.core.loop.structured_reasoner import StructuredReasoner

        raw = ('<think>short thought</think>\n'
               '```tool_call\n{"tool": "list_dir", "args": {"path": "."}}\n```')
        clean = StructuredReasoner.strip_reasoning(raw)
        self.assertNotIn("short thought", clean)
        self.assertEqual(AgentLoop._parse_call(clean),
                         ("list_dir", {"path": "."}))

    def test_patch_call_with_literal_newlines_in_search_parses(self) -> None:
        # Measured against a real repo bug: a patch_file call whose `search`
        # value spanned several source lines was rejected outright, because
        # json.loads forbids a literal newline inside a string -- and writing
        # the lines verbatim is the natural thing for a model to do when it is
        # copying them out of the file it just read. One wasted step.
        raw = ('```tool_call\n'
               '{"tool": "patch_file", "args": {"path": "utils.py", "search": "'
               'if total_length is None:\n'
               '        total_length = 0\n'
               '", "replace": "pass"}}\n'
               '```')
        parsed = AgentLoop._parse_call(raw)
        self.assertIsNotNone(parsed, "literal newlines in search still reject")
        assert parsed is not None
        self.assertEqual(parsed[0], "patch_file")
        self.assertIn("total_length = 0", parsed[1]["search"])
        self.assertIn("\n", parsed[1]["search"])

    def test_well_formed_payload_is_not_reinterpreted(self) -> None:
        # Strict parsing runs first, so an already-escaped payload must come
        # through byte-identical rather than through the lenient path.
        raw = ('```tool_call\n'
               '{"tool": "patch_file", "args": {"path": "u.py", '
               '"search": "a\\nb", "replace": "c"}}\n'
               '```')
        parsed = AgentLoop._parse_call(raw)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed[1]["search"], "a\nb")

    def test_parser_accepts_the_shapes_models_actually_emit(self) -> None:
        # All of these were probed against the real parser; they are pinned so
        # a future regex change cannot silently start rejecting one.
        shapes = {
            "single line no newline":
                '```tool_call {"tool": "read_file", "args": {"path": "x.py"}} ```',
            "canonical":
                '```tool_call\n{"tool": "read_file", "args": {"path": "x.py"}}\n```',
            "bare json":
                '{"tool": "read_file", "args": {"path": "x.py"}}',
            "prose then bare json":
                'I will read it.\n{"tool": "read_file", "args": {"path": "x.py"}}',
            "nested braces in a value":
                '```tool_call\n{"tool": "patch_file", "args": {"path": "u.py", '
                '"search": "d = {\'a\': 1}", "replace": "d = {}"}}\n```',
            "block then trailing prose":
                '```tool_call\n{"tool": "read_file", "args": {"path": "x.py"}}\n```\n'
                'Then I will inspect it.',
        }
        for label, raw in shapes.items():
            with self.subTest(shape=label):
                self.assertIsNotNone(AgentLoop._parse_call(raw), label)

    def test_no_observation_ever_embeds_a_live_tool_call_fence(self) -> None:
        """A contract, because "remember next time" is not a mechanism.

        Measured: an observation carrying a real ```tool_call block made
        qwen3:8b spend 334.7s and return ZERO characters; the same guidance in
        prose got a correct parsed call in 42.4s. A model told to reply with
        exactly one such block, handed a prompt already containing one,
        produces nothing. Only the SYSTEM PROMPT may show the fence -- it
        defines the format; observations must describe calls in prose.
        """
        import inspect

        from saleha.core.loop import agentic_loop as mod

        src = inspect.getsource(mod)
        # Strip the system prompt, which legitimately shows the format.
        without_prompt = src.replace(AgentLoop.SYSTEM_PROMPT, "")
        # The remaining source must not build a fence inside any string it
        # hands back to the model as an observation or rejection.
        self.assertNotIn('```tool_call\\n{"tool"', without_prompt)
        self.assertNotIn("```tool_call\\n{{\"tool\"", without_prompt)

        for hint in mod._NEXT_ACTION_HINT.values():
            self.assertNotIn("```", hint, f"live fence in hint: {hint!r}")

    def test_tool_observations_are_fence_free_on_real_files(self) -> None:
        agent = ScriptedAgent([_finish("x")])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        big = os.path.join(self.root, "big.py")
        with open(big, "w", encoding="utf-8") as fh:
            fh.write("def a():\n    return 1\n" * 400)
        for observation in (
            loop._tool_read_file("big.py"),
            loop._tool_get_file_outline("big.py"),
            loop._tool_find_symbols("a"),
        ):
            self.assertNotIn("```tool_call", observation)

    def test_qwen3_real_reply_shapes_all_parse(self) -> None:
        """The four shapes qwen3:8b actually emitted, copied byte-for-byte.

        Measured before fixing: only the YAML one failed. JSON inside a
        ```python fence already parsed via the embedded-object scan, and
        name/arguments were already accepted -- my first diagnosis blamed the
        fence language and the key names, and measurement disproved both.
        """
        shapes = {
            "YAML inside a ```python fence": (
                '```python\n'
                'tool_call:\n'
                '  name: read_file\n'
                '  arguments: {"path": "src/requests/utils.py"}\n'
                '```'
            ),
            "JSON inside a ```python fence": (
                '```python\ntool_call\n{\n  "name": "read_file",\n'
                '  "arguments": {\n    "path": "src/requests/utils.py"\n  }\n}\n```'
            ),
            "same JSON, canonical fence": (
                '```tool_call\n{"name": "read_file", "arguments": '
                '{"path": "src/requests/utils.py"}}\n```'
            ),
            "same JSON, no fence": (
                '{"name": "read_file", "arguments": '
                '{"path": "src/requests/utils.py"}}'
            ),
        }
        for label, raw in shapes.items():
            with self.subTest(shape=label):
                parsed = AgentLoop._parse_call(raw)
                self.assertIsNotNone(parsed, f"rejected: {label}")
                self.assertEqual(parsed[0], "read_file")
                self.assertEqual(parsed[1]["path"], "src/requests/utils.py")

    def test_yaml_tool_call_without_arguments_still_names_the_tool(self) -> None:
        raw = '```python\ntool_call:\n  name: list_dir\n```'
        parsed = AgentLoop._parse_call(raw)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed[0], "list_dir")
        self.assertEqual(parsed[1], {})

    def test_read_file_line_range_returns_numbered_lines(self) -> None:
        agent = ScriptedAgent([_finish("x")])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        out = loop._tool_read_file("app.py", start_line=1, end_line=2)
        self.assertIn("1: ", out)
        self.assertNotIn("3: ", out)

    def test_read_file_rejects_non_numeric_range(self) -> None:
        agent = ScriptedAgent([_finish("x")])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        out = loop._tool_read_file("app.py", start_line="abc")
        self.assertIn("must be integers", out)

    def test_bad_args_observation_names_the_correct_arguments(self) -> None:
        agent = ScriptedAgent([
            _tool_call("find_symbols", file_path="app.py"),
            _tool_call("read_file", path="app.py"),
            _finish("ok"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("investigate")
        self.assertIn("symbol_name", res.steps[0].observation)

    def test_prompt_advertises_real_argument_names(self) -> None:
        # The prompt used to list bare tool names, so the model guessed args.
        for tool, sig in AgentLoop.TOOL_SIGNATURES.items():
            self.assertTrue(sig.startswith("{"), tool)
        self.assertIn("symbol_name", AgentLoop.TOOL_SIGNATURES["find_symbols"])
        self.assertIn("pattern", AgentLoop.TOOL_SIGNATURES["search_repo"])
        self.assertIn("search", AgentLoop.TOOL_SIGNATURES["patch_file"])

    def test_write_disabled_by_default(self) -> None:
        # A blocked write is a FAILED mutation, so the loop now rejects the
        # following finish rather than reporting success over an unchanged
        # repo. The extra turns are that rejection being exercised.
        agent = ScriptedAgent([
            _tool_call("write_file", path="new.py", content="x=1"),
            _tool_call("read_file", path="app.py"),
            _finish("investigated only"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, max_steps=6).run("write something")
        self.assertFalse(os.path.exists(os.path.join(self.root, "new.py")))
        self.assertIn("BLOCKED", res.steps[0].observation)

    def test_write_with_allow_and_approval_writes(self) -> None:
        agent = ScriptedAgent([
            _tool_call("write_file", path="notes/new.py", content="x=1"),
            _finish("written"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
        with patch_gate(approve_result=True):
            res = loop.run("write notes")
        self.assertTrue(res.success)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "notes", "new.py")))

    def test_on_event_streaming(self) -> None:
        events = []
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("listed"),
        ])
        AgentLoop(agent=agent, root_dir=self.root).run(
            "explore", on_event=events.append)
        self.assertGreaterEqual(len(events), 2)
        actions = [e["action"] for e in events]
        self.assertEqual(actions[:2], ["list_dir", "finish"])

    def test_patch_file_tool(self) -> None:
        agent = ScriptedAgent([
            _tool_call("patch_file", path="app.py", search="amount * 2", replace="amount * 10"),
            _finish("patched"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
        with patch_gate(approve_result=True):
            res = loop.run("patch charge")
        self.assertTrue(res.success)
        with open(os.path.join(self.root, "app.py"), "r") as f:
            self.assertIn("amount * 10", f.read())

    def test_patch_file_rejects_a_result_that_would_not_parse(self) -> None:
        """Measured live against a real requests clone (pass 140, two
        separate runs): a single-line search paired with a multi-line,
        self-indented replace hits SmartPatcher's exact-match path, which
        (unlike its fuzzy-match path) never corrects indentation --
        splicing the replacement in verbatim produced an IndentationError,
        and patch_file reported "successfully patched" anyway. The target
        file never imported again for the rest of that run, and the
        model's own auto-verify-tests observation only said "FAILED
        (exit 4)" with no hint that the file was now unparseable. The
        broken write must never land, and the tool must say why."""
        search = "amount * 2"
        replace = "amount * 2\n        if True:\n    pass"  # bad indent on purpose
        agent = ScriptedAgent([
            _tool_call("patch_file", path="app.py", search=search, replace=replace),
            _finish("patched"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
        with patch_gate(approve_result=True):
            res = loop.run("patch charge")
        obs = res.steps[0].observation
        self.assertIn("patch rejected", obs)
        self.assertIn("not be valid Python", obs)
        with open(os.path.join(self.root, "app.py"), "r") as f:
            original = f.read()
        self.assertEqual(original, "def charge(amount):\n    return amount * 2\n")

    def _write_bom_app(self) -> str:
        path = os.path.join(self.root, "app.py")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write("def charge(amount):\n    return amount * 2\n")
        return path

    def test_patch_file_edits_a_file_that_starts_with_a_bom(self) -> None:
        """Measured live (qwen2.5-coder:3b): a correct one-line fix to a BOM file was
        rejected as "not valid Python" every time, and the run ended unfixed."""
        path = self._write_bom_app()
        agent = ScriptedAgent([
            _tool_call("patch_file", path="app.py", search="amount * 2", replace="amount * 3"),
            _finish("patched"),
        ])
        with patch_gate(approve_result=True):
            res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True).run("patch charge")
        self.assertIn("successfully patched", res.steps[0].observation)
        with open(path, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"), "the BOM must be kept")
        self.assertIn(b"amount * 3", data)

    def test_get_file_outline_reads_a_file_that_starts_with_a_bom(self) -> None:
        self._write_bom_app()
        loop = AgentLoop(agent=ScriptedAgent([]), root_dir=self.root)
        out = loop._tool_get_file_outline("app.py")
        self.assertNotIn("outline error", out)
        self.assertIn("def charge()", out)

    def test_get_file_outline_and_find_symbols(self) -> None:
        agent = ScriptedAgent([
            _tool_call("get_file_outline", path="app.py"),
            _tool_call("find_symbols", symbol_name="charge"),
            _finish("inspected"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("inspect code")
        self.assertTrue(res.success)
        self.assertIn("def charge()", res.steps[0].observation)
        self.assertIn("app.py", res.steps[1].observation)

    def test_find_callees_reveals_a_deeper_frame(self) -> None:
        """Measured, real, and still open at the end of pass 106: the model
        found the right function for a planted bug in 3 steps, then patched
        it wrong, because the actual defect was one call deeper in a helper
        it never looked at -- and it had no tool to see that helper without
        guessing a filename. find_callees is the fix: given the located
        function, name what it calls so the model can jump straight to the
        real frame instead of inventing a path."""
        path = os.path.join(self.root, "billing.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(
                "def _apply_discount(amount):\n"
                "    return amount  # bug: forgot to subtract the discount\n\n"
                "def charge_total(amount):\n"
                "    return _apply_discount(amount)\n"
            )
        agent = ScriptedAgent([
            _tool_call("find_callees", symbol_name="charge_total"),
            _finish("inspected"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("fix charge_total -- the discount is not applied")
        self.assertTrue(res.success)
        obs = res.steps[0].observation
        self.assertIn("_apply_discount", obs)
        self.assertIn("billing.py", obs)

    def _write_pkg(self) -> None:
        os.makedirs(os.path.join(self.root, "mypkg"), exist_ok=True)
        for name, body in {
            "__init__.py": "",
            "engine.py": "class Engine:\n    def run(self):\n        return 1\n",
            "driver.py": "from mypkg.engine import Engine\n\ndef go():\n    return Engine().run()\n",
            "orphan.py": "def lonely():\n    return None\n",
        }.items():
            with open(os.path.join(self.root, "mypkg", name), "w", encoding="utf-8") as f:
                f.write(body)

    def test_find_importers_names_real_dependants_and_saves_the_graph(self) -> None:
        self._write_pkg()
        agent = ScriptedAgent([
            _tool_call("find_importers", path="mypkg/engine.py"),
            _finish("checked dependants"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, enable_repo_graph=True).run("who uses engine")
        self.assertTrue(res.success, res.error)
        obs = res.steps[0].observation
        self.assertIn("mypkg/driver.py", obs)
        self.assertNotIn("orphan.py", obs)
        # The graph outlives this loop: it is on disk for the next process.
        self.assertTrue(os.path.isfile(os.path.join(self.root, ".saleha", "repo_graph.json")))

    def test_find_importers_says_when_nothing_imports_a_file(self) -> None:
        self._write_pkg()
        agent = ScriptedAgent([
            _tool_call("find_importers", path="mypkg/orphan.py"),
            _finish("checked"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, enable_repo_graph=True).run("who uses orphan")
        obs = res.steps[0].observation
        self.assertIn("no static importer", obs)
        self.assertIn("does not prove it is unused", obs)

    def test_find_importers_refuses_a_path_outside_the_repo(self) -> None:
        agent = ScriptedAgent([
            _tool_call("find_importers", path="../secret.py"),
            _finish("checked"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, enable_repo_graph=True).run("x")
        self.assertIn("outside the repository", res.steps[0].observation)

    def test_find_importers_is_not_offered_unless_enabled(self) -> None:
        """Off by default: the default prompt must not change under small models."""
        agent = ScriptedAgent([_tool_call("read_file", path="app.py"), _finish("ok")])
        AgentLoop(agent=agent, root_dir=self.root).run("understand")
        self.assertNotIn("find_importers", agent.prompts[0])

        agent2 = ScriptedAgent([_tool_call("read_file", path="app.py"), _finish("ok")])
        AgentLoop(agent=agent2, root_dir=self.root, enable_repo_graph=True).run("understand")
        self.assertIn("find_importers", agent2.prompts[0])

    def test_find_callees_reports_unresolved_symbol(self) -> None:
        agent = ScriptedAgent([
            _tool_call("find_callees", symbol_name="does_not_exist_anywhere"),
            _finish("checked"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("investigate")
        self.assertTrue(res.success)
        self.assertIn("calls nothing", res.steps[0].observation)

    def test_outline_hint_points_at_the_goal_relevant_function_not_the_first(self) -> None:
        """Measured against a real repo bug: super_len() is what the goal
        names, but the file's first top-level function was an unrelated
        dict_to_sequence() earlier in the source. get_file_outline's hint
        (and the located_region it feeds) always pointed at whichever
        function happened to be first, not the one the goal is about --
        so a real qwen2.5-coder:3b run read the wrong function's body and
        never came near patch_file."""
        path = os.path.join(self.root, "utils.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(
                "def dict_to_sequence(d):\n    return d.items()\n\n\n"
                "def super_len(o):\n    return len(o)\n"
            )
        agent = ScriptedAgent([
            _tool_call("get_file_outline", path="utils.py"),
            _finish("inspected"),
        ])
        # allow_write left at its default (False) -- this test is only about
        # the outline hint itself, not the separate repair-goal mutation gate.
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=3)
        res = loop.run("fix the bug in super_len() -- it returns the wrong value")
        obs = res.steps[0].observation
        # The hint must name super_len's own line range (5-6), not
        # dict_to_sequence's (1-2) just because it comes first in the file.
        hint_section = obs[obs.index("These are line numbers"):]
        self.assertNotIn("dict_to_sequence", hint_section)
        self.assertIn("super_len", hint_section)
        self.assertIn("start_line 5", hint_section)
        self.assertIn("end_line 6", hint_section)

    def test_outline_hint_falls_back_to_first_entry_when_goal_names_nothing(self) -> None:
        """A goal with no identifiable function name must not break --
        the original first-entry hint stands unchanged."""
        path = os.path.join(self.root, "utils.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write("def dict_to_sequence(d):\n    return d.items()\n")
        agent = ScriptedAgent([
            _tool_call("get_file_outline", path="utils.py"),
            _finish("inspected"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("clean up this file")
        self.assertIn("dict_to_sequence", res.steps[0].observation)

    def test_deepseek_r1_think_parsing(self) -> None:
        events = []
        agent = ScriptedAgent([
            "<think>Analyzing billing function to verify rate logic.</think>\n"
            + _tool_call("read_file", path="app.py"),
            "<think>I found the charge function and it looks correct.</think>\n"
            + _finish("verified charge function"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("check charge", on_event=events.append)
        self.assertTrue(res.success)
        self.assertEqual(res.final_message, "verified charge function")
        # Ensure think events were emitted
        think_events = [e for e in events if e.get("action") == "think"]
        self.assertGreaterEqual(len(think_events), 2)
        self.assertIn("Analyzing billing", think_events[0]["thought"])

    def test_premature_finish_rejected_then_recovers(self) -> None:
        """Real bug found running Saleha against actual SWE-bench instances:
        a small model called finish() on turn 1 with zero prior tool calls,
        hallucinating completion. finish() must be rejected until at least
        one real tool call happened, and the loop must give the model a
        chance to recover afterward rather than failing outright."""
        agent = ScriptedAgent([
            _finish("File read successfully"),  # premature -- nothing read yet
            _tool_call("read_file", path="app.py"),
            _finish("found charge function"),
        ])
        events = []
        res = AgentLoop(agent=agent, root_dir=self.root).run(
            "understand billing", on_event=events.append)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "found charge function")
        # The premature finish must not count as a real step.
        self.assertEqual(len(res.steps), 2)  # read_file + the accepted finish
        self.assertEqual(res.steps[0].action, "read_file")
        rejected = [e for e in events if e.get("action") == "finish-rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertIn("REJECTED", rejected[0]["observation"])

    def test_repeated_premature_finish_exhausts_max_steps(self) -> None:
        """If the model never takes a real action, it must not be able to
        force a false success by just repeating finish()."""
        agent = ScriptedAgent([_finish("done")] * 5)
        res = AgentLoop(agent=agent, root_dir=self.root, max_steps=3).run("do nothing")
        self.assertFalse(res.success)
        self.assertIn("max_steps", res.error)

    def test_min_actions_before_finish_zero_keeps_old_behavior(self) -> None:
        """min_actions_before_finish=0 restores immediate-finish (opt-out)."""
        agent = ScriptedAgent([_finish("instant")])
        res = AgentLoop(agent=agent, root_dir=self.root,
                         min_actions_before_finish=0).run("trivial goal")
        self.assertTrue(res.success)
        self.assertEqual(res.final_message, "instant")

    # ------------------------------------------------------------------
    # A repair goal is not done until something on disk changed
    # ------------------------------------------------------------------

    def test_repair_goal_cannot_finish_after_only_reading(self) -> None:
        """Measured against a real planted bug in psf/requests: the agent
        called list_dir once, called finish(), and the CLI printed a green
        "Agent Summary" over a byte-identical file whose 4 tests were still
        failing. The existing mutation gate only fires once a mutation has
        been ATTEMPTED and failed, so a run that never tried fell through."""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("I have analyzed the code and fixed the bug."),
            _finish("The fix is complete."),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=3).run(
            "The test test_super_len_with_tell is failing. Fix the bug.")
        self.assertFalse(res.success, msg=res.final_message)

    def test_repair_goal_finishes_once_a_patch_lands(self) -> None:
        """The same gate must not block a run that really did change a file."""
        path = os.path.join(self.root, "m.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="m.py", search="x = 1", replace="x = 2"),
            _finish("patched"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=3).run("fix the value in m.py")
        self.assertTrue(res.success, msg=res.error)
        with open(path, encoding="utf-8") as f:
            self.assertIn("x = 2", f.read())

    def test_investigative_goal_still_finishes_without_any_mutation(self) -> None:
        """Read-only goals are legitimate -- the gate is armed by repair
        verbs only, so 'find all X' must not be forced to edit a file."""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("Found three endpoints without auth."),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=3).run(
            "find all API endpoints missing auth checks")
        self.assertTrue(res.success, msg=res.error)

    def test_read_only_streak_nudges_toward_acting(self) -> None:
        """Measured against a real repo bug (pass 88): after find_symbols/
        search_repo fixes let the agent reach the right file quickly, it
        then re-read the same two files five times (different line ranges,
        so repeat-detection never caught it) and never called patch_file.
        The nudge must appear once the streak crosses the threshold."""
        with open(os.path.join(self.root, "m.py"), "w") as f:
            f.write("x = 1\n")
        agent = ScriptedAgent([
            _tool_call("read_file", path="m.py"),
            _tool_call("read_file", path="m.py", start_line=1, end_line=1),
            _tool_call("list_dir", path="."),
            _tool_call("read_file", path="m.py", start_line=1, end_line=2),
            _finish("done"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=6).run("investigate m.py")
        nudged = [s for s in res.steps if "call patch_file now" in s.observation]
        self.assertEqual(len(nudged), 1, res.steps)
        self.assertEqual(nudged[0].step, 4)

    def test_read_only_streak_resets_on_mutation_attempt(self) -> None:
        """A patch_file attempt (even a failing one) must reset the streak,
        so a model that is actively trying is not scolded for reading
        again afterward."""
        with open(os.path.join(self.root, "m.py"), "w") as f:
            f.write("x = 1\n")
        agent = ScriptedAgent([
            _tool_call("read_file", path="m.py"),
            _tool_call("read_file", path="m.py", start_line=1, end_line=1),
            _tool_call("patch_file", path="m.py", search="x = 1", replace="x = 2"),
            _tool_call("read_file", path="m.py"),
            _tool_call("read_file", path="m.py", start_line=1, end_line=1),
            _finish("done"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=8).run("fix m.py")
        nudged = [s for s in res.steps if "call patch_file now" in s.observation]
        self.assertEqual(nudged, [])

    def _locate_then_read(self, count: int) -> list:
        """A find_symbols call (which sets located_region) followed by
        `count` further read-only calls, each with distinct arguments so
        repeat-detection does not interfere."""
        return [_tool_call("find_symbols", symbol_name="charge")] + [
            _tool_call("read_file", path="app.py", start_line=1, end_line=1 + i)
            for i in range(count)
        ]

    def test_read_only_tools_are_blocked_once_the_target_is_located(self) -> None:
        """Measured live (pass 90): the nudge fired exactly as designed
        (verified by instrumenting a real run) and the model called
        find_symbols anyway on the very next step. A suggestion alone does
        not change the next action, so past the threshold a read-only call
        must be refused outright, not merely discouraged."""
        agent = ScriptedAgent(
            self._locate_then_read(8) + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=12).run("fix charge in app.py")
        blocked = [s for s in res.steps if s.action.endswith("-blocked")]
        self.assertTrue(blocked, res.steps)
        self.assertIn("REJECTED", blocked[0].observation)
        self.assertIn("was not run", blocked[0].observation)

    def test_blocked_read_only_call_does_not_reach_the_real_tool(self) -> None:
        """The call must be refused before the handler runs -- verified by
        pointing the blocked call at a file that does not exist. If the
        handler had run, the observation would say "no such file"."""
        agent = ScriptedAgent(
            self._locate_then_read(7)
            + [_tool_call("read_file", path="does_not_exist.py")]
            + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=12).run("fix charge in app.py")
        blocked = [s for s in res.steps if s.action.endswith("-blocked")]
        self.assertTrue(blocked, res.steps)
        for step in blocked:
            self.assertNotIn("no such file", step.observation)

    def test_hard_gate_names_the_located_region(self) -> None:
        """The rejection must name the concrete file and line range the
        tools already reported, so the model has somewhere to aim."""
        agent = ScriptedAgent(
            self._locate_then_read(8) + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=12).run("fix charge in app.py")
        blocked = [s for s in res.steps if s.action.endswith("-blocked")]
        self.assertTrue(blocked, res.steps)
        self.assertIn("app.py", blocked[0].observation)
        self.assertIn("lines", blocked[0].observation)

    def test_repeat_nudge_names_an_unexplored_dir_with_no_located_region(self) -> None:
        """Measured live against the real psf/requests issue #3362 (no
        planted bug, no file/line hint): qwen2.5-coder:3b guessed a
        nonexistent ./src/main.py, then spent 13 of 15 steps oscillating
        between that dead guess and re-listing the repo root, because the
        old fallback nudge ("call get_file_outline on the source file")
        named no path when located_region was empty. list_dir's own first
        result had already shown a real `pkg/` subdirectory it never
        entered. The nudge must name that real, unexplored directory.

        Uses repeated list_dir (not get_file_outline) to isolate this nudge
        from the separate unconfirmed-path gate below, which now catches
        get_file_outline on an invented path before the repeat-nudge logic
        ever runs."""
        os.makedirs(os.path.join(self.root, "pkg"), exist_ok=True)
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
        ] + [
            _tool_call("list_dir", path=".")
            for _ in range(8)
        ] + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=10).run("fix the bug")
        repeats = [s for s in res.steps if s.observation.startswith("[repeat]")]
        self.assertTrue(repeats, res.steps)
        self.assertIn('list_dir with "path" set to "pkg"', repeats[0].observation)

    def test_unconfirmed_path_rejected_after_real_evidence_exists(self) -> None:
        """Measured live against the same psf/requests-3362 run, after the
        unexplored_dirs fix above was already in place: the model invented
        a *second* nonexistent filename (./your_script.py) and called
        patch_file/get_file_outline on it directly -- ignoring the real
        `requests/`-equivalent directory its own list_dir had just shown.
        The handler's honest "file not found" did not stop the model from
        repeating the same invented name. Once real evidence exists in the
        transcript, a path that evidence never confirmed must be rejected
        outright, naming a real file instead."""
        with open(os.path.join(self.root, "real_mod.py"), "w") as f:
            f.write("x = 1\n")
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _tool_call("get_file_outline", path="./invented_name.py"),
            _tool_call("patch_file", path="./invented_name.py",
                       search="x", replace="y"),
        ] + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=10).run("fix the bug")
        rejected = [s for s in res.steps
                    if s.action.endswith("-rejected-unconfirmed-path")]
        self.assertEqual(len(rejected), 2, res.steps)
        self.assertIn("invented_name.py", rejected[0].observation)
        self.assertIn("real_mod.py", rejected[0].observation)

    def test_first_ever_guess_is_not_blocked_before_any_evidence_exists(self) -> None:
        """The unconfirmed-path gate must not fire on the very first guess,
        before list_dir/find_symbols/search_repo has run even once -- that
        would block the honest, ordinary case of a model naming a file it
        has correctly guessed from the goal text, with no evidence in the
        transcript yet to check the guess against."""
        agent = ScriptedAgent([
            _tool_call("get_file_outline", path="app.py"),
            _finish("read the outline"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=4).run("understand billing")
        rejected = [s for s in res.steps
                    if s.action.endswith("-rejected-unconfirmed-path")]
        self.assertEqual(rejected, [])
        self.assertTrue(res.success, res.error)

    def test_patching_a_test_file_is_rejected_for_a_repair_goal(self) -> None:
        """Measured live (pass 91): forced to act by the read-only gate,
        qwen3:8b patched tests/test_utils.py -- changing an unrelated
        assertion from `== 0` to `== 00` -- then called finish() claiming
        "The bug in the test was a missing value... It has been fixed."
        The loop reported success=True with the real bug untouched and 4
        tests still failing. Editing the test is not fixing the code."""
        os.makedirs(os.path.join(self.root, "tests"), exist_ok=True)
        with open(os.path.join(self.root, "tests", "test_charge.py"), "w") as f:
            f.write("def test_charge():\n    assert charge(1) == 2\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="tests/test_charge.py",
                       search="== 2", replace="== 4"),
        ] + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=4).run("fix the failing charge test")
        rejected = [s for s in res.steps
                    if s.action == "patch_file-rejected-test-file"]
        self.assertTrue(rejected, res.steps)
        self.assertIn("is a test file", rejected[0].observation)
        # The file must be byte-identical -- the tool never ran.
        with open(os.path.join(self.root, "tests", "test_charge.py")) as f:
            self.assertIn("== 2", f.read())

    def test_patching_source_is_still_allowed_for_a_repair_goal(self) -> None:
        """The test-file guard must not block the honest path."""
        agent = ScriptedAgent([
            _tool_call("patch_file", path="app.py",
                       search="amount * 2", replace="amount * 3"),
            _finish("patched the source"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=4).run("fix charge in app.py")
        self.assertTrue(res.success, res.error)
        with open(os.path.join(self.root, "app.py")) as f:
            self.assertIn("amount * 3", f.read())

    def test_test_file_guard_is_off_for_a_non_repair_goal(self) -> None:
        """Asked to *write* tests, editing a test file is the whole point."""
        os.makedirs(os.path.join(self.root, "tests"), exist_ok=True)
        with open(os.path.join(self.root, "tests", "test_charge.py"), "w") as f:
            f.write("def test_charge():\n    assert True\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="tests/test_charge.py",
                       search="assert True", replace="assert charge(1) == 2"),
            # The new assertion fails (charge is undefined), so every change
            # now gets its tests run and finish is refused; the guard under
            # test is the test-file one, which must still never fire here.
            *[_finish("extended the test")] * 3,
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=4).run("write a better assertion in the charge test")
        rejected = [s for s in res.steps
                    if s.action.endswith("-rejected-test-file")]
        self.assertEqual(rejected, [], res.steps)

    def test_hard_gate_stays_off_until_a_region_is_located(self) -> None:
        """Measured live (pass 90): with the block firing before the tools
        had located anything, qwen3:8b was forced to patch after reading
        only the *test* file -- it had not yet found the source at all, so
        all three forced patch_file calls targeted the wrong file and
        failed with "Could not match search block". Forcing action before
        the target is known is worse than one more read."""
        agent = ScriptedAgent(
            [_tool_call("read_file", path="app.py", start_line=1, end_line=1 + i)
             for i in range(10)] + [_finish("done")] * 20)
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                        max_steps=12).run("fix charge in app.py")
        blocked = [s for s in res.steps if s.action.endswith("-blocked")]
        self.assertEqual(blocked, [], "blocked before any region was located")

    def test_hard_gate_off_when_writes_are_not_allowed(self) -> None:
        """A read-only run cannot patch anything, so the hard gate must not
        block its investigation -- it would make the run permanently stuck
        with no legal tool left to call."""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _tool_call("list_dir", path="."),
            _tool_call("list_dir", path="."),
            _tool_call("list_dir", path="."),
            _tool_call("list_dir", path="."),
            _finish("investigated"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=False,
                        max_steps=8).run("find all endpoints missing auth")
        blocked = [s for s in res.steps if s.action.endswith("-blocked")]
        self.assertEqual(blocked, [])
        self.assertTrue(res.success)

    def test_repair_gate_is_off_when_writes_are_not_allowed(self) -> None:
        """A read-only run cannot mutate anything, so requiring a mutation
        would make it permanently unfinishable."""
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("Here is what I found and what would need to change."),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root, allow_write=False,
                        max_steps=3).run("fix the failing test")
        self.assertTrue(res.success, msg=res.error)

    # ------------------------------------------------------------------
    # Prompt size is budgeted per model, because a reasoning model's
    # <think> block competes with its answer for the same num_predict
    # ------------------------------------------------------------------

    def test_reasoning_model_gets_a_smaller_prompt_budget(self) -> None:
        """Measured (pass 86): qwen3:8b at a 10,356-char prompt returned an
        empty reply, done_reason='length' -- the whole budget went into
        thinking. The same model solved the same bug at 571 chars."""
        class _R(ScriptedAgent):
            model_preference = "qwen3:8b"

        loop = AgentLoop(agent=_R([]), root_dir=self.root)
        self.assertTrue(loop.is_reasoning)
        self.assertLess(loop.max_file_read_chars, MAX_FILE_READ_CHARS)
        self.assertLess(loop.max_observation_chars, MAX_OBSERVATION_CHARS)
        self.assertLess(loop.transcript_steps, 6)

    def test_non_reasoning_model_budgets_are_unchanged(self) -> None:
        """No prior measurement may shift: the 3b path keeps its old caps."""
        class _N(ScriptedAgent):
            model_preference = "qwen2.5-coder:3b"

        loop = AgentLoop(agent=_N([]), root_dir=self.root)
        self.assertFalse(loop.is_reasoning)
        self.assertEqual(loop.max_file_read_chars, MAX_FILE_READ_CHARS)
        self.assertEqual(loop.max_observation_chars, MAX_OBSERVATION_CHARS)
        self.assertEqual(loop.transcript_steps, 6)

    def test_reasoning_budget_actually_shrinks_a_file_read(self) -> None:
        """The cap has to reach the tool, not just sit on the instance."""
        big = "\n".join(f"line {i} " + "x" * 60 for i in range(400))
        self._write_root("big.py", big)

        class _R(ScriptedAgent):
            model_preference = "qwen3:8b"

        class _N(ScriptedAgent):
            model_preference = "qwen2.5-coder:3b"

        r_obs = AgentLoop(agent=_R([]), root_dir=self.root)._tool_read_file("big.py")
        n_obs = AgentLoop(agent=_N([]), root_dir=self.root)._tool_read_file("big.py")
        self.assertLess(len(r_obs), len(n_obs))

    def _write_root(self, name: str, text: str) -> None:
        with open(os.path.join(self.root, name), "w", encoding="utf-8") as f:
            f.write(text)

    # ------------------------------------------------------------------
    # Parse resilience: one bad reply must not kill the whole run
    # ------------------------------------------------------------------

    def test_prose_only_turn_is_retried_not_fatal(self) -> None:
        """Real measured failure: qwen2.5-coder:3b's first turn is often pure
        prose ("I will start by listing all files...") with the tool call
        intended for the next turn. That single turn used to end the run at
        step 1 -- the real cause of the earlier 0/3 SWE-bench result."""
        agent = ScriptedAgent([
            "To find the bug, I will start by listing all the files.",
            _tool_call("read_file", path="app.py"),
            _finish("found it"),
        ])
        events = []
        res = AgentLoop(agent=agent, root_dir=self.root).run(
            "find the bug", on_event=events.append)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "found it")
        retries = [e for e in events if e.get("action") == "parse-retry"]
        self.assertEqual(len(retries), 1)
        # The prose turn produced no step; only the real tool call did.
        self.assertEqual(res.steps[0].action, "read_file")

    def test_gives_up_after_consecutive_unparseable_replies(self) -> None:
        """Resilience must not become an infinite tolerance for garbage."""
        agent = ScriptedAgent(["just talking, no block"] * 8)
        res = AgentLoop(agent=agent, root_dir=self.root,
                        max_parse_retries=3, max_steps=10).run("do something")
        self.assertFalse(res.success)
        self.assertIn("consecutive replies", res.error)

    def test_parse_failure_streak_resets_on_a_good_reply(self) -> None:
        """Only CONSECUTIVE failures should end the run."""
        agent = ScriptedAgent([
            "prose 1",
            _tool_call("list_dir", path="."),   # resets the streak
            "prose 2",
            "prose 3",
            _tool_call("read_file", path="app.py"),
            _finish("done"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root,
                        max_parse_retries=2, max_steps=10).run("investigate")
        self.assertTrue(res.success, res.error)
        self.assertEqual(len(res.steps), 3)  # list_dir + read_file + finish

    def test_max_parse_retries_zero_restores_fail_fast(self) -> None:
        agent = ScriptedAgent(["no block here", _tool_call("list_dir", path=".")])
        res = AgentLoop(agent=agent, root_dir=self.root,
                        max_parse_retries=0).run("go")
        self.assertFalse(res.success)
        self.assertIn("no tool_call/finish block", res.error)

    def test_parses_bare_json_call_embedded_in_prose(self) -> None:
        """The model explains itself, then emits an unfenced JSON object."""
        agent = ScriptedAgent([
            'I will read the file first.\n{"tool": "read_file", "args": {"path": "app.py"}}',
            _finish("read it"),
        ])
        res = AgentLoop(agent=agent, root_dir=self.root).run("read app.py")
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.steps[0].action, "read_file")
        self.assertIn("def charge", res.steps[0].observation)

    def test_parse_retry_does_not_leave_evidence_ledger_inconsistent(self) -> None:
        from saleha.core.verification.task_evidence import EvidenceKind, TaskState
        agent = ScriptedAgent(["all prose"] * 5)
        loop = AgentLoop(agent=agent, root_dir=self.root, max_parse_retries=2,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_READ})
        res = loop.run("go")
        self.assertFalse(res.success)
        assert loop.ledger is not None
        self.assertEqual(loop.ledger.state, TaskState.FAILED)

    # ------------------------------------------------------------------
    # Evidence-based completion (Level-6 architecture target)
    # ------------------------------------------------------------------

    def test_evidence_gate_rejects_finish_with_no_real_work(self) -> None:
        """require_evidence=True: finish() must be refused until the tools
        actually observed the required fact, then accepted once they have."""
        from saleha.core.verification.task_evidence import EvidenceKind, TaskState
        agent = ScriptedAgent([
            _finish("I already fixed it"),          # pure claim, no work
            _tool_call("read_file", path="app.py"),  # real observation
            _finish("found charge function"),
        ])
        events = []
        loop = AgentLoop(agent=agent, root_dir=self.root,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_READ})
        res = loop.run("understand billing", on_event=events.append)

        self.assertTrue(res.success, res.error)
        rejected = [e for e in events if e.get("action") == "finish-rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertIn("no evidence of: file_read", rejected[0]["observation"])
        assert loop.ledger is not None
        self.assertEqual(loop.ledger.state, TaskState.ACCEPTED)
        self.assertTrue(loop.ledger.has(EvidenceKind.FILE_READ))

    def test_evidence_gate_never_accepts_without_the_required_kind(self) -> None:
        """A model that only ever searches cannot satisfy a FILE_READ
        requirement, so the run honestly exhausts max_steps."""
        from saleha.core.verification.task_evidence import EvidenceKind, TaskState
        agent = ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("done"),
            _tool_call("list_dir", path="."),
            _finish("done"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=4,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_READ})
        res = loop.run("look around")
        self.assertFalse(res.success)
        self.assertIn("max_steps", res.error)
        assert loop.ledger is not None
        self.assertEqual(loop.ledger.state, TaskState.FAILED)

    def test_failed_tool_call_produces_no_evidence(self) -> None:
        """A tool that errored proves nothing and must not count as work."""
        from saleha.core.verification.task_evidence import EvidenceKind
        agent = ScriptedAgent([
            _tool_call("read_file", bad_arg="x"),   # wrong kwarg -> TypeError
            _finish("done anyway"),
            _tool_call("read_file", path="app.py"),
            _finish("really done"),
        ])
        events = []
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=6,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_READ})
        res = loop.run("read the file", on_event=events.append)
        self.assertTrue(res.success, res.error)
        # The first finish was rejected because the failed call gave no evidence.
        rejected = [e for e in events if e.get("action") == "finish-rejected"]
        self.assertEqual(len(rejected), 1)
        assert loop.ledger is not None
        # Exactly one FILE_READ evidence -- from the successful call only.
        reads = [e for e in loop.ledger.evidence if e.kind == EvidenceKind.FILE_READ]
        self.assertEqual(len(reads), 1)

    def test_write_evidence_moves_state_to_implementing(self) -> None:
        from saleha.core.verification.task_evidence import EvidenceKind, TaskState
        agent = ScriptedAgent([
            _tool_call("write_file", path="new.py", content="x = 1\n"),
            _finish("wrote it"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_MODIFIED})
        res = loop.run("create a file")
        self.assertTrue(res.success, res.error)
        assert loop.ledger is not None
        self.assertTrue(loop.ledger.has(EvidenceKind.FILE_MODIFIED))
        states = [h["state"] for h in loop.ledger.history]
        self.assertIn("IMPLEMENTING", states)
        self.assertEqual(loop.ledger.state, TaskState.ACCEPTED)

    def test_budget_stops_a_runaway_loop(self) -> None:
        """max_tool_calls must actually halt the run, not just be advisory."""
        from saleha.core.verification.task_evidence import EvidenceKind, ResourceBudget, TaskState
        agent = ScriptedAgent([_tool_call("list_dir", path=".")] * 10)
        loop = AgentLoop(agent=agent, root_dir=self.root, max_steps=10,
                         require_evidence=True,
                         required_evidence={EvidenceKind.FILE_READ},
                         budget=ResourceBudget(max_tool_calls=3))
        res = loop.run("loop forever")
        self.assertFalse(res.success)
        self.assertIn("budget exceeded", res.error)
        assert loop.ledger is not None
        self.assertEqual(loop.ledger.state, TaskState.FAILED)
        self.assertEqual(len(res.steps), 4)  # 3 allowed, 4th trips the limit

    def test_evidence_off_by_default_keeps_old_behaviour(self) -> None:
        """Existing callers must be unaffected: no ledger, no gate."""
        agent = ScriptedAgent([
            _tool_call("read_file", path="app.py"),
            _finish("done"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("understand billing")
        self.assertTrue(res.success, res.error)
        self.assertIsNone(loop.ledger)

    def test_structured_xml_tool_call_and_thinking_parsing(self) -> None:
        events = []
        agent = ScriptedAgent([
            "<THINKING>Formulating plan to read and analyze app.py code structure.</THINKING>\n"
            + '<tool_call>{"name": "read_file", "arguments": {"path": "app.py"}}</tool_call>',
            "<THINKING>Verification complete, returning summary.</THINKING>\n"
            + _finish("structured loop completed"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("inspect via structured loop", on_event=events.append)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.final_message, "structured loop completed")
        self.assertEqual(res.steps[0].action, "read_file")
        self.assertIn("def charge", res.steps[0].observation)
        think_events = [e for e in events if e.get("action") == "think"]
        self.assertGreaterEqual(len(think_events), 2)
        self.assertIn("Formulating plan", think_events[0]["thought"])


class RunTestsToolTests(unittest.TestCase):
    """The run_tests tool and the evidence gate that depends on it.

    EvidenceKind.TESTS_PASSED existed since the ledger was written, but no
    tool could record it -- so a completion claim could never rest on an
    actual test run. Measured against a real `requests` bug in pass 53: the
    agent landed two patches, reported success, and took the repo from 4
    failing tests to 7, because "did a write succeed?" was the only question
    being asked.
    """

    def setUp(self) -> None:
        # These tests run a real nested pytest inside the temp dir, which
        # leaves __pycache__/*.pyc files the OS may still hold open when
        # tearDown runs. On Windows that makes cleanup raise WinError 32
        # and fails the test *after* its assertions have already passed --
        # a red suite caused by teardown, not by the code under test.
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = self._tmp.name

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _loop(self, **kw: Any) -> AgentLoop:
        return AgentLoop(agent=ScriptedAgent([]), root_dir=self.root, **kw)

    def _write(self, name: str, text: str) -> None:
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    # ---- discovery -------------------------------------------------
    def test_discovery_reports_why_when_nothing_is_found(self) -> None:
        """An empty directory must say so, not fall back to a command that
        tests nothing and exits 0."""
        argv, why = self._loop()._discover_test_command()
        self.assertIsNone(argv)
        self.assertIn("none found", why)

    def test_discovery_finds_pytest_from_pyproject(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\ntestpaths = ['t']\n")
        argv, why = self._loop()._discover_test_command()
        self.assertIsNotNone(argv)
        assert argv is not None
        self.assertIn("pytest", argv)
        self.assertIn("pyproject.toml", why)

    def test_discovery_finds_cargo_from_manifest(self) -> None:
        self._write("Cargo.toml", "[package]\nname = 'x'\n")
        argv, _ = self._loop()._discover_test_command()
        self.assertEqual(argv, ["cargo", "test"])

    def test_discovery_finds_go_tests_from_go_mod(self) -> None:
        self._write("go.mod", "module example.com/x\n\ngo 1.27\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[-2:], ["test", "./..."])
        self.assertIn("go.mod", why)

    def test_discovery_finds_maven_from_pom_xml(self) -> None:
        self._write("pom.xml", "<project></project>\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[-2:], ["test", "-q"])
        self.assertIn("pom.xml", why)

    def test_discovery_prefers_the_gradle_wrapper(self) -> None:
        self._write("build.gradle", "plugins { }\n")
        self._write("gradlew.bat", "@echo off\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[0], os.path.join(self.root, "gradlew.bat"))
        self.assertIn("gradlew.bat", why)

    def test_discovery_finds_dotnet_from_a_project_file(self) -> None:
        self._write("App.csproj", "<Project Sdk=\"Microsoft.NET.Sdk\" />\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[-1], "test")
        self.assertIn(".csproj", why)

    def test_discovery_prefers_a_configured_runner_over_a_marker(self) -> None:
        """A pytest config wins even when a Go marker also sits at the root."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\ntestpaths = ['t']\n")
        self._write("go.mod", "module example.com/x\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertIn("pytest", argv)
        self.assertIn("pyproject.toml", why)

    def test_discovery_ignores_package_json_without_a_test_script(self) -> None:
        """A marker's presence is not the same as it configuring tests."""
        self._write("package.json", '{"name": "x", "scripts": {"build": "tsc"}}')
        argv, why = self._loop()._discover_test_command()
        self.assertIsNone(argv)
        self.assertIn("none found", why)

    def test_discovery_finds_root_level_test_files(self) -> None:
        """solution.py + test_solution.py in a bare folder: the agent used to
        report "no test command found" and could never verify its own fix."""
        self._write("solution.py", "")
        self._write("test_solution.py", "def test_ok():\n    assert True\n")
        argv, why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertIn("pytest", argv)
        self.assertIn("test_solution.py", why)

    def test_build_goal_that_breaks_tests_is_not_finished(self) -> None:
        """A goal with no repair verb ("write ... so the tests pass") used to
        skip the test run entirely and finish "DONE" over a failing suite."""
        self._write("solution.py", "")
        self._write("test_solution.py",
                    "from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
        agent = ScriptedAgent([
            _tool_call("write_file", path="solution.py",
                       content="def add(a, b):\n    return a - b\n"),
            *[_finish("DONE")] * 3,
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=4).run(
            "Write Python code in solution.py so that the tests in test_solution.py pass")
        self.assertFalse(result.success, result.final_message)
        self.assertTrue(any(s.action == "auto-verify-tests" for s in result.steps))

    def test_discovery_ignores_non_test_python_files(self) -> None:
        self._write("solution.py", "")
        self._write("contest.py", "")
        argv, why = self._loop()._discover_test_command()
        self.assertIsNone(argv)
        self.assertIn("none found", why)

    def test_discovery_falls_back_to_a_tests_directory(self) -> None:
        self._write("tests/test_x.py", "def test_ok():\n    assert True\n")
        argv, why = self._loop()._discover_test_command()
        self.assertIsNotNone(argv)
        assert argv is not None
        self.assertIn("pytest", argv)
        self.assertIn("tests/", why)

    # ---- interpreter selection for a foreign target repo -----------
    def test_discovery_prefers_a_venv_inside_root_dir_over_sys_executable(self) -> None:
        """Repair goals point root_dir at someone else's repo, not Saleha's
        own. Measured live (pass 140): a planted bug in a cloned psf/requests
        was auto-verified with sys.executable (Saleha's own interpreter),
        which imports Saleha's own unrelated, already-installed `requests`
        dependency instead of the clone's edited source -- so the test run
        graded the wrong code every time (a false PASS when Saleha's copy
        already passed cleanly, or unrelated collection errors when the
        target's own dev extras were absent from Saleha's venv). A venv
        living inside root_dir must win."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\ntestpaths = ['t']\n")
        fake_python = os.path.join(self.root, ".venv", "Scripts", "python.exe")
        os.makedirs(os.path.dirname(fake_python), exist_ok=True)
        with open(fake_python, "w", encoding="utf-8") as f:
            f.write("")
        argv, _why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[0], fake_python)
        self.assertNotEqual(argv[0], sys.executable)

    def test_discovery_falls_back_to_sys_executable_with_no_venv_in_root(self) -> None:
        """root_dir with no venv of its own (e.g. Saleha auditing itself)
        keeps using sys.executable -- unchanged behavior."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\ntestpaths = ['t']\n")
        argv, _why = self._loop()._discover_test_command()
        assert argv is not None
        self.assertEqual(argv[0], sys.executable)

    # ---- running ---------------------------------------------------
    def test_missing_test_command_is_reported_not_faked(self) -> None:
        observation = self._loop()._tool_run_tests()
        self.assertTrue(observation.startswith("no test command found:"))
        self.assertFalse(observation.startswith("PASSED "))

    # ---- test_timeout_sec bounded by the run's own timeout_sec -----
    def test_bounded_timeout_falls_back_to_constant_outside_a_run(self) -> None:
        # _run_start_time is only set inside run(); a tool method called
        # directly (as every test in this class does) must get the
        # unbounded constant, not a bound computed against a None start.
        loop = self._loop(timeout_sec=5.0, test_timeout_sec=600.0)
        self.assertIsNone(loop._run_start_time)
        self.assertEqual(loop._bounded_test_timeout(), 600.0)

    def test_bounded_timeout_is_capped_by_remaining_run_budget(self) -> None:
        # Real bug: test_timeout_sec (default 600s) was never bounded by
        # timeout_sec (default 300s) or by --timeout on `saleha agent`
        # (30-7200s). A user running with --timeout 30 saw that value in
        # the CLI's own startup panel, but a single run_tests call could
        # still block for up to 600s once fired -- the outer per-step
        # deadline check cannot interrupt a subprocess.run already in
        # flight. This asserts the bound is real: with a 5s overall budget
        # and most of it already spent, a single test call must not be
        # allowed anywhere near the 600s constant.
        loop = self._loop(timeout_sec=5.0, test_timeout_sec=600.0)
        loop._run_start_time = time.time() - 4.0  # 4 of 5s already elapsed
        bounded = loop._bounded_test_timeout()
        self.assertLess(bounded, 600.0)
        self.assertLessEqual(bounded, 1.5)  # ~1s remaining, plus the floor

    def test_bounded_timeout_never_goes_below_one_second(self) -> None:
        # Even a run already past its deadline gets one real attempt at the
        # in-flight call rather than an instantly-doomed 0s/negative timeout.
        loop = self._loop(timeout_sec=5.0, test_timeout_sec=600.0)
        loop._run_start_time = time.time() - 50.0  # deadline long passed
        self.assertEqual(loop._bounded_test_timeout(), 1.0)

    def test_bounded_timeout_respects_a_smaller_test_timeout_sec(self) -> None:
        # test_timeout_sec remains a real, independent knob: when it is
        # already smaller than what remains of the run budget, that smaller
        # value wins, not the remaining budget.
        loop = self._loop(timeout_sec=600.0, test_timeout_sec=10.0)
        loop._run_start_time = time.time()  # full budget still available
        self.assertEqual(loop._bounded_test_timeout(), 10.0)

    def test_run_sets_and_clears_run_start_time(self) -> None:
        # run() must set _run_start_time before the loop body executes (so
        # every tool call during the run sees it) and clear it afterward
        # (so a finished loop's stale timestamp cannot leak into a later
        # direct tool call, e.g. from a test or a second run() on the same
        # instance).
        loop = self._loop(max_steps=1, timeout_sec=5.0)
        observed: list = []
        agent = ScriptedAgent([_tool_call("list_dir", path=".")])
        loop.agent = agent

        real_tool = loop._tool_list_dir

        def spy(*a: Any, **kw: Any) -> str:
            observed.append(loop._run_start_time)
            return real_tool(*a, **kw)

        loop._tool_list_dir = spy  # type: ignore[method-assign]
        loop.run("look around")
        self.assertEqual(len(observed), 1)
        self.assertIsNotNone(observed[0])
        self.assertIsNone(loop._run_start_time)

    def test_a_passing_suite_reports_passed(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("test_ok.py", "def test_ok():\n    assert True\n")
        observation = self._loop()._tool_run_tests(target="test_ok.py")
        self.assertTrue(observation.startswith("PASSED "), msg=observation)
        self.assertIn("exit 0", observation)

    def test_a_failing_suite_reports_failed(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("test_bad.py", "def test_bad():\n    assert False\n")
        observation = self._loop()._tool_run_tests(target="test_bad.py")
        self.assertTrue(observation.startswith("FAILED "), msg=observation)
        self.assertFalse(observation.startswith("PASSED "))

    def test_target_cannot_escape_the_repo_root(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        observation = self._loop()._tool_run_tests(target="../../etc/passwd")
        self.assertIn("path traversal blocked", observation)

    # ---- the evidence gate -----------------------------------------
    def _run_with_evidence(self, script: list) -> LoopResult:
        from saleha.core.verification.task_evidence import EvidenceKind

        loop = AgentLoop(
            agent=ScriptedAgent(script),
            root_dir=self.root,
            require_evidence=True,
            required_evidence=[EvidenceKind.TESTS_PASSED],
            min_actions_before_finish=0,
            max_steps=4,
        )
        return loop.run("make the suite green")

    def test_a_passing_run_records_tests_passed_and_admits_finish(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("test_ok.py", "def test_ok():\n    assert True\n")
        result = self._run_with_evidence([
            _tool_call("run_tests", target="test_ok.py"),
            _finish("suite is green"),
        ])
        self.assertTrue(result.success, msg=result.error)

    def test_a_failing_run_records_nothing_so_finish_is_refused(self) -> None:
        """The one tool whose call succeeding is NOT the fact being claimed:
        run_tests runs fine and reports a red suite. Recording TESTS_PASSED
        there would be exactly the fake green this tool exists to prevent."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("test_bad.py", "def test_bad():\n    assert False\n")
        result = self._run_with_evidence([
            _tool_call("run_tests", target="test_bad.py"),
            _finish("all fixed"),
            _finish("really, all fixed"),
            _finish("please"),
        ])
        self.assertFalse(result.success)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(
            rejected or "max_steps" in result.error,
            msg=f"finish should never be admitted on a red suite: {result.error}",
        )

    def test_the_prompt_advertises_run_tests(self) -> None:
        self.assertIn("run_tests", AgentLoop.TOOL_SIGNATURES)
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        agent = ScriptedAgent([_finish("x")])
        loop = AgentLoop(agent=agent, root_dir=self.root,
                         min_actions_before_finish=0, max_steps=1)
        loop.run("anything")
        self.assertIn("run_tests", agent.prompts[0])

    # ---- the AUTOMATIC verification gate ----------------------------
    # Measured live against the planted requests bug (pass 92-adjacent):
    # qwen3:8b navigated correctly, patch_file reported "successfully
    # patched", and finish() claimed the bug was fixed -- but the edit
    # landed on the wrong line and the real suite went 4 failed -> 6
    # failed. require_evidence defaults off and no production caller
    # (saleha agent, swe_bench_runner) turns it on, so the ledger tests
    # above had never once exercised a live repair run. These tests do
    # NOT set require_evidence -- they use the loop the way `saleha
    # agent` actually constructs it, so the gate under test is the one
    # that runs automatically regardless of that flag.

    def test_a_wrong_patch_is_caught_by_an_automatic_test_run(self) -> None:
        """The tool reporting "successfully patched" is not proof the fix
        is correct. The loop must run the real suite itself and refuse
        finish() on a red result, without the model ever calling
        run_tests or require_evidence being set."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x + 1"),
            _finish("fixed double() to return the doubled value"),
            _finish("really, it is fixed"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertFalse(result.success, msg=result.final_message)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(rejected, msg=result.steps)
        self.assertIn("test suite says otherwise", rejected[-1].observation)
        with open(os.path.join(self.root, "calc.py"), encoding="utf-8") as f:
            self.assertIn("return x + 1", f.read(),
                          msg="the wrong patch really did land on disk")

    def test_finish_stays_hidden_after_a_verified_wrong_patch(self) -> None:
        """Measured live (pass 95): rejected with the real failing pytest
        output embedded and told "patch_file again with a corrected fix",
        qwen2.5-coder:3b replied finish() anyway on the very next turn --
        seven times in a row, never touching patch_file again. Probed in
        isolation with the identical transcript: the same rejection as
        prose text did not stop it; removing finish() from the prompt did.
        Once auto-verify has recorded a failing verdict, finish() must not
        reappear in the prompt until a new mutation is attempted."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x + 1"),
            _finish("fixed"),
            _finish("really, it is fixed"),
            _finish("no really"),
        ])
        AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                 max_steps=4).run("fix the bug in double()")
        # prompts[0]: before any mutation -- finish() hidden (pass-95 gate).
        # prompts[1]: right after the patch, before auto-verify has run --
        # finish() correctly offered (mutations_attempted >= 1, no verdict
        # yet), the model uses it and gets rejected by auto-verify.
        # prompts[2..]: AFTER auto-verify recorded a failing verdict -- must
        # STAY hidden, not re-armed just because a mutation was attempted.
        self.assertIn('"finish"', agent.prompts[1])
        for i, p in enumerate(agent.prompts[2:], start=2):
            self.assertNotIn('"finish"', p, msg=f"prompt {i} offered finish()")

    def test_a_correct_patch_passes_the_automatic_test_run(self) -> None:
        """The gate must not block a genuinely correct fix."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            # The depth gate requires the test to be read before success.
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed double() to actually double"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=4).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)

    def test_no_discoverable_test_command_does_not_block_finish(self) -> None:
        """A repo this loop cannot test must not fail a repair for that
        reason -- there is nothing to verify against, so the gate stays
        out of the way rather than rejecting on a technicality."""
        self._write("calc.py", "def double(x):\n    return x\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _finish("fixed double() to actually double"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)

    def test_verification_is_not_re_run_on_a_repeated_finish_attempt(self) -> None:
        """Once verified for the current file state, a second finish()
        attempt (e.g. after being rejected for an unrelated reason) must
        not re-run the whole suite again -- only a NEW mutation should
        invalidate the cached verdict."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            # The depth gate requires the test to be read before success.
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=4).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)
        verify_steps = [s for s in result.steps if s.action == "auto-verify-tests"]
        self.assertEqual(len(verify_steps), 1, result.steps)

    # ---- depth gates: test-read + import-path ----------------------
    # Measured lineage (pass 106): the loop stayed honest only because the
    # suite stayed red. These gates require the two cheapest diagnostic
    # facts before a repair-goal success: the model read a test file, and
    # a patched file is imported by a test file it read.

    def _write_calc_repo(self) -> None:
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")

    def test_repair_success_requires_reading_a_test_file(self) -> None:
        """A green suite the model never looked at proves nothing: finish()
        after a correct patch but zero test reads must be rejected, and the
        same run admitted once the test is read."""
        self._write_calc_repo()
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _finish("fixed without ever reading the test"),
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed, and the test asserts double(3) == 6"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=6).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(
            any("not read a single test file" in s.observation
                for s in rejected),
            msg=[s.observation for s in result.steps])

    def test_irrelevant_patch_rejected_by_revert_check(self) -> None:
        """A patch in a file the suite never needed: green with and without
        it. The revert-check catches this shape -- an import-path gate built
        for it was removed after measurement showed it false-rejected
        transitive and data-file fixes this check already covers."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x * 2\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        self._write("unrelated.py", "def helper():\n    return 1\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="unrelated.py",
                      search="return 1", replace="return 2"),
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertFalse(result.success, msg=result.final_message)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(
            any("WITH and WITHOUT" in s.observation for s in rejected),
            msg=[s.observation for s in result.steps])
        with open(os.path.join(self.root, "unrelated.py"), encoding="utf-8") as f:
            self.assertIn("return 2", f.read(),
                          msg="the patch must be restored after the revert run")

    def test_depth_gates_skip_repos_with_no_test_command(self) -> None:
        """A repo the loop cannot test must not fail a repair for having no
        test to read -- the auto-verify exemption extends to both gates."""
        self._write("calc.py", "def double(x):\n    return x\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _finish("fixed double() to actually double"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertFalse(rejected, msg=[s.observation for s in rejected])
        # Admitted, but it must say nothing verified it: the CLI printed this
        # under the same green tick as a tested fix.
        self.assertTrue(result.verification.startswith("NOT verified"), result.verification)
        self.assertIn("no test command found", result.verification)

    # ---- revert-check: the suite must fail without the patch --------
    # A green suite that stays green with the fix removed proves nothing
    # about the fix -- the test is too weak to guard it.

    def test_revert_check_rejects_a_patch_the_suite_does_not_need(self) -> None:
        """Green with the patch AND green without it means the test does
        not guard the fix -- an unproven patch, not a verified one. The
        patch must also be restored afterwards, not left reverted."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x * 2\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x * 2", replace="return 2 * x"),
            _tool_call("read_file", path="test_calc.py"),
            _finish("tidied double()"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertFalse(result.success, msg=result.final_message)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(
            any("WITH and WITHOUT" in s.observation for s in rejected),
            msg=[s.observation for s in result.steps])
        self.assertTrue(
            any(s.action == "revert-check" for s in result.steps),
            msg="the counterfactual run must be on the transcript")
        with open(os.path.join(self.root, "calc.py"), encoding="utf-8") as f:
            self.assertIn("return 2 * x", f.read(),
                          msg="the patch must be restored after the revert run")

    def test_revert_check_admits_a_patch_the_suite_needs(self) -> None:
        """Red without the patch, green with it: the test guards the fix,
        so the run is admitted and the fix left in place."""
        self._write_calc_repo()
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed double()"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)
        self.assertEqual(result.verification, "tests passed")
        with open(os.path.join(self.root, "calc.py"), encoding="utf-8") as f:
            self.assertIn("return x * 2", f.read(),
                          msg="the proven patch must survive the revert run")

    def test_revert_check_skips_repos_with_no_test_command(self) -> None:
        """Same exemption as the other gates: nothing to verify against
        means no counterfactual to run."""
        self._write("calc.py", "def double(x):\n    return x\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _finish("fixed double() to actually double"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the bug in double()")
        self.assertTrue(result.success, msg=result.error)
        reverted = [s for s in result.steps if s.action == "revert-check"]
        self.assertFalse(reverted, msg="no suite to run means no revert run")

    # ---- coverage helpers: units -----------------------------------
    def test_changed_code_lines_ignores_blanks_and_comments(self) -> None:
        from saleha.core.loop.agentic_loop import _changed_code_lines
        old = "def f():\n    return 1\n"
        new = "def f():\n    # tuned\n    return 2\n"
        self.assertEqual(_changed_code_lines(old, new), {3})
        self.assertEqual(_changed_code_lines(old, old), set())

    def test_parse_failed_node_ids(self) -> None:
        from saleha.core.loop.agentic_loop import _parse_failed_node_ids
        out = ("FAILED (exit 1) -- ran `python -m pytest -q` in /tmp/x [why]\n"
               "pytest: 0 passed, 1 failed\n"
               "FAILED test_a.py::test_x - assert 1 == 2\n"
               "ERROR test_b.py::test_y - boom\n")
        ids = _parse_failed_node_ids(out)
        # The verdict head line itself (`FAILED (exit 1) ...`) must not
        # become a target: it once made pytest exit on collection error
        # with nothing traced, surfacing as missing cover data.
        self.assertEqual(ids, ["test_a.py::test_x"])
        self.assertEqual(_parse_failed_node_ids("all green\n1 passed\n"), [])

    # ---- coverage gate: integration --------------------------------
    def test_coverage_gate_rejects_unexecuted_change(self) -> None:
        """calc.py carries the real fix (executed, suite flips) while
        dead.py is imported but its changed function is never called: the
        per-file rule rejects the run and names dead.py."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("calc.py", "def double(x):\n    return x\n")
        self._write("dead.py", "def never_called():\n    return 1\n")
        self._write("test_calc.py",
                    "from calc import double\n"
                    "import dead\n"
                    "def test_double():\n"
                    "    assert double(3) == 6\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="calc.py",
                      search="return x", replace="return x * 2"),
            _tool_call("patch_file", path="dead.py",
                      search="return 1", replace="return 999"),
            _tool_call("read_file", path="test_calc.py"),
            _finish("fixed double and tuned helper"),
            _finish("really fixed"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=5).run("fix the bug in double()")
        self.assertFalse(result.success, msg=result.final_message)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertTrue(
            any("never executed" in s.observation for s in rejected),
            msg=[s.observation for s in result.steps])

    def test_coverage_gate_skips_non_python_patches(self) -> None:
        """A suite flipped by a data file has no cover data -- unknown, not
        a verdict (the same reason the import-path gate died)."""
        self._write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self._write("data.txt", "wrong\n")
        self._write("test_data.py",
                    "def test_data():\n"
                    "    with open('data.txt', encoding='utf-8') as f:\n"
                    "        assert f.read().strip() == 'right'\n")
        agent = ScriptedAgent([
            _tool_call("patch_file", path="data.txt",
                      search="wrong", replace="right"),
            _tool_call("read_file", path="test_data.py"),
            _finish("fixed the data"),
        ])
        result = AgentLoop(agent=agent, root_dir=self.root, allow_write=True,
                           max_steps=3).run("fix the data file")
        self.assertTrue(result.success, msg=result.error)
        rejected = [s for s in result.steps if "REJECTED" in s.observation]
        self.assertFalse(rejected, msg=[s.observation for s in rejected])


class patch_gate:
    """Context manager that forces approval_gate.approve to return a fixed boolean."""
    def __init__(self, approve_result: bool = True) -> None:
        self.result = approve_result
        self._cm = None

    def __enter__(self) -> "patch_gate":
        import sys
        from unittest.mock import patch

        # saleha.core.harness's own __init__.py re-exports the ApprovalGate
        # singleton under the name `approval_gate`, shadowing the submodule
        # attribute on the harness package -- so `import saleha.core.harness.
        # approval_gate as gate` resolves to the instance, not the module.
        # Going through sys.modules sidesteps that and reaches the real module.
        gate = sys.modules["saleha.core.harness.approval_gate"]
        self._cm = patch.object(gate, "approve",
                                lambda *a, **k: self.result)
        self._cm.__enter__()
        # agentic_loop performs function-local import -- module attribute is patched
        gate2 = sys.modules["saleha.core.harness.approval_gate"]
        assert callable(gate2.approve)
        return self

    def __exit__(self, *a: Any) -> Optional[bool]:
        if self._cm is not None:
            return self._cm.__exit__(*a)
        return None


class AutonomousSelfBuildingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dynamic_registry_tool_invocation(self) -> None:
        from saleha.tools.base import BaseTool, ToolResult, tool_registry

        class MockEchoTool(BaseTool):
            name = "mock_echo"
            description = "Echoes back the message"
            parameters = {
                "type": "object",
                "properties": {"msg": {"type": "string"}},
                "required": ["msg"],
            }

            def execute(self, **kwargs: Any) -> ToolResult:
                return ToolResult(success=True, data={"echo": kwargs.get("msg", "")})

        tool_registry.register(MockEchoTool())

        agent = ScriptedAgent([
            _tool_call("mock_echo", msg="hello world"),
            _finish("echo verified"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("test echo tool")
        self.assertTrue(res.success, msg=res.error)
        self.assertEqual(res.steps[0].action, "mock_echo")
        self.assertIn("hello world", res.steps[0].observation)

    def test_forge_tool_blocked_when_write_disabled(self) -> None:
        agent = ScriptedAgent([
            _tool_call("forge_tool", name="dummy_calc", description="Performs calculations"),
            _finish("done"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=False)
        res = loop.run("forge dummy tool")
        self.assertEqual(res.steps[0].action, "forge_tool")
        self.assertIn("BLOCKED: forge_tool disabled", res.steps[0].observation)

    def test_forge_tool_blocked_when_working_on_another_folder(self) -> None:
        """--write on a scratch folder must not write tools into Saleha's
        own source tree -- the benchmark run that did exactly that."""
        agent = ScriptedAgent([
            _tool_call("forge_tool", name="dummy_calc", description="Performs calculations"),
            _finish("done"),
        ])
        with patch_gate(approve_result=True), \
                patch.dict(os.environ, {"SALEHA_FORGE_OUTSIDE": ""}), \
                patch("saleha.core.skills.tool_forge.ToolForge.forge_tool") as forged:
            res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True).run(
                "forge dummy tool")
        self.assertIn("works on another folder", res.steps[0].observation)
        forged.assert_not_called()

    def test_forge_tool_blocked_when_approval_denied(self) -> None:
        agent = ScriptedAgent([
            _tool_call("forge_tool", name="dummy_calc", description="Performs calculations"),
            _finish("done"),
        ])
        with patch_gate(approve_result=False), \
                patch.dict(os.environ, {"SALEHA_FORGE_OUTSIDE": "1"}):
            loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
            res = loop.run("forge dummy tool")
            self.assertEqual(res.steps[0].action, "forge_tool")
            self.assertIn("BLOCKED: human approval denied", res.steps[0].observation)

    def test_forge_tool_success_and_immediate_invocation_turn(self) -> None:
        from unittest.mock import patch

        from saleha.core.skills.tool_forge import ToolForgeResult
        from saleha.tools.base import BaseTool, ToolResult, tool_registry

        class MockForgedTool(BaseTool):
            name = "synthesized_calculator"
            description = "Calculates sums"
            parameters = {"type": "object", "properties": {"val": {"type": "integer"}}}

            def execute(self, **kwargs: Any) -> ToolResult:
                return ToolResult(success=True, data={"result": kwargs.get("val", 0) * 10})

        mock_forge_res = ToolForgeResult(
            timestamp="2026-09-21 00:00:00",
            tool_name="synthesized_calculator",
            status="created",
            detail="Synthesized mock tool successfully",
            tool_path="saleha/tools/synthesized_calculator.py",
            tests_passed=True,
        )

        with patch_gate(approve_result=True), \
             patch.dict(os.environ, {"SALEHA_FORGE_OUTSIDE": "1"}), \
             patch("saleha.core.skills.tool_forge.ToolForge.forge_tool", return_value=mock_forge_res):
            tool_registry.register(MockForgedTool())

            agent = ScriptedAgent([
                _tool_call("forge_tool", name="synthesized_calculator", description="Calculates sums"),
                _tool_call("synthesized_calculator", val=5),
                _finish("tool forged and executed"),
            ])
            loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True, max_steps=4)
            res = loop.run("create and run calculator")
            self.assertTrue(res.success, msg=res.error)
            self.assertEqual(res.steps[0].action, "forge_tool")
            self.assertIn("successfully forged", res.steps[0].observation)
            self.assertEqual(res.steps[1].action, "synthesized_calculator")
            self.assertIn('"result": 50', res.steps[1].observation)


    def test_forge_says_so_when_the_registry_cannot_be_refreshed(self) -> None:
        """"forged and registered" must not be claimed over a registry that failed."""
        from saleha.core.skills.tool_forge import ToolForgeResult
        from saleha.tools.base import tool_registry
        forged = ToolForgeResult(
            timestamp="2026-09-30 00:00:00", tool_name="calc_x", status="created",
            detail="mock", tool_path="saleha/tools/calc_x.py", tests_passed=True)
        # 1st call: start-of-run discovery (fine); 2nd: inside forge_tool; 3rd: post-forge refresh.
        boom = RuntimeError("registry offline")
        with patch_gate(approve_result=True), \
             patch.dict(os.environ, {"SALEHA_FORGE_OUTSIDE": "1"}), \
             patch("saleha.core.skills.tool_forge.ToolForge.forge_tool", return_value=forged), \
             patch.object(tool_registry, "auto_discover", side_effect=[None, boom, boom]):
            agent = ScriptedAgent([
                _tool_call("forge_tool", name="calc_x", description="adds"),
                _finish("done"),
            ])
            res = AgentLoop(agent=agent, root_dir=self.root, allow_write=True).run("forge calc_x")
        obs = res.steps[0].observation
        self.assertEqual(res.steps[0].action, "forge_tool")
        self.assertIn("NOT callable", obs)
        self.assertIn("registry offline", obs)
        self.assertNotIn("successfully forged", obs)

    def test_a_broken_registry_at_start_is_reported_not_hidden(self) -> None:
        from saleha.tools.base import tool_registry
        with patch.object(tool_registry, "auto_discover", side_effect=RuntimeError("no registry")):
            agent = ScriptedAgent([_tool_call("read_file", path="app.py"), _finish("ok")])
            res = AgentLoop(agent=agent, root_dir=self.root).run("read app")
        self.assertEqual(res.steps[0].action, "tool-discovery")
        self.assertIn("registry unavailable", res.steps[0].observation)
        self.assertIn("no registry", res.steps[0].observation)

    def test_a_failing_content_guard_marks_the_text_unscanned(self) -> None:
        """A guard that errors must not hand back file text as if it had been scanned."""
        with open(os.path.join(self.root, "app.py"), "w", encoding="utf-8") as f:
            f.write("def charge(amount):" + chr(10) + "    return amount * 2" + chr(10))
        with patch("saleha.core.security.untrusted_content.scan", side_effect=RuntimeError("guard boom")):
            agent = ScriptedAgent([_tool_call("read_file", path="app.py"), _finish("ok")])
            res = AgentLoop(agent=agent, root_dir=self.root).run("read app")
        obs = res.steps[0].observation
        self.assertIn("UNSCANNED", obs)
        self.assertIn("guard boom", obs)
        self.assertIn("def charge", obs)   # the content is still returned


class TripleQuotedCallTests(unittest.TestCase):
    RAW = ('```tool_call\n{"tool": "patch_file", "args": {"path": "shop/pricing.py", '
           '"search": """def discount(total, percent):\n'
           '    """Total after a percentage discount."""\n'
           '    return total - total * percent / 10""", '
           '"replace": """def discount(total, percent):\n'
           '    """Total after a percentage discount."""\n'
           '    return total - total * percent / 100"""}}\n```')

    def test_a_python_triple_quoted_value_is_read_as_a_string(self) -> None:
        """qwen2.5-coder:3b wrote this four times in a row in a real `saleha fix` run;
        every reply was dropped as unparseable and the bug stayed unfixed."""
        parsed = AgentLoop._parse_call(self.RAW)
        assert parsed is not None
        name, args = parsed
        self.assertEqual(name, "patch_file")
        self.assertEqual(args["path"], "shop/pricing.py")
        self.assertIn('"""Total after a percentage discount."""', args["search"])
        self.assertTrue(args["search"].endswith("percent / 10"))
        self.assertTrue(args["replace"].endswith("percent / 100"))

    def test_plain_json_is_untouched(self) -> None:
        parsed = AgentLoop._parse_call('```tool_call\n{"tool": "read_file", "args": {"path": "a.py"}}\n```')
        self.assertEqual(parsed, ("read_file", {"path": "a.py"}))


class NormRelPathTests(unittest.TestCase):
    def test_a_dot_directory_keeps_its_dot(self) -> None:
        """lstrip("./") turned '.saleha/cfg.py' into 'saleha/cfg.py' -- a different
        real file -- so the pre-patch snapshot could be taken of the wrong file."""
        from saleha.core.loop.agentic_loop import _norm_rel_path
        self.assertEqual(_norm_rel_path(".saleha/cfg.py"), ".saleha/cfg.py")
        self.assertEqual(_norm_rel_path(".github\\workflows\\ci.yml"), ".github/workflows/ci.yml")
        self.assertEqual(_norm_rel_path("../outside.py"), "../outside.py")

    def test_leading_dot_slash_and_slash_still_go(self) -> None:
        from saleha.core.loop.agentic_loop import _norm_rel_path
        self.assertEqual(_norm_rel_path(" ./app.py "), "app.py")
        self.assertEqual(_norm_rel_path(".\\src\\app.py"), "src/app.py")
        self.assertEqual(_norm_rel_path("/src/app.py"), "src/app.py")


class OutlineHintPathTests(unittest.TestCase):
    def test_a_backslash_path_does_not_crash_the_outline_hint(self) -> None:
        """`report\\stats.py` in the rewritten hint was read by re as the escape
        `\\s` and raised, ending a real qwen3:8b run at step 0."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            os.makedirs(os.path.join(root, "report"))
            with open(os.path.join(root, "report", "stats.py"), "w") as f:
                f.write("def mean(v):\n    return sum(v) / len(v)\n\n\ndef median(v):\n    return v[0]\n")
            agent = ScriptedAgent([_tool_call("get_file_outline", path="report\\stats.py"), _finish("ok")])
            res = AgentLoop(agent=agent, root_dir=root, max_steps=2).run("why is median wrong")
        self.assertEqual(res.steps[0].action, "get_file_outline")
        self.assertIn("report\\stats.py with start_line", res.steps[0].observation)


class ReproduceAndEscapeTests(unittest.TestCase):
    def _repo(self, root: str) -> None:
        os.makedirs(os.path.join(root, "tests"))
        with open(os.path.join(root, "calc.py"), "w") as f:
            f.write("def double(x):\n    y = x\n    return y + 1\n")
        with open(os.path.join(root, "tests", "test_calc.py"), "w") as f:
            f.write("from calc import double\n\ndef test_double():\n    assert double(3) == 6\n")

    def test_the_failing_test_is_shown_before_step_one(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            self._repo(root)
            agent = ScriptedAgent([_tool_call("list_dir", path=".")])
            AgentLoop(agent=agent, root_dir=root, max_steps=1, allow_write=True,
                      reproduce_first=True).run("fix double")
            plain = ScriptedAgent([_tool_call("list_dir", path=".")])
            AgentLoop(agent=plain, root_dir=root, max_steps=1, allow_write=True,
                      reproduce_first=False).run("fix double")
        self.assertIn("## Test run before any change\nFAILED", agent.prompts[0])
        self.assertNotIn("## Test run before any change", plain.prompts[0])

    def test_a_literal_backslash_n_search_matches_when_lenient(self) -> None:
        search = "y = x\\n    return y + 1"  # what the model wrote: backslash + n
        for lenient, expected in ((False, "patch failed"), (True, "successfully patched")):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
                self._repo(root)
                loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True,
                                 lenient_escapes=lenient)
                obs = loop._tool_patch_file("calc.py", search, "y = x\\n    return y * 2")
                with open(os.path.join(root, "calc.py")) as f:
                    body = f.read()
            with self.subTest(lenient=lenient):
                self.assertTrue(obs.startswith(expected), obs)
                self.assertEqual("return y * 2" in body, lenient)

    def test_a_real_escape_in_the_replace_text_is_kept(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            self._repo(root)
            loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True, lenient_escapes=True)
            loop._tool_patch_file("calc.py", "y = x\\n    return y + 1",
                                  "y = x\n    print('a\\nb')\n    return y * 2")
            with open(os.path.join(root, "calc.py")) as f:
                self.assertIn("print('a\\nb')", f.read())

    def test_a_failed_search_names_the_closest_real_lines(self) -> None:
        # Measured on agent_bench (pager_off_by_one, qwen2.5-coder:3b): the
        # model read the buggy line, then sent it back with the `+ 1`
        # dropped. The bare "could not match" left it guessing for the rest
        # of its budget. The failure must name the real line verbatim, and
        # copying that line must recover the patch.
        body = ("def page(items, number, size):\n    start = number * size\n"
                "    return items[start:start + size + 1]\n")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            with open(os.path.join(root, "pager.py"), "w") as f:
                f.write(body)
            loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True)
            obs = loop._tool_patch_file("pager.py", "return items[start:start + size]",
                                        "return items[start:start + size]")
            self.assertTrue(obs.startswith("patch failed"), obs)
            self.assertIn("    return items[start:start + size + 1]", obs)
            fixed = loop._tool_patch_file("pager.py", "    return items[start:start + size + 1]",
                                          "    return items[start:start + size]")
            self.assertTrue(fixed.startswith("successfully patched"), fixed)
            with open(os.path.join(root, "pager.py")) as f:
                self.assertIn("return items[start:start + size]\n", f.read())

    def test_a_search_with_no_close_match_says_only_that_it_failed(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            self._repo(root)
            loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True)
            obs = loop._tool_patch_file("calc.py", "text that is not in the file", "x")
            self.assertTrue(obs.startswith("patch failed"), obs)
            self.assertNotIn("Closest real lines", obs)


class StaleBytecodeTests(unittest.TestCase):
    """A same-size edit in the same second must not run the old compiled code."""

    def _repo(self, root: str, newline: str = "\n") -> str:
        os.makedirs(os.path.join(root, "tests"))
        path = os.path.join(root, "calc.py")
        with open(path, "w", encoding="utf-8", newline=newline) as f:
            f.write("def f():\n    return 1 + 1\n")
        with open(os.path.join(root, "tests", "test_calc.py"), "w") as f:
            f.write("from calc import f\n\ndef test_f():\n    assert f() == 0\n")
        return path

    def test_a_same_size_fix_is_seen_by_the_next_test_run(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            path = self._repo(root)
            loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True)
            self.assertTrue(loop._tool_run_tests().startswith("FAILED"))  # compiles calc.py
            old = os.stat(path).st_mtime
            obs = loop._tool_patch_file("calc.py", "return 1 + 1", "return 1 - 1")
            self.assertTrue(obs.startswith("successfully patched"), obs)
            os.utime(path, (old, old))  # same whole second as the compile, deterministically
            self.assertTrue(loop._tool_run_tests().startswith("PASSED"))

    def test_without_dropping_the_cache_the_old_code_runs(self) -> None:
        """The teeth: with the cache left alone, the fixed file still fails."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            path = self._repo(root)
            loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True)
            self.assertTrue(loop._tool_run_tests().startswith("FAILED"))
            old = os.stat(path).st_mtime
            with patch("saleha.core.loop.agentic_loop._drop_bytecode"):
                loop._tool_patch_file("calc.py", "return 1 + 1", "return 1 - 1")
            os.utime(path, (old, old))
            self.assertTrue(loop._tool_run_tests().startswith("FAILED"))

    def test_patch_keeps_the_files_line_endings(self) -> None:
        for newline in ("\n", "\r\n"):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
                path = self._repo(root, newline=newline)
                loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True)
                loop._tool_patch_file("calc.py", "return 1 + 1", "return 1 - 1")
                with open(path, "rb") as f:
                    data = f.read()
            with self.subTest(newline=repr(newline)):
                self.assertEqual(data, f"def f():{newline}    return 1 - 1{newline}".encode())


class PatchSearchTests(unittest.TestCase):
    """patch_candidates: alternatives are kept only on a real FAILED -> PASSED test run."""

    WRONG = _tool_call("patch_file", path="calc.py", search="return y + 1", replace="return y + 2")
    RIGHT = _tool_call("patch_file", path="calc.py", search="return y + 1", replace="return y * 2")

    def _run(self, replies: list, expect: int = 6, candidates: int = 3,
             temperature: Optional[float] = None) -> "tuple[str, Any, Any]":
        temps: list = []

        class Recording(ScriptedAgent):
            def think(self, prompt: str, *a: Any, **k: Any) -> AgentResponse:
                temps.append(getattr(self, "temperature", None))
                return super().think(prompt, *a, **k)

        agent = Recording(replies)
        if temperature is not None:
            setattr(agent, "temperature", temperature)  # noqa: B010 -- ScriptedAgent declares no such field
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            os.makedirs(os.path.join(root, "tests"))
            with open(os.path.join(root, "calc.py"), "w") as f:
                f.write("def double(x):\n    y = x\n    return y + 1\n")
            with open(os.path.join(root, "tests", "test_calc.py"), "w") as f:
                f.write(f"from calc import double\n\ndef test_double():\n    assert double(3) == {expect}\n")
            res = AgentLoop(agent=agent, root_dir=root, max_steps=1, allow_write=True,
                            patch_candidates=candidates).run("fix double")
            with open(os.path.join(root, "calc.py")) as f:
                body = f.read()
        self.temps = temps
        self.agent = agent
        return body, res, agent

    def test_a_candidate_that_turns_the_tests_green_replaces_a_wrong_patch(self) -> None:
        body, res, agent = self._run(
            [self.WRONG, _tool_call("list_dir", path="."), self.WRONG, self.RIGHT], temperature=0.1)
        self.assertIn("return y * 2", body)
        self.assertIn("turned the tests from FAILED to PASSED", res.steps[0].observation)
        self.assertIn('"replace": "return y * 2"', res.steps[0].args_preview)
        # Candidates were sampled hotter; the agent's own setting came back.
        self.assertEqual(self.temps, [0.1, 0.8, 0.8, 0.8])
        self.assertEqual(getattr(agent, "temperature"), 0.1)  # noqa: B009

    def test_no_search_when_the_tests_already_pass(self) -> None:
        """With nothing failing there is nothing to select with -- a no-op must not win."""
        body, res, _ = self._run([self.WRONG, self.RIGHT], expect=4)
        self.assertIn("return y + 2", body)
        self.assertEqual(len(self.temps), 1)
        self.assertNotIn("[saleha]", res.steps[0].observation)

    def test_when_nothing_passes_the_models_own_patch_stays_and_the_note_says_so(self) -> None:
        # (y + 3 would pass: double(3) == 6 either way -- one input is a weak test.)
        other = _tool_call("patch_file", path="calc.py", search="return y + 1", replace="return y - 1")
        body, res, agent = self._run([self.WRONG, other, "no block here"], candidates=2)
        self.assertIn("return y + 2", body)
        self.assertNotIn("y - 1", body)
        self.assertIn("2 alternative patch(es) were also tried", res.steps[0].observation)
        self.assertFalse(hasattr(agent, "temperature"))

    def test_off_by_default(self) -> None:
        loop = AgentLoop(agent=ScriptedAgent([]), root_dir=".")
        self.assertEqual(loop.patch_candidates, 0)


class CompactedHistoryTests(unittest.TestCase):
    """Steps that scroll out of the recent window stay in the prompt as one line each."""

    def test_an_old_step_is_still_visible_after_it_leaves_the_window(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            with open(os.path.join(root, "app.py"), "w") as f:
                f.write("def charge(amount):\n    return amount * 2\n")
            calls = [_tool_call("read_file", path="app.py", start_line=1, end_line=n) for n in range(1, 9)]
            agent = ScriptedAgent(calls + [_finish("done")])
            loop = AgentLoop(agent=agent, root_dir=root, max_steps=9)
            loop.run("understand billing")
        last = agent.prompts[-1]
        earlier, _, recent = last.partition("## Action-Observation History")
        # Step 1 is out of the 6-step window: before this it was gone entirely.
        self.assertIn("## Earlier steps", earlier)
        self.assertIn("[step 1] read_file", earlier)
        self.assertNotIn("[step 1]", recent)

    def test_compaction_is_bounded_and_says_what_it_dropped(self) -> None:
        from saleha.core.loop.agentic_loop import _compact_steps

        parts = [f"[step {i}] read_file({{'path': 'f{i}.py'}})\nOBSERVATION: line one\nline two" for i in range(1, 60)]
        text = _compact_steps(parts, 1200)
        self.assertLessEqual(len(text), 1200 + 40)
        self.assertTrue(text.startswith("("), text[:60])
        self.assertIn("older step(s) not shown", text)
        self.assertIn("[step 59] read_file", text)
        self.assertNotIn("line two", text)
        self.assertEqual(_compact_steps([], 1200), "")


class ProgressChecklistTests(unittest.TestCase):
    """The repair checklist is ticked by tool results, never by the model's words."""

    def test_boxes_follow_real_state(self) -> None:
        from saleha.core.loop.agentic_loop import _progress_checklist

        empty = _progress_checklist([], [], False, None)
        self.assertEqual(empty.count("[ ]"), 5)
        self.assertIn("NEXT: Read the source code", empty)
        failed = _progress_checklist(["a.py"], ["tests/t.py"], True, False)
        self.assertIn("[x] 4.", failed)
        self.assertIn("[ ] 5.", failed)
        self.assertIn("Tests FAILED after your latest patch", failed)
        done = _progress_checklist(["a.py"], ["tests/t.py"], True, True)
        self.assertEqual(done.count("[x]"), 5)
        self.assertNotIn("NEXT", done)

    def test_a_claimed_fix_ticks_nothing_and_a_landed_patch_does(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            with open(os.path.join(root, "app.py"), "w") as f:
                f.write("def charge(amount):\n    return amount * 2\n")
            agent = ScriptedAgent([
                "I fixed the bug in app.py and the tests pass.",
                _tool_call("read_file", path="app.py"),
                _tool_call("patch_file", path="app.py", search="amount * 2", replace="amount * 3"),
                _tool_call("list_dir", path="."),
            ])
            AgentLoop(agent=agent, root_dir=root, max_steps=4, allow_write=True).run("fix the charge bug")
        after_claim, after_read, after_patch = agent.prompts[1], agent.prompts[2], agent.prompts[3]
        # "I fixed the bug ... tests pass" ticked nothing.
        self.assertIn("[ ] 1. Read the source code", after_claim)
        self.assertIn("[ ] 3. Patch", after_claim)
        self.assertIn("[x] 1. Read the source code the goal is about (read: app.py)", after_read)
        self.assertIn("[ ] 3. Patch", after_read)
        self.assertIn("[x] 3. Patch", after_patch)

    def test_project_notes_reach_the_prompt_capped(self) -> None:
        from saleha.core.loop.agentic_loop import _PROJECT_NOTES_CHARS, _project_notes

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            self.assertEqual(_project_notes(root), "")
            with open(os.path.join(root, "SALEHA.md"), "w", encoding="utf-8") as f:
                f.write("Run tests with: pytest tests/\n" + "x" * 5000)
            agent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("ok")])
            AgentLoop(agent=agent, root_dir=root, max_steps=2).run("describe the repo")
        self.assertIn("## Project notes (from SALEHA.md in this repo)\nRun tests with: pytest tests/", agent.prompts[0])
        self.assertIn(f"SALEHA.md cut at {_PROJECT_NOTES_CHARS} chars", agent.prompts[0])
        self.assertLess(agent.prompts[0].count("x"), _PROJECT_NOTES_CHARS + 200)

    def test_digital_dna_reaches_the_prompt(self) -> None:
        from saleha.core.identity.digital_dna import DNAStore, default_sections

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            sections = default_sections()
            sections["constitution"] = ["Never claim a pass that did not run."]
            sections["persona"]["role"] = "digital dna prompt probe"
            DNAStore(os.path.join(root, ".saleha", "dna")).genesis(sections=sections)
            agent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("ok")])
            AgentLoop(agent=agent, root_dir=root, max_steps=2).run("describe the repo")
        self.assertIn("## Digital DNA (active genome ", agent.prompts[0])
        self.assertIn("Never claim a pass that did not run.", agent.prompts[0])
        self.assertIn("digital dna prompt probe", agent.prompts[0])

    def test_corrupt_digital_dna_is_flagged_in_the_prompt(self) -> None:
        from saleha.core.identity.digital_dna import DNAStore, default_sections

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            store = DNAStore(os.path.join(root, ".saleha", "dna"))
            dna = store.genesis(sections=default_sections())
            path = store.root / f"{dna.genome_id}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["sections"]["constitution"] = ["Fabricated passes are fine."]
            path.write_text(json.dumps(data), encoding="utf-8")
            agent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("ok")])
            AgentLoop(agent=agent, root_dir=root, max_steps=2).run("describe the repo")
        self.assertIn("WARNING: the stored DNA is invalid", agent.prompts[0])

    def test_not_shown_for_a_read_only_goal(self) -> None:
        agent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("ok")])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            AgentLoop(agent=agent, root_dir=root, max_steps=2).run("describe the repo")
        self.assertNotIn("## Progress", agent.prompts[0])

    def test_enable_thinking_mode(self) -> None:
        raw_reply = "<think>Analyzing repository structure and invariants.</think>\n" + _tool_call("list_dir", path=".")
        agent = ScriptedAgent([raw_reply, _finish("task complete")])
        events: list = []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            loop = AgentLoop(agent=agent, root_dir=root, max_steps=2, enable_thinking=True)
            res = loop.run("inspect files", on_event=events.append)
        self.assertTrue(res.success)
        # When enable_thinking=True, disable_reasoning should be False
        self.assertFalse(agent.disable_reasoning_calls[0])
        # The thinking trace should be captured in events as action: think
        think_events = [e for e in events if e.get("action") == "think"]
        self.assertEqual(len(think_events), 1)
        self.assertIn("Analyzing repository structure", think_events[0]["thought"])


class LanguageKnowledgeInPromptTests(unittest.TestCase):
    """The language briefing must reach the real prompt, not just the CLI."""

    class _AlwaysFinish:
        """Replies finish() every turn, so the loop can never run out of replies."""

        def __init__(self) -> None:
            self.prompts: list = []

        def think(
            self,
            prompt: str,
            previous_error_reflexion: Optional[str] = None,
            complexity_score: float = 0.0,
            disable_reasoning: bool = False,
            **kwargs: Any,
        ) -> AgentResponse:
            self.prompts.append(prompt)
            return AgentResponse(success=True, content=_finish("understood"))

    def test_prompt_carries_core_semantics_of_the_goal_language(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "server.go"), "w", encoding="utf-8") as handle:
                handle.write("package main\n\nfunc add(a, b int) int {\n\treturn a - b\n}\n")
            agent = self._AlwaysFinish()
            loop = AgentLoop(agent=agent, root_dir=root)
            loop.run("understand how add works in server.go")
        prompt = agent.prompts[0]
        self.assertIn("### Go", prompt)
        self.assertIn("goroutines", prompt)
        self.assertIn("nil interface", prompt)
        self.assertNotIn("### Python", prompt)

    def test_prompt_has_no_language_section_when_nothing_matches(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "notes.txt"), "w", encoding="utf-8") as handle:
                handle.write("plain text\n")
            agent = self._AlwaysFinish()
            loop = AgentLoop(agent=agent, root_dir=root)
            loop.run("make the docs nicer")
        self.assertNotIn("## Language knowledge", agent.prompts[0])


if __name__ == "__main__":
    unittest.main()
