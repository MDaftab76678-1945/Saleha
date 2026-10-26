# `saleha/core/alignment`

Constitutional alignment, verifiable reward models, and formal safety guardrails.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `contrastive_rlcd.py`
Saleha Alignment: Reinforcement Learning from Contrastive Dialogue (RLCD).

- **Classes**: `RLCDPair`, `RLCDGenerator`

### `multi_file_prm.py`
Saleha Alignment: Cross-File Multi-Module Process Reward Model (MultiFilePRM).

- **Classes**: `MultiFilePRMScore`, `MultiFilePRM`

### `preference_store.py`
Saleha Alignment: Human Feedback (RLHF) & Direct Preference Optimization (DPO) Store.

- **Classes**: `HumanFeedback`, `RLHFStore`, `DPOBatchExporter`

### `prm_mcts_engine.py`
Saleha Core: Process Reward Model (PRM) & Monte Carlo Tree Search (MCTS) Engine.

- **Classes**: `CodeStep`, `ProcessRewardModel`, `PRMNode`, `PRMMCTSResult`, `PRMMCTSEngine`

### `verifiable_rewards.py`
Saleha Alignment: Reinforcement Learning from Hardware & Verifiable Rewards (RLHVR)

- **Classes**: `RewardSignal`, `RLHVRVerifier`, `RLAIFAuditor`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.alignment` and registered in the centralized lazy loader `saleha/core/__init__.py`.
