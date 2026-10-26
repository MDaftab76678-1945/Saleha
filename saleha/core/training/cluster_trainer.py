"""
Saleha Core: Cloud Cluster Training & Multi-GPU Orchestration Engine

Generates reproducible, production-grade distributed training manifests for
large frontier models (14B, 32B, 70B, MoE) across cloud GPU clusters (RunPod,
Lambda Labs, Nebius, AWS, bare-metal Slurm/SSH).

Generates:
1. DeepSpeed ZeRO-3 configuration with CPU/NVMe offloading.
2. PyTorch FSDP2 (Fully Sharded Data Parallelism) configuration.
3. Node setup script (CUDA 12.4, FlashAttention-2, DeepSpeed, TRL, PEFT).
4. Distributed launch script (torchrun / accelerate launch).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ClusterConfig:
    provider: str = "runpod"  # "runpod", "lambda", "nebius", "custom_ssh"
    node_name: str = "saleha-cluster-node-01"
    gpu_type: str = "H100"  # "H100", "A100", "L40S", "RTX4090"
    num_gpus: int = 4
    base_model: str = "qwen2.5-coder:14b"
    distributed_backend: str = "deepspeed_zero3"  # "deepspeed_zero3", "fsdp2"
    dataset_path: str = "saleha_golden_ratio.jsonl"
    output_model_name: str = "saleha-frontier-14b"
    epochs: int = 3
    learning_rate: float = 1e-4
    micro_batch_size: int = 2
    gradient_accumulation_steps: int = 8
    max_seq_len: int = 4096
    use_flash_attn: bool = True
    save_hf_repo: Optional[str] = None
    extra_env_vars: Dict[str, str] = field(default_factory=dict)


class ClusterTrainer:
    """Orchestrates configuration generation and node preparation for multi-GPU training."""

    def __init__(self, config: Optional[ClusterConfig] = None) -> None:
        self.config = config or ClusterConfig()

    def generate_deepspeed_config(self) -> Dict[str, Any]:
        """Generates real DeepSpeed ZeRO-3 configuration for 14B-70B models."""
        return {
            "fp16": {"enabled": False},
            "bf16": {"enabled": True},
            "zero_optimization": {
                "stage": 3,
                "offload_optimizer": {
                    "device": "cpu",
                    "pin_memory": True,
                },
                "offload_param": {
                    "device": "none" if self.config.gpu_type == "H100" else "cpu",
                    "pin_memory": True,
                },
                "overlap_comm": True,
                "contiguous_gradients": True,
                "sub_group_size": 1e9,
                "reduce_bucket_size": "auto",
                "stage3_prefetch_bucket_size": "auto",
                "stage3_param_persistence_threshold": "auto",
                "stage3_max_live_parameters": 1e9,
                "stage3_max_reuse_distance": 1e9,
                "stage3_gather_16bit_weights_on_model_save": True,
            },
            "gradient_accumulation_steps": self.config.gradient_accumulation_steps,
            "gradient_clipping": 1.0,
            "steps_per_print": 10,
            "train_micro_batch_size_per_gpu": self.config.micro_batch_size,
            "wall_clock_breakdown": False,
        }

    def generate_accelerate_config(self) -> Dict[str, Any]:
        """Generates HuggingFace Accelerate configuration for distributed nodes."""
        if self.config.distributed_backend == "deepspeed_zero3":
            return {
                "compute_environment": "LOCAL_MACHINE",
                "distributed_type": "DEEPSPEED",
                "deepspeed_config": {
                    "deepspeed_config_file": "deepspeed_zero3.json",
                    "zero3_init_flag": True,
                },
                "downcast_bf16": "no",
                "machine_rank": 0,
                "main_training_function": "main",
                "mixed_precision": "bf16",
                "num_machines": 1,
                "num_processes": self.config.num_gpus,
                "rdzv_backend": "static",
                "same_network": True,
                "tpu_env": [],
                "tpu_use_cluster": False,
                "tpu_use_sudo": False,
                "use_cpu": False,
            }
        # Fallback to FSDP2
        return {
            "compute_environment": "LOCAL_MACHINE",
            "distributed_type": "FSDP",
            "fsdp_config": {
                "fsdp_auto_wrap_policy": "TRANSFORMER_BASED_WRAP",
                "fsdp_backward_prefetch": "BACKWARD_PRE",
                "fsdp_cpu_ram_efficient_loading": True,
                "fsdp_forward_prefetch": False,
                "fsdp_offload_params": False,
                "fsdp_sharding_strategy": "FULL_SHARD",
                "fsdp_state_dict_type": "SHARDED_STATE_DICT",
                "fsdp_sync_module_states": True,
                "fsdp_use_orig_params": True,
            },
            "mixed_precision": "bf16",
            "num_processes": self.config.num_gpus,
        }

    def generate_node_setup_script(self) -> str:
        """Generates bash installation script for remote cloud GPU node."""
        return (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n\n"
            "echo '=== [Saleha Cluster] Initializing Cloud Node Environment ==='\n"
            "export DEBIAN_FRONTEND=noninteractive\n"
            "apt-get update -y && apt-get install -y git curl wget rsync build-essential\n\n"
            "# 1. Python & Core Dependencies\n"
            "pip install --upgrade pip setuptools wheel\n"
            "pip install torch==2.5.1 torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124\n"
            "pip install transformers==4.47.1 peft==0.14.0 trl==0.13.0 accelerate==1.2.1 datasets==3.2.0 bitsandbytes==0.45.0 deepspeed==0.16.2\n\n"
            "# 2. FlashAttention-2 (optional fast attention)\n"
            + ("pip install flash-attn --no-build-isolation || echo 'Flash-attn install skipped (using SDPA)'\n\n" if self.config.use_flash_attn else "")
            + "# 3. Clone / Setup Saleha workspace\n"
            "if [ ! -d 'saleha-0.1' ]; then\n"
            "    echo 'Setting up project directory...'\n"
            "    mkdir -p saleha-0.1\n"
            "fi\n"
            "echo '=== [Saleha Cluster] Node Environment Successfully Initialized ==='\n"
        )

    def generate_launch_script(self) -> str:
        """Generates distributed torchrun execution command script."""
        hf_base_model = self.config.base_model
        # Map known models to full HuggingFace paths
        from saleha.core.training.lora_tuner import BASE_MODEL_HF_MAP
        if hf_base_model in BASE_MODEL_HF_MAP:
            hf_base_model = BASE_MODEL_HF_MAP[hf_base_model]

        return (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n\n"
            "echo '=== [Saleha Cluster] Launching Distributed Training ==='\n"
            f"export NUM_GPUS={self.config.num_gpus}\n"
            "export OMP_NUM_THREADS=4\n"
            "export NCCL_DEBUG=INFO\n\n"
            "accelerate launch \\\n"
            "    --config_file accelerate_config.yaml \\\n"
            "    -m saleha.core.training.distributed_sft \\\n"
            f"    --model_id \"{hf_base_model}\" \\\n"
            f"    --dataset_path \"{self.config.dataset_path}\" \\\n"
            f"    --output_dir \"output/{self.config.output_model_name}\" \\\n"
            f"    --epochs {self.config.epochs} \\\n"
            f"    --lr {self.config.learning_rate} \\\n"
            f"    --max_seq_len {self.config.max_seq_len}\n\n"
            "echo '=== [Saleha Cluster] Training Run Completed Successfully ==='\n"
        )

    def generate_cluster_package(self, output_dir: str) -> Dict[str, str]:
        """Writes all cluster configuration assets to disk."""
        out_p = Path(output_dir)
        out_p.mkdir(parents=True, exist_ok=True)

        ds_path = out_p / "deepspeed_zero3.json"
        accel_path = out_p / "accelerate_config.yaml"
        setup_path = out_p / "setup_node.sh"
        launch_path = out_p / "launch_train.sh"
        manifest_path = out_p / "cluster_manifest.json"

        # Write DeepSpeed JSON
        with open(ds_path, "w", encoding="utf-8") as f:
            json.dump(self.generate_deepspeed_config(), f, indent=2)

        # Write Accelerate Config (JSON or YAML syntax)
        with open(accel_path, "w", encoding="utf-8") as f:
            # dumping JSON formatted YAML
            json.dump(self.generate_accelerate_config(), f, indent=2)

        # Write Setup Script
        with open(setup_path, "w", encoding="utf-8") as f:
            f.write(self.generate_node_setup_script())

        # Write Launch Script
        with open(launch_path, "w", encoding="utf-8") as f:
            f.write(self.generate_launch_script())

        # Write Cluster Manifest
        manifest_data = {
            "config": asdict(self.config),
            "generated_files": {
                "deepspeed_config": str(ds_path.name),
                "accelerate_config": str(accel_path.name),
                "setup_script": str(setup_path.name),
                "launch_script": str(launch_path.name),
            },
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=2)

        return {
            "output_dir": str(out_p),
            "deepspeed_config": str(ds_path),
            "accelerate_config": str(accel_path),
            "setup_script": str(setup_path),
            "launch_script": str(launch_path),
            "manifest": str(manifest_path),
        }
