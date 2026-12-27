# AGENTS-MIGRATION.md（AGENTS.md 托管与自定义项目迁移）

> 给目标仓库的 AI 按需查阅。回答两个问题：AGENTS.md 归谁管；已有自定义 AGENTS.md 的项目怎么对齐。
> 唯一首读是 `.agov/README.md`。本文件随产物分发并在安装时复制到 `.agov/AGENTS-MIGRATION.md`；重装会覆盖，不要手改。

## 1. 托管声明

**目标仓库根目录的 `AGENTS.md` 由 agent-governance（agov）托管管理。**

- 真源是 `.agov/AGENTS.md.template`（上游模板，安装/升级时刷新，只读参考）。
- 安装器只写 `.agov/`，**不创建也不覆盖根 `AGENTS.md`**；由下游 AI 按本文件创建或对齐，`verify.py` 校验章节与协议口径。
- 托管标记：`AGENTS.md` 首行 `<!-- agov:managed -->` 表示该文件已按 agov 模板托管；模板首部含「托管模板版本：vX」，实例 `AGENTS.md` 顶部写同一版本行，`verify.py` 对版本落后给建议提示（不失败）。
- 协议章节（验证、收尾回执、挂起账本、提交推送、受保护路径、未覆盖情形等）以模板为准，**不要手改**；上游升级以新模板为准。
- 项目自有内容（项目卡、命令、模块、场景入口、代码风格、非常规约定、边界）写在模板对应的占位章节里，不另起体系。

## 2. 三种情况

### A. 没有 AGENTS.md

按 `.agov/AGENTS.md.template` 在仓库根创建 `AGENTS.md`（首行保留 `<!-- agov:managed -->`），把 `{{占位符}}` 填成本仓库真实内容，其余协议章节保留模板原文。

### B. 已有 AGENTS.md 且已托管（首行有 `<!-- agov:managed -->`）

升级时安装器不覆盖原文，只刷新模板。你按 `.agov/UPGRADE-TODO.md` 的待办：

- 缺的章节：从 `.agov/AGENTS.md.template` 补进来（保留项目自有内容）；
- 旧口径：按模板替换对应协议文字；
- 项目自有内容不要动。

### C. 已有 AGENTS.md 但未托管（自定义/重度使用，无托管标记）

安装器不会覆盖它，并会在 `.agov/UPGRADE-TODO.md` 标出「AGENTS.md 未托管/待对齐」。**由你（目标仓库的 AI）完成迁移，不要交给用户手工合并：**

1. 读 `.agov/AGENTS.md.template`（目标结构）和现有 `AGENTS.md`（项目自有内容）。
2. 把项目自有内容并入模板对应章节：项目卡（定位/语言工具链/入口/产物）、命令、模块、场景入口、代码风格、非常规约定、边界（可做/先问/不做）。
3. 与 agov 协议重复或冲突的内容**删除，以模板为准**（如收尾回执、提交推送、验证档、受保护路径、未覆盖情形）。
4. 长期约定、经验、流程迁出 AGENTS.md：
   - 长期偏好/约定 → `.agov/docs` 的 `kind=pref`（`py -3 .agov/docs/ai_doc.py new --kind pref --title "..."`，编号 F-xxx）
   - 可复用经验 → `.agov/knowledge/<库名>/`（含 `00-索引.md` 条目）
   - 流程配方 → `.agov/workflows/<名字>.md`
5. 在 `AGENTS.md` 首行加上托管标记 `<!-- agov:managed -->`；旧文件备份到 `.agov/backup/`。
6. 验收：运行 `py -3 .agov/scripts/finalize.py` 刷新 `.agov/UPSTREAM.md` 与 `setup`（返回 0、显示已对齐）；`py -3 .agov/scripts/verify.py --target .` 无「AGENTS.md 未托管或口径待对齐」提示；`AGENTS.md` 含模板全部章节。

## 3. 边界

- 托管的是根目录 `AGENTS.md` 这份文件的模板与协议章节；项目业务代码、文档数据（`.agov/docs`）、知识库（`.agov/knowledge`）、工作流（`.agov/workflows`）仍归项目所有。
- 迁移只改 `AGENTS.md` 与迁出内容，不改 `.agov/hook`、`.agov/state`（受保护，人工终端处理）。
- 迁移中发现模板缺项或协议冲突：记 `.agov/docs` 待办或挂起账本，不要私自改模板。
