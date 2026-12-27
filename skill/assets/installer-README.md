# agent-governance-installer

> 这是 **agent-governance** 的可安装分发包（不是业务项目仓库）。推荐直接用单文件安装器 `agov.pyz`：在目标仓库根目录执行一条命令，仓库里只会多出 `.agov/`。

## 推荐安装/升级（一条命令）

在目标仓库根目录执行，安装/升级自动判断（已有 `.agov/` 时自动刷新框架、保留 knowledge/工作流/已有 `AGENTS.md` 与宿主配置）：

```powershell
irm https://github.com/Feseis/agent-governance/releases/latest/download/agov.pyz -OutFile agov.pyz; py -3 agov.pyz; if ($?) { del agov.pyz }
```

```bash
curl -fL -o agov.pyz https://github.com/Feseis/agent-governance/releases/latest/download/agov.pyz && python3 agov.pyz && rm -f agov.pyz
```

终端只提示两行：`agov 已就绪 → .agov/README.md` 与 `对 AI 说：看一眼 .agov`。随后把这句话交给目标项目的 AI：AI 读 `.agov/README.md`，按固定步骤创建/对齐 `AGENTS.md`、按 `.agov/host/` 模板完成宿主接线、运行 `.agov/scripts/finalize.py` 并验收。

**分工**：安装器只写 `.agov/`（框架、模板、三份手册、`UPSTREAM.md`、`INSTALLATION.json`、校验脚本）；根 `AGENTS.md`、`.trae/hooks.json`、`.codex/hooks.json`、`.pi/extensions/agent-governance.ts`、WorkBuddy 用户级 `settings.json` 均由下游 AI 按 `.agov/README.md` 完成（WorkBuddy 仓库外配置先征得用户同意并备份）。

## 给 AI 的入口与手册

| 情况 | 读哪份 |
|---|---|
| 任何情况先读 | `.agov/README.md`（唯一首读：状态判定 + 固定步骤 + 验收表） |
| 目标仓库还没有 `.agov/`（首次安装细则） | `.agov/INSTALL.md` |
| 已有 `.agov/`（升级细则） | `.agov/UPGRADE.md` + `.agov/TODO.md` |
| 本次要做什么 | `.agov/TODO.md`（只列本次新增发布卡，不要通读 CHANGELOG 历史） |
| `AGENTS.md` 是自定义/未托管 | `.agov/AGENTS-MIGRATION.md` |

## 备用：本目录方式

1. 把整个 `agent-governance-installer/` 目录放到任意位置（无需放进目标仓库）。
2. 在目标仓库根执行：`py -3 "<agent-governance-installer>\scripts\install.py" --target .`（同样只写 `.agov/`）。
3. 细控：先 `--dry-run` 看计划；`--rollback` 恢复未完成安装；`--only hook|docs` 仅维护使用。

## 目录地图

| 路径 | 作用 | 是否进入目标仓库 |
|---|---|---|
| `README.md` / `AGENTS.md` | 本导航（人读 / AI 薄索引） | 否 |
| `INSTALL.md` / `UPGRADE.md` / `AGENTS-MIGRATION.md` | 给目标项目 AI 的细则手册，安装时复制到 `.agov/` | 是 → `.agov/` |
| `SKILL.md` | 治理模型说明与使用入口 | 否 |
| `使用说明书.md` | 完整使用说明、细控命令与排障 | 否 |
| `feedback-prompt.md` | 下游反馈提示词 | 否 |
| `references/` | 共享协议细则（目标仓库通过 `.agov/UPSTREAM.md` 引用） | 否 |
| `scripts/` | 安装、校验、收尾与知识库检查脚本 | 否（校验脚本随 install 复制到 `.agov/scripts/`） |
| `assets/.agov/` | 要装进目标仓库的 `.agov/` 内容（hook、docs 工具、knowledge 骨架、README 入口、`.gitignore`、`host/` 宿主模板） | 是 → `.agov/` |
| `assets/AGENTS.md.template`、`assets/UPSTREAM.md.template`、`assets/example-AGENTS.md` | 目标仓库模板 | 复制到 `.agov/` |
| `assets/SNAPSHOT.txt` | 包内文件哈希清单（核对版本用） | 否 |
| `CHANGELOG.md` | 版本、改动与升级动作 | 是 → `.agov/CHANGELOG.md` |
| `what-is-agent-governance.html` | 对外标识页 | 否 |

## 上下游边界与文件归属

- **上游**：`agent-governance` 源仓库。所有规则、脚本、模板、协议与文档在源仓库修改，`tools/ci.py` 通过后由 `tools/package.py` 单向重建本包。
- **下游**：目标项目仓库（如 `fall`）。安装器只写目标仓库的 `.agov/`，不写仓库其他位置，不写上游源仓库，也不会自动同步到其它目标项目。
- 完整共享协议看 `references/`（不随安装进目标仓库）；目标仓库的接入清单与文件归属见其 `.agov/UPSTREAM.md`。

## 校验

```powershell
py -3 "<包>\scripts\verify.py" --target <目标仓库>                 # 完整验收（AI 接线后）
py -3 "<包>\scripts\verify.py" --target <目标仓库> --phase installer  # 安装阶段：只查 .agov/
py -3 "<包>\scripts\check_all.py" --target <目标仓库>
```

安装后也可在目标仓库跑 `py -3 .agov/hook/selftest.py` 与 `py -3 .agov/docs/selftest_docs.py`。
