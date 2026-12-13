# 按任务进入一层

脚本参数以对应层的 `--help` 为准。只展开当前任务需要的契约和技能。

| 任务 | 入口及交付检查 |
| --- | --- |
| 文献 | Subagent_evidence。核对登记来源，运行 ensure_source_corpus.py，逐篇核页并建立卡片和引文账本。verify_quotes.py 核对有页码的短引文。聚焦查询用 run_evidence_query.py，保留全部命中和书目。 |
| 数据 | Subagent_process_data。先核对 provider、键、单位、时间窗与缺失值口径。用 build_regression_panels.py 生成全部面板、规则报告和异常表，检查各组重复键与观测数。 |
| 实证 | Subagent_regress_stata/skills/workspace。设 REGRESSION_CASE_ROOT，运行 scan_data_assets.py，按需取列名和候选项。确认设计后依次跑所需基准、追加和最终设计，检查全部预定模型、失败行、诊断、样本和聚类项。交付代码、设定、数值、表图与运行元数据。 |
| 排版 | Subagent_format_latex。只处理 manifests/source_manifest.json 已登记原文。运行 convert_sources_to_latex.py 后执行本技能的 `python scripts/verify_layout.py CASE`，重验清单、输入输出摘要和 TeX 逐字节一致性。Markdown 转换另核公式、表格和引文。保留原文，核验编译产物。 |
| 演示 | Subagent_presentation。验证 evidence_bound 模式、每帧唯一标签、已登记来源和允许的变换。先检查来源，后编译，逐页查溢出与遮挡。 |
| 统筹或检查 | Subagent_integrate 只协调所请求能力。Subagent_check 仅向自己的案例写报告。未做的专项检查明确列出。 |

无法在当前材料与授权范围内完成的部分，应交付可核验的已有结果，具体指出缺口。
