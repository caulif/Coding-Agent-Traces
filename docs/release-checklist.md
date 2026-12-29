# 发布前检查

在独立仓库根目录执行。以下命令不会重写批次文件。

```sh
python -B scripts/test_audit.py
python -B scripts/test_extension.py
python -B scripts/verify.py --all
python -B scripts/audit.py
```

四条命令均须成功。verify 从原始轨迹和选定证据复算表格，核对批次文件清单、摘要及统计约束。audit 扫描本地候选目录中的文件、CSV 公式风险和 Markdown 本地链接。两者都不验证远程网页、Git 历史或法律授权。

## 逐文件复核

每个批次可以有一份 evidence/privacy-reviews.csv，列名和顺序见首批记录（见配套数据集）。trace 是批次内相对路径。sha256 按完整文件字节计算，reviewed_on 使用日期 YYYY-MM-DD。decision 仅接受 no_user_data_found。reason 记录无敏感值的分类，批次复核文档列出证据。findings 按规则名排序，保存各类非重叠命中次数。long 指长编码样式字符串，image 指图片数据标记，其他规则见 [audit.py](../scripts/audit.py)。

|状态|含义|
|---|---|
|CLEAR|没有扩展告警且没有历史记录|
|REVIEWED|路径、摘要、当前命中类型和次数均符合已复核记录|
|REVIEW|新增的未复核命中，即使同一内容在其他路径已复核也会报告|
|CHANGED / STALE / MISSING|内容变化、规则命中变化或原路径消失|
|BLOCK|高风险特征、本机环境值匹配或非轨迹文件出现扩展命中，复核记录不能豁免|

只有 CLEAR 和 REVIEWED 可通过。其他状态、重复记录和无效格式均会使检查返回非零。对新增或变更文件，先核对原始来源、上下文、编码载荷和个人信息，再手动更新该文件的复核依据。不要批量批准或只替换摘要。移除或改名时复查原路径的记录。确认所有变更后才可运行 `python -B scripts/verify.py --batch <批次名> --seal`，然后重跑上方四项检查。签封只更新 SHA256SUMS，无法生成隐私复核结论。

## 对外发布前

- 核实 Git 根目录、历史、远端、隐藏文件、忽略规则与实际待发布清单。比较已审核版本的差异，尤其是复核记录本身。摘要没有签名，不能证明审核人身份。
- 对照采集依据检查样本选择、任务版本、通过条件和时延覆盖。保留第三方许可及必要声明，另行核实账户协议和分发范围。
- 仅在获得明确发布授权后配置目标并上传。
