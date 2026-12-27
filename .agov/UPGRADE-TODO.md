# UPGRADE-TODO.md（本次升级待办，安装器生成；完成后可留作记录）

- 本次更新：2026-12-27 同版本重装（读 `.agov/CHANGELOG.md` 顶部条目确认是否有需对齐项）
- 必读：`.agov/UPGRADE.md`（升级步骤与验收）、`.agov/CHANGELOG.md` 顶部条目（晚于上次安装版本的「升级」行）。

## 1. AGENTS.md 对齐/迁移
- [ ] 缺少章节：非常规约定、场景入口、代码风格、验证、文档、记忆与流程
- [ ] 按 `.agov/AGENTS-MIGRATION.md` 对齐 `AGENTS.md`（保留项目自有内容，不整篇照抄模板）

## 2. 升级动作
- [ ] 读 `.agov/CHANGELOG.md` 中晚于上次安装版本的所有条目，逐条执行「升级」行（跨多个版本从旧到新；文档数据变更后运行 `py -3 .agov/docs/ai_doc.py sync` 重建派生）

## 3. 配置核对
- [ ] 宿主接线命令串有改动时重新信任（Codex `/hooks`、Trae 设置、WorkBuddy 重启或开新会话、pi project trust）

## 4. 验收
- [ ] `py -3 .agov/scripts/verify.py --target .` 全部 PASS 且无「待对齐」提示
- [ ] `py -3 .agov/hook/selftest.py` 通过
- [ ] `py -3 .agov/docs/selftest_docs.py` 通过
- [ ] `py -3 .agov/docs/ai_doc.py --read-only check` 0 项不通过
- [ ] `py -3 .agov/hook/doctor.py` 有宿主调用记录
- [ ] 全部完成后重跑安装器（幂等）刷新 `.agov/UPSTREAM.md` 与待办：UPSTREAM 显示已对齐、本清单待办清空
