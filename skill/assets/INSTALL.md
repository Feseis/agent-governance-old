# INSTALL.md（新装细则：把 agov 装进本仓库）

> 给目标仓库的 AI 按需查阅。**唯一首读是 `.agov/README.md`**，本文件只补新装细节。
> 已装过 `.agov/` 的看 `UPGRADE.md`；已有自定义 `AGENTS.md` 的另看 `AGENTS-MIGRATION.md`。
> 本文件随产物分发并在安装时复制到 `.agov/INSTALL.md`；重装会覆盖，不要手改。

## 你现在的位置

- 用户已在仓库根目录执行安装命令（`agov.pyz` 单文件安装器或安装包 `scripts/install.py`）。
- 安装器只写 `.agov/`，其他文件没有改动；`.agov/INSTALLATION.json` 的 `setup` 为 `needs_setup=true`、`mode=fresh`。
- 你（AI）要做的是：读 `.agov/README.md` 并按其第 1 步执行，补齐 `.agov/` 之外的接线并验收。**验收没全过不算装完。**

## 安装器已放进 `.agov/` 的东西

- 框架：`hook/`（规则层）、`docs/`（文档工具）、`knowledge/` 骨架、`workflows/README.md`、`CHANGELOG.md`。
- 入口与模板：`README.md`（唯一首读）、`AGENTS.md.template`（AGENTS.md 真源）、`host/`（宿主接线模板：`trae.json`、`codex.json`、`workbuddy.json`、`pi.ts`）、`.gitignore`（只作用于 `.agov/` 的忽略规则）。
- 脚本与说明：`scripts/`（`verify.py`、`check_knowledge.py`、`check_all.py`、`finalize.py` 及依赖）、`UPSTREAM.md`、三份手册 `INSTALL.md`/`UPGRADE.md`/`AGENTS-MIGRATION.md`。

## 你要补的（详见 `.agov/README.md` 固定步骤）

1. 在仓库根创建 `AGENTS.md`（按 `.agov/AGENTS.md.template` 填占位符；已有自定义 `AGENTS.md` 则按 `AGENTS-MIGRATION.md` 迁移）。
2. 按 `.agov/host/` 模板写宿主配置（`.trae/hooks.json`、`.codex/hooks.json`、`.pi/extensions/agent-governance.ts`；WorkBuddy 用户级 `settings.json` 先征得用户同意并备份）。
3. 运行 `py -3 .agov/scripts/finalize.py` 收尾。
4. 跑完整验收（命令见 `.agov/README.md` 第 1 步表格）。

## 失败处理

- 安装中断：重跑同一条安装命令；或 `py -3 agov.pyz --rollback`。
- 校验失败：看 `.agov/README.md` 与 `.agov/UPGRADE.md` 的失败处理；仍失败把命令与输出交给用户。
- 想知道装了什么：`py -3 .agov/scripts/verify.py --target . --inventory`。
