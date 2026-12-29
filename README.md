# Coding Agent Traces

**Execution traces for studying how coding agent harnesses affect model behavior.**

[Hugging Face Dataset](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces) · [Browse Traces](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces/blob/main/standardized/README.md) · [中文](README.zh-CN.md) · [License](docs/licensing.md)

I run the same coding tasks with the same model across different coding agents. I record the reasoning each harness exposes, tool calls, execution results, token usage, and request latency.

I share execution traces so researchers can study how harness design affects the model’s decisions, execution efficiency, and task completion.

## Experiments

**DeepSeek V4.1 Flash** · 10 tasks from **Terminal-Bench 2.1** · 3 runs per task and mode

| Harness | Version | Modes tested | Runs |
|---|---|---|---:|
| DSH | `0.3.0-rc.4` | Direct / PTC | 60 |
| MiniMax Code | `0.9.2` | Direct / PTC | 60 |
| Codex | `0.180.0` | Direct / Code Mode | 60 |
| Claude Code | `2.1.356` | Direct | 30 |
| PI-Desktop | `4227ff8` | Native PTC | 30 |
| Kimi Code | `2.9.1` | Direct | 30 |
| Qwen Code | `0.34.0` | Direct / PTC | 60 |
| **Total** | | | **330** |

## Research Notes

[Does Programmatic Tool Calling (PTC) Really Save Tokens?](https://x.com/ttfadelld/status/2137810190489792739) (in Chinese)
