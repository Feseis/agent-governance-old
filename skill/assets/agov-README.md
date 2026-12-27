# .agov/README.md（唯一首读）

> 给本仓库的 AI：先读本文件，再只读 `.agov/TODO.md` 这一张任务卡；不要先翻手册或历史。本文件随安装刷新，勿手改。

## 0 先读任务卡 `.agov/TODO.md`

- `状态：已完成（本次无新增待办）`：不改文件，向用户汇报当前版本与「无待办」即可。
- `状态：待接入 / 待升级`：按 TODO 从上到下逐项完成，做完把 `- [ ]` 改成 `- [x]`；全部完成后跑 `py -3 .agov/scripts/finalize.py`（未勾完会返回 1 并列出剩余项）。

## 1 固定顺序

1. 读 `.agov/TODO.md`；需要细则时只打开 TODO 引用的文件。
2. 处理 `AGENTS.md`：
   - 没有或仍是占位符：按 `.agov/AGENTS.md.template` 在仓库根创建/填写，首行保留 `<!-- agov:managed -->` 与模板版本行。
   - 未托管/旧口径/模板版本落后：按 `.agov/AGENTS-MIGRATION.md` 把项目自有内容并入模板结构，旧文件备份到 `.agov/backup/`。
   - 已托管且与模板一致：跳过。
3. 宿主接线（模板在 `.agov/host/`）：
   - `.agov/host/trae.json` → `.trae/hooks.json`（合并，保留已有其他 hook）
   - `.agov/host/codex.json` → `.codex/hooks.json`（合并）
   - `.agov/host/pi.ts` → `.pi/extensions/agent-governance.ts`（整文件复制）
   - `.agov/host/workbuddy.json` 合并到用户级 `settings.json` 的 `hooks` 键：先征得用户同意，保留其他设置键，备份为同目录 `settings.json.bak-<摘要>`；项目级 `.codebuddy/settings.json` 不参与加载
   - 提醒用户在宿主里启用并信任：Trae 设置 > Hooks；Codex `/hooks`；WorkBuddy 重启或开新会话后 `/hooks` 审核；pi project trust
4. 收尾：`py -3 .agov/scripts/finalize.py`（刷新 `UPSTREAM.md`、`setup` 与已处理发布 id；有未勾/未对齐/未检测到宿主会返回 1）。
5. 验收（全过才算完成）：

   | 检查 | 命令 | 预期 |
   |---|---|---|
   | 安装/形态 | `py -3 .agov/scripts/verify.py --target .` | 全部 PASS |
   | 规则层自测 | `py -3 .agov/hook/selftest.py` | 末尾 `N/N 通过` |
   | 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 末尾 `N/N 通过` |
   | 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check` | 0 项不通过 |
   | 接线 | `py -3 .agov/hook/doctor.py` | 有宿主调用记录 |

6. 提交：执行 `finalize.py` 打印的 git 命令（或让用户在人工终端执行；`.agov/hook` 等受保护路径不纳入 agent 提交）。

## 2 .agov 目录地图（只在需要时看）

| 路径 | 作用 |
|---|---|
| `README.md` / `TODO.md` | 本页与本次任务卡（唯一必读） |
| `hook/` | 规则层（受保护，由安装器/人工终端更新） |
| `docs/` | 项目文档真源与工具（`ai_doc.py`） |
| `knowledge/` | 知识库（`agov-guide` 为受管使用说明，其余项目自有） |
| `workflows/` | 流程配方（默认不加载，按需读） |
| `scripts/` | 校验与收尾脚本（`verify.py`、`finalize.py`、`check_all.py`） |
| `host/` | 宿主接线模板；`changelog/` 发布卡；`UPGRADE.md`/`INSTALL.md`/`AGENTS-MIGRATION.md` 细则 |
| `UPSTREAM.md` / `INSTALLATION.json` | 来源与文件归属 / 机器状态（启动不需要先读） |

## 3 失败与回滚

- 安装中断：重跑同一命令；或 `py -3 agov.pyz --rollback`。
- 验收失败：先看 `.agov/UPGRADE.md` 的失败处理；仍失败把命令与输出交给用户。
- 想回退：用备份恢复 `AGENTS.md` 与宿主配置，再删除 `.agov/`。

## 4 细则路由

| 需要什么 | 读哪里 |
|---|---|
| 新装细节 | `.agov/INSTALL.md` |
| 升级细节 | `.agov/UPGRADE.md` + `.agov/TODO.md` |
| `AGENTS.md` 迁移 | `.agov/AGENTS-MIGRATION.md` |
| 版本与发布卡 | `.agov/changelog/00-索引.md`（只读 TODO 引用的卡） |
| agov 用法与升级 | `.agov/knowledge/agov-guide/00-索引.md` |
| 文件归属/反馈 | `.agov/UPSTREAM.md` |
