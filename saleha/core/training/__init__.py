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
from saleha.core.training.rlvr_dataset_ingester import (
    BilingualAnchorDatasetGenerator,
    RLVRDatasetIngester,
    RLVRIngestionResult,
    RLVRSample,
    compile_golden_ratio_dataset,
)

__all__ = [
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
    "apply_quantum_cube_surgery",
    "compile_golden_ratio_dataset",
    "factorize_into_3d_cube",
    "get_quantum_cube_classes",
]



