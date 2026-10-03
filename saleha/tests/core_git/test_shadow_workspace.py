"""
Tests for Saleha Core: Git-Backed Shadow Workspace & Anti-Anchor Rollback Engine.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

from saleha.core.git.shadow_workspace import GitShadowWorkspace, ShadowCheckpoint, RollbackResult


class TestGitShadowWorkspace(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="saleha_shadow_test_")
        # Initialize a real git repo in the tempdir
        subprocess.run(["git", "init"], cwd=self.tmp, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@saleha.ai"], cwd=self.tmp, check=True)
        subprocess.run(["git", "config", "user.name", "Saleha Tester"], cwd=self.tmp, check=True)

        # Create initial test files
        self.main_file = os.path.join(self.tmp, "main.py")
        with open(self.main_file, "w", encoding="utf-8") as f:
            f.write("def calculate_tax(amount):\n    return amount * 0.1\n")

        self.util_file = os.path.join(self.tmp, "utils.py")
        with open(self.util_file, "w", encoding="utf-8") as f:
            f.write("# Utility functions\n")

        subprocess.run(["git", "add", "."], cwd=self.tmp, check=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=self.tmp, check=True)

        self.shadow_ws = GitShadowWorkspace(root_dir=self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_git_checkpoint_creation_and_isolated_staging(self) -> None:
        cp = self.shadow_ws.create_checkpoint(label="clean_baseline", step=0)

        self.assertTrue(cp.is_git_backed)
        self.assertIsNotNone(cp.tree_sha)
        self.assertIsNotNone(cp.commit_sha)

        # Assert real git index and staging area are 100% clean
        status = subprocess.run(["git", "diff", "--staged", "--name-only"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(status.stdout.strip(), "", "Real git staging must not be modified by shadow index")

    def test_rollback_reverts_broken_mutations_and_deletes_rogue_files(self) -> None:
        # Step 0: Take baseline checkpoint
        baseline = self.shadow_ws.create_checkpoint(label="before_mutation", step=0)

        # Step 1: Agent performs a bad mutation on main.py
        with open(self.main_file, "w", encoding="utf-8") as f:
            f.write("BROKEN SYNTAX ERROR AND CORRUPTED CODE\n")

        # Agent creates a rogue new file
        rogue_file = os.path.join(self.tmp, "rogue_dependency.py")
        with open(rogue_file, "w", encoding="utf-8") as f:
            f.write("# Unwanted hallucinated file\n")

        # Agent accidentally deletes utils.py
        os.remove(self.util_file)

        # Verify state is dirty before rollback
        self.assertTrue(os.path.isfile(rogue_file))
        self.assertFalse(os.path.isfile(self.util_file))
        with open(self.main_file, "r") as f:
            self.assertIn("BROKEN", f.read())

        # EXECUTE PHYSICAL HARD ROLLBACK
        res = self.shadow_ws.rollback(baseline)

        self.assertTrue(res.success, res.message)
        self.assertIn("main.py", res.restored_files)
        self.assertIn("utils.py", res.restored_files)
        self.assertIn("rogue_dependency.py", res.deleted_rogue_files)

        # Assert working directory is 100% restored
        self.assertFalse(os.path.exists(rogue_file), "Rogue file must be completely deleted")
        self.assertTrue(os.path.isfile(self.util_file), "Deleted file must be restored")

        with open(self.main_file, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertEqual(content, "def calculate_tax(amount):\n    return amount * 0.1\n")

    def test_non_git_fallback_snapshotting(self) -> None:
        # Create non-git temporary folder
        non_git_dir = tempfile.mkdtemp(prefix="saleha_nongit_")
        try:
            file_a = os.path.join(non_git_dir, "calc.py")
            with open(file_a, "w") as f:
                f.write("def score(): return 100\n")

            ws = GitShadowWorkspace(root_dir=non_git_dir)
            self.assertFalse(ws.is_git)

            cp = ws.create_checkpoint(label="fs_baseline", step=0)
            self.assertFalse(cp.is_git_backed)

            # Mutate and add rogue file
            with open(file_a, "w") as f:
                f.write("def score(): return 0\n")
            rogue = os.path.join(non_git_dir, "junk.txt")
            with open(rogue, "w") as f:
                f.write("junk data\n")

            # Rollback
            res = ws.rollback(cp)
            self.assertTrue(res.success)
            self.assertFalse(os.path.exists(rogue))
            with open(file_a) as f:
                self.assertEqual(f.read(), "def score(): return 100\n")
        finally:
            shutil.rmtree(non_git_dir, ignore_errors=True)

    def test_checkpoint_pruning(self) -> None:
        ws = GitShadowWorkspace(root_dir=self.tmp, max_checkpoints=3)
        for i in range(5):
            ws.create_checkpoint(label=f"cp_{i}", step=i)

        self.assertEqual(len(ws.list_checkpoints()), 3)
        self.assertEqual(ws.list_checkpoints()[-1]["label"], "cp_4")

    def test_agent_loop_rollback_tool_execution(self) -> None:
        from saleha.core.loop.agentic_loop import AgentLoop
        from saleha.agents.base_agent import AgentResponse

        class DummyAgent:
            def __init__(self, replies):
                self.replies = list(replies)
                self.prompts = []
            def think(self, prompt, **kwargs):
                self.prompts.append(prompt)
                return AgentResponse(success=True, content=self.replies.pop(0) if self.replies else '```json\n{"finish": "done"}\n```')

        agent = DummyAgent([
            '```tool_call\n{"tool": "patch_file", "args": {"path": "main.py", "search": "amount * 0.1", "replace": "amount * 999.0"}}\n```',
            '```tool_call\n{"tool": "rollback_to_checkpoint", "args": {"step": 0}}\n```',
            '```json\n{"finish": "reverted successfully"}\n```',
        ])
        loop = AgentLoop(agent=agent, root_dir=self.tmp, allow_write=True, max_steps=4)
        res = loop.run("test rollback tool")

        self.assertTrue(res.success)
        # Content of main.py must be back to original
        with open(self.main_file, "r") as f:
            self.assertIn("amount * 0.1", f.read())
            self.assertNotIn("999.0", f.read())

    def test_agent_loop_auto_rollback_on_rejection(self) -> None:
        from saleha.core.loop.agentic_loop import AgentLoop
        from saleha.agents.base_agent import AgentResponse

        # Add pytest file
        with open(os.path.join(self.tmp, "pyproject.toml"), "w") as f:
            f.write("[tool.pytest.ini_options]\n")
        with open(os.path.join(self.tmp, "test_main.py"), "w") as f:
            f.write("from main import calculate_tax\ndef test_tax(): assert calculate_tax(100) == 10\n")

        class DummyAgent:
            def __init__(self, replies):
                self.replies = list(replies)
                self.prompts = []
            def think(self, prompt, **kwargs):
                self.prompts.append(prompt)
                return AgentResponse(success=True, content=self.replies.pop(0) if self.replies else '```json\n{"finish": "done"}\n```')

        agent = DummyAgent([
            # Broken patch
            '```tool_call\n{"tool": "patch_file", "args": {"path": "main.py", "search": "amount * 0.1", "replace": "amount * 999.0"}}\n```',
            # Premature finish attempt
            '```json\n{"finish": "I fixed the tax"}\n```',
            # Second attempt
            '```json\n{"finish": "done"}\n```',
        ])
        loop = AgentLoop(agent=agent, root_dir=self.tmp, allow_write=True, max_steps=4, auto_rollback_on_rejection=True)
        res = loop.run("fix tax")

        # Because auto_rollback_on_rejection was True, main.py should have been restored!
        with open(self.main_file, "r") as f:
            content = f.read()
            self.assertIn("amount * 0.1", content)
            self.assertNotIn("999.0", content)


if __name__ == "__main__":
    unittest.main()
