"""Turn a model's answer into something that has actually been run.

The catalog's model path returns `verified: False` with a reason, because a model
answering is not an artifact having been built. That is honest but it is also the
end of the road: every one of the 1,004 skills without a code handler stops at
"generated", and a user has no way to tell a working answer from a plausible one.

IDC's 2026 finding makes this the commercially important gap. 67% of enterprises
overran their agent budget without knowing what the agents had actually done.
Counting tokens answers "what did it cost"; running the artifact answers "did it
work", and only the second one is what makes the first trustworthy.

So: pull the code out of the reply, check it parses, run it in the sandbox, and
report what happened. The verdicts are deliberately narrow.

  * `executed` -- the code parsed and ran to completion. That is a real claim:
    the code did not crash. It is not a claim that it does the right thing.
  * `ran_with_error_output` -- it ran but printed a traceback. A failure.
  * `syntax_error` -- it did not parse.
  * `no_code` -- the reply was prose, or contained code in a shape nothing can
    run. Not a pass.
  * `not_executed` -- verification was asked for and could not run at all.

A reply with several fenced blocks is checked in order and the first that
executes wins, because a model that writes three alternatives has not decided,
and picking the one that happens to run is how a wrong answer gets dressed up as
a working one. The losers are counted and named in the result so the choice is
visible.

There is no partial credit here. A reply that produces no artifact scores zero
artifacts, because "verified" without something to point at is the word this
repository is trying to retire.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

EXECUTED = "executed"
RAN_WITH_ERROR = "ran_with_error_output"
SYNTAX_ERROR = "syntax_error"
NO_CODE = "no_code"
NOT_EXECUTED = "not_executed"

VERDICTS = (EXECUTED, RAN_WITH_ERROR, SYNTAX_ERROR, NO_CODE, NOT_EXECUTED)

# A traceback header is what separates "ran and printed an error" from "ran clean".
_TRACEBACK = re.compile(r"Traceback \(most recent call last\)|^\s*\w*(Error|Exception):",
                        re.MULTILINE)


@dataclass
class Verification:
    """What happened when we tried to run what the model produced."""
    verdict: str
    detail: str
    ran: bool = False
    stdout: str = ""
    blocks_found: int = 0
    blocks_executed: int = 0
    selected_block: Optional[str] = None
    skipped: List[str] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        """True only when code actually ran to completion.

        Deliberately narrower than "the model said something plausible". This is
        the flag a caller is allowed to rely on, so it means the code did not
        crash -- and nothing more than that.
        """
        return self.verdict == EXECUTED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verdict": self.verdict,
            "detail": self.detail,
            "verified": self.verified,
            "ran": self.ran,
            "blocks_found": self.blocks_found,
            "blocks_executed": self.blocks_executed,
            "stdout": self.stdout[-2000:],
            "skipped": self.skipped,
            "meaning": ("the code parsed and ran to completion"
                        if self.verdict == EXECUTED else
                        "this is not a working artifact"),
        }


def extract_code_blocks(text: str) -> List[str]:
    """Every fenced block that looks like it holds Python.

    An untagged fence counts, because models routinely write ``` with no
    language and still mean code. An explicitly non-Python tag (sql, yaml, json,
    bash) is excluded: running it as Python would only produce a syntax error
    that says nothing about the model, and a misleading verdict is worse than a
    missing one.
    """
    if not text:
        return []
    blocks: List[str] = []
    for match in re.finditer(r"```[ \t]*([a-zA-Z0-9_+-]*)[ \t]*\n(.*?)```", text, re.DOTALL):
        language = match.group(1).lower()
        body = match.group(2)
        if language and language not in ("python", "py", "python3"):
            continue
        if body.strip():
            blocks.append(body)
    return blocks


def looks_executable(code: str) -> bool:
    """Whether a block has anything to run.

    A block of only comments, only a docstring, or only an import has no
    observable behaviour. Running it and calling that a pass would make an empty
    answer look like a working one.
    """
    if not code or not code.strip():
        return False
    try:
        import ast

        tree = ast.parse(code)
    except SyntaxError:
        return True  # let the caller report the syntax error rather than guess
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue  # a bare string / docstring
        if isinstance(node, ast.Pass):
            continue
        return True
    return False


def verify_reply(reply: str, timeout: float = 30.0,
                 runner: Optional[Any] = None) -> Verification:
    """Check the code out of `reply`, run it, and report what actually happened.

    `runner` is injectable so tests need no sandbox; it receives the code and
    returns `(verdict, detail, stdout)`.
    """
    if not reply or not reply.strip():
        return Verification(NO_CODE, "the model returned nothing to run")

    blocks = extract_code_blocks(reply)
    if not blocks:
        return Verification(
            NO_CODE,
            "the reply has no fenced code block, so there is nothing to execute")

    executable = [block for block in blocks if looks_executable(block)]
    if not executable:
        return Verification(
            NO_CODE,
            f"found {len(blocks)} fenced block(s), none with anything to execute",
            blocks_found=len(blocks))

    run = runner or _default_runner
    ran = 0
    for position, code in enumerate(executable):
        try:
            verdict, detail, stdout = run(code, timeout)
        except Exception as exc:
            verdict, detail, stdout = NOT_EXECUTED, f"{type(exc).__name__}: {exc}", ""
        ran += 1

        if verdict == EXECUTED:
            return Verification(
                EXECUTED,
                detail if position == 0 else
                f"{detail} (block {position + 1} of {len(executable)}; "
                "earlier blocks did not run cleanly)",
                ran=True, stdout=stdout,
                blocks_found=len(blocks), blocks_executed=ran,
                selected_block=_summarise(code),
                skipped=[_summarise(b) for b in executable[:position]],
            )
        if verdict == SYNTAX_ERROR:
            continue   # try the next block; a syntax error is a block problem
        # It ran and failed. That is a real answer, so stop here rather than
        # moving on to another block that happens to be happy.
        return Verification(
            verdict, detail, ran=True, stdout=stdout,
            blocks_found=len(blocks), blocks_executed=ran,
            selected_block=_summarise(code),
            skipped=[_summarise(b) for b in executable[:position]],
        )

    return Verification(
        SYNTAX_ERROR,
        f"none of the {len(executable)} block(s) parsed",
        blocks_found=len(blocks), blocks_executed=ran,
        skipped=[_summarise(b) for b in executable],
    )


def _default_runner(code: str, timeout: float) -> Tuple[str, str, str]:
    """Run in Saleha's sandbox and classify the result."""
    from saleha.agents import artifact_check as ac

    syntax = ac.check_python(code, "skill output")
    if syntax.status != ac.PASS:
        return SYNTAX_ERROR, f"did not parse: {syntax.detail}", ""
    try:
        check, output = ac.run_python(code, timeout=timeout)
    except Exception as exc:
        return NOT_EXECUTED, f"could not run it: {type(exc).__name__}: {exc}", ""
    if check.status == ac.NOT_RUN:
        return NOT_EXECUTED, f"verification did not run: {check.detail}", output
    if check.status != ac.PASS:
        return RAN_WITH_ERROR, f"ran and failed: {check.detail}", output
    if _TRACEBACK.search(output or ""):
        return RAN_WITH_ERROR, "ran but printed a traceback", output
    return EXECUTED, "parsed and ran to completion", output


def _summarise(code: str, limit: int = 90) -> str:
    """First meaningful line of a block, so a skipped one is identifiable."""
    for line in (code or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:limit]
    return (code or "")[:limit]
