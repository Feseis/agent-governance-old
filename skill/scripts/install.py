#!/usr/bin/env python3
"""把 agent-governance 装进目标仓库：只写目标仓库的 .agov/ 目录，其他文件一律不动。

用法：
  python scripts/install.py [--target <repo>]           # 默认目标当前目录；已有 .agov 时自动走升级
  python scripts/install.py --target <repo> --dry-run   # 只打印计划，不落盘
  python scripts/install.py --target <repo> --rollback  # 人工终端恢复未完成安装
  python scripts/install.py --target <repo> --only docs --force   # 维护：只更新指定组件
  python scripts/install.py --target <repo> --migrate-legacy      # 维护：显式迁移旧 agent/ 目录

安装器写入范围仅限 <repo>/.agov/：框架、模板（含 .agov/host/ 宿主接线模板）、
.agov/README.md 唯一首读入口、.agov/.gitignore、三份 AI 手册、UPSTREAM.md、
INSTALLATION.json（含 setup 状态）与校验脚本（.agov/scripts/）。根 AGENTS.md、
.gitignore、宿主配置由下游 AI 按 .agov/README.md 完成。

--host / --append-agents 仅为旧命令兼容保留，不再写 .agov/ 之外的文件。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402
import _installation as installation  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
ASSETS = HERE / "assets"
SKILL_PLACEHOLDER = "<agent-governance-installer>"
AGENTS_REF = Path(".agov") / "AGENTS.md.template"
MANUALS = ("INSTALL.md", "UPGRADE.md", "AGENTS-MIGRATION.md")
# 随安装复制到目标仓库 .agov/scripts/ 的校验脚本（含其实际 import 依赖；install.py 本身不复制）
TARGET_SCRIPTS = ("_paths.py", "_installation.py", "verify.py",
                  "check_knowledge.py", "check_all.py", "finalize.py")


def say(msg: str) -> None:
    print(msg)


def _current_release(assets: Path) -> str:
    ids = installation.release_ids(assets / ".agov" / "changelog")
    return ids[-1] if ids else "未知"


def _release_cards(assets: Path, release_ids) -> list:
    cards = []
    for rid in release_ids:
        path = assets / ".agov" / "changelog" / ("%s.md" % rid)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        cards.append({"id": rid,
                      "title": installation.release_title(text, rid),
                      "action": installation.release_upgrade_action(text)})
    return cards


def _selftest_baseline(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "未知"
    n = len(re.findall(r"(?m)^@case\(", text))
    return ("%d/%d" % (n, n)) if n else "未知"


def _snapshot_digest(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return "未提供（缺少 assets/SNAPSHOT.txt）"
    return "assets/SNAPSHOT.txt sha256=%s" % hashlib.sha256(data).hexdigest()[:12]


def relative_skill_dir(target: Path) -> str:
    """技能包相对目标仓库根的 POSIX 路径；跨盘/无法计算返回空串（保留占位）。"""
    try:
        rel = os.path.relpath(HERE, target)
    except ValueError:
        return ""
    if not rel or rel == ".":
        return ""
    return rel.replace("\\", "/")


def fill_skill_placeholder(text: str, target: Path) -> str:
    """把模板里的 <agent-governance-installer> 回填为相对本仓库的技能包路径（幂等，不写绝对路径）。
    agov.pyz 单文件安装器模式没有技能包目录，统一回填为 agov.pyz 命令（不留尖括号占位）。"""
    if os.environ.get("AGOV_PYZ") == "1":
        text = text.replace(
            "（打包产物，安装时按目标仓库自动回填相对路径；移动安装包后重装刷新或手工替换）",
            "（单文件安装器，重跑即升级）")
        text = text.replace(
            "以下为来源包方式，`<agent-governance-installer>` 为安装包目录，安装时已自动回填相对路径，移动后重装刷新或手工替换；",
            "")
        text = text.replace('"<agent-governance-installer>/scripts/install.py"', "agov.pyz")
        text = text.replace("<agent-governance-installer>/scripts/install.py", "agov.pyz")
        return text.replace(SKILL_PLACEHOLDER, "agov.pyz（单文件安装器）")
    rel = relative_skill_dir(target)
    if not rel:
        return text
    return text.replace(SKILL_PLACEHOLDER, rel)


def change_note(previous: str, current: str, pending_ids=None) -> str:
    """本次更新说明（写入 UPSTREAM.md）：上次安装版本 → 当前版本 + 新增发布卡数。"""
    pending = list(pending_ids or [])
    if not current:
        current = "未知"
    if pending:
        listed = "、".join(pending)
        if not previous:
            return "%s（首次安装或旧安装无版本记录；本次新增 %d 条发布：%s，按 `.agov/TODO.md` 处理）" % (
                current, len(pending), listed)
        if previous == current:
            return "%s 同 id 重装（本次仍有 %d 条待办发布：%s，按 `.agov/TODO.md` 处理）" % (
                current, len(pending), listed)
        return "%s → %s（本次新增 %d 条发布：%s，按 `.agov/TODO.md` 处理）" % (
            previous, current, len(pending), listed)
    if not previous:
        return "%s（首次安装或旧安装无版本记录；本次无新增发布卡，按 `.agov/TODO.md` 验收）" % current
    if previous == current:
        return "%s 同版本重装（无新增发布卡，按 `.agov/TODO.md` 验收）" % current
    return "%s → %s（无新增发布卡，按 `.agov/TODO.md` 验收）" % (previous, current)


def copy_manuals(target: Path, dry: bool, publication=None) -> tuple:
    """把三份 AI 手册（INSTALL/UPGRADE/AGENTS-MIGRATION）复制到目标 .agov/；内容一致跳过。"""
    copied, skipped = [], []
    for name in MANUALS:
        src = HERE / name
        if not src.is_file():
            continue
        data = fill_skill_placeholder(src.read_text(encoding="utf-8"), target).encode("utf-8")
        dst = target / ".agov" / name
        old = dst.read_bytes() if dst.is_file() else None
        if old == data:
            skipped.append(name)
            continue
        copied.append(name)
        put_file(target, dst, data, dry, publication)
    return copied, skipped


def _todo_footer_lines():
    return [
        "",
        "## 3 收尾与验收",
        "- [ ] `py -3 .agov/scripts/finalize.py` 返回 0（刷新 `.agov/UPSTREAM.md` 与 setup 状态）",
        "- [ ] `py -3 .agov/scripts/verify.py --target .` 全部 PASS",
        "- [ ] `py -3 .agov/hook/selftest.py` 与 `py -3 .agov/docs/selftest_docs.py` 通过；"
        "`py -3 .agov/docs/ai_doc.py --read-only check` 0 项不通过",
        "- [ ] `py -3 .agov/hook/doctor.py` 有宿主调用记录",
        "- [ ] 向用户报告结果，并按 `finalize.py` 打印的人工终端命令提交（受保护路径由人工终端提交）",
    ]


def fresh_todo_text(current: str, agents: str) -> str:
    """新装任务卡（写入 .agov/TODO.md）。"""
    lines = [
        "# .agov/TODO.md（本次接入任务卡；逐项完成后勾选，finalize 会检查）",
        "",
        "- 状态：待接入",
        "- 版本：%s（新装）" % current,
        "- 必读：本文件；需要细则时只打开本文件引用的文件",
        "",
        "## 1 接入动作",
        "- [ ] 处理 `AGENTS.md`（当前：%s）：缺则按 `.agov/AGENTS.md.template` 创建并填占位符；"
        "已有自定义/未托管则按 `.agov/AGENTS-MIGRATION.md` 迁移（保留项目自有内容，首行保留 `<!-- agov:managed -->`）" % agents,
        "- [ ] 宿主接线：按 `.agov/README.md` 与 `.agov/host/` 模板写入/合并 `.trae/hooks.json`、"
        "`.codex/hooks.json`、`.pi/extensions/agent-governance.ts`；WorkBuddy 用户级 settings.json 先征得用户同意并备份；"
        "提醒用户到宿主启用并信任",
        "",
        "## 2 目录地图（只在需要时看）",
        "- `hook/` 规则层（受保护，安装器更新）；`docs/` 文档真源；`knowledge/` 知识库；`workflows/` 流程配方",
        "- `scripts/` 校验与收尾；`host/` 宿主接线模板；`changelog/` 发布卡；`UPSTREAM.md`/`INSTALLATION.json` 来源与机器状态",
    ]
    lines += _todo_footer_lines()
    return "\n".join(lines) + "\n"


def upgrade_todo_text(previous: str, current: str, align_todos: list, agents: str = "",
                      pending_ids=None, cards=None) -> str:
    """升级任务卡（写入 .agov/TODO.md）：新增发布卡动作 + AGENTS 对齐 + 宿主核对 + 验收。"""
    pending = list(pending_ids or [])
    card_map = {c["id"]: c for c in (cards or [])}
    lines = [
        "# .agov/TODO.md（本次升级任务卡；逐项完成后勾选，finalize 会检查）",
        "",
        "- 状态：待升级",
        "- 版本：%s → %s（本次新增 %d 条发布）" % (previous or "未知", current, len(pending)),
        "- 必读：本文件 + 下面引用的发布卡；其他手册按需查，不要通读历史",
        "",
        "## 1 本次更新动作（来自新增发布卡）",
    ]
    if pending:
        for rid in pending:
            card = card_map.get(rid) or {}
            title = card.get("title") or ""
            action = card.get("action") or ""
            prefix = "`%s`%s：" % (rid, (" " + title) if title else "")
            if installation.no_downstream_action(action):
                lines.append("- [x] %s升级：无（随框架生效，无需动作）" % prefix)
            else:
                lines.append("- [ ] %s%s（详见 `.agov/changelog/%s.md`）" % (prefix, action, rid))
    else:
        lines.append("- [x] 本次无新增发布卡")
    lines += [
        "",
        "## 2 项目文件",
    ]
    if align_todos:
        for todo in align_todos:
            lines.append("- [ ] %s" % todo)
        lines.append("- [ ] 按 `.agov/AGENTS-MIGRATION.md` 对齐 `AGENTS.md`（保留项目自有内容，不整篇照抄模板）")
    else:
        lines.append("- [x] AGENTS.md 已托管且与模板一致")
    lines += [
        "- [ ] 宿主接线核对：按 `.agov/README.md` 与 `.agov/host/` 模板核对四处配置"
        "（命令串有改动时重新信任：Codex `/hooks`、Trae 设置、WorkBuddy 重启或开新会话、pi project trust）",
    ]
    lines += _todo_footer_lines()
    return "\n".join(lines) + "\n"


def noop_todo_text(current: str) -> str:
    """无新增待办时的状态卡（写入 .agov/TODO.md）。"""
    return "\n".join([
        "# .agov/TODO.md（本次任务卡）",
        "",
        "- 状态：已完成（本次无新增待办）",
        "- 版本：%s" % current,
        "- 结论：无需改动文件；向用户汇报当前版本与「无待办」即可。需要自查再跑 `py -3 .agov/scripts/verify.py --target .`。",
        "",
    ])


def render_upstream(text: str, assets: Path, target: Path, previous: str = "",
                    current: str = "", pending_ids=None) -> str:
    """填充接入说明模板：只取产物内稳定信息，不写本机绝对路径或当前时间。"""
    version = current or _current_release(assets)
    align = installation.agents_align_text(target, target / AGENTS_REF)
    values = {
        "{{VERSION}}": version,
        "{{CHANGE_NOTE}}": change_note(previous, version, pending_ids),
        "{{SELFTEST}}": _selftest_baseline(assets / ".agov" / "hook" / "selftest.py"),
        "{{SNAPSHOT}}": _snapshot_digest(assets / "SNAPSHOT.txt"),
        "{{AGENTS_ALIGN}}": "<!-- AGENTS_ALIGN_START -->\n%s\n<!-- AGENTS_ALIGN_END -->" % align,
    }
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def put_file(target, path, data, dry, publication=None):
    if publication is not None:
        publication.put(path.relative_to(target), data)
    elif not dry:
        installation.replace(path, data)


def ensure_agents_reference(target: Path, dry: bool, publication=None) -> tuple:
    """把上游 AGENTS.md.template 作为只读工作流参考刷新到 .agov/AGENTS.md.template。"""
    src = ASSETS / "AGENTS.md.template"
    if not src.is_file():
        return "缺少模板 assets/AGENTS.md.template（请用重新打包的产物）", False
    tpl = fill_skill_placeholder(src.read_text(encoding="utf-8"), target)
    dst = target / AGENTS_REF
    old = dst.read_text(encoding="utf-8", errors="replace") if dst.is_file() else None
    if old == tpl:
        return "已存在，未改动", False
    put_file(target, dst, tpl.encode("utf-8"), dry, publication)
    return ("已生成" if old is None else "已刷新"), True


def ensure_workflows(target: Path, dry: bool, publication=None) -> tuple:
    """确保 .agov/workflows/README.md 就位（升级/重装也补目录）；不覆盖项目自有配方。"""
    src = ASSETS / ".agov" / "workflows" / "README.md"
    if not src.is_file():
        return "缺少模板 assets/.agov/workflows/README.md（请用重新打包的产物）", False
    data = src.read_bytes()
    dst = target / ".agov" / "workflows" / "README.md"
    old = dst.read_bytes() if dst.is_file() else None
    if old == data:
        return "已存在，未改动", False
    put_file(target, dst, data, dry, publication)
    return ("已生成" if old is None else "已刷新"), True


def _sync_tree(target: Path, src_dir: Path, dst_dir: Path, dry: bool, publication=None) -> list:
    """把受管目录逐文件同步到目标（内容一致跳过）；返回相对目标的路径列表。"""
    changed = []
    if not src_dir.is_dir():
        return changed
    for src in sorted(src_dir.rglob("*")):
        if not src.is_file() or "__pycache__" in src.parts or src.suffix == ".pyc":
            continue
        dst = dst_dir / src.relative_to(src_dir)
        data = src.read_bytes()
        old = dst.read_bytes() if dst.is_file() else None
        if old == data:
            continue
        changed.append(dst.relative_to(target).as_posix())
        put_file(target, dst, data, dry, publication)
    return changed


def ensure_changelog_dir(target: Path, dry: bool, publication=None) -> list:
    """把发布卡目录（.agov/changelog/）按包内内容刷新到目标（升级也更新）。"""
    return _sync_tree(target, ASSETS / ".agov" / "changelog", target / ".agov" / "changelog",
                      dry, publication)


def ensure_agov_guide(target: Path, dry: bool, publication=None) -> list:
    """把受管知识库 agov-guide 刷新到目标（不碰项目自有知识库）。"""
    return _sync_tree(target, ASSETS / ".agov" / "knowledge" / "agov-guide",
                      target / ".agov" / "knowledge" / "agov-guide", dry, publication)


def ensure_agov_extras(target: Path, dry: bool, publication=None) -> tuple:
    """刷新 .agov/ 内随安装分发的入口与模板：README.md、.gitignore、host/ 宿主模板。"""
    pairs = []
    for name in ("README.md", ".gitignore"):
        src = ASSETS / ".agov" / name
        if src.is_file():
            pairs.append((src, target / ".agov" / name))
    host_dir = ASSETS / ".agov" / "host"
    if host_dir.is_dir():
        for src in sorted(host_dir.rglob("*")):
            if src.is_file() and "__pycache__" not in src.parts and src.suffix != ".pyc":
                pairs.append((src, target / ".agov" / "host" / src.relative_to(host_dir)))
    changed = []
    for src, dst in pairs:
        data = src.read_bytes()
        old = dst.read_bytes() if dst.is_file() else None
        if old == data:
            continue
        changed.append(dst.relative_to(target).as_posix())
        put_file(target, dst, data, dry, publication)
    return changed


def ensure_upstream(target: Path, dry: bool, publication=None,
                    previous: str = "", current: str = "", pending_ids=None) -> tuple:
    """生成/刷新 .agov/UPSTREAM.md（接入清单）；返回 (结果说明, 是否有变化)。"""
    src = ASSETS / "UPSTREAM.md.template"
    if not src.is_file():
        return "缺少模板 assets/UPSTREAM.md.template（请用重新打包的产物）", False
    text = render_upstream(src.read_text(encoding="utf-8"), ASSETS, target, previous, current, pending_ids)
    text = fill_skill_placeholder(text, target)
    dst = target / ".agov" / "UPSTREAM.md"
    old = dst.read_text(encoding="utf-8", errors="replace") if dst.is_file() else None
    if old == text:
        return "已存在，未改动", False
    put_file(target, dst, text.encode("utf-8"), dry, publication)
    return ("已生成" if old is None else "已刷新"), True


def copy_agent(target: Path, dry: bool, force: bool, only=None, publication=None) -> tuple:
    """only: 组件名列表（hook/docs/knowledge）；None 表示全量复制 .agov/。"""
    src_root = ASSETS / ".agov"
    dst = target / ".agov"
    copied, skipped = [], []
    files = []
    if only:
        top_changelog = src_root / "CHANGELOG.md"
        if top_changelog.is_file():
            files.append(top_changelog)
        for name in only:
            comp = src_root / name
            if comp.is_dir():
                files.extend(sorted(p for p in comp.rglob("*") if p.is_file()))
    else:
        files = sorted(p for p in src_root.rglob("*") if p.is_file())
    for f in files:
        if "__pycache__" in f.parts or f.suffix.lower() == ".pyc":
            continue
        rel = f.relative_to(src_root)
        out = dst / rel
        data = f.read_bytes()
        if out.exists():
            try:
                same = out.read_bytes() == data
            except OSError:
                same = False
            if same or not force:
                skipped.append(str(rel))
                continue
        copied.append(str(rel))
        put_file(target, out, data, dry, publication)
    return copied, skipped


def copy_scripts(target: Path, dry: bool, publication=None) -> tuple:
    """把校验/收尾脚本随安装复制到目标仓库 `.agov/scripts/`（随仓库入库；内容一致跳过）。"""
    src_dir = _paths.scripts_dir(HERE)
    dst_dir = target / ".agov" / "scripts"
    copied, skipped, missing = [], [], []
    for name in TARGET_SCRIPTS:
        src = src_dir / name
        if not src.is_file():
            missing.append(name)
            continue
        data = src.read_bytes()
        out = dst_dir / name
        old = out.read_bytes() if out.is_file() else None
        if old == data:
            skipped.append(name)
            continue
        copied.append(name)
        put_file(target, out, data, dry, publication)
    return copied, skipped, missing


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="install agent-governance into a repo (.agov/ only)",
                                allow_abbrev=False)
    p.add_argument("--target", default=".", help="目标仓库根目录（默认当前目录）")
    p.add_argument("--host", default="none",
                   help="已废弃：安装器只写 .agov/；宿主接线由下游 AI 按 .agov/host/ 模板完成")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--rollback", action="store_true", help="在人工终端恢复未完成安装的文件")
    p.add_argument("--force", action="store_true", help="覆盖已存在的 .agov/ 文件")
    p.add_argument("--upgrade", action="store_true",
                   help="显式升级：刷新 hook+docs，保留 knowledge/AGENTS.md（目标已有 .agov/hook/gate.py 时自动启用）")
    p.add_argument("--only", default="",
                   help="维护：只更新指定组件（逗号分隔：hook,docs,knowledge）；仍刷新 .agov/scripts/、"
                        "UPSTREAM.md、AGENTS.md.template、入口与手册")
    p.add_argument("--append-agents", action="store_true",
                   help="已废弃：安装器不再改根 AGENTS.md，由下游 AI 按 .agov/AGENTS-MIGRATION.md 迁移")
    p.add_argument("--migrate-legacy", action="store_true",
                   help="维护：显式把旧 agent/ 目录迁移为 .agov/（默认只检测提示，不动旧目录）")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--skill-dir", default="",
                   help="技能包根目录（默认取 AGENT_GOVERNANCE_SKILL_DIR 或本脚本所在包）")
    return p


LEGACY_DIR_NAME = "agent"
NEW_DIR_NAME = ".agov"


def detect_legacy(target: Path) -> str:
    """只读检测旧 agent/ 目录；返回提示文本（空串表示未检测到）。"""
    legacy = target / LEGACY_DIR_NAME
    if not legacy.is_dir():
        return ""
    markers = ("hook/gate.py", "hook/_common.py", "docs/ai_doc.py", "CHANGELOG.md")
    if not any((legacy / m).is_file() for m in markers):
        return ""
    return ("检测到旧 agent/ 目录：安装器默认不迁移；运行同一命令加 --migrate-legacy 迁移为 .agov/，"
            "或按 .agov/README.md 处理旧引用")


def migrate_legacy(target: Path, dry: bool) -> str:
    """显式迁移旧 agent/ → .agov/：保留用户内容，重写 AGENTS.md 路径，迁移旧状态目录。"""
    legacy = target / LEGACY_DIR_NAME
    new = target / NEW_DIR_NAME
    if not detect_legacy(target):
        return ""
    if dry:
        return "dry-run：将迁移旧 agent/ → .agov/"
    moved = 0
    if not new.exists():
        os.replace(legacy, new)
        moved = 1
    else:
        for src in sorted(legacy.rglob("*")):
            if src.is_dir():
                continue
            rel = src.relative_to(legacy)
            dst = new / rel
            if dst.exists():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
            moved += 1
        shutil.rmtree(legacy, ignore_errors=True)
    agents = target / "AGENTS.md"
    if agents.is_file():
        try:
            text = agents.read_text(encoding="utf-8", errors="replace")
            new_text = text.replace("agent/", ".agov/")
            if new_text != text:
                agents.write_text(new_text, encoding="utf-8", newline="\n")
        except OSError:
            pass
    gitdir = target / ".git"
    if gitdir.is_dir():
        old_state = gitdir / "agent-kit"
        new_state = gitdir / "agent-governance"
        if old_state.is_dir() and not new_state.exists():
            try:
                os.replace(old_state, new_state)
            except OSError:
                pass
    return "已迁移旧 agent/ → .agov/（%d 项）" % moved


def main() -> int:
    args = build_parser().parse_args()
    global HERE, ASSETS
    package = _paths.package_root(getattr(args, "skill_dir", ""))
    if package is None:
        say("安装源缺失：install.py 需在技能包（打包产物目录或源仓库 skill/）中执行")
        say("  目标仓库 .agov/scripts/install.py 只是随仓库存档的副本，不用于安装/升级。")
        say("  请先打包：py -3 tools/package.py --to ..\\agent-governance-installer")
        return 2
    HERE = package
    ASSETS = HERE / "assets"

    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        say("目标目录不存在：%s" % target)
        return 2
    if args.rollback:
        if args.dry_run or args.only or args.force or args.upgrade or args.migrate_legacy:
            say("--rollback 只能单独用于恢复目标仓库")
            return 2
        installation.Publication(target).rollback()
        say("已恢复未完成安装的文件")
        return 0

    only = [x.strip() for x in (args.only or "").split(",") if x.strip()]
    valid_only = {"hook", "docs", "knowledge"}
    bad = [x for x in only if x not in valid_only]
    if bad:
        say("--only 不支持：%s（可选：hook,docs,knowledge）" % ",".join(bad))
        return 2

    src_agent = ASSETS / ".agov"
    if not src_agent.is_dir():
        say("安装源缺失：%s" % src_agent)
        say("  这是源仓库的 skill/scripts/install.py，尚未打包，无法直接安装。")
        say("  请先打包：py -3 tools/package.py --to ..\\agent-governance-installer")
        return 2

    legacy_note = detect_legacy(target)
    if args.migrate_legacy:
        migrated = migrate_legacy(target, args.dry_run)
        if migrated:
            say(migrated)
        legacy_note = ""

    current_ids = installation.release_ids(ASSETS / ".agov" / "changelog")
    current_version = current_ids[-1] if current_ids else _current_release(ASSETS)
    try:
        previous_record = installation.read_record(target / installation.INVENTORY)
    except Exception:
        previous_record = {}
    previous_version = str(previous_record.get("package_version") or "")
    fresh = not previous_record and not (target / ".agov" / "hook" / "gate.py").is_file()
    upgrade = bool(args.upgrade) or (
        not only and not args.force and (target / ".agov" / "hook" / "gate.py").is_file())
    copy_only = ["hook", "docs"] if upgrade else (only or None)
    copy_force = args.force or upgrade

    upgrade_rec = previous_record.get("upgrade") if isinstance(
        previous_record.get("upgrade"), dict) else {}
    has_seen = isinstance(upgrade_rec, dict) and "seen_ids" in upgrade_rec
    old_pending = list(upgrade_rec.get("pending_ids") or []) if isinstance(upgrade_rec, dict) else []
    if fresh:
        seen_ids = set(current_ids)
        pending_ids = []
        bootstrapped = False
    elif has_seen:
        seen_ids = {rid for rid in (upgrade_rec.get("seen_ids") or []) if rid in current_ids}
        pending_set = {rid for rid in current_ids if rid not in seen_ids}
        pending_set |= {rid for rid in old_pending if rid in current_ids}
        pending_ids = [rid for rid in current_ids if rid in pending_set]
        if not pending_ids:
            seen_ids = set(current_ids)
        bootstrapped = False
    else:
        if previous_version and installation.RELEASE_ID_RE.match(previous_version):
            base = installation.release_key(previous_version)
            seen_ids = {rid for rid in current_ids if installation.release_key(rid) <= base}
        elif previous_version:
            date = previous_version[:10]
            seen_ids = {rid for rid in current_ids if rid.split(".")[0] <= date}
        else:
            # 旧安装无版本记录：只把最新发布算作本次待办，其余作为已见基线
            seen_ids = set(current_ids[:-1]) if current_ids else set()
        pending_ids = [rid for rid in current_ids if rid not in seen_ids]
        bootstrapped = bool(previous_version)
    seen_sorted = sorted(seen_ids, key=installation.release_key)
    if fresh:
        change_from, change_ids = "", []
    elif previous_version and previous_version != current_version:
        change_from, change_ids = previous_version, list(pending_ids)
    elif pending_ids:
        change_from = str(upgrade_rec.get("change_from") or previous_version)
        change_ids = list(pending_ids)
    else:
        change_from = str(upgrade_rec.get("change_from") or "")
        change_ids = list(upgrade_rec.get("change_ids") or [])

    plan = installation.Publication(target)
    copied, skipped = copy_agent(target, args.dry_run, copy_force, copy_only, plan)
    if not copied and not skipped:
        say("安装源 %s 下没有匹配的组件（%s），请确认使用的是已重新打包的产物"
            % (src_agent, ",".join(copy_only) if copy_only else "全部"))
        return 2

    scripts_copied, scripts_skipped, scripts_missing = copy_scripts(target, args.dry_run, plan)
    if scripts_missing:
        say("安装源缺少校验脚本：%s（请用重新打包的产物）" % "、".join(scripts_missing))
        return 2

    upstream_result, upstream_changed = ensure_upstream(
        target, args.dry_run, plan, change_from, current_version, change_ids)
    agents_ref_result, agents_ref_changed = ensure_agents_reference(target, args.dry_run, plan)
    workflows_result, workflows_changed = ensure_workflows(target, args.dry_run, plan)
    manuals_copied, manuals_skipped = copy_manuals(target, args.dry_run, plan)
    extras_changed = ensure_agov_extras(target, args.dry_run, plan)
    changelog_changed = ensure_changelog_dir(target, args.dry_run, plan)
    guide_changed = ensure_agov_guide(target, args.dry_run, plan)

    agents = installation.agents_state(target)
    align_todos = installation.agents_align_todos(target, target / AGENTS_REF)
    if fresh:
        mode = "fresh"
    elif only:
        mode = "refresh"
    elif pending_ids or align_todos or agents != "managed":
        mode = "upgrade"
    elif previous_version and previous_version != current_version:
        mode = "upgrade"
    else:
        mode = "refresh"
    needs_setup = fresh or bool(pending_ids) or bool(align_todos) or agents != "managed"

    todo_changed = False
    if not only:
        if fresh:
            todo_text = fresh_todo_text(current_version, agents)
        elif pending_ids or align_todos or agents != "managed":
            cards = _release_cards(ASSETS, pending_ids)
            todo_text = upgrade_todo_text(previous_version, current_version, align_todos,
                                          agents, pending_ids, cards)
        else:
            todo_text = noop_todo_text(current_version)
        todo_dst = target / ".agov" / "TODO.md"
        old_todo = (todo_dst.read_text(encoding="utf-8", errors="replace")
                    if todo_dst.is_file() else None)
        if old_todo != todo_text:
            put_file(target, todo_dst, todo_text.encode("utf-8"), args.dry_run, plan)
            todo_changed = True
        old_upgrade = target / ".agov" / "UPGRADE-TODO.md"
        if old_upgrade.is_file():
            pointer = ("# UPGRADE-TODO.md（已合并到 `.agov/TODO.md`）\n\n"
                       "> 新版接入/升级任务卡统一在 `.agov/TODO.md`，本文件可删除。\n")
            if old_upgrade.read_text(encoding="utf-8", errors="replace") != pointer:
                put_file(target, old_upgrade, pointer.encode("utf-8"), args.dry_run, plan)
                todo_changed = True

    changed = []
    if only:
        for rel in copied:
            parts = rel.replace("\\", "/").split("/")
            path = ".agov/" + parts[0] if parts[0] in ("hook", "docs", "knowledge") else ".agov/" + rel
            if path not in changed:
                changed.append(path)
        if scripts_copied and ".agov/scripts" not in changed:
            changed.append(".agov/scripts")
        if upstream_changed and ".agov/UPSTREAM.md" not in changed:
            changed.append(".agov/UPSTREAM.md")
        if agents_ref_changed and ".agov/AGENTS.md.template" not in changed:
            changed.append(".agov/AGENTS.md.template")
        if workflows_changed and ".agov/workflows/README.md" not in changed:
            changed.append(".agov/workflows/README.md")
        for name in manuals_copied:
            if ".agov/" + name not in changed:
                changed.append(".agov/" + name)
        for rel in extras_changed + changelog_changed + guide_changed:
            if rel not in changed:
                changed.append(rel)
    else:
        if (copied or scripts_copied or upstream_changed or agents_ref_changed
                or workflows_changed or manuals_copied or extras_changed or todo_changed
                or changelog_changed or guide_changed):
            changed.append(".agov")

    source = _snapshot_digest(ASSETS / "SNAPSHOT.txt")
    record = installation.inventory(plan, ASSETS, copy_only or list(installation.COMPONENTS),
                                    source, {})
    record["package_version"] = current_version
    record["previous_version"] = previous_version
    record["upgrade"] = {
        "seen_ids": seen_sorted,
        "pending_ids": list(pending_ids),
        "change_from": change_from,
        "change_ids": list(change_ids),
        "bootstrapped": bootstrapped,
    }
    if only and previous_record.get("setup"):
        setup = dict(previous_record["setup"])
    else:
        setup = {
            "mode": mode,
            "needs_setup": bool(needs_setup),
            "phase": "needs_setup" if needs_setup else "done",
            "agents": agents,
            "from": previous_version,
            "to": current_version,
            "pending_ids": list(pending_ids),
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
    record["setup"] = setup
    plan.put(installation.INVENTORY, installation.encode(record))
    if installation.INVENTORY in plan.files and ".agov" not in changed:
        changed.append(installation.INVENTORY.as_posix())
    if not args.dry_run:
        plan.apply({"package": source, "only": sorted(only),
                    "force": args.force, "upgrade": upgrade, "version": current_version})

    if args.dry_run:
        say("目标：%s（dry-run，不落盘）" % target)
        say("模式：%s；将写入/刷新：%s" % (mode, "、".join(changed) if changed else "无变化"))
        if legacy_note:
            say(legacy_note)
        return 0

    if args.no_verify:
        selftest_ok = True
    else:
        selftest = target / ".agov" / "hook" / "selftest.py"
        selftest_ok = True
        if selftest.exists():
            env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
            proc = subprocess.run([sys.executable, "-B", str(selftest)],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", env=env)
            if proc.returncode != 0:
                selftest_ok = False
                tail = (proc.stdout or "").strip().splitlines()
                say("自检未通过：%s" % (tail[-1] if tail else "无输出"))
                say("安装可能不完整；请重跑同一命令，或加 --rollback 恢复未完成文件")
                return 1

    if only:
        say("agov 组件已更新（%s）→ .agov/README.md" % ",".join(only))
        say("对 AI 说：看一眼 .agov do")
    elif mode == "fresh":
        say("agov 已就绪（新装 %s）→ .agov/TODO.md" % current_version)
        say("对 AI 说：看一眼 .agov 并完成接入 do")
    elif mode == "upgrade":
        say("agov 待升级（%s → %s，新增 %d 条更新）→ .agov/TODO.md" % (
            previous_version or "未知", current_version, len(pending_ids)))
        say("对 AI 说：看一眼 .agov 并完成升级 do")
    else:
        say("agov 已是最新（%s，无新增待办）→ .agov/TODO.md" % current_version)
        say("对 AI 说：看一眼 .agov do")
    if legacy_note:
        say(legacy_note)
    return 0 if selftest_ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print("安装未完成：%s" % exc, file=sys.stderr)
        sys.exit(2)
