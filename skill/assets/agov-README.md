# .agov/README.md（唯一首读）

> 给本仓库的 AI：先读本文件，按下面固定步骤做，不要先翻三份手册。本文件随安装刷新，勿手改。

## 0 先看状态（10 秒）

读 `.agov/INSTALLATION.json` 的 `setup` 字段：

- `needs_setup=false`：已接入，直接向用户汇报状态，不要改文件。
- `needs_setup=true`：继续下面步骤。`mode`：`fresh` 新装 / `upgrade` 升级 / `refresh` 同版本重跑。
- `agents`：`missing` 没有 `AGENTS.md`；`placeholder` 有占位符；`unmanaged` 未托管；`managed` 已托管。

## 1 固定步骤

1. **处理 `AGENTS.md`（必做）**
   - `missing` / `placeholder`：读 `.agov/AGENTS.md.template`，在仓库根创建或填写 `AGENTS.md`；首行保留 `<!-- agov:managed -->`，占位符换成本项目真实内容，协议章节保留模板原文。
   - `unmanaged`：按 `.agov/AGENTS-MIGRATION.md` 把项目自有内容对齐进模板结构，协议冲突以模板为准，旧文件备份到 `.agov/backup/`。
   - `managed` 且没有对齐待办：跳过。
2. **宿主接线（必做，模板在 `.agov/host/`）**
   - `.agov/host/trae.json` → `.trae/hooks.json`（合并，保留已有其他 hook）
   - `.agov/host/codex.json` → `.codex/hooks.json`（合并）
   - `.agov/host/pi.ts` → `.pi/extensions/agent-governance.ts`（整文件复制）
   - `.agov/host/workbuddy.json` 合并进用户级 `settings.json` 的 `hooks` 键：先征得用户同意，保留其他设置键，原文件备份为同目录 `settings.json.bak-<摘要>`；项目级 `.codebuddy/settings.json` 不参与加载。
   - 提醒用户到宿主里启用并信任：Trae 设置 > Hooks；Codex `/hooks`；WorkBuddy 重启或开新会话后 `/hooks` 审核；pi project trust。
3. **升级时**逐项完成 `.agov/UPGRADE-TODO.md`（含 `.agov/CHANGELOG.md` 晚于旧版本的「升级」动作）。
4. **收尾**：运行 `py -3 .agov/scripts/finalize.py`（刷新 `UPSTREAM.md` 对齐状态与 `setup`，只读观察宿主配置；未完成会报原因）。
5. **验收（全过才算完成）**

   | 检查 | 命令 | 预期 |
   |---|---|---|
   | 安装/形态 | `py -3 .agov/scripts/verify.py --target .` | 全部 PASS |
   | 规则层自测 | `py -3 .agov/hook/selftest.py` | 末尾 `N/N 通过` |
   | 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 末尾 `N/N 通过` |
   | 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check` | 0 项不通过 |
   | 接线 | `py -3 .agov/hook/doctor.py` | 有宿主调用记录 |

6. **提交**：执行 `finalize.py` 打印的 git 命令（或让用户在终端执行）。

## 2 失败与回滚

- 安装中断：重跑同一条安装命令；或 `py -3 agov.pyz --rollback`。
- 验收失败：先看 `.agov/UPGRADE.md` 的失败处理；仍失败把命令与输出交给用户。
- 想回退：用备份恢复 `AGENTS.md` 与宿主配置，再删除 `.agov/`。

## 3 细则路由

| 需要什么 | 读哪里 |
|---|---|
| 新装细节 | `.agov/INSTALL.md` |
| 升级细节与验收 | `.agov/UPGRADE.md` + `.agov/UPGRADE-TODO.md` |
| `AGENTS.md` 迁移 | `.agov/AGENTS-MIGRATION.md` |
| 版本与文件归属 | `.agov/UPSTREAM.md`、`.agov/CHANGELOG.md` |
