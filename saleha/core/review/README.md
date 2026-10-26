# `saleha/core/review`

Multi-perspective code review ensembles, technical debt analysis, and automated review reports.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `ai_reviewer.py`
Saleha Core: AI-Powered Deep Code Review Engine

- **Classes**: `ReviewIssue`, `CodeReviewReport`, `AICodeReviewer`

### `ensemble_reviewer.py`
Saleha Core: Multi-Model Consensus Ensemble Code Reviewer

- **Classes**: `AgentReview`, `ReviewConsensus`, `EnsembleReviewer`

### `review_reporter.py`
Saleha Core: Code Review HTML Report Generator

- **Classes**: `ReviewReporter`

### `tech_debt_analyzer.py`
Saleha Core: Technical Debt & Cognitive Complexity De-Synthesizer

- **Classes**: `FunctionComplexityMetric`, `CodebaseDebtReport`, `_ComplexityVisitor`, `TechDebtAnalyzer`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.review` and registered in the centralized lazy loader `saleha/core/__init__.py`.
