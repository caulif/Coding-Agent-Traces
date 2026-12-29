# 两个平台的分工

本地完整仓库是唯一维护源。GitHub 目录包含脚本、说明、示例和许可文件。Hugging Face 目录包含两个独立批次、原始文件、派生视图、统计表和同版本复算脚本快照。两者都带 RELEASE-SHA256SUMS。[GitHub](https://github.com/caulif/Coding-Agent-Traces) · [Hugging Face](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces)

## 生成

从完整维护源的根目录执行。目标必须是仓库外尚不存在的目录。构建与核验不联网，不修改原始轨迹。

```sh
python -B scripts/release.py ../Coding-Agent-Traces-release
python -B scripts/release.py ../Coding-Agent-Traces-release --check
```

脚本先执行全批次验证和本地隐私扫描。--check 重新计算每个预期文件，比较字节、清单、内部链接、调用 ID、工具名、父子关系以及回执配对。更新时生成新目录后比较，避免覆盖旧版。不要将已生成的发布目录用作下一次生成的输入。

## 阅读轨迹

Hugging Face 下的 standardized/README.md 提供逐次双链接。index.csv 的 native 和 sts 相对于该索引所在目录。batches 下保留原始字节及每批自己的校验清单。standardized 下每个会话使用[官方 STS 规范](https://huggingface.co/docs/hub/main/session-traces-format)。sourceLine 是原文件行号。模型推理在 reasoningContent，工具参数按 JSON 字符串写入，工具响应按 ID 配对。parentToolCallId 是额外的父调用标记，查看器可能忽略。客户端没记录的用户提示不会补写。没有可靠事件时间时省略 timestamp。

- DSH 取 thinking、text 和工具事件，跳过重复的 final。
- MiniMax Code 按开始事件排序，使用完成快照的内容，completedLine 指向完成行。嵌套调用单独展示。
- Codex 使用 response_item，开发者消息映射为 system。只展示记录的推理摘要。
- Claude Code 使用 user 和 assistant 消息，不展开重复请求快照和附件。
- PI-Desktop 使用结束消息、tool_start 与 tool_end。保留异常结束，不重复工具进度。RACP 不能假设等同于上游 Pi 的日志格式。

查看副本侧重可读对话，部分媒体显示为占位符，流式增量、额外元数据、完整媒体和提示词以原始文件为准。超时后事件仍保留并按可确定时间标记 afterDeadline。首批 Codex SQL 第 2 次的三个额外调用不进入统计表。

数据卡为各批非空 CSV 分别配置 test 子集，不混读不同客户端 JSONL。STS 单独提供文件索引。Hub 在混合仓库中的实际界面、默认预览和服务端解析仍需在获准上传后验证。
