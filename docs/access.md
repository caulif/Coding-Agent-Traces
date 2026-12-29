# Reading the traces · 数据使用指南

The GitHub package includes the [configuration totals](figures/results.csv), [task totals](figures/by-task.csv) and [all three MiniMax repeats](figures/minimax.csv). The companion Hugging Face package includes native logs, Session Trace Simple Format (STS) files, full tables and a copy of the analysis scripts. [Open the dataset](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces).

GitHub 版包含图表源数据。配套 Hugging Face 版另含完整原生轨迹、STS 阅读副本、八张统计表与复算脚本。[访问数据集](https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces)。

## Read one example · 阅读示例

Open `standardized/index.csv` in the data package. Filter by `run_id` for `sanitize-git-repo/mcode-programmatic-1` and `sanitize-git-repo/mcode-programmatic-3`. Paths in the index are relative to the index file. The STS viewer copy groups messages and tool calls. The original JSONL preserves the complete event stream.

打开数据包的 `standardized/index.csv`，按上述两个运行 ID 筛选。以索引文件所在目录为基准打开 sts 或 native 列的相对路径。在原始 JSONL 中分别查看第 148 和 232 行，能看到第一轮程序及回执。

## Verify locally · 本地复算

Run the commands from the dataset root or place its complete `batches/` directory beside `scripts/` in the code repository. Both packages carry the same script snapshot. Only Python 3.10+ is required.

在数据集根目录运行，或将完整的 `batches/` 放在代码仓库的 `scripts/` 旁。仅依赖 Python 3.10 及以上版本。

```sh
python -B scripts/verify.py --all
python -B scripts/rebuild.py --batch terminal-bench-2.1-deepseek-v4.1-flash --check
python -B scripts/rebuild.py --batch terminal-bench-2.1-pi-desktop-4227ff8 --check
```

The public checks reproduce the tables from the selected records. They cannot rerun the benchmark or repeat the search over private gateway candidates.

这些命令从已选记录复算统计表。它们不会重新运行评测，也不能重现私有网关候选池的筛选。
