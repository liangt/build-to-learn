"""Shared training config: JSON defaults, backend merges, and CLI overrides."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Literal, Optional, get_type_hints

import torch

Backend = Literal["ddp", "deepspeed", "ray"]

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.json"


@dataclass
class TrainingConfig:
    # I/O
    out_dir: str = "out"
    eval_interval: int = 2000
    log_interval: int = 1
    eval_iters: int = 200
    eval_only: bool = False
    always_save_checkpoint: bool = True
    # wandb
    wandb_log: bool = False
    wandb_project: str = "test-project"
    wandb_run_name: str = "gpt2"
    # data
    data_path: str = "tiny-textbooks"
    gradient_accumulation_steps: int = 40
    batch_size: int = 48
    block_size: int = 1024
    num_workers: int = 0
    # model
    n_layer: int = 12
    n_head: int = 12
    n_embd: int = 768
    dropout: float = 0.0
    bias: bool = False
    vocab_size: int = 50304
    # optimizer
    learning_rate: float = 6e-4
    max_iters: int = 600000
    weight_decay: float = 1e-1
    beta1: float = 0.9
    beta2: float = 0.95
    grad_clip: float = 1.0
    # LR schedule
    decay_lr: bool = True
    warmup_iters: int = 2000
    lr_decay_iters: int = 600000
    min_lr: float = 6e-5
    # system / DDP
    backend: str = "nccl"
    device: str = "cuda"
    dtype: str = "auto"
    compile: bool = True
    seed: int = 1337
    # MFU: device peak FLOPS used as the denominator (e.g. 277.1e12 for 5880 bf16)
    flops_promised: float = 277.1e12
    # DeepSpeed (populated when backend=deepspeed)
    deepspeed_config: str = "ds_config.json"
    zero_stage: int = 2
    # Ray (populated when backend=ray)
    num_gpus: int = 4
    pg_strategy: str = "PACK"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def resolve_dtype(self) -> str:
        if self.dtype != "auto":
            return self.dtype
        if torch.cuda.is_available() and torch.cuda.is_bf16_supported():
            return "bfloat16"
        return "float16"


def _coerce(field_type: type, value: Any) -> Any:
    if field_type is bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in ("1", "true", "yes", "y")
        return bool(value)
    if field_type is int:
        return int(value)
    if field_type is float:
        return float(value)
    if field_type is str:
        return str(value)
    return value


def _apply_overrides(cfg: TrainingConfig, overrides: dict[str, Any]) -> None:
    hints = get_type_hints(TrainingConfig)
    known = {f.name for f in fields(cfg)}
    for key, value in overrides.items():
        if key not in known:
            continue
        setattr(cfg, key, _coerce(hints.get(key, type(value)), value))


def load_config(
    backend: Backend = "ddp",
    config_path: Optional[str | Path] = None,
    cli_args: Optional[list[str]] = None,
) -> TrainingConfig:
    """Load JSON defaults, merge backend section, then apply CLI overrides."""
    parser = _build_arg_parser(backend)
    # parse_known_args so launchers (deepspeed/torchrun) can pass through extras
    args, _ = parser.parse_known_args(cli_args)

    if config_path is not None:
        path = Path(config_path)
    elif args.config is not None:
        path = Path(args.config)
    else:
        path = DEFAULT_CONFIG_PATH

    with open(path, "r") as f:
        raw = json.load(f)

    backend_sections = {
        "deepspeed": raw.pop("deepspeed", {}) or {},
        "ray": raw.pop("ray", {}) or {},
        "ddp": raw.pop("ddp", {}) or {},
    }
    # Strip any leftover nested sections that are not TrainingConfig fields
    for key in list(raw.keys()):
        if isinstance(raw[key], dict):
            raw.pop(key)

    cfg = TrainingConfig()
    _apply_overrides(cfg, raw)
    _apply_overrides(cfg, backend_sections.get(backend, {}))

    cli_overrides = {
        k: v for k, v in vars(args).items()
        if k != "config" and v is not None
    }
    _apply_overrides(cfg, cli_overrides)

    cfg.dtype = cfg.resolve_dtype()
    return cfg


def _build_arg_parser(backend: Backend) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=True)
    p.add_argument("--config", type=str, default=None, help="Path to config.json")

    # Shared overrides (match docstring examples across entrypoints)
    p.add_argument("--out_dir", type=str, default=None)
    p.add_argument("--eval_interval", type=int, default=None)
    p.add_argument("--log_interval", type=int, default=None)
    p.add_argument("--eval_iters", type=int, default=None)
    p.add_argument("--eval_only", type=_str2bool, default=None)
    p.add_argument("--always_save_checkpoint", type=_str2bool, default=None)
    p.add_argument("--wandb_log", type=_str2bool, default=None)
    p.add_argument("--wandb_project", type=str, default=None)
    p.add_argument("--wandb_run_name", type=str, default=None)
    p.add_argument("--data_path", type=str, default=None)
    p.add_argument("--gradient_accumulation_steps", type=int, default=None)
    p.add_argument("--batch_size", type=int, default=None)
    p.add_argument("--block_size", type=int, default=None)
    p.add_argument("--num_workers", type=int, default=None)
    p.add_argument("--n_layer", type=int, default=None)
    p.add_argument("--n_head", type=int, default=None)
    p.add_argument("--n_embd", type=int, default=None)
    p.add_argument("--dropout", type=float, default=None)
    p.add_argument("--bias", type=_str2bool, default=None)
    p.add_argument("--vocab_size", type=int, default=None)
    p.add_argument("--learning_rate", type=float, default=None)
    p.add_argument("--max_iters", type=int, default=None)
    p.add_argument("--weight_decay", type=float, default=None)
    p.add_argument("--beta1", type=float, default=None)
    p.add_argument("--beta2", type=float, default=None)
    p.add_argument("--grad_clip", type=float, default=None)
    p.add_argument("--decay_lr", type=_str2bool, default=None)
    p.add_argument("--warmup_iters", type=int, default=None)
    p.add_argument("--lr_decay_iters", type=int, default=None)
    p.add_argument("--min_lr", type=float, default=None)
    p.add_argument("--backend", type=str, default=None)
    p.add_argument("--device", type=str, default=None)
    p.add_argument("--dtype", type=str, default=None)
    p.add_argument("--compile", type=_str2bool, default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--flops_promised", type=float, default=None)

    if backend == "deepspeed":
        p.add_argument("--deepspeed_config", type=str, default=None)
        p.add_argument("--zero_stage", type=int, default=None)
    if backend == "ray":
        p.add_argument("--num_gpus", type=int, default=None)
        p.add_argument("--pg_strategy", type=str, default=None)

    return p


def _str2bool(v: str) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).lower()
    if s in ("1", "true", "yes", "y"):
        return True
    if s in ("0", "false", "no", "n"):
        return False
    raise argparse.ArgumentTypeError(f"expected bool, got {v!r}")
