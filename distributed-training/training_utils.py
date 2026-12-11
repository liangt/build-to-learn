"""Shared helpers for nanoGPT training entrypoints."""

from __future__ import annotations

import inspect
import math
import os
from contextlib import nullcontext
from itertools import islice
from typing import Any, Callable, Optional

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torch.utils.data.distributed import DistributedSampler

from config import TrainingConfig
from dataset import TextDataset
from model import GPT, GPTConfig


def setup_runtime(seed: int, seed_offset: int = 0) -> None:
    torch.manual_seed(seed + seed_offset)
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True


def device_type_of(device: str) -> str:
    return "cuda" if "cuda" in device else "cpu"


def autocast_context(device_type: str, dtype: str):
    ptdtype = {
        "float32": torch.float32,
        "bfloat16": torch.bfloat16,
        "float16": torch.float16,
    }[dtype]
    if device_type == "cpu":
        return nullcontext()
    return torch.amp.autocast(device_type=device_type, dtype=ptdtype)


def tokens_per_iteration(
    gradient_accumulation_steps: int,
    world_size: int,
    batch_size: int,
    block_size: int,
) -> int:
    return gradient_accumulation_steps * world_size * batch_size * block_size


def move_batch(batch: dict, device: str, device_type: str) -> dict:
    return {
        k: v.to(device, non_blocking=(device_type == "cuda"))
        for k, v in batch.items()
    }


class CycleLoader:
    """Infinite iterator over a DataLoader; advances DistributedSampler epoch on wrap."""

    def __init__(self, loader, sampler=None, device: str = "cpu", device_type: str = "cpu"):
        self.loader = loader
        self.sampler = sampler
        self.device = device
        self.device_type = device_type
        self.epoch = 0
        if self.sampler is not None:
            self.sampler.set_epoch(self.epoch)
        self._iter = iter(self.loader)

    def next(self):
        try:
            batch = next(self._iter)
        except StopIteration:
            self.epoch += 1
            if self.sampler is not None:
                self.sampler.set_epoch(self.epoch)
            self._iter = iter(self.loader)
            batch = next(self._iter)
        return move_batch(batch, self.device, self.device_type)


def build_dataloaders(
    cfg: TrainingConfig,
    *,
    world_size: int = 1,
    rank: int = 0,
    distributed: bool = False,
    device_type: str = "cpu",
    explicit_sampler_ranks: bool = False,
):
    """Build train/val datasets, samplers, and loaders.

    When ``explicit_sampler_ranks`` is True (DeepSpeed / Ray before process-group
    init), pass num_replicas/rank explicitly to DistributedSampler.
    """
    train_dataset = TextDataset(cfg.data_path, "train", max_length=cfg.block_size)
    val_dataset = TextDataset(cfg.data_path, "test", max_length=cfg.block_size)

    if distributed:
        if explicit_sampler_ranks:
            train_sampler = DistributedSampler(
                train_dataset, num_replicas=world_size, rank=rank, shuffle=True
            )
            val_sampler = DistributedSampler(
                val_dataset, num_replicas=world_size, rank=rank, shuffle=False
            )
        else:
            train_sampler = DistributedSampler(train_dataset, shuffle=True)
            val_sampler = DistributedSampler(val_dataset, shuffle=False)
    else:
        train_sampler = None
        val_sampler = None

    train_loader = DataLoader(
        train_dataset,
        batch_size=cfg.batch_size,
        shuffle=(train_sampler is None),
        sampler=train_sampler,
        num_workers=cfg.num_workers,
        pin_memory=(device_type == "cuda"),
        drop_last=True,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=cfg.batch_size,
        shuffle=False,
        sampler=val_sampler,
        num_workers=cfg.num_workers,
        pin_memory=(device_type == "cuda"),
        drop_last=False,
    )
    return train_loader, val_loader, train_sampler, val_sampler


def build_gpt_model(cfg: TrainingConfig) -> tuple[GPT, dict]:
    print("Initializing a new model from scratch")
    print(f"defaulting to vocab_size of GPT-2 to {cfg.vocab_size} (50257 rounded up for efficiency)")
    model_args = dict(
        n_layer=cfg.n_layer,
        n_head=cfg.n_head,
        n_embd=cfg.n_embd,
        block_size=cfg.block_size,
        bias=cfg.bias,
        vocab_size=cfg.vocab_size,
        dropout=cfg.dropout,
    )
    gptconf = GPTConfig(**model_args)
    model = GPT(gptconf)
    return model, model_args


