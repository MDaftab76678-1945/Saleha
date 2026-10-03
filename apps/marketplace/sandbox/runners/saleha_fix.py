#!/usr/bin/env python3
"""Saleha Fix: `saleha fix` from the Saleha repo, run for real on pasted code.

Input is a small project: each file starts with a line `=== <path>` (source
files and their pytest tests); text before the first such line is ignored.
JSON works too: {"files": {"<path>": "<text>"}, "test_command": "..."}.
Input that names no files runs the built-in sample bug, and says so.

The sandbox has no network, so no model is asked: Saleha's repair search
tries small one-edit fixes at the lines fault localization ranks, and a fix
is kept only when the proof receipt says PROVEN (the tests pass with it and
fail without it, in a clean checkout). Any other verdict leaves the code as
it was and says why. Artifacts: fix.diff, receipt.md, result.json.

Needs the saleha-fix image (sandbox/images/saleha-fix.Dockerfile).
"""
import json
import os
import re
import subprocess
import sys
import tempfile

MAX_FILES = 40
MAX_BYTES = 256 * 1024
SEARCH_BUDGET_S = 60.0
TEST_TIMEOUT_S = 30.0
HEADER = re.compile(r"^=== +(\S.*?)\s*$")

SAMPLE = {
    "pricing.py": (
        "def bulk_discount(quantity):\n"
        '    """10% off orders of 10 items or more."""\n'
        "    if quantity > 10:\n"
        "        return 0.10\n"
        "    return 0.0\n"
    ),
    "test_pricing.py": (
        "from pricing import bulk_discount\n"
        "\n"
        "\n"
        "def test_ten_items_get_the_discount():\n"
        "    assert bulk_discount(10) == 0.10\n"
        "\n"
        "\n"
        "def test_small_orders_pay_full_price():\n"
        "    assert bulk_discount(3) == 0.0\n"
    ),
}

USAGE = (
    "Paste the code with its failing tests, each file after a header line:\n"
    "  === calc.py\n"
    "  def add(a, b):\n"
    "      return a - b\n"
    "  === test_calc.py\n"
    "  from calc import add\n"
    "  def test_add():\n"
    "      assert add(2, 3) == 5"
)


class InputError(ValueError):
    pass


def clean_path(raw):
    path = raw.replace("\\", "/").strip()
    parts = path.split("/")
    if (not path or path.startswith("/") or re.match(r"^[A-Za-z]:", path)
            or any(part in ("", ".", "..", ".git") for part in parts)):
        raise InputError(f"bad file path {raw!r}: relative paths only, no '..' and no .git")
    return path


def parse(text):
    """(files, test_command) named by the input; files is {} when it names none."""
    text = text.lstrip("﻿")        # a byte-order mark would hide the first header
    stripped = text.strip()
    command = None
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
        except ValueError as exc:
            raise InputError(f"the input looks like JSON but does not parse: {exc}")
        raw = data.get("files") if isinstance(data, dict) else None
        if not isinstance(raw, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
            raise InputError('JSON input needs "files": {"<path>": "<file text>"}')
        command = data.get("test_command")
        if command is not None and (not isinstance(command, str) or not command.strip()):
            raise InputError('"test_command" must be a non-empty string')
    else:
        raw, current, lines = {}, None, []
        for line in text.splitlines():
            match = HEADER.match(line)
            if match:
                if current is not None:
                    raw[current] = "\n".join(lines) + "\n"
                current, lines = match.group(1), []
            elif current is not None:
                lines.append(line)
        if current is not None:
            raw[current] = "\n".join(lines) + "\n"
    files = {}
    for path, body in raw.items():
        path = clean_path(path)
        if path in files:
            raise InputError(f"{path} is given twice")
        files[path] = body
    if len(files) > MAX_FILES:
        raise InputError(f"{len(files)} files; at most {MAX_FILES}")
    size = sum(len(body.encode("utf-8")) for body in files.values())
    if size > MAX_BYTES:
        raise InputError(f"{size} bytes of code; at most {MAX_BYTES}")
    return files, command


def make_repo(files):
    root = tempfile.mkdtemp(prefix="fix-", dir="/tmp" if os.path.isdir("/tmp") else None)
    for path, body in files.items():
        target = os.path.join(root, *path.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
    for argv in (["git", "init", "-q"], ["git", "add", "-A"],
                 ["git", "commit", "-q", "--no-gpg-sign", "-m", "input"]):
        done = subprocess.run(argv, cwd=root, capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"{' '.join(argv)} failed: {done.stderr.strip()}")
    return root


def write_artifact(name, text):
    try:
        with open(os.path.join("/out", name), "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"Artifact ready → /out/{name}", flush=True)
    except OSError:
        pass


def main():
    # Saleha keeps its ledger and anchors under ~/.saleha: inside the sandbox
    # that is the throwaway /tmp, the only writable place.
    home = os.path.join(tempfile.gettempdir(), "home")
    os.makedirs(home, exist_ok=True)
    os.environ["HOME"] = home
    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        os.environ[key] = "saleha-fix"
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        os.environ[key] = "fix@saleha.invalid"

    try:
        files, command = parse(sys.stdin.read())
    except InputError as exc:
        print(f"✗ input not used: {exc}", flush=True)
        print(USAGE, flush=True)
        return 0
    if not files:
        print("No files in the input → fixing the built-in sample (pricing.py and its test).",
              flush=True)
        files = SAMPLE
    print(f"Saleha Fix · {len(files)} file(s): {', '.join(sorted(files))}", flush=True)
    print("Mode: model-free repair search (the sandbox has no network, so no model is asked)",
          flush=True)

    from saleha.core.loop.fix_flow import FIXED, fix_repo, split_command

    root = make_repo(files)
    result = fix_repo(
        root,
        test_command=split_command(command) if command else None,
        use_model=False, memory=False, record=False,
        search_budget=SEARCH_BUDGET_S, test_timeout=TEST_TIMEOUT_S,
        on_event=lambda ev: print(f"▸ {ev.get('stage', '?')}: {ev.get('message', '')}", flush=True),
    )

    print("", flush=True)
    print(f"Verdict: {result.verdict}", flush=True)
    print(f"Why: {result.reason}", flush=True)
    if result.failing_before:
        print(f"Failing before: {', '.join(result.failing_before)}", flush=True)
    if result.suspects:
        print(f"Suspect lines: {', '.join(result.suspects)}", flush=True)
    if result.diff:
        print("", flush=True)
        print(result.diff.rstrip("\n"), flush=True)
    if result.receipt_markdown:
        print("", flush=True)
        print(result.receipt_markdown.rstrip("\n"), flush=True)
        print("(Its ledger entry was written to this sandbox's /tmp, which is discarded "
              "after the run.)", flush=True)
    if result.verdict != FIXED:
        print("", flush=True)
        print("No proven fix: your code is unchanged.", flush=True)

    if result.diff:
        write_artifact("fix.diff", result.diff)
    if result.receipt_markdown:
        write_artifact("receipt.md", result.receipt_markdown)
    write_artifact("result.json", json.dumps(result.to_dict(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
