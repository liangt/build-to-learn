# Distributed Training (DDP / DeepSpeed / Ray)

用同一套 GPT 训练任务，对比三种分布式训练入口：

- **PyTorch DDP**（`torchrun`）
- **DeepSpeed**（ZeRO）
- **Ray**（placement group + DDP）

模型与数据逻辑共享，差异集中在进程启动、通信与优化器/显存策略上，方便对照阅读和实验。

## 结构

| 文件 | 说明 |
|------|------|
| `config.json` / `config.py` | 统一超参与 CLI 覆盖 |
| `model.py` / `dataset.py` | 共享模型与数据 |
| `training_utils.py` | 数据、优化器、LR、评测等公共逻辑 |
| `torch_train_loop.py` | 原生 PyTorch / DDP 训练循环 |
| `train.py` | 单卡 / DDP 入口 |
| `deepspeed_train.py` | DeepSpeed 入口（`ds_config.json`） |
| `ray_train.py` / `ray_worker.py` | Ray 调度与 worker |

## 运行

```bash
# 单卡（对照基线）
python train.py --batch_size=32 --compile=False

# PyTorch DDP（4 卡）
torchrun --standalone --nproc_per_node=4 train.py

# DeepSpeed
deepspeed --num_gpus=4 deepspeed_train.py

# Ray（本机直接跑，自动起本地集群）
python ray_train.py --num_gpus=4
```

### Ray：手动起集群并提交任务

在 head 节点：

```bash
ray start --head --port=6379
```

在 worker 节点（替换 `<head-ip>`）：

```bash
ray start --address=<head-ip>:6379
```

方式一：在已连接集群的机器上直接跑 driver（通过 `RAY_ADDRESS` 连上集群）：

```bash
export RAY_ADDRESS=<head-ip>:6379
python ray_train.py --num_gpus=4 --pg_strategy=SPREAD
```

方式二：用 Job 提交（推荐，不占用交互终端）：

```bash
# 仍先保证集群已启动；可从任意能访问 dashboard/GCS 的机器提交
export RAY_ADDRESS=http://<head-ip>:8265   # Ray Job 用 dashboard 地址
ray job submit --working-dir . -- python ray_train.py --num_gpus=4
```

查看 / 停止：

```bash
ray job list
ray job logs <job-id>
ray job stop <job-id>
ray stop   # 在各节点停止 Ray 进程
```

## 配置

默认读 `config.json`。可用 `--config path` 或 CLI 覆盖，例如：

```bash
python train.py --batch_size=32 --learning_rate=3e-4 --compile=False
```

`deepspeed` / `ray` 段存放后端差异项；共享超参优先改 `config.json`。

### 数据集

`config.json` 中 `data_path` 默认为 `tiny-textbooks`。该数据集需自行下载，并将路径改成你本机上的实际位置（本地目录或 Hugging Face 数据集名均可，由 `datasets.load_dataset` 加载）：

```json
"data_path": "/path/to/tiny-textbooks"
```

也可在命令行覆盖：

```bash
python train.py --data_path=/path/to/tiny-textbooks
```
