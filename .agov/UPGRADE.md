# UPGRADE.md（升级：把已装 agov 的仓库对齐到新版本）

> 给目标仓库的 AI 读。适用：本仓库已有 `.agov/`，要用新版产物升级。
> 首次安装看 `INSTALL.md`；`AGENTS.md` 需要迁移看 `AGENTS-MIGRATION.md`。
> 本文件随产物分发并在安装时复制到 `.agov/UPGRADE.md`；重装会覆盖，不要手改。

## 第 0 步：确认当前版本

读这三个位置，确认本仓库当前装的是哪一版、目标产物是哪一版：

- `.agov/INSTALLATION.json` → `package_version`（上次安装的产物版本）
- `.agov/UPSTREAM.md` → 「接入记录」里的来源版本与本次更新
- `.agov/CHANGELOG.md` → 顶部条目（最新）与上次安装版本之间的所有条目

## 第 1 步：运行安装器

在仓库根目录执行（与安装同一条命令；目标已有 `.agov/` 时自动走升级，保留 `.agov/knowledge` 与 `AGENTS.md` 原文）：

```powershell
py -3 agov.pyz
```

```powershell
py -3 "../agent-governance-installer/scripts/install.py" --target .
```

安装器会刷新 `.agov/` 框架、宿主 hooks 配置、`.agov/UPSTREAM.md`、`.agov/AGENTS.md.template` 与三份手册，并生成 **`.agov/UPGRADE-TODO.md`**（本次升级的可执行待办清单）。

## 第 2 步：逐项完成 `.agov/UPGRADE-TODO.md`

按清单从上到下做，每项做完勾选；清单包含三类：

1. **AGENTS.md 对齐/迁移**：清单列出缺的章节、旧口径或未托管标记。按 `.agov/AGENTS-MIGRATION.md` 把项目自有内容对齐进 `.agov/AGENTS.md.template` 的结构，保留项目卡/命令/模块/非常见约定等自有内容，不整篇照抄占位符。
2. **升级动作**：读 `.agov/CHANGELOG.md` 中**晚于上次安装版本**的所有条目，逐条看「升级」行并执行（跨多个版本时从旧到新逐条做；文档数据变更通常要求 `py -3 .agov/docs/ai_doc.py sync` 重建派生）。
3. **配置核对**：宿主接线命令串改动后需重新信任（Codex `/hooks`、Trae 设置、WorkBuddy 重启或开新会话、pi project trust）。

全部勾完后重跑一次安装器（同一命令，幂等）：它会刷新 `.agov/UPSTREAM.md`（对齐待办清空、显示已对齐）与 `.agov/UPGRADE-TODO.md`；确认待办清空后再做第 3 步验收。

## 第 3 步：验收（全过才算升完）

| 检查 | 命令 | 预期 |
|---|---|---|
| 安装/形态 | `py -3 .agov/scripts/verify.py --target .` | 全部 PASS，无「待对齐」提示 |
| 规则层自测 | `py -3 .agov/hook/selftest.py` | 末尾 `N/N 通过` |
| 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 末尾 `N/N 通过` |
| 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check` | 0 项不通过 |
| 接线 | `py -3 .agov/hook/doctor.py` | 有宿主调用记录 |

## 第 4 步：提交

按安装器打印的人工终端交接命令提交；受保护路径由人工终端提交。完成后 `.agov/UPGRADE-TODO.md` 可留作记录或随下次安装刷新。

## 失败处理

- 升级中断：同一命令重试；或 `py -3 "../agent-governance-installer/scripts/install.py" --target . --rollback`
- 只更新部分组件：`py -3 "../agent-governance-installer/scripts/install.py" --target . --only hook|docs --force --host none`
- 校验失败：先看 `references/04-排障与验收.md`（产物内）；仍失败把命令与输出交给用户
