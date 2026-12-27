# UPGRADE.md（升级细则：把已装 agov 的仓库对齐到新版本）

> 给目标仓库的 AI 按需查阅。**唯一首读是 `.agov/README.md` 与 `.agov/TODO.md`**，本文件只补升级细节。
> 首次安装看 `INSTALL.md`；`AGENTS.md` 需要迁移看 `AGENTS-MIGRATION.md`。
> 本文件随产物分发并在安装时复制到 `.agov/UPGRADE.md`；重装会覆盖，不要手改。

## 升级是怎么算出来的

- 版本身份是发布 id（`YYYY-MM-DD.N`，一个发布一张卡，位于 `.agov/changelog/<id>.md`）。
- 安装器把包内发布 id 与 `INSTALLATION.json` 的 `upgrade.seen_ids` 做差集，得到「本次新增发布卡」，写进 `.agov/TODO.md` 的「本次更新动作」；`升级：无` 的卡会自动标为已完成。**不需要通读 CHANGELOG 历史。**
- 只有 `seen_ids` 在 `finalize.py` 成功后才推进；中途重跑安装器不会丢掉未完成待办。

## 第 1 步：运行安装器（用户做）

在仓库根目录执行与安装同一条命令（`py -3 agov.pyz` 或安装包 `scripts/install.py --target .`）。目标已有 `.agov/` 时自动走升级：保留 `.agov/knowledge` 项目库、项目自有工作流、`AGENTS.md` 原文与已有宿主配置；刷新 `.agov/` 框架、`scripts/`、`host/` 模板、`changelog/`、`UPSTREAM.md`、`AGENTS.md.template` 与三份手册，并重新生成 `.agov/TODO.md`。

## 第 2 步：逐项完成 `.agov/TODO.md`

按清单从上到下做，每项做完把 `- [ ]` 改成 `- [x]`：

1. **本次更新动作**：每条来自一张新增发布卡的「升级」行；需要细节时只打开该卡（路径在条目里）。文档数据变更后运行 `py -3 .agov/docs/ai_doc.py sync` 重建派生。
2. **项目文件**：`AGENTS.md` 对齐/迁移（缺章节、旧口径、未托管、模板版本落后）；按 `.agov/AGENTS-MIGRATION.md` 保留项目自有内容，不整篇照抄模板。
3. **宿主接线核对**：按 `.agov/README.md` 与 `.agov/host/` 模板核对四处配置；命令串有变化时需重新信任（Codex `/hooks`、Trae 设置、WorkBuddy 重启或开新会话、pi project trust）。
4. **收尾与验收**：`finalize.py` 返回 0 后再跑验收表。

## 第 3 步：验收（全过才算升完）

| 检查 | 命令 | 预期 |
|---|---|---|
| 安装/形态 | `py -3 .agov/scripts/verify.py --target .` | 全部 PASS |
| 规则层自测 | `py -3 .agov/hook/selftest.py` | 末尾 `N/N 通过` |
| 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 末尾 `N/N 通过` |
| 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check` | 0 项不通过 |
| 接线 | `py -3 .agov/hook/doctor.py` | 有宿主调用记录 |

## 第 4 步：提交

执行 `finalize.py` 打印的 git 命令（或让用户在人工终端执行）；受保护路径由人工终端提交。

## 失败处理

- 升级中断：同一命令重试；或 `py -3 agov.pyz --rollback`（来源包方式为 `scripts/install.py --target . --rollback`）。
- 只更新部分组件：`py -3 agov.pyz --target . --only hook|docs --force --host none`。
- 校验失败：看 `.agov/README.md` 失败与回滚；仍失败把命令与输出交给用户。
