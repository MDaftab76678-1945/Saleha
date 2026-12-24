"""Datasets, fine-tuning and prompt optimisation."""

from saleha.core.training.cluster_trainer import (
    ClusterConfig,
    ClusterTrainer,
)
from saleha.core.training.golden_ratio_mixer import (
    BilingualHygieneAuditor,
    CuratedSFTExample,
    GoldenRatioDatasetMixer,
    MinHashLSHDeduplicator,
)
from saleha.core.training.live_micro_lora import (
    LiveMicroLoRAEngine,
    MicroLoRAPatch,
    PatchApplicationResult,
)
from saleha.core.training.local_qlora_trainer import (
    LocalQLoRAConfig,
    LocalQLoRAResult,
    LocalQLoRATrainer,
)
from saleha.core.training.quantum_cube_surgery import (
    apply_quantum_cube_surgery,
    factorize_into_3d_cube,
    get_quantum_cube_classes,
)
from saleha.core.training.representation_surgeon import (
    RepresentationSurgeon,
    SurgeryReport,
    compute_refusal_direction,
    detect_attractor_loop,
    excise_thinking_loop_trap,
    project_out_direction,
)
from saleha.core.training.rlvr_dataset_ingester import (
    BilingualAnchorDatasetGenerator,
    RLVRDatasetIngester,
    RLVRIngestionResult,
    RLVRSample,
    compile_golden_ratio_dataset,
)

from saleha.core.training.transformer_spec import (
    PRESETS,
    TransformerArchConfig,
    cache_bytes_per_token,
    config_report,
    list_presets,
    preset_config,
)
from saleha.core.training.transformer_tokenizer import BPETokenizer, train_bpe

__all__ = [
    "BPETokenizer",
    "PRESETS",
    "TransformerArchConfig",
    "cache_bytes_per_token",
    "config_report",
    "list_presets",
    "preset_config",
    "train_bpe",
    "BilingualAnchorDatasetGenerator",
    "BilingualHygieneAuditor",
    "ClusterConfig",
    "ClusterTrainer",
    "CuratedSFTExample",
    "GoldenRatioDatasetMixer",
    "LocalQLoRAConfig",
    "LocalQLoRAResult",
    "LocalQLoRATrainer",
    "MinHashLSHDeduplicator",
    "RLVRDatasetIngester",
    "RLVRIngestionResult",
    "RLVRSample",
    "RepresentationSurgeon",
    "SurgeryReport",
    "apply_quantum_cube_surgery",
    "compile_golden_ratio_dataset",
    "compute_refusal_direction",
    "detect_attractor_loop",
    "excise_thinking_loop_trap",
    "factorize_into_3d_cube",
    "get_quantum_cube_classes",
    "project_out_direction",
]



