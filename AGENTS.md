# AGENTS.md

> 薄索引：项目卡 + 路由；共享协议在 `skill/references/01-模型与边界.md`、`03-文档资产.md`。字符预算：软 6000 / 硬 8000。

## 项目

agent-governance：给仓库提供「授权闸门 + 文档资产 + 短索引」三层 agent 治理模型。

- 语言/工具链：Python 3.9+ / 无构建工具（仅标准库）
- 主入口：`.agov/hook/gate.py`、`.agov/hook/mode.py`、`.agov/docs/ai_doc.py`
- 构建产物：无；发布产物由 `tools/package.py` 生成到仓库外

## 命令

| 用途 | 命令 | 说明 |
|---|---|---|
| 编译 | `py -3 -m compileall -q .agov/docs tools skill/scripts` | 仓库根目录（`.agov/hook` 受保护，由宿主执行） |
| 规则层自测 | `py -3 .agov/hook/selftest.py` | 期望 107/107 通过 |
| 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 期望 52/52 通过 |
| 全量校验 | `py -3 tools/ci.py`（`--timings` 打耗时） | 自检 + AGENTS 形态 + 打包哈希 + 临时安装 |
| 打包 | `py -3 tools/package.py --to ..\agent-governance-installer --commit` | `ci.py` 全过后重建产物并提交/推送产物仓库 |
| 单文件安装器 | `py -3 tools/build_zipapp.py` | 产出 `dist/agov.pyz`（GitHub Release `releases/latest/download/agov.pyz`；`v*` tag 由 Actions 构建） |
| 人工发布收尾 | `py -3 tools/release.py` 或 `release.cmd` | 人工终端：补丁→校验→重建产物→全宿主→自动关闭待办→提交推送→tag（见 `--help`） |
| 接线/审计 | `py -3 .agov/hook/doctor.py` | hook 是否被宿主调用；`--stats`/`--denies`/`--feedback` |
| 文档校验 | `py -3 .agov/docs/ai_doc.py check` | 改文档后必跑；`check --doc <编号>`；`--verify` 归人工终端/CI |
| 文档回溯 | `py -3 .agov/docs/ai_doc.py --read-only brief` | 新会话看待办；可加 `--path`/`--task` |
| 标识页 | `py -3 tools/build_whatis.py` / `--check` | 规则文案/正则/契约变化后重建；`ci.py`/`package.py` 已含校验 |
| 知识库校验 | `py -3 skill/scripts/check_knowledge.py --target . --strict` | 索引引用、反向孤儿与时效 |

## 模块

| 路径 | 职责 |
|---|---|
| `.agov/hook/` | 规则层：模式闸门、守卫、自反馈与自检 |
| `.agov/docs/` | 资产层：`ai_doc.py`、`retrieval.py`、模板与 schema、文档库与 export 阅读层 |
| `.agov/knowledge/` | 通用知识库骨架：`README.md` 与 `_template/` |
| `skill/` | 分发的 SKILL.md、references、安装/校验脚本与模板素材 |
| `tools/` | `package.py` 打包、`ci.py` 全量校验、`release.py`/`sync_counts.py`/`temp_guard.py` |
| `evaluation/` | 评估报告、路线图、pilot 实验 |
| `docs/` | 使用说明书源（随 skill 分发） |

## 非常规约定

- 联网默认允许资料访问，依赖安装/拉取仍需授权；子代理默认放行并继承当前会话模式，子任务文本不授权；受保护路径只读。
- 只用 Python 标准库 + SQLite；`.agov/hook`、`.agov/state` 对 agent 只读；源仓库自举/升级与 `install.py --only hook|knowledge`、全量安装均由人工终端把补丁放 `tools/*.patch` 后跑 `tools/release.py`；build 只改 `--only docs` 与文档数据。
- 补丁名含 `T-xxx` 视为发布通过即验收并自动关闭待办；`--close T-xxx` 显式关闭（需人工二次验收的任务不把 T-xxx 写进补丁名）。
- 发布产物单向生成：`tools/ci.py` 全过后自动 `tools/package.py --to ..\agent-governance-installer --commit` 重建并提交/推送，不反向同步；目标项目独立，复制产物到根目录双击 `install.cmd` 安装/升级。
- 改规则后同步 `selftest.py` 与文档用例数（当前 107；文档回归 52；补丁新增用例由 `release.py` 自动 `tools/sync_counts.py`）；更新统一全宿主（含 `.pi/extensions` 的 pi），新宿主直接进全宿主清单。
- 改规则层/模板/文档后在 `skill/CHANGELOG.md` 顶部补条目（改动/升级/验证）；改能力/命令/注入/收尾协议同步 `prompts/06-反馈.md`；改规则文案/契约重建标识页。

## 场景入口

> 触发 → 先读；库路由以 `.agov/knowledge/triggers.json` 为准（仅提示，不强制拦截；本仓库暂无正式知识库）。

| 触发 | 先读 |
|---|---|
| 改规则层、hook 判定或宿主边界 | `.agov/hook/README.md`，再改 `.agov/hook/selftest.py` 用例 |
| 改模板、`verify.py`、打包或升级 | `docs/使用说明书.md` §7、`skill/CHANGELOG.md`、`evaluation/roadmap.md`；模板改动同步 `skill/assets/example-AGENTS.md` |
| 改 AGENTS.md 形态/预算或下游迁移 | `references/03`「AGENTS.md 编写与迁移」、`prompts/07-AGENTS瘦身.md` |
| 文档编号、状态、锚点与导出 | `references/03` |
| 改知识库条目、索引或新增库 | `.agov/knowledge/README.md` 与该库 `00-使用说明.md`、`00-索引.md` |
| 改对外标识页、模拟器或对外叙述 | `tools/whatis_template.html`、`tools/build_whatis.py`；说明见 D-051 |
| 真实使用后收集反馈、复盘与迭代 | `.agov/docs` M-001；先 `ai_doc.py --read-only search 使用反馈` |

