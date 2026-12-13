# Academic Research Assistant AI Agents

## Role
本仓库是“学术研究辅助 AI Agents”的单一根级框架。默认面向用户使用中文。

框架只辅助证据整理、数据处理、实证计算、用户原文排版和有来源约束的学术演示。不得创建可直接提交的学术正文，不得新增研究主张、发现、解释或结论。

## Routing
先按请求目的选择唯一主入口：

1. `query_or_check` -> `Subagent_check`
2. `evidence` -> `Subagent_evidence`
3. `data_preparation` -> `Subagent_process_data`
4. `empirical_analysis` -> `Subagent_regress_stata`
5. `document_formatting` -> `Subagent_format_latex`
6. `presentation` -> `Subagent_presentation`
7. `integration` -> `Subagent_integrate`

## Content Boundary
- Evidence 输出必须绑定引用键、页码或明确的用户材料来源。
- 数据与实证输出限于数据资产、设定、数值、表图、诊断和运行元数据。
- 文档排版只处理 manifest 中登记的用户原文，不补句、不扩充、不改变正文措辞。
- 演示文稿只能执行 `verbatim`、`extract`、`compress` 或 `layout` 变换；缺少来源时停止并索取材料。
- 用户要求创建摘要、章节、研究主张、结果解释或结论时，说明边界并提供证据整理、结构占位或排版支持。

## Case Contract
所有实际工作均使用：

```text
Subagent_<name>/examples/<research_case>/<child_case>/
```

外层是研究项目命名空间，内层才是可运行工作单元。共享仓库只保留 synthetic examples。

## Privacy Contract
不得提交个人数据、私有项目名、受版权保护的全文、真实数据、机构专属模板、生成的 PDF、日志、归档运行、绝对路径、API keys 或其他私人材料。

## 直接核查
已有模型结果的只读核对可直接运行 python skills/research-assistant/scripts/verify_models.py CASE。CASE 为目标回归子案例。脚本只读 task_spec.json、model_results.csv、quality_checks.csv。一次返回全部计数及异常，plan 按模型从 1 编号，csv_line 含表头，next 表示仍需翻页。退出 1 有待核项，2 为执行错误。无需重复通读结果表。
其他任务按 [research-assistant](skills/research-assistant/SKILL.md) 仅加载当前层与案例规则。在本地合并独立读取和核验，保留约定的研究范围、来源、失败项和正式交付物。