def configure_optimizers(
    model: nn.Module,
    weight_decay: float,
    learning_rate: float,
    betas: tuple[float, float],
    device_type: str,
) -> torch.optim.AdamW:
    """AdamW with separate decay / no-decay param groups (2D tensors decay)."""
    param_dict = {pn: p for pn, p in model.named_parameters() if p.requires_grad}
    decay_params = [p for n, p in param_dict.items() if p.dim() >= 2]
    nodecay_params = [p for n, p in param_dict.items() if p.dim() < 2]
    optim_groups = [
        {"params": decay_params, "weight_decay": weight_decay},
        {"params": nodecay_params, "weight_decay": 0.0},
    ]
    num_decay_params = sum(p.numel() for p in decay_params)
    num_nodecay_params = sum(p.numel() for p in nodecay_params)
    print(f"num decayed parameter tensors: {len(decay_params)}, with {num_decay_params:,} parameters")
    print(f"num non-decayed parameter tensors: {len(nodecay_params)}, with {num_nodecay_params:,} parameters")
    fused_available = "fused" in inspect.signature(torch.optim.AdamW).parameters
    use_fused = fused_available and device_type == "cuda"
    extra_args = dict(fused=True) if use_fused else dict()
    optimizer = torch.optim.AdamW(optim_groups, lr=learning_rate, betas=betas, **extra_args)
    print(f"using fused AdamW: {use_fused}")
    return optimizer


def get_lr(
    it: int,
    *,
    learning_rate: float,
    warmup_iters: int,
    lr_decay_iters: int,
    min_lr: float,
) -> float:
    """Cosine decay with linear warmup."""
    if it < warmup_iters:
        return learning_rate * (it + 1) / (warmup_iters + 1)
    if it > lr_decay_iters:
        return min_lr
    decay_ratio = (it - warmup_iters) / (lr_decay_iters - warmup_iters)
    assert 0 <= decay_ratio <= 1
    coeff = 0.5 * (1.0 + math.cos(math.pi * decay_ratio))
    return min_lr + coeff * (learning_rate - min_lr)


def estimate_mfu(
    *,
    num_params: int,
    n_layer: int,
    n_head: int,
    n_embd: int,
    block_size: int,
    fwdbwd_per_iter: int,
    dt: float,
    flops_promised: float,
) -> float:
    """Estimate model FLOPs utilization (MFU) vs a device peak FLOPS budget.

    FLOPs formula follows PaLM Appendix B: https://arxiv.org/abs/2204.02311
    """
    assert flops_promised > 0, "flops_promised must be positive"
    L, H, Q, T = n_layer, n_head, n_embd // n_head, block_size
    flops_per_token = 6 * num_params + 12 * L * H * Q * T
    flops_per_fwdbwd = flops_per_token * T
    flops_per_iter = flops_per_fwdbwd * fwdbwd_per_iter
    flops_achieved = flops_per_iter * (1.0 / dt)
    return flops_achieved / flops_promised


@torch.no_grad()
def estimate_loss(
    forward: Callable,
    train_loader,
    val_loader,
    *,
    eval_iters: int,
    device: str,
    device_type: str,
    ctx=None,
    set_train_mode: Optional[Callable[[bool], None]] = None,
) -> dict[str, float]:
    """Estimate train/val loss over up to ``eval_iters`` batches.

    ``forward`` should accept (input_ids, labels, attention_mask=...) and return
    ``(_, loss)``. ``set_train_mode(False/True)`` switches eval/train if provided;
    otherwise the callable is assumed to expose ``.eval()`` / ``.train()``.
    """
    if ctx is None:
        ctx = nullcontext()

    model_like = forward
    if set_train_mode is None:
        def set_train_mode(training: bool):
            if training:
                model_like.train()
            else:
                model_like.eval()

    out = {}
    set_train_mode(False)
    for split, loader in [("train", train_loader), ("val", val_loader)]:
        losses = torch.zeros(eval_iters)
        for k, batch in enumerate(islice(loader, eval_iters)):
            batch = move_batch(batch, device, device_type)
            with ctx:
                _, loss = forward(
                    batch["input_ids"],
                    batch["labels"],
                    attention_mask=batch["attention_mask"],
                )
            losses[k] = loss.item() if hasattr(loss, "item") else float(loss)
        n = min(eval_iters, len(loader)) if len(loader) > 0 else 0
        out[split] = losses[:n].mean().item() if n > 0 else float("nan")
    set_train_mode(True)
    return out


def ensure_out_dir(out_dir: str, master_process: bool) -> None:
    if master_process:
        os.makedirs(out_dir, exist_ok=True)


def build_checkpoint(
    *,
    model_state: dict,
    model_args: dict,
    iter_num: int,
    best_val_loss: float,
    config: dict[str, Any],
    optimizer_state: Optional[dict] = None,
) -> dict:
    ckpt = {
        "model": model_state,
        "model_args": model_args,
        "iter_num": iter_num,
        "best_val_loss": best_val_loss,
        "config": config,
    }
    if optimizer_state is not None:
        ckpt["optimizer"] = optimizer_state
    return ckpt


def maybe_init_wandb(cfg: TrainingConfig, config_dict: dict, master_process: bool):
    if cfg.wandb_log and master_process:
        import wandb
        wandb.init(project=cfg.wandb_project, name=cfg.wandb_run_name, config=config_dict)
        return wandb
    return None
