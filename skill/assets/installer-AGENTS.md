# AGENTS.md

> 薄索引：只放包卡与路由；上游/下游边界与文件归属见 `README.md`，完整共享协议见 `references/`（不随安装入仓库）。本目录是安装包产物，不是业务项目仓库，不要手改任何文件。

## 项目

agent-governance-installer：`agent-governance` 的可安装分发包（由上游源仓库 `tools/package.py` 单向生成）。推荐用 GitHub Release 附件 `agov.pyz` 在目标仓库根执行一条命令；安装器只写目标仓库的 `.agov/`，其余由目标项目的 AI 按 `.agov/README.md` 完成。

- 只读产物：改包内文件会被重新打包覆盖，所有改动回上游源仓库

## 命令

| 用途 | 命令 | 说明 |
|---|---|---|
| 安装 / 升级（推荐） | `irm .../agov.pyz -OutFile agov.pyz; py -3 agov.pyz; if ($?) { del agov.pyz }` | 在目标仓库根执行；只写 `.agov/`，已有 `.agov` 自动升级 |
| 备用安装/升级 | `py -3 scripts/install.py --target <目标仓库>` | 只写 `.agov/`；`--dry-run` 可预演 |
| 安装阶段校验 | `py -3 scripts/verify.py --target <目标仓库> --phase installer` | 只查 `.agov/` 内 |
| 完整校验 | `py -3 scripts/verify.py --target <目标仓库>` | AI 接线收尾后全部 PASS |
| 统一校验 | `py -3 scripts/check_all.py --target <目标仓库>` | 自动跑存在的检查，缺项显式跳过 |

## 模块

| 路径 | 职责 |
|---|---|
| `README.md` | 包定位、目录地图、安装/升级、文件归属与上下游边界 |
| `INSTALL.md` / `UPGRADE.md` / `AGENTS-MIGRATION.md` | 给目标项目 AI 的三份细则手册（新装 / 升级 / AGENTS.md 托管与迁移），安装时复制到 `.agov/` |
| `SKILL.md` / `使用说明书.md` | 治理模型说明与完整使用说明、细控命令 |
| `references/` | 共享协议细则（不随安装进入目标仓库） |
| `scripts/` | 安装、校验、收尾与知识库检查脚本（校验脚本随 install 复制到目标仓库 `.agov/scripts/` 入库） |
| `assets/` | 安装模板与资产（`assets/.agov/` 整棵目录、`AGENTS.md.template`、`UPSTREAM.md.template`、SNAPSHOT） |
| `CHANGELOG.md` | 版本、改动与升级动作 |
| `what-is-agent-governance.html` | 对外标识页 |

## 边界

- 不手改本目录任何文件；要改回上游源仓库改后重新打包。
- 安装器只写目标仓库的 `.agov/`（框架、入口 README、`.gitignore`、`host/` 宿主模板、三份手册、`UPSTREAM.md`、`INSTALLATION.json`、`scripts/`），不写根 `AGENTS.md`、`.trae`/`.codex`/`.pi`、用户级配置，也不自动同步其它目标项目。
- 目标仓库根 `AGENTS.md` 由下游 AI 按 `.agov/AGENTS.md.template` 与 `.agov/AGENTS-MIGRATION.md` 创建或对齐；宿主配置由下游 AI 按 `.agov/README.md` 与 `.agov/host/` 模板写入。
