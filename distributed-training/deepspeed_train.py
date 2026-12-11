"""
DeepSpeed training script for nanoGPT.

To run on a single GPU:
$ deepspeed --num_gpus=1 ds_train.py

To run on 4 GPUs on 1 node:
$ deepspeed --num_gpus=4 ds_train.py

Optional: override DeepSpeed JSON (batch / amp / clip are still filled from script config):
$ deepspeed --num_gpus=4 ds_train.py --deepspeed_config=ds_config.json
"""

import json
import os
import time

import deepspeed
import torch

from config import load_config
from training_utils import (
    CycleLoader,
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


def main():
    cfg = load_config(backend="deepspeed")

    # distributed / device setup (process group is created later inside deepspeed.initialize)
    os.environ.setdefault("MASTER_ADDR", "127.0.0.1")
    os.environ.setdefault("MASTER_PORT", "29500")
    local_rank = int(os.environ.get("LOCAL_RANK", 0))
    rank = int(os.environ.get("RANK", 0))
    world_size = int(os.environ.get("WORLD_SIZE", 1))
    device = f"cuda:{local_rank}" if torch.cuda.is_available() else "cpu"
    if device.startswith("cuda"):
        torch.cuda.set_device(local_rank)
    master_process = rank == 0
    seed_offset = rank
    device_type = device_type_of(device)

    # world_size processes train simultaneously; scale GAS so global batch matches the DDP script
    gradient_accumulation_steps = cfg.gradient_accumulation_steps
    assert gradient_accumulation_steps % world_size == 0
    gradient_accumulation_steps //= world_size

    tpi = tokens_per_iteration(
        gradient_accumulation_steps, world_size, cfg.batch_size, cfg.block_size
    )
    print(f"tokens per iteration will be: {tpi:,}")

    ensure_out_dir(cfg.out_dir, master_process)
    setup_runtime(cfg.seed, seed_offset)

    train_loader, val_loader, train_sampler, _ = build_dataloaders(
        cfg,
        world_size=world_size,
        rank=rank,
        distributed=(world_size > 1),
        device_type=device_type,
        explicit_sampler_ranks=True,
    )
    train_batches = CycleLoader(
        train_loader, train_sampler, device=device, device_type=device_type
    )

    iter_num = 0
    best_val_loss = 1e9

    model, model_args = build_gpt_model(cfg)
    optimizer = configure_optimizers(
        model, cfg.weight_decay, cfg.learning_rate, (cfg.beta1, cfg.beta2), device_type
    )

    # build DeepSpeed config: start from JSON, then fill values from TrainingConfig
    with open(cfg.deepspeed_config, "r") as f:
        ds_config = json.load(f)

    ds_config["train_micro_batch_size_per_gpu"] = cfg.batch_size
    ds_config["gradient_accumulation_steps"] = gradient_accumulation_steps
    ds_config["gradient_clipping"] = cfg.grad_clip
    ds_config["steps_per_print"] = max(cfg.log_interval, 10)
    ds_config.setdefault("zero_optimization", {})["stage"] = cfg.zero_stage

    # mixed precision: DeepSpeed owns casting / GradScaler; do not also wrap with torch.autocast
    if cfg.dtype == "bfloat16":
        ds_config["bf16"] = {"enabled": True}
        ds_config["fp16"] = {"enabled": False}
    elif cfg.dtype == "float16":
        ds_config["bf16"] = {"enabled": False}
        ds_config["fp16"] = {
            "enabled": True,
            "loss_scale": 0,
            "loss_scale_window": 1000,
            "initial_scale_power": 16,
            "hysteresis": 2,
            "min_loss_scale": 1,
        }
    else:
        ds_config["bf16"] = {"enabled": False}
        ds_config["fp16"] = {"enabled": False}

    model_engine, optimizer, _, _ = deepspeed.initialize(
        model=model,
        optimizer=optimizer,
        model_parameters=model.parameters(),
        config=ds_config,
    )
    device = model_engine.device

    if cfg.compile:
        print("compiling the model... (takes a ~minute)")
        model_engine.compile(backend="inductor")

    config_dict = cfg.to_dict()
    wandb = maybe_init_wandb(cfg, config_dict, master_process)

    batch = train_batches.next()
    t0 = time.time()
    local_iter_num = 0
    raw_model = model_engine.module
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

        # evaluate on all ranks so DeepSpeed stays in sync
        if iter_num % cfg.eval_interval == 0:
            losses = estimate_loss(
                model_engine,
                train_loader,
                val_loader,
                eval_iters=cfg.eval_iters,
                device=device,
                device_type=device_type_of(str(device)),
                set_train_mode=lambda training: (
                    model_engine.train() if training else model_engine.eval()
                ),
            )
            if master_process:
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
                    client_state = {
                        "model_args": model_args,
                        "iter_num": iter_num,
                        "best_val_loss": best_val_loss,
                        "config": config_dict,
                    }
                    if master_process:
                        print(f"saving DeepSpeed checkpoint to {cfg.out_dir}")
                    # DeepSpeed requires every rank to enter save_checkpoint
                    model_engine.save_checkpoint(cfg.out_dir, client_state=client_state)
                    if master_process:
                        checkpoint = build_checkpoint(
                            model_state=raw_model.state_dict(),
                            model_args=model_args,
                            iter_num=iter_num,
                            best_val_loss=best_val_loss,
                            config=config_dict,
                        )
                        torch.save(checkpoint, os.path.join(cfg.out_dir, "ckpt.pt"))
        if iter_num == 0 and cfg.eval_only:
            break

        # DeepSpeed managed gradient accumulation: forward/backward/step each micro-batch;
        # the engine applies the optimizer update only on the last micro-batch.
        lossf = 0.0
        for _ in range(gradient_accumulation_steps):
            _, loss = model_engine(
                batch["input_ids"],
                batch["labels"],
                attention_mask=batch["attention_mask"],
            )
            model_engine.backward(loss)
            model_engine.step()
            lossf += loss.item()
            batch = train_batches.next()
        lossf /= gradient_accumulation_steps

        t1 = time.time()
        dt = t1 - t0
        t0 = t1
        if iter_num % cfg.log_interval == 0 and master_process:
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


if __name__ == "__main__":
    main()
