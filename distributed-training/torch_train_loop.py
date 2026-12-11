"""Shared native PyTorch / DDP training loop (used by train.py and Ray workers)."""

from __future__ import annotations

import os
import time
from typing import Optional

import torch
from torch.nn.parallel import DistributedDataParallel as DDP

from config import TrainingConfig
from training_utils import (
    CycleLoader,
    autocast_context,
    build_checkpoint,
    build_dataloaders,
    build_gpt_model,
    configure_optimizers,
    device_type_of,
    ensure_out_dir,
    estimate_loss,
    estimate_mfu,
    get_lr,
    maybe_init_wandb,
    setup_runtime,
    tokens_per_iteration,
)


def run_torch_training(
    cfg: TrainingConfig,
    *,
    device: str,
    master_process: bool,
    seed_offset: int,
    ddp: bool,
    ddp_world_size: int,
    ddp_local_rank: int = 0,
    ddp_rank: int = 0,
    rank_label: Optional[str] = None,
    explicit_sampler_ranks: bool = False,
    destroy_ddp_group: bool = False,
) -> None:
    """Run the full native training loop on an already-configured process/device."""
    device_type = device_type_of(device)
    prefix = f"[{rank_label}] " if rank_label else ""

    # Scale GAS so global batch matches the configured value across ranks
    gradient_accumulation_steps = cfg.gradient_accumulation_steps
    if ddp:
        assert gradient_accumulation_steps % ddp_world_size == 0
        gradient_accumulation_steps //= ddp_world_size

    tpi = tokens_per_iteration(
        gradient_accumulation_steps, ddp_world_size, cfg.batch_size, cfg.block_size
    )
    print(f"{prefix}tokens per iteration will be: {tpi:,}")

    ensure_out_dir(cfg.out_dir, master_process)
    setup_runtime(cfg.seed, seed_offset)
    ctx = autocast_context(device_type, cfg.dtype)

    train_loader, val_loader, train_sampler, _ = build_dataloaders(
        cfg,
        world_size=ddp_world_size,
        rank=ddp_rank,
        distributed=ddp,
        device_type=device_type,
        explicit_sampler_ranks=explicit_sampler_ranks,
    )
    train_batches = CycleLoader(
        train_loader, train_sampler, device=device, device_type=device_type
    )

    iter_num = 0
    best_val_loss = 1e9

    model, model_args = build_gpt_model(cfg)
    model.to(device)

    scaler = torch.amp.GradScaler("cuda", enabled=(cfg.dtype == "float16"))
    optimizer = configure_optimizers(
        model, cfg.weight_decay, cfg.learning_rate, (cfg.beta1, cfg.beta2), device_type
    )

    if cfg.compile:
        print(f"{prefix}compiling the model... (takes a ~minute)")
        model = torch.compile(model)

    if ddp:
        model = DDP(model, device_ids=[ddp_local_rank] if device_type == "cuda" else None)

    config_dict = cfg.to_dict()
    wandb = maybe_init_wandb(cfg, config_dict, master_process)

    def forward_fn(*args, **kwargs):
        return model(*args, **kwargs)

    batch = train_batches.next()
    t0 = time.time()
    local_iter_num = 0
    raw_model = model.module if ddp else model
    running_mfu = -1.0

    while True:
        lr = (
            get_lr(
                iter_num,
                learning_rate=cfg.learning_rate,
                warmup_iters=cfg.warmup_iters,
                lr_decay_iters=cfg.lr_decay_iters,
                min_lr=cfg.min_lr,
            )
            if cfg.decay_lr
            else cfg.learning_rate
        )
        for param_group in optimizer.param_groups:
            param_group["lr"] = lr

        if iter_num % cfg.eval_interval == 0 and master_process:
            losses = estimate_loss(
                forward_fn,
                train_loader,
                val_loader,
                eval_iters=cfg.eval_iters,
                device=device,
                device_type=device_type,
                ctx=ctx,
                set_train_mode=lambda training: model.train(training),
            )
            print(
                f"step {iter_num}: train loss {losses['train']:.4f}, "
                f"val loss {losses['val']:.4f}"
            )
            if wandb is not None:
                wandb.log({
                    "iter": iter_num,
                    "train/loss": losses["train"],
                    "val/loss": losses["val"],
                    "lr": lr,
                    "mfu": running_mfu * 100,
                })
            if losses["val"] < best_val_loss or cfg.always_save_checkpoint:
                best_val_loss = losses["val"]
                if iter_num > 0:
                    checkpoint = build_checkpoint(
                        model_state=raw_model.state_dict(),
                        model_args=model_args,
                        iter_num=iter_num,
                        best_val_loss=best_val_loss,
                        config=config_dict,
                        optimizer_state=optimizer.state_dict(),
                    )
                    print(f"saving checkpoint to {cfg.out_dir}")
                    torch.save(checkpoint, os.path.join(cfg.out_dir, "ckpt.pt"))
        if iter_num == 0 and cfg.eval_only:
            break

        for micro_step in range(gradient_accumulation_steps):
            if ddp:
                model.require_backward_grad_sync = (
                    micro_step == gradient_accumulation_steps - 1
                )
            with ctx:
                _, loss = model(
                    batch["input_ids"],
                    batch["labels"],
                    attention_mask=batch["attention_mask"],
                )
                loss = loss / gradient_accumulation_steps
            batch = train_batches.next()
            scaler.scale(loss).backward()

        if cfg.grad_clip != 0.0:
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)

        t1 = time.time()
        dt = t1 - t0
        t0 = t1
        if iter_num % cfg.log_interval == 0 and master_process:
            lossf = loss.item() * gradient_accumulation_steps
            if local_iter_num >= 5:
                mfu = estimate_mfu(
                    num_params=raw_model.get_num_params(),
                    n_layer=cfg.n_layer,
                    n_head=cfg.n_head,
                    n_embd=cfg.n_embd,
                    block_size=cfg.block_size,
                    fwdbwd_per_iter=cfg.batch_size * gradient_accumulation_steps,
                    dt=dt,
                    flops_promised=cfg.flops_promised,
                )
                running_mfu = mfu if running_mfu == -1.0 else 0.9 * running_mfu + 0.1 * mfu
            print(
                f"iter {iter_num}: loss {lossf:.4f}, time {dt*1000:.2f}ms, "
                f"mfu {running_mfu*100:.2f}%"
            )
        iter_num += 1
        local_iter_num += 1

        if iter_num > cfg.max_iters:
            break

    if destroy_ddp_group and ddp:
        from torch.distributed import destroy_process_group
        destroy_process_group()
