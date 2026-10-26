# `saleha/core/github`

GitHub PR automated generation, issue resolution, and code review bots.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `github_integrator.py`
Saleha Core: GitHub / GitLab Cloud Remote PR & Git Publisher

- **Classes**: `GitHubPRResult`, `GitHubIntegrator`

### `issue_resolver.py`
Saleha Core: GitHub issue -> local fix branch, with a PR description.

- **Classes**: `GitHubIssue`, `IssueResolutionResult`, `IssueResolver`

### `pr_generator.py`
Saleha Core: Autonomous Git CI/CD & PR Generation Agent

- **Classes**: `PRResult`, `PRGenerator`

### `pr_reviewer.py`
Saleha Core: GitHub PR Auto-Reviewer & CI Bot

- **Classes**: `PRReviewReport`, `PRReviewer`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.github` and registered in the centralized lazy loader `saleha/core/__init__.py`.
