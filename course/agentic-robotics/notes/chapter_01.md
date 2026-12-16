# 导论

## 机器人如何完成任务

| 方式 | 实现方式 | 优势 | 局限 |
| --- | --- | --- | --- |
| Programming | 工程师编写程序 | 快、可预测、容易调试 | 任务变化时需要修改程序 |
| Policy Learning | 收集 Demonstration，训练 Policy | 动作连贯，擅长精细操作 | 新任务通常需要重新训练 |
| LLM-based Agent | LLM 根据指令和观测决定下一步 | 泛化能力强，可以理解新指令 | 推理慢，精细控制能力不足 |


## Robot Agent: LLM + Harness + Robot

![Robot Agent](assets/harness-position.svg)

Harness 是连接 LLM 与机器人本体的中间执行系统。本教程

| 组成部分 | 核心问题 | 主要职责 |
| --- | --- | --- |
| Capability Interface & Gating | 如何让 LLM 使用机器人能力？ | 工具接口、输入输出规范、安全约束 |
| Orchestration | 如何组织复杂任务？ | 多步骤任务编排 |
| Monitoring & Recovery | 如何知道执行是否成功？ | 检查、失败检测、重试、恢复 |
| Memory | 如何保留历史信息？ | 场景状态、历史观测、执行记录 |
| Hierarchical System | 如何协调不同控制频率？ | 高层 LLM 与低层控制器协作 |

## 从执行到改进

![RSI](assets/exe_rsi.png)

## Experiments

* 一个成功和一个失败的样例

    | Seed | 状态 | Grader输出 | 演示 |
    | --- | --- | --- | --- |
    | 80 | 成功 | 成功：红色积木稳定地放在绿色积木上 |![80](assets/80_replay.gif) |
    | 88 | 失败 | 失败：红色积木不在绿色积木上 | ![88](assets/88_replay.gif) |

* 失败样例分析: 第3步，gripper下降中碰到了绿色方块，导致绿色方块位置偏移了28mm，而机械臂还按旧位置来放置红色方块，从而失败
* 为什么脚本打印「完成」时，叠放仍可能失败？因为脚本打印「完成」，只是完成了预定义的步骤，并不是任务成功与否的标志。
