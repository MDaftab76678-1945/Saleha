# `saleha/core/training`

Consumer-GPU 4-bit NF4 QLoRA fine-tuning, GRPO reasoning trainer, and dynamic LoRA routers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `cgfuse_neural_symbolic.py`
Saleha Core: CGFuse GNN-Transformer Layered Fusion & Cross-Graph Matching Engine.

- **Classes**: `CloneMatchResult`, `PurePythonInfoNCESimulator`
- **Key Functions**: `build_pytorch_cgfuse_components()`

### `cluster_trainer.py`
Saleha Core: Cloud Cluster Training & Multi-GPU Orchestration Engine

- **Classes**: `ClusterConfig`, `ClusterTrainer`

### `dataset_synthesizer.py`
SalehaDatasetSynthesizer: writes the hand-written seed samples as a fine-tuning file.

- **Classes**: `DatasetSample`, `SalehaDatasetSynthesizer`

### `distributed_sft.py`
Saleha Core: Distributed Multi-GPU Supervised Fine-Tuning (SFT) Engine.

- **Key Functions**: `parse_args()`, `main()`

### `dpo_dataset_engine.py`
Saleha Core: Polyglot DPO (Direct Preference Optimization) & SFT Dataset Engine

- **Classes**: `DPOPreferencePair`, `SFTInstructionSample`, `SalehaDPODatasetEngine`

### `dynamic_lora_router.py`
Saleha Core: keyword-based domain classifier for task prompts.

- **Classes**: `MicroAdapterSpec`, `LoRARoutingDecision`, `DynamicLoRARouter`

### `frontier_trainer.py`
Saleha Core: Frontier Model Trainer & Benchmark Alignment Engine

- **Classes**: `TrainingRunReport`, `FrontierTrainer`

### `golden_ratio_mixer.py`
Saleha Core: Golden Ratio Dataset Mixer & MinHash LSH Deduplication Engine.

- **Classes**: `CuratedSFTExample`, `BilingualHygieneAuditor`, `MinHashLSHDeduplicator`, `GoldenRatioDatasetMixer`

### `grpo_reasoning_trainer.py`
Saleha Core: GRPO (Group Relative Policy Optimization) Reasoning Scorer

- **Classes**: `GRPORollout`, `GRPOTrainingStepResult`, `GRPOTrainingSummary`, `GRPOReasoningTrainer`

### `lact_fast_weight.py`
Large-Chunk Test-Time Training (LaCT) & MesaNet Fast-Weight Engine.

- **Key Functions**: `is_torch_available()`, `newton_schulz_orthogonalize_py()`, `build_pytorch_lact_layer()`

### `local_qlora_trainer.py`
Saleha Core: Local 6GB VRAM QLoRA Fine-Tuning Pipeline

- **Classes**: `LocalQLoRAConfig`, `LocalQLoRAResult`, `LocalQLoRATrainer`

### `lora_tuner.py`
Saleha Core: Local LoRA Fine-Tuning Pipeline

- **Classes**: `TuningConfig`, `TuningResult`, `LoRATuner`, `SoupMergeResult`
- **Key Functions**: `ensure_trl_dpo_importable()`

### `model_distillation_pipeline.py`
ModelDistillationPipeline: Generates Standalone LoRA / QLoRA Training Scripts & Configs for Local SLMs.

- **Classes**: `ModelDistillationPipeline`

### `prompt_evolution.py`
Saleha Core: Prompt Evolution (genetic search over real fitness)

- **Classes**: `Genome`, `EvolutionTask`, `GenerationRecord`, `EvolutionResult`, `PromptEvolver`
- **Key Functions**: `extract_code()`

### `prompt_optimizer.py`
Saleha Core: Auto-Curriculum & Prompt Self-Optimization Engine (PromptOptimizer)

- **Classes**: `PromptOptimizationRecord`, `PromptOptimizer`
- **Key Functions**: `recent_real_errors()`

### `quantum_cube_surgery.py`
Saleha Core: Quantum Cube TT-SVD Tensor Surgery & Micro-Tick Recurrence.

- **Key Functions**: `factorize_into_3d_cube()`, `get_quantum_cube_classes()`, `apply_quantum_cube_surgery()`

### `rlvr_dataset_ingester.py`
Saleha Core: RLVR (Reinforcement Learning with Verifiable Rewards) Dataset Ingester.

- **Classes**: `RLVRSample`, `RLVRIngestionResult`, `RLVRDatasetIngester`, `BilingualAnchorDatasetGenerator`
- **Key Functions**: `compile_golden_ratio_dataset()`

### `training_collector.py`
Saleha Core: Automatic Training Dataset Collector

- **Classes**: `TrainingSample`, `TrainingCollector`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.training` and registered in the centralized lazy loader `saleha/core/__init__.py`.
