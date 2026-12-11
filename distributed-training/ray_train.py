"""
Ray-launched nanoGPT training with placement groups (1 GPU per bundle) + DDP.

To run on a single GPU:
$ python ray_train.py --num_gpus=1 --batch_size=32 --compile=False

To run on 4 GPUs (PACK: prefer same node):
$ python ray_train.py --num_gpus=4

To spread bundles across nodes:
$ python ray_train.py --num_gpus=4 --pg_strategy=SPREAD
"""

import ray
from ray.util.placement_group import placement_group, remove_placement_group
from ray.util.scheduling_strategies import PlacementGroupSchedulingStrategy

from config import load_config
# Import actor from a real module (not __main__) so Ray ships it by reference
# instead of cloudpickle'ing torch.backends.cudnn out of the driver script.
from ray_worker import TrainWorker


def main():
    cfg = load_config(backend="ray")
    config = cfg.to_dict()

    world_size = int(config["num_gpus"])
    strategy = config["pg_strategy"]
    assert world_size >= 1, "num_gpus must be >= 1"
    assert strategy in ("PACK", "SPREAD"), f"pg_strategy must be PACK or SPREAD, got {strategy}"

    ray.init()
    print(world_size, "finish connecting")

    bundles = [{"GPU": 1, "CPU": 1} for _ in range(world_size)]
    pg = placement_group(bundles, strategy=strategy)
    print(f"Waiting for placement group ({world_size} x GPU:1, strategy={strategy})...")
    ray.get(pg.ready())
    print("Placement group ready.")

    # Consume 1 GPU + 1 CPU from each reserved bundle (no double-booking against the cluster pool).
    workers = [
        TrainWorker.options(
            num_cpus=1,
            num_gpus=1,
            scheduling_strategy=PlacementGroupSchedulingStrategy(
                placement_group=pg,
                placement_group_bundle_index=i,
                placement_group_capture_child_tasks=True,
            ),
        ).remote()
        for i in range(world_size)
    ]

    master_addr, master_port = ray.get(workers[0].get_master_addr_port.remote())
    print(f"DDP master: {master_addr}:{master_port}, world_size={world_size}")

    try:
        ray.get([
            w.run.remote(i, world_size, master_addr, master_port, config)
            for i, w in enumerate(workers)
        ])
    finally:
        remove_placement_group(pg)
        ray.shutdown()


if __name__ == "__main__":
    main()
