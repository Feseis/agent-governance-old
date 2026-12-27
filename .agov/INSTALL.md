# INSTALL.md（新装：把 agov 装进本仓库）

> 给目标仓库的 AI 读。适用：本仓库还没有 `.agov/`（首次安装）。
> 已装过 `.agov/` 的看 `UPGRADE.md`；已有自定义 `AGENTS.md` 的另看 `AGENTS-MIGRATION.md`。
> 本文件随产物分发并在安装时复制到 `.agov/INSTALL.md`；内容与产物一致，重装会覆盖，不要手改。

## 你现在的位置

- 用户已把静态产物放到本仓库：`agov.pyz`（单文件，推荐）或 `agent-governance-installer/` 目录。
- 你（AI）要做的是：跑安装器，再按下面第 2–4 步补齐并逐项验收。**验收没全过不算装完。**

## 第 1 步：运行安装器

在仓库根目录执行（任选其一；目标已有 `.agov/` 时会自动走升级）：

```powershell
py -3 agov.pyz
```

```powershell
py -3 "../agent-governance-installer/scripts/install.py" --target .
```

> `../agent-governance-installer` 指用户放好的产物目录路径（单文件安装器运行时保留此占位符，直接跑 `agov.pyz` 即可）。

安装器已完成：复制 `.agov/`（框架 + 三份手册）、合并宿主 hooks 配置、追加 `.gitignore`、刷新 `.agov/UPSTREAM.md` 与 `.agov/AGENTS.md.template`；没有 `AGENTS.md` 时按模板生成（含 `{{占位符}}`）。输出末尾会打印「贴给 AI 的指令」。

## 第 2 步：AGENTS.md 托管

- **没有 `AGENTS.md`**：安装器已按模板生成。你只需把 `{{PROJECT_NAME}}`、`{{一句话定位}}`、`{{LANG}}` 等占位符填成本仓库真实内容（项目卡、命令、模块、场景入口、代码风格），其余协议章节保留模板原文。
- **已有 `AGENTS.md`**：安装器不覆盖。按 `.agov/AGENTS-MIGRATION.md` 把项目自有内容对齐进模板结构，完成后 `verify` 应无「待对齐」提示。

## 第 3 步：宿主接线与信任

- Trae：设置 > Hooks 启用并信任
- Codex：`/hooks` 审核并信任（命令串改动后需重新信任）
- WorkBuddy：用户级 `settings.json` 由安装器写入；重启或开新会话后用 `/hooks` 审核
- pi：项目 trust 后加载 `.pi/extensions/agent-governance.ts`

预期：`py -3 .agov/hook/doctor.py` 能看到宿主调用记录。

## 第 4 步：验收（全过才算装完）

| 检查 | 命令 | 预期 |
|---|---|---|
| 安装/形态 | `py -3 .agov/scripts/verify.py --target .` | 全部 PASS，无「待对齐」提示 |
| 规则层自测 | `py -3 .agov/hook/selftest.py` | 末尾 `N/N 通过` |
| 文档回归 | `py -3 .agov/docs/selftest_docs.py` | 末尾 `N/N 通过` |
| 文档校验 | `py -3 .agov/docs/ai_doc.py --read-only check` | 0 项不通过 |
| 接线 | `py -3 .agov/hook/doctor.py` | 有宿主调用记录 |

## 第 5 步：提交

按安装器打印的人工终端交接命令提交（`.agov/`、宿主 hooks 配置、`.gitignore`、`AGENTS.md`）；受保护路径由人工终端提交。`agov.pyz` 与产物目录不入库，安装后可删除。

## 失败处理

- 安装中断：同一命令重试；或 `py -3 "../agent-governance-installer/scripts/install.py" --target . --rollback`
- 校验失败：先看 `references/04-排障与验收.md`（产物内）；仍失败把命令与输出交给用户
- 想知道装了什么：`py -3 .agov/scripts/verify.py --target . --inventory`
