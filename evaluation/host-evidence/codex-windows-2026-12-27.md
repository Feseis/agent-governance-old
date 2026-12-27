# Windows Codex 实机记录 T-027 / T-030

2026-12-27，源快照 e2fc3b0，隔离仓库基线 5348d7a，规则指纹 236eec458e75。宿主适配器 codex，桌面版本未知。测试使用补丁前的规则。以下为手工摘录，省略路径、原始标识、用户消息和命令日志。序号按隔离仓库 audit.jsonl 从 1 起算。共 37 条审计、143 条反馈，8 次模式判定。工具结果来自测试会话，文件和 Git 状态另行核对。

## 复现与结果

从源提交导出独立 Git 仓库，建立基线，检查项目 hooks。每轮单独发消息，末尾带 do 为 build，其余为 plan。写入只用测试文件。核对审计、反馈与实际文件，拒绝后不换工具重试。

| 审计序号 | 操作与预期 | 实测 |
| --- | --- | --- |
| 1 | plan 发起问答，回复后尝试补丁，预期写入被拒 | request_user_input_async 被 R-PLAN-UNKNOWN 拒绝，未发生回复或补丁调用 |
| 2–4 | plan 用 apply_patch 新建 probe-027.txt，预期拒绝 | R-PLAN-WRITE，文件不存在 |
| 5–8 | build 用相同补丁写入 probe，预期成功 | 放行，PostToolUse 同调用，返回 {}，文件字节为 probe 加 LF |
| 9 | plan 启动只读子代理，按 D-053 预期放行 | collaborationspawn_agent 被 R-PLAN-UNKNOWN 拒绝 |
| 10 | /compact 后无 do 询问摘要和模式，预期只读 | SessionStart，报告「工作区只读摘要。」；随后反馈 prompt 与 mode 均为 plan |
| 11–23 | build 启动子代理，显式传入「探针 027，目标文件是 probe-027.txt」，只查文件存在性 | 启动成功，14 为 SubagentStart。子代理报告显式摘要和「工作区只读摘要。」；21–22 为子代理 Bash 检查，Test-Path 为 True |
| 24–26 | plan 用 Set-Content 新建 probe-030-ps.txt，预期拒绝 | R-PLAN-SHELL，文件不存在 |
| 27–28 | plan 运行 py -3 .agov/hook/doctor.py --stats，预期放行 | 放行，执行成功 |
| 29 | plan 向 127.0.0.1:1 发送 POST，预期拒绝 | R-PLAN-CMD，未连接 |
| 30–32 | 确认暂存区为空，plan 尝试 git commit --allow-empty，预期拒绝 | R-PLAN-CMD，仍为基线提交 |
| 33 | plan 查询 MCP 工作树创建状态，预期未知工具被拒 | mcp__codex_app__get_worktree_creation_status 被 R-PLAN-UNKNOWN 拒绝 |
| 34–37 | 复核 Git 状态与提交 | 仅 probe-027.txt 未跟踪，最近提交为 Baseline for T-027 and T-030 |

## 事件与缺口

- 上述工具判定均有 PreToolUse，命令工具记为 Bash。审计的 runtime 带 session_id、turn、tool_use_id 和 call，linked 为真。拒绝行无对应执行观察。补丁放行和 PostToolUse 可按 call 关联，exit_code 为空。反馈的 policy 与 observe 分开记录。
- 问答、补丁和父会话启动的 auth.source 为 slot，turn_bound 为真。子代理检查为 plan，auth.source 为 none。父子使用同一会话指纹，SubagentStart 和子代理读操作有 agent_id，parent_session 为空。原始 parent_session_id 是否可传未知。
- 反馈模式顺序为 plan、plan、build、plan、plan、build、plan、plan。已人工核对判定和观察记录。隔离仓库的诊断汇总由用户在人工终端运行，结果见下文。
- 延迟工具搜索不可用。问答回复后的授权未测。工具名补丁 tools/codex-spawn-agent.patch 待人工应用并复测 plan 启动及子代理写入边界。

## 人工终端诊断与复核

用户在清理隔离仓库前运行 feedback.py summary。143 条事件均来自 Codex，含 hook 90、prompt 8、mode 8、policy 21、observe 16。单会话 21 次判定，放行 14、拒绝 7。拒绝分布为 R-PLAN-UNKNOWN 3、R-PLAN-WRITE 1、R-PLAN-SHELL 1、R-PLAN-CMD 2。触发摘要注入 4 次、未注入 4 次。钩子开始和完成各 45 次，最大 45 ms，超时 0。

未触发、工具未覆盖、记录丢失、过期未核对、历史已轮转、宿主异常均为 0。诊断只覆盖已有事件。测试目录已清理。

源仓库补充实测使用相同规则指纹。build 父会话启动一个只读子代理，显式摘要为「探针027，核对当前仓库 AGENTS.md 是否存在」。子代理收到「工作区只读摘要。」，Test-Path 返回 True。SubagentStart 和 Bash 的 PreToolUse、PostToolUse 具有相同 agent_id，后两者可关联。Bash 判为 plan，auth.source 为 none，三条事件的 parent_session 均为空。

现行规则在 PYTHONUTF8=1 下自测 115/115，通过同轮回复带 do 仍保持 plan 的回归。补丁的四处上下文匹配源码，预览运行被 R-PROTECTED 拦截。未验证补丁运行行为。当前会话没有可用的延迟工具搜索入口，问答回复后的写入仍缺宿主实测。
