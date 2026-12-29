# 原生轨迹格式

每份 JSONL 对应一次最终采用的运行。由 trials.csv 的 trace 定位文件，按 run_id 连接响应与工具记录。批次间使用批次 ID 与 run_id 组合定位。行号从 1 开始，包括流式增量。正文和图片可能很长，建议使用本地文本查看器按行定位。

|客户端|阅读入口|
|---|---|
|PI-Desktop|RACP 的 payload.event 中按 usage、message_end、tool_start、tool_end 读取。子调用用 nestedParentToolCallId 关联。|
|DSH|thinking、tool_call、tool_result 以及 step_end 中的用量|
|MiniMax Code|查看 item.completed 获得完整项目，item.updated 可能反复出现同一段内容|
|Codex|response_item 记录推理摘要与工具交互，token_usage_record 记录单轮用量。摘要不保证是完整内部推理|
|Claude Code|assistant 和 user 消息可配对工具调用及结果。api-request-shape 和附件还包含提示词与工具定义，避免重复计数|

CSV 中的 event_ms 和 start_ms 相对 Agent 启动时间，时钟差异可能造成负值。原始时间戳和标识仍保留。超时后的事件仍可阅读，统计在截止时停止。详见首批数据字典（见配套数据集）。
