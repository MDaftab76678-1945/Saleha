# Changelog

All notable changes to Saleha are recorded here. This project has a long
history of reporting work it did not do, so entries describe what was actually
run and verified, not what was intended.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

`v2.6.0` was tagged on 2026-09-02. Substantial work has landed since then
without a version bump or a tag, which is a release-hygiene gap rather than a
feature. The themes below are grouped from the commit history.

### Fixed: components that reported work they had not done

The dominant theme. Individually these were small; together they are the reason
this changelog exists.

- The skill catalog reported success for a thousand-plus skills that never ran.
  It now runs them, records output, and lists what was not found.
- `sidecar_daemon.py` fabricated results for Auto-Fix and Gen Tests.
- The swarm pipeline verified nothing while reporting that it had.
- The test harness allowed a passing run that no real execution produced.
- The leaderboard held no real run; the security scanner and approval gate
  reported outcomes for work that had not happened.
- `constitutional-check` reported COMPLIANT for code that wipes the disk;
  `threat_modeler` reported threats for an empty directory;
  `emergence-check` reported the health of an empty list.
- Four orchestrators reported confident results without calling a model.
- Benchmark scripts printed hand-typed literals as measured results.
- A self-improving test candidate could skip its own tests and score as passed.
- `AgentLoop` accepted `finish()` with zero real tool calls.
- `SALEHA_APPROVAL=dangerous` did not gate file writes.

### Fixed: silent correctness and robustness defects

- The native emergence detector iterated an unordered map, so identical input
  produced different health verdicts run to run. Neighbour order, node order and
  timestamps are now deterministic. **The shipped native library has not been
  rebuilt since this change, so the fix is not yet active at runtime.**
- A test timeout could exceed the run's own timeout.
- Server responses never sent `Content-Length`, aborting connections.
- An installed Saleha wrote agent state under `site-packages` instead of the
  user's home directory.
- Every subprocess call is now bounded with an explicit timeout.
- The sandbox's static-screen bypasses are closed.
- `ApprovalGate.check()` was fail-open, ignoring its own mode.
- Large prompts silently lost their content.

### Added: verified repair, and a proof trail for it

- `saleha fix` repairs failing tests and proves the fix by running them, or
  leaves the repository untouched.
- `saleha verify` emits a proof receipt under the name people look for.
- Answers about code are typed: PROVEN by running, or marked ESTIMATED.
- `saleha pin` checks that a proven fix stands on tests that pin it down.
- `saleha decide` answers typed questions about code, proven by execution.
- Repair search learns from previously proven fixes.
- A real-bug benchmark built from 2026 upstream fixes, applying their tests to
  the code as it was before them.

### Added: honesty as a feature

- A self-audit command that reports what could not be checked.
- Model output is executed and recorded rather than paraphrased.
- Documentation state is enforced in the commit gate: a stated count must match
  the tree.
- `ARCHITECTURE.md` is regenerated from the current tree.

### Changed: structure

- Flat modules were reorganised into category subpackages under
  `saleha/core/`.
- A durable repository graph and graph memory layer.
- Agents gained live runs with streaming, cancellation, approval and goals, plus
  file, browser and computer tools.
- A web studio and desktop app render real backend data.
- The Rust workspace grew by 21 crates.
- Contracts were renamed to Saleha and made to compile; their behaviour is still
  untested.
- Local model default moved to `qwen3.5:4b`.

### Known gaps

These are stated so nobody has to discover them later:

- 88 core modules have no test.
- Four CosmWasm contracts compile but have no behaviour tests.
- The native GNN library predates its determinism fix.
- The CLI surface is large; not every command has been audited for fabrication
  in the same pass as the ones listed above.
- No published benchmark backs any speed or accuracy claim. None is made.

## [2.6.0] - 2026-09-02

First tagged release. See the commit history for the full range.

## [1.2.0] - 2026-08-25

First tag.

[Unreleased]: https://github.com/MDaftab76678-1945/Saleha/compare/v2.6.0...HEAD
[2.6.0]: https://github.com/MDaftab76678-1945/Saleha/compare/v1.2.0...v2.6.0
[1.2.0]: https://github.com/MDaftab76678-1945/Saleha/releases/tag/v1.2.0
