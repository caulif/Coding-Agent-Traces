# 追加独立评测批次

所有批次均放在 `batches/<batch-id>/`，每个模型、基准版本或需要独立比较的配置使用一个批次。目录名以小写英文字母或数字开头，可包含下划线、短横线和版本号中的点。目录名必须与 batch.json 的 id 一致。示例名为 demo-01。跨批次关联请使用批次 id 和 run_id 的组合。

```text
batches/demo-01/
  README.md
  docs/
  batch.json
  evidence/runs.jsonl
  traces/task-1/demo.jsonl
  data/                    由脚本生成
  SHA256SUMS               验证后生成
```

## 准备输入

batch.json 示例

```json
{
  "schema_version": 1,
  "id": "demo-01",
  "benchmark": "my-benchmark-v1",
  "model": "my-model",
  "baseline": "plain",
  "timeout_ms": 900000,
  "expected": {"runs": 1, "responses": 1, "tokens": 12}
}
```

expected.runs 必填，使用计划中的最终运行数量。其余核对指标可参照已有批次配置（见配套数据集），按独立记录填写。没有对照组时省略 baseline。不要复制首批专用的 calibration。每批同一 agent、mode、task、repeat 组合只放最终采用的一次运行，保留失败和超时。不同配置使用不同 mode。按 agent、task、repeat 与 baseline 取交集配对，缺少对照的运行仍保留在汇总中。各批次的 pairs.csv 用 baseline_run、comparison_run、mode 指明比较对象。旧版 direct、programmatic 列已统一为 baseline_run、comparison_run。

evidence/runs.jsonl 每行一个 JSON 对象。下例展示字段，实际使用时按真实文件替换摘要与运行值。

```json
{"run_id":"task-1/demo-plain-1","task":"task-1","agent":"demo","format":"standard","mode":"plain","repeat":1,"version":"1.0","trace":"traces/task-1/demo.jsonl","trace_sha256":"文件实际SHA256","event_count":1,"task_hash":"任务版本校验和","started_ms":1000,"agent_ms":20,"timeout":false,"reward":1,"expected_pass":1,"expected_total":12,"expected_cache":3,"expected_output":2,"selected_update":false,"gateway":[]}
```

- started_ms 为 UTC Unix 毫秒。agent_ms 由采集端按本批截止口径给出。单次 timeout_ms 可覆盖批次设置。timeout 为真时，脚本会跳过截止后的带时间戳事件。无时间戳的轨迹需在采集端确认边界。reward 采用二值验证结果，expected_pass、expected_total 由独立证据提供。expected_cache 和 expected_output 无独立证据时可填 null。
- format 缺省等于 agent。沿用 dsh、mcode、codex、claude 时，把原生 JSONL 放到 traces 下，保留与首批相同的事件结构。MiniMax 仍需要逐轮用量证据，现有解析器可补一个缺口。其他批次不会自动套用首批的双轮推算。
- gateway 按响应顺序存放，整批未采集可填 []，单轮缺失填 null。成功记录包含 start_ms、ttft_ms、latency_ms、total_tokens、input_tokens、cache_read、output_tokens。start_ms 是相对 Agent 起点的毫秒。中断请求须核实对应事件，增加 failed=true、http_status、error，保留网关的原记账值。对这类时延记录，客户端必须有独立的用量。没有可确认的对应关系请填 null。
- 新客户端可先用 format=standard，把响应和工具事件导出为下方约定的 JSONL。可在事件中添加 native 字段保留原生信息。脚本只读统计所需字段。按原生格式直接读入新客户端时，仍需新增解析逻辑及测试。

```json
{"type":"response","ms":20,"total_tokens":12,"output_tokens":2,"cache_read":3}
```

每条 response 都是单轮用量，total_tokens 含缓存和输出。工具可选，tool_call 包含 id、name、input、从 1 开始的 response 和可选 parent_id，tool_result 包含同一 id 和 output。事件 ms 为相对毫秒。SHA-256 取实际保存字节，event_count 取 JSONL 非空事件行数，文件内不要加入空行。

## 生成与核对

从仓库根目录执行，先检查原始材料和隐私风险，再生成校验清单。

```sh
python -B scripts/rebuild.py --batch demo-01
python -B scripts/verify.py --batch demo-01 --seal
python -B scripts/verify.py --batch demo-01
python -B scripts/verify.py --all
```

--seal 会写入或替换指定批次的 SHA256SUMS，只在确认变更符合预期时使用。重建或写入摘要必须指定 --batch。verify.py 不带参数或指定 --all 时，逐一校验 batches 下的所有批次。每份 SHA256SUMS 只覆盖对应批次内的文件。修改共享脚本后需重新验证全部批次。每批独立生成 CSV，没有跨批聚合或自动选优。可用 python -B scripts/test_extension.py 在临时目录进行最小样本测试，含非对称重复和账单不一致检查。

## 批次说明与索引

在批次 README 中列明模型、基准版本、客户端版本、抽样范围、运行与通过次数、已知局限和数据授权。将该批次的特殊处理和复核证据放进批次内的 docs/。可参考现有批次（见配套数据集）。完成复核后在[仓库首页](../README.md)的数据目录中添加相对链接。


## 隐私复核记录

新增批次不会继承其他批次的复核结果。原生轨迹需放在 traces/ 下，文件名和子目录使用英文、数字、下划线或连字符。存在扩展告警时，按[发布检查](release-checklist.md)逐份核实并记录，复核表和说明均纳入批次 SHA256SUMS。无告警时无需建立空表。