## 代码风格

- Python 3.9+ 标准库；`from __future__ import annotations` 与中文文档字符串；CLI 输出中文短句，校验失败集中报告。例：`def leak_words(text: str, words: tuple) -> list: return [w for w in words if w in text]`。

## 验证

- 改规则跑 `selftest.py`（107/107）；文档回归 `selftest_docs.py`（52/52）；文档库 `ai_doc.py check`（提交前 `dump`+`export`）；知识库 `check_knowledge.py --target . --strict`；失败不得声称完成。
- 验证档/停止条件见 `references/01`「验证分级与停止条件」：动代码前定档（按风险分层），同档通过即停；失败分产品缺陷/测试脚本/环境；工具设计宗旨以正确率不降、减少模型往返为目标；交付说明写覆盖范围与未覆盖项，交付可见性按声明面核对（API 200≠界面可见）；交付后默认视为验收通过；plan 被拒的自定义检查记 `blocked-check`。
- 收尾/挂起账本/回执见 `references/03`「任务收尾与知识沉淀」：遗留项（含框架缺陷、blocked-check）发现即记——plan 用 `pending.py add --kind proposed`，build 用 `ai_doc.py new --kind todo` 或 `promote-pending` 转正（`resolve --ref` 必填）；T 条目自解释、不复述 P 原文。
- 收尾回执四行（docs、knowledge、todo、审查/场景）：有内容才写、全无则整块省略；只列有内容项，plan 标待写入，todo 涉及受保护路径/人工终端时列一条人工命令；指令块仅按需，有需人工终端命令才给「【需要你输入的指令】」代码块，没有就整块省略。
- 改动先写结构判定（轻量改动（单文件、不触字段/协议/权限/数据迁移）用一句：根因→落点；触发新增/改字段、分支/档位/兜底、误拒漏拒、跨文件协议时写完整：根因/影响面/落点与不重构理由/可预见边界矩阵），能从结构解决就整体重构，不做逐条补救。
- 跨文档协议按 `references/03`「协议同步清单」同步并跑 `tools/check_consistency.py`（`ci.py` 已含，不通过不得提交）；打包前 `py -3 tools/ci.py` 全过，产物核对 `assets/SNAPSHOT.txt` 与临时安装验证。

## 边界

- ✅ 可做：改 `.agov/docs`、`.agov/knowledge`、`skill/`、`tools/`、`docs/`、`evaluation/`；`.agov/hook` 只读（可备补丁交人工终端），自举/升级走人工终端。
- ⚠️ 先问：改受保护路径判定逻辑、打包产物结构或闸门默认语义、跨模块重构；删除、发布等不可逆动作先确认。
- 🚫 不做：手改发布产物 `..\agent-governance-installer`；提交 `docs.db`、`.agov/state` 与本地数据。

## 提交

- 自动本地提交：任务/决策完成后自动 commit 作检查点；提交前跑最小确定性验证并确认 git status 不含密钥、docs.db、.agov/state、备份；失败不提交；受保护路径不纳入 agent 提交（由人工终端提交）；回执 todo 行列一条人工命令。
- 推送：自动 commit 后直接 push（同一 build 授权轮内；无上游先 `git push -u origin HEAD`）；失败不 force、不 rebase、不改 remote，回报未推送 commit 与原因；force、改 remote、整仓还原与发布仍归用户人工终端。

## 文档

- 真源为 `.agov/docs`，用 `ai_doc.py` 读写（编号只由 `new` 分配；新会话先 `--read-only brief`；plan 用 `--read-only`）；提交前 `dump`+`export`；`.agov/view/` 不入库可重建；删库用 `load --in .agov/docs/docs.dump.sql`。
- 只读核对按工具设计宗旨先批量（多编号 `get`、多目标检索、摘要视图），不写临时脚本；`search` 查文档，`--scope knowledge` 查知识库。

## 知识库

- 通用/可复用原则库在 `.agov/knowledge/<库名>/`；项目事实/决策/规范在 `.agov/docs/`，两者不混放；硬契约只引用 D/T 编号，不复制项目数值或协议字段。
- 使用前对照 `triggers.json`（仅提示，不强制拦截），命中读 `00-使用说明.md` 与 `00-索引.md` 并先列 3–8 条候选再读条目；无匹配明说依据；改条目同步索引；外部检索协议见 `.agov/knowledge/README.md`（`来源`/`检索日期` 不写入 `验证依据`）；子 agent 须传命中库、入口与审查项。

## 未覆盖情形

- 规则未覆盖/有歧义/被拒：先停下提问或给方案，不得绕过或扩大授权；新需求先复述理解与边界一次，确认后再动手；问答工具确认≠授权；宿主默认模式不参与判定，以 hook 注入为准。
- 未触发 hook 的删除工具（如 Trae `DeleteFile`）与 WorkBuddy 未覆盖/异常场景不受保护：删除只走 Shell 点名具体文件（禁目录/通配/递归）；WorkBuddy 覆盖按 `.agov/hook/README.md`「宿主工具覆盖检查」探针，模板在受治理仓库脚本/解释器缺失时 `exit 2`，hook 未加载/宿主异常仍 fail-open。
