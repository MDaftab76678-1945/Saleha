"""Ground-truth tests for OctopusMinimalRunner (parallel arms + diff judge + DPO)."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from typing import Any, List, Optional

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.octopus_minimal import ArmSpec, OctopusMinimalRunner


def _reply(content: str) -> AgentResponse:
    return AgentResponse(content=content, success=True)


class _ArmModel:
    def __init__(
        self,
        replies: List[AgentResponse],
        *,
        barrier: Optional[threading.Barrier] = None,
    ) -> None:
        self.replies = list(replies)
        self.barrier = barrier
        self.temps: List[Any] = []
        self.prompts: List[str] = []

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Any = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> AgentResponse:
        if self.barrier is not None and not self.prompts:
            self.barrier.wait(timeout=5.0)
        self.prompts.append(prompt)
        self.temps.append(kwargs.get("temperature"))
        if not self.replies:
            return _reply('```tool_call\n{"tool": "finish", "args": {"summary": "done"}}\n```')
        return self.replies.pop(0)


def _make_buggy_repo(tmp_path: Path) -> str:
    (tmp_path / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n",
        encoding="utf-8",
    )
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    py = Path(sys.executable).as_posix()
    return f"{py} -m pytest test_calc.py -q"


def test_octopus_parallel_arms_pick_verified_winner_and_harvest_dedup_dpo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    verify_cmd = _make_buggy_repo(repo)
    barrier = threading.Barrier(2)

    wrong_replies = [
        _reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return a * b"}}\n```'),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "wrong fix"}}\n```'),
    ]
    right_replies = [
        _reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return a + b"}}\n```'),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "right fix"}}\n```'),
    ]

    bad_arm_model = _ArmModel(wrong_replies, barrier=barrier)
    good_arm_model = _ArmModel(right_replies, barrier=barrier)

    arms = [
        ArmSpec("wrong_arm", lambda: bad_arm_model, temperature=0.0, strategy_hint="try multiply", max_steps=3),
        ArmSpec("right_arm", lambda: good_arm_model, temperature=0.4, strategy_hint="fix addition", max_steps=3),
    ]

    traj = tmp_path / "trajectories.jsonl"
    dpo = tmp_path / "dpo.jsonl"
    runner = OctopusMinimalRunner(repo, max_workers=2)
    res1 = runner.run("Fix add() in calc.py", verify_cmd, arms, trajectory_path=traj, dpo_path=dpo)

    assert res1.solved is True
    assert res1.winner_name == "right_arm"
    assert res1.applied_files == ["calc.py"]
    assert res1.trajectory_written is True
    assert res1.dpo_pair_written is True
    assert "return a + b" in (repo / "calc.py").read_text(encoding="utf-8")
    assert bad_arm_model.temps[0] == 0.0
    assert good_arm_model.temps[0] == 0.4
    assert "fix addition" in good_arm_model.prompts[0]

    dpo_row = json.loads(dpo.read_text(encoding="utf-8").splitlines()[0])
    assert "+    return a + b" in dpo_row["chosen"]
    assert "+    return a * b" in dpo_row["rejected"]

    # Re-running same goal/diff must be deduplicated (zero fake volume)
    (repo / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8")
    res2 = runner.run(
        "Fix add() in calc.py",
        verify_cmd,
        [
            ArmSpec("wrong_arm", lambda: _ArmModel(list(wrong_replies)), max_steps=3),
            ArmSpec("right_arm", lambda: _ArmModel(list(right_replies)), max_steps=3),
        ],
        trajectory_path=traj,
        dpo_path=dpo,
    )
    assert res2.solved is True
    assert res2.trajectory_written is False
    assert res2.dpo_pair_written is False
    assert len(traj.read_text(encoding="utf-8").splitlines()) == 1
    assert len(dpo.read_text(encoding="utf-8").splitlines()) == 1


def test_octopus_tie_breaks_by_smallest_real_diff(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    verify_cmd = _make_buggy_repo(repo)

    noisy_pass = [
        _reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "# note 1\\n    # note 2\\n    # note 3\\n    return a + b"}}\n```'),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "noisy"}}\n```'),
    ]
    clean_pass = [
        _reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return a + b"}}\n```'),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "clean"}}\n```'),
    ]

    runner = OctopusMinimalRunner(repo, max_workers=2)
    res = runner.run(
        "Fix add()",
        verify_cmd,
        [
            ArmSpec("noisy", lambda: _ArmModel(noisy_pass), max_steps=3),
            ArmSpec("clean", lambda: _ArmModel(clean_pass), max_steps=3),
        ],
    )

    assert res.solved is True
    assert res.winner_name == "clean"
    assert res.winner_diff_lines == 2
    assert "# note 1" not in (repo / "calc.py").read_text(encoding="utf-8")


def test_octopus_leaves_repo_untouched_when_all_arms_fail(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    verify_cmd = _make_buggy_repo(repo)
    original = (repo / "calc.py").read_text(encoding="utf-8")

    bad1 = [_reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return 0"}}\n```')]
    bad2 = [_reply('```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return -1"}}\n```')]

    runner = OctopusMinimalRunner(repo, max_workers=2)
    res = runner.run(
        "Fix add()",
        verify_cmd,
        [
            ArmSpec("bad1", lambda: _ArmModel(bad1), max_steps=2),
            ArmSpec("bad2", lambda: _ArmModel(bad2), max_steps=2),
        ],
    )

    assert res.solved is False
    assert res.winner_name == ""
    assert res.applied_files == []
    assert (repo / "calc.py").read_text(encoding="utf-8") == original


def test_octopus_skips_identical_chosen_rejected_dpo_pair(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    verify_cmd = _make_buggy_repo(repo)
    same_patch = _reply(
        '```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", '
        '"search": "return a - b", "replace": "return a + b"}}\n```'
    )
    winner = [same_patch, _reply('```tool_call\n{"tool": "finish", "args": {"summary": "ok"}}\n```')]
    # Applies the exact same diff, then hits max_steps without calling finish.
    loser = [same_patch]
    dpo = tmp_path / "dpo.jsonl"

    runner = OctopusMinimalRunner(repo, max_workers=2)
    res = runner.run(
        "Fix add()",
        verify_cmd,
        [
            ArmSpec("winner", lambda: _ArmModel(winner), max_steps=3),
            ArmSpec("loser", lambda: _ArmModel(loser), max_steps=1),
        ],
        dpo_path=dpo,
    )
    assert res.solved is True
    assert res.dpo_pair_written is False
    assert not dpo.exists()
