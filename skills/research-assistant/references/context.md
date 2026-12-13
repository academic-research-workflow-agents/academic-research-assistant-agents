# 用小范围回显完成全量核验

脚本相对于本技能目录，Python 3.10+。CASE 表示一个活动子案例，其他输入路径相对于该案例。受检业务案例只读。运行记录和中间文件只能留在有权写入的案例。以下命令按需选一项，无需逐项执行。

```text
python scripts/flow.py CASE audit evidence outputs/evidence/evidence_ledger.jsonl
python scripts/verify_quotes.py CASE
python scripts/flow.py CASE view outputs/evidence/evidence_ledger.jsonl --where citation_key=S1 --fields page_span claim_summary confidence
python scripts/flow.py CASE view outputs/runtime/fulltext/S1.pages.json --start 7 --end 9
python scripts/flow.py CASE audit table assets/sample.csv --key firm_id year --required outcome
python scripts/flow.py CASE audit panels outputs/regression_panel_manifest/panel_manifest.json
python scripts/flow.py CASE view outputs/results/summaries/asset_scan_summary.json --at /direct_assets --where asset_type=direct_file --fields file_name candidate_columns
python scripts/verify_models.py CASE
python scripts/flow.py CASE audit models outputs/results/logs/model_results.csv --bad
python scripts/flow.py CASE audit issues outputs/check/source_check_report.json
python scripts/flow.py CASE view source/main.tex --before source/previous.tex
python scripts/flow.py CASE view build.log --find error --find warning
```

- `view` 读文本行、CSV/TSV、JSONL 或 JSON。用 `--section 关键词` 取 Markdown 标题及其下级小节，用 `--at` 指向 JSON 字段或列表。分页 JSON 默认展开 pages。序号从 1 开始，指解析后的记录。多个 where 取交集，多个 find 取并集。漏检风险高时恢复完整范围，特别是图表、反例、假设和否定条件。
- 响应含文件 SHA-256。出现 next 表示未读完，带上相同参数和 `--cursor 值` 继续。长行可用较大 `--bytes`，或拼接 fragment 解码后的文本再解析为一条 JSON。默认 2400 个 UTF-8 字节，包含元数据。这是工具回显限制，模型总用量需单独计量。
- `audit` 检查全表，first 只列前三项，用 `--bad` 分页取完异常序号。键按去首尾空格后的原值比较，不合并前导零。models 检查执行标志、正整数样本量、有限系数、正标准误和概率范围。特殊估计的空值需按方法复核。另核预期模型清单、聚类、缺失、统计口径和假设。issues 只查报告状态和严重级别。
- `audit pages` 检查页序、空页与总页数。`verify_quotes.py` 读取已登记的案例内 PDF、提取结果和账本，按物理页序检查短引文，只折叠空白。意译、外部文件、特殊页码、OCR 差异和过期内容需人工或原页复核。不能据字面匹配推断主张成立。
- verify_models.py 将 task_spec.json 中的计划项与 model_results.csv 逐个匹配，检查遗漏、重复、意外行和数值错误。quality_checks.csv 非空时全部提示复核。动态追加项、变换项和信息性诊断需按原始设定判断。plan 编号按模型顺序，results 和 quality 编号按各表数据行。csv_line 包含表头，跨行记录给出范围，plan_neighbors_csv 是相邻计划项的模型名和实际 CSV 行号。
- 合并独立核验时，用 `python scripts/flow.py CASE batch requests/audit.json`。计划为 JSON 数组，例如 `[{"kind":"table","file":"assets/sample.csv","key":["id","year"]}]`。支持上述所有 audit 类型。结果逐项对应计划次序，失败项不阻止余项。退出码 0 表示本次指定机械检查无异常或查询执行成功，1 表示存在待复核项，2 表示输入或执行错误。空命中不能证明某事不存在。

## 直接出核验报告

需反复执行相同的机械核对时，本机可直接生成完整 Markdown。以下命令只读输入，向标准输出写报告。将输出定向到获准的检查目录中的新文件。案例材料、日志和报告保持私有。不要把长报告全文回传给模型。需要判断的部分再取相应行和原页。

    python scripts/local_report.py CASE models
    python scripts/local_report.py CASE quotes
    python scripts/local_report.py CASE table assets/sample.csv --key firm_id year --required outcome

退出 1 表示报告中有待核项，应保留报告。退出 2 表示执行失败，不能当作已核验。用模型协助时优先使用较短的 verify_models、verify_quotes 或 flow 命令。

## 长任务

同一阶段将独立读取合并，完整成果保存本地。先用现有 manifest 和检查报告，避免回放历史会话。长任务确需跨阶段或换上下文时，保存必要范围、未决项和依据。短任务直接完成。

```text
python scripts/handoff.py CASE save step1 --scope "核验样本" --next "复验排除规则" --open "两条缺值" --watch requests/spec.json assets/sample.csv
python scripts/handoff.py CASE resume step1 --pin 上一步的pin
```

记录只写到 outputs/handoffs，ID 不覆盖。将 ID、pin 和当前请求交给下一阶段。核对 scope、open、next 及原始约束，expand 指示需用 view 展开的字段。文件顺序对应 first_stale。未固定 pin 的记录仅用于导航。新增来源、依赖、配置或指令变化需重新清点。内容摘要只覆盖显式 watch 的文件。过期时重算受影响部分，保留原验证范围。已有对话的上下文及缓存由宿主管理，写交接记录本身不会清空它们。

## 用量对照

python scripts/meter.py 基线.jsonl 候选.jsonl。两份本地账本每个完整任务各一行 JSON。task 是匿名任务号，scope 是冻结的输入及验收范围标识，model 是模型及设置，三项需配对。input_tokens 包含缓存，cached_input_tokens 是其中的缓存量，output_tokens 包含推理。review 填 pass、fail 或 pending。完整任务含所有工具、子任务、失败重试和交付，每次调用只累计一次。只用宿主真实用量，不能用字符数或估算代替。退出 0 要求两边同范围复核通过且总量至少节约 100 倍。退出 1 表示未达目标或未通过复核，2 表示账本无效。不得上传账本。
