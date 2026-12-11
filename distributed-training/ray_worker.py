"""Ray TrainWorker actor and training loop (importable module, not __main__).

Keeping this out of __main__ avoids cloudpickle trying to serialize
torch.backends.cudnn when the driver is launched as `python ray_train.py`.
"""

import os
import socket
from dataclasses import fields

import ray
import torch
from torch.distributed import init_process_group

from config import TrainingConfig
from torch_train_loop import run_torch_training


def train_loop(rank, world_size, master_addr, master_port, config):
    """Run nanoGPT training on one Ray worker (one GPU)."""
    known = {f.name for f in fields(TrainingConfig)}
    cfg = TrainingConfig(**{k: v for k, v in config.items() if k in known})
    # Re-resolve dtype in case worker env differs from driver
    cfg.dtype = cfg.resolve_dtype()

    ddp = world_size > 1
    if ddp:
        os.environ["MASTER_ADDR"] = master_addr
        os.environ["MASTER_PORT"] = str(master_port)
        os.environ["RANK"] = str(rank)
        os.environ["WORLD_SIZE"] = str(world_size)
        os.environ["LOCAL_RANK"] = "0"  # Ray isolates one GPU per worker via CUDA_VISIBLE_DEVICES
        init_process_group(backend=cfg.backend, rank=rank, world_size=world_size)

    # Ray sets CUDA_VISIBLE_DEVICES so each worker sees a single device as cuda:0
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    if device.startswith("cuda"):
        torch.cuda.set_device(device)

    run_torch_training(
        cfg,
        device=device,
        master_process=(rank == 0),
        seed_offset=rank,
        ddp=ddp,
        ddp_world_size=world_size,
        ddp_local_rank=0,
        ddp_rank=rank,
        rank_label=f"rank {rank}",
        explicit_sampler_ranks=True,
        destroy_ddp_group=ddp,
    )


@ray.remote
class TrainWorker:
    """One training rank; scheduled onto a single GPU placement-group bundle."""

    def get_master_addr_port(self):
        addr = ray.util.get_node_ip_address()
        with socket.socket() as s:
            s.bind(("", 0))
            port = s.getsockname()[1]
        return addr, port

    def run(self, rank, world_size, master_addr, master_port, config):
        train_loop(rank, world_size, master_addr, master_port, config)
