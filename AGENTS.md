<!-- agov:managed -->
# AGENTS.md

> 托管模板版本：v2（2026-12-28）

> 薄索引：项目卡 + 工具/入口地图；共享规则在 `skill/references/01-模型与边界.md`、`03-文档资产.md`。字符预算：软 6000 / 硬 8000（当前 118/118；文档回归 60/60）。

## 项目

agent-governance：为 LLM（通用大模型）量身定制的文档工具与文档治理体系（AI-first）。第一读者是模型：好查、好写、稳定可预期、极少上下文开销、不破坏治理安全。

- 语言/工具链：Python 3.9+ / 标准库 + SQLite
- 主入口：`.agov/hook/gate.py`、`.agov/hook/mode.py`、`.agov/docs/ai_doc.py`
- 发布产物：`tools/package.py` 生成到仓库外

## 命令

| 用途 | 命令 |
|---|---|
| 编译 | `py -3 -m compileall -q .agov/docs tools skill/scripts` |
| 规则层自测 | `py -3 .agov/hook/selftest.py`（118/118） |
| 文档回归 | `py -3 .agov/docs/selftest_docs.py`（60/60） |
| 全量校验 | `py -3 tools/ci.py`（`--timings` 打耗时） |
| 人工发布 | `py -3 tools/release.py`（发布前 agent 派子 agent 自检 F-003；补丁→校验→打包→全宿主→关单→提交推送→tag） |
| 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check`；只读回溯 `--read-only brief`/`search`/`get` |
| 知识库校验 | `py -3 skill/scripts/check_knowledge.py --target . --strict` |
| 单文件安装器 | `py -3 tools/build_zipapp.py` → `dist/agov.pyz`（Release `releases/latest/download/agov.pyz`） |
| 下游安装（只写 `.agov/`） | 目标仓库根执行 `agov.pyz` → 对 AI 说「看一眼 `.agov`」；AI 按 `.agov/README.md` 接线并跑 `py -3 .agov/scripts/finalize.py` |

## 模块

| 路径 | 职责 |
|---|---|
| `.agov/hook/` | 规则层：模式闸门、守卫、注入与自检（受保护只读；改动走 `tools/*.patch` + 人工终端 release） |
| `.agov/docs/` | 文档真源：`ai_doc.py`、`retrieval.py`、模板、文档库与 export/view 阅读层 |
| `.agov/knowledge/` | 实践库：可复用经验条目（自用库 `agov-practice`） |
| `.agov/workflows/` | 工作流：用户自定义 Markdown 配方（默认不加载、不执行） |
| `skill/` | 分发的 SKILL.md、references、安装/校验/收尾/接线脚本（`install.py`、`verify.py`、`finalize.py`、`wire_hosts.py`）、模板（`agov-README.md` 唯一首读入口、`host/` 宿主模板）与三份 AI 手册（`INSTALL`/`UPGRADE`/`AGENTS-MIGRATION`，安装复制到 `.agov/`） |
| `tools/` | `package.py`、`ci.py`、`release.py`、`sync_counts.py`、`temp_guard.py`、`build_whatis.py` |
| `evaluation/` | 评估报告、路线图、pilot 实验 |
| `docs/` | 使用说明书源（随 skill 分发） |

## 工具与入口

- 文档读写：`ai_doc.py new/get/edit/set/list/search/check/dump/export/sync/deliver/supersede`；局部改字 `edit --section X --replace`（含 `=`/多行用 `--replace-json`/`--replace-file`）；程序读取 `get --json`/`--raw`；替代 `supersede 旧 --by 新`；`new --section-file` 含多个 `##` 自动拆章。类型含决策/规范/手册/偏好/待办/草稿/归档。偏好 `F-xxx`（`new --kind pref`）生效时导出 `preferences.txt`，由注入层作为单行数据带入上下文。
- 验证与输出：`list/search/check` 支持紧凑 `--json`，`list`/`search` 支持 `--limit`；`search --scope all` 覆盖 docs、knowledge、guidance（references/prompts/使用说明书）。
- 记忆/经验/流程：偏好进 `.agov/docs`（`pref`）；经验进 `.agov/knowledge/agov-practice/`；流程放 `.agov/workflows/`。`triggers.json` 仅提示，不强制拦截。
- 只读入口：`ai_doc.py --read-only ...`、`doctor.py`、`sqlite_ro.py --db ... --sql ...`；plan 下 `python -c` 走严格 AST 白名单，`tools/*.py --help` 可读。
- 规则层改动：`.agov/hook` 等受保护路径对 agent 只读；补丁写 `tools/T-xxx-*.patch`，人工终端执行 `py -3 tools/release.py` 一条命令完成应用/计数同步/校验/打包/宿主/关单/提交推送；发布前由 agent 派子 agent 模拟真实使用自检（F-003，见 references/01 验证档第 8 条）；补丁名含 `T-xxx` 视为发布通过即验收。
- 安装边界：`install.py` 只写目标仓库 `.agov/`（含 `.agov/README.md`、`.agov/host/` 全宿主模板、`.agov/.gitignore`、`scripts/finalize.py`）；根 `AGENTS.md` 与宿主配置由下游 AI 按 `.agov/README.md` 完成；`verify.py --phase installer|full` 分阶段验收；上游宿主更新由 `tools/release.py` 调 `wire_hosts.py`（人工终端）。
- 提示词文案与总览：固定文案单一真源 `.agov/hook/prompts.json`（受保护，人工终端可改）；段清单只读导出 `py -3 .agov/hook/prompts.py dump --root <仓库>`；页面 `docs/what-is-agent-governance.html` 由 `py -3 tools/build_whatis.py` 生成（静态部分 `--check` 防漂移，动态段为仓库快照）。
- 受保护路径：`.git`、`.agov/hook`、`.agov/state` 只读；源仓库自举/升级与 `install.py --only hook|knowledge` 由人工终端执行；build 只改 `--only docs` 与文档数据。

## 边界

- ✅ 可改：`.agov/docs`、`.agov/knowledge`、`.agov/workflows`、`skill/`、`tools/`、`docs/`、`evaluation/`
- ⚠️ 先确认：受保护路径判定逻辑、产物结构、闸门默认语义、跨模块协议/数据迁移；删除、发布等不可逆动作
- 🚫 不做：手改 `..\agent-governance-installer`；提交 `docs.db`、`.agov/state` 与本地数据
- 验证档 D/T0–T3 与停止条件见 `skill/references/01`（同档通过即停；失败分产品缺陷/测试脚本/环境）

## 提交

- 自动本地提交：任务/决策完成后自动 commit 作检查点；提交前跑最小确定性验证并确认 git status 不含密钥、docs.db、.agov/state、备份；受保护路径不纳入 agent 提交，由人工终端提交；回执 `todo` 行列一条人工命令。
- 推送：自动 commit 后直接 push（同一 build 授权轮；无上游先 `git push -u origin HEAD`）；失败不 force、不 rebase、不改 remote，只回报原因；force、改 remote、整仓还原与发布仍归用户人工终端。

## 知识库

- `.agov/knowledge/<库名>/` 放可复用经验条目（`00-使用说明.md`、`00-索引.md`、主题文件）；`triggers.json` 提供路径/文件类型触发的提示（仅提示，不强制拦截）；协议与校验见 `.agov/knowledge/README.md`。
- 硬契约只引用 `.agov/docs` 的 D/T 编号，不复制项目数值/协议字段；改条目同步 `00-索引.md` 与强度分布；`py -3 skill/scripts/check_knowledge.py --target . --strict` 校验。

## 未覆盖情形

- 被拒或规则未覆盖/有歧义：停下说明原因与可行替代，不绕过或扩大授权；问答工具确认≠授权；宿主默认模式不参与判定，以 hook 注入为准。
- Trae `DeleteFile` 等未触发 hook 的删除工具与 WorkBuddy 异常场景不受保护：删除只走 Shell 点名具体文件；覆盖探针见 `.agov/hook/README.md`「宿主工具覆盖检查」；模板在脚本/解释器缺失时 `exit 2`，hook 未加载时 fail-open。
