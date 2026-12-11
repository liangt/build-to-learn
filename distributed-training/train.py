"""
This training script can be run both on a single gpu in debug mode,
and also in a larger training run with distributed data parallel (ddp).

To run on a single GPU, example:
$ python train.py --batch_size=32 --compile=False

To run with DDP on 4 gpus on 1 node, example:
$ torchrun --standalone --nproc_per_node=4 train.py
"""

import os

import torch
from torch.distributed import init_process_group

from config import load_config
from torch_train_loop import run_torch_training


def main():
    cfg = load_config(backend="ddp")

    ddp = int(os.environ.get("RANK", -1)) != -1
    if ddp:
        init_process_group(backend=cfg.backend)
        ddp_rank = int(os.environ["RANK"])
        ddp_local_rank = int(os.environ["LOCAL_RANK"])
        ddp_world_size = int(os.environ["WORLD_SIZE"])
        device = f"cuda:{ddp_local_rank}"
        torch.cuda.set_device(device)
        master_process = ddp_rank == 0
        seed_offset = ddp_rank
    else:
        ddp_rank = 0
        ddp_local_rank = 0
        ddp_world_size = 1
        device = cfg.device
        master_process = True
        seed_offset = 0

    run_torch_training(
        cfg,
        device=device,
        master_process=master_process,
        seed_offset=seed_offset,
        ddp=ddp,
        ddp_world_size=ddp_world_size,
        ddp_local_rank=ddp_local_rank,
        ddp_rank=ddp_rank,
        destroy_ddp_group=ddp,
    )


if __name__ == "__main__":
    main()
