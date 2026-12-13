# 学术研究辅助 AI Agents

English name: **Academic Research Assistant AI Agents**

这是一个学术研究辅助框架，把研究流程拆成七个协作 subagent：

- `Subagent_evidence`：学术文献、证据卡、引用和页码记录
- `Subagent_process_data`：数据清理、拼接和分析资产
- `Subagent_regress_stata`：Stata 执行、表图、诊断和结构化结果
- `Subagent_format_latex`： LaTeX 排版、表图和参考文献处理
- `Subagent_presentation`： TeX/Beamer 演示文稿
- `Subagent_integrate`：按请求组合所需能力
- `Subagent_check`：路径、契约、来源追踪、编译和边界检查

## 第二版技能包

[下载 research-assistant-v2.zip](https://github.com/academic-research-workflow-agents/academic-research-assistant-agents/releases/download/workflow-v2/research-assistant-v2.zip) · [查看新版入口](skills/research-assistant/SKILL.md) · [查看旧版代码](https://github.com/academic-research-workflow-agents/academic-research-assistant-agents/tree/workflow-v1) · [查看用量对照和复验方法](docs/validation.md)

1. 解压 ZIP，将整个 `research-assistant` 文件夹放进 Codex 的 skills 目录，重启后用 `$research-assistant` 指定入口。也可以直接从仓库按 AGENTS.md 工作。
2. 新项目在解压后的技能目录执行 `python scripts/init_workspace.py <新目录>`。目标须尚不存在，Windows 宜选短路径。工作区包含七个模块、原始规则、运行脚本、依赖清单和合成样例。按任务安装下文依赖。已有项目可直接用技能脚本指向原案例，无需重建。
3. 整批数据留在本地运行。先看核验结果与异常，再按引用键、模型名、页码或文件版本取原始依据。换上下文时传递已固定的交接记录。必须通读、复算或查阅原始图表的步骤仍完整执行。

维护者可在仓库根目录运行 `python tools/package_skill.py` 离线重建压缩包，输出在 `outputs/`。打包只接受 `tools/distribution.sha256` 中路径和内容都匹配的文件，忽略未列出的本机资料。下载包与对应 Release 上的 SHA-256 对照后再使用。

回退时从 `workflow-v1` 标签另取一份旧版，使用独立目录保留现有案例和产物。新版本标签为 `workflow-v2`。仓库历史与技能发布包分开维护。

## 内容边界

从用户提供的学术文献中提取和归类信息
对用户提供的原始数据进行清洗处理和实证分析
将用户提供的原始文稿排成 LaTeX 文档或TeX/Beamer演示文稿

## Case 结构

```text
Subagent_<name>/examples/<research_case>/<child_case>/
```

共享仓库中的 `example_research/example_case` 只用于验证结构。真实材料应放在私有工作目录。

## Beamer 命令

```powershell
npm run presentation:inspect -- --case examples/example_research/example_presentation
npm run presentation:check-source -- --case examples/example_research/example_presentation
npm run presentation:render -- --case examples/example_research/example_presentation
npm run presentation:render:png -- --case examples/example_research/example_presentation
```

## 检查

```powershell
npm run check:terminology
npm run test:presentation
python -m pytest
```

## 隐私

本仓库作为研究辅助框架，只保存通用脚本、契约、skills 和 synthetic examples。真实研究材料应留在受控的私有工作目录中；不要提交真实数据、机构专属模板、运行输出、日志、归档、API keys 或本地私人信息。

## 安装与环境配置（Windows PowerShell）

两个仓库使用相近的核心运行环境。建议 Python 3.12 64 位，Node.js 20 或以上。Python 3.8 32 位不适合作为本项目的数据分析和 OCR 环境。

| 用途 | 必需环境 |
| --- | --- |
| 数据、PDF 文本、校验 | Python 3.12 x64，`requirements.txt` 中的 NumPy、pandas、openpyxl、xlrd、pypdf、PyYAML、pytest |
| 扫描 PDF OCR | 另装 `requirements-ocr.txt`，含 PyMuPDF、RapidOCR 与 ONNX Runtime 依赖 |
| 演示脚本 | Node.js >=20，npm 随官方 Node.js 安装器提供；当前 package.json 无第三方 npm 依赖 |
| Stata 实证 | 已授权的 Stata 17+，配置 `REGRESSION_STATA_PATH`；按模型安装 ado 包 |
| LaTeX / Beamer | TeX Live 或 MiKTeX，确保 `xelatex`、`latexmk`、`bibtex`、`biber` 可运行；latexmk 需要 Perl |
| PDF 转 PNG | Poppler 的 `pdftoppm` |
| 公共仓库的 Markdown 转换 | Pandoc，处理 Markdown 转 LaTeX 时需要 |

在各仓库根目录执行（先安装 Python，再打开新终端）。

```powershell
winget install --id Python.Python.3.12 -e --source winget --scope user
winget install --id OpenJS.NodeJS.LTS -e --source winget
py -3.12 -m pip install -r requirements.txt
# 需要扫描件 OCR 时执行
py -3.12 -m pip install -r requirements-ocr.txt
py -3.12 --version
```

Stata 使用官方安装介质和有效许可证。可在 PATH 中查找已安装的版本，或将变量设为本机可执行文件路径，再在同一终端启动 Agent。

```powershell
$env:REGRESSION_STATA_PATH = (Get-Command StataMP-64.exe).Source
```

在 Stata 中安装核心外部包，已有包可用 `which reghdfe` 等命令检查。

```stata
ssc install ftools
ssc install reghdfe
ssc install psmatch2
ssc install estout
```

其他估计方法所需的 ado 包按任务补装。依赖清单给出兼容版本范围，精确复现时请在受控工作目录保存 `py -3.12 -m pip freeze` 的结果。真实材料、许可证、机器路径和运行日志保留在本地。

公共仓库在根目录执行 `py -3.12 -m pytest`、`node scripts/check-terminology.mjs` 和 `node --test Subagent_presentation/tests/*.test.mjs`。上述现有 npm 命令也可继续使用。

Stata 版本要求为 17 或以上。配置 `REGRESSION_STATA_PATH` 后，可通过回归层的 `run_stata_skill_workflow.py` 在指定 `REGRESSION_CASE_ROOT` 中运行模型，并检查 `model_results.csv` 中的成功状态、样本量和数值。基础环境验证应使用合成数据。
