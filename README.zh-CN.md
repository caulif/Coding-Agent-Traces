# Coding Agent Traces

**通过执行轨迹研究 Coding Agent 的 Harness 设计如何影响模型行为。**

[Hugging Face 数据集](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces) · [浏览轨迹](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces/blob/main/standardized/README.md) · [English](README.md) · [许可证](docs/licensing.md)

我使用相同的模型，在不同 Coding Agent 中执行相同的编程任务，记录模型的推理过程、工具调用、执行结果、Token 消耗和请求时延。

通过公开执行轨迹，我希望研究者能够分析不同 Harness 的设计如何影响模型的决策、执行效率和任务完成情况。

## 已完成的实验

**DeepSeek V4.1 Flash** · **Terminal-Bench 2.1** 中的 10 道题 · 每种模式每题运行 3 次

| Harness | 版本 | 测试模式 | 运行次数 |
|---|---|---|---:|
| DSH | `0.3.0-rc.4` | Direct / PTC | 60 |
| MiniMax Code | `0.9.2` | Direct / PTC | 60 |
| Codex | `0.180.0` | Direct / Code Mode | 60 |
| Claude Code | `2.1.356` | Direct | 30 |
| PI-Desktop | `4227ff8` | 原生 PTC | 30 |
| Kimi Code | `2.9.1` | Direct | 30 |
| Qwen Code | `0.34.0` | Direct / PTC | 60 |
| **合计** | | | **330** |

## 研究笔记

[程序化工具调用（PTC）真的能节省 Token 吗？](https://x.com/ttfadelld/status/2137810190489792739)
