# Contributing to Saleha

Thanks for looking. This project has a specific problem it is trying to fix, and
that problem shapes what a useful contribution looks like.

## The thing that matters most

Saleha has a history of components claiming work they did not do: fabricated
test counts, hardcoded `PASSED`, orchestrators returning confident results
without ever calling a model. A fabricated pass is worse than a wrong answer,
because a wrong answer gets caught by the next person to look.

So the rule is simple and absolute:

**A change that cannot run must say so.** Never return a reassuring default.
Never report a measurement without stating where the ground truth came from. A
step that did not run is reported as not run.

If you fix one of these, say so plainly and add the test that would have caught
it.

## Before you open a pull request

```bash
# Tests. PYTHONIOENCODING is required; this console is cp1252.
PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/ -q

# The commit gate. Also runs automatically on commit. Never bypass it.
python .agents/scripts/preflight_lint.py

# TypeScript workspace; every workspace must pass.
npx turbo run typecheck
```

Run the suite. Do not quote a pass or fail count from memory, from a document, or
from an earlier session. If a number matters, run the command that produces it.

Never bypass the pre-commit gate. Do not use `git add .`, `git add -A`, or
`git commit -a`; stage the exact paths you changed.

## Code rules

1. **English only** in code, comments, docstrings and log strings. Non-English
   *data* a feature needs -- detection patterns, keyword lists, test fixtures --
   is the exception, and removing it has broken real features twice.
2. **Leave no editor diagnostics behind.** Do not dismiss one as pre-existing.
   If a diagnostic is genuinely wrong, explain why in the description.
3. **No decorative emoji.** They raise `UnicodeEncodeError` on Windows consoles.
   This is a live crash, not a style preference.
4. **Initialise a variable before the branches that assign it.**
5. **Read the whole surrounding area before editing.** The same bug usually has
   siblings in the same file.
6. **Name the edge cases before you write the code.** Empty, null, duplicate,
   malformed, "the step did not run": decide what each should do first. Tests
   confirm decisions; they are not how edge cases get discovered.
7. **Windows first.** Use `pathlib.Path`. No POSIX-only modules (`resource`,
   `fcntl`) or signals without a guard.

## Where things live

| Path | What |
| --- | --- |
| `saleha/core/` | Engines, in category subpackages |
| `saleha/cli/commands/` | CLI command implementations |
| `saleha/agents/` | Agent personas |
| `saleha/tests/` | The test suite |
| `NOTEBOOK_IMPORT.md` | Audit ledger: one section per pass, with evidence |

Read `AGENTS.md` first. It is the shared contract every agent in this repository
follows, and if any other document disagrees with it, `AGENTS.md` wins.

## Adding tests for an untested module

Coverage is currently incomplete and that is stated openly in `CHANGELOG.md`.
Tests are welcome. Two rules:

- Test behaviour the module actually has. Read the source; do not test the
  docstring, because in this repository the docstring is sometimes the thing
  that is wrong.
- A test that passes without the module doing anything is worse than no test. If
  you can break the module deliberately and watch the test go red, the test is
  real.

## Reporting a bug

Please include the command you ran, the output, your Python version, and your
platform. A bug report that says "does not work" will be asked for more
information.

## Licence

By contributing you agree that your contributions are licensed under the MIT
Licence, the same as the project. See [LICENSE](LICENSE).
