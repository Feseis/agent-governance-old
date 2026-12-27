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


def _changelog_date(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "未知"
    m = re.search(r"(?m)^##\s+(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else "未知"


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


def change_note(previous: str, current: str) -> str:
    """本次更新说明（写入 UPSTREAM.md）：上次安装版本 → 当前版本。"""
    if not current:
        current = "未知"
    if not previous:
        return "%s（旧安装无版本记录；读 `.agov/CHANGELOG.md` 顶部条目确认对齐项）" % current
    if previous == current:
        return "%s 同版本重装（读 `.agov/CHANGELOG.md` 顶部条目确认是否有需对齐项）" % current
    return "%s → %s（读 `.agov/CHANGELOG.md` 顶部条目完成对齐）" % (previous, current)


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


def upgrade_todo_text(previous: str, current: str, align_todos: list, agents: str = "") -> str:
    """升级待办清单（写入 .agov/UPGRADE-TODO.md）：对齐待办 + 升级动作 + 验收命令。"""
    lines = [
        "# UPGRADE-TODO.md（本次升级待办，安装器生成；完成后可留作记录）",
        "",
        "- 本次更新：%s" % change_note(previous, current),
        "- 必读：`.agov/README.md`（唯一首读入口）、`.agov/UPGRADE.md`（升级步骤与验收）、"
        "`.agov/CHANGELOG.md` 顶部条目（晚于上次安装版本的「升级」行）。",
        "",
        "## 1. AGENTS.md 对齐/迁移",
    ]
    if align_todos:
        for todo in align_todos:
            lines.append("- [ ] %s" % todo)
        lines.append("- [ ] 按 `.agov/AGENTS-MIGRATION.md` 对齐 `AGENTS.md`（保留项目自有内容，不整篇照抄模板）")
    else:
        lines.append("- [x] 已对齐，无需处理（若手工改过 AGENTS.md，以 `.agov/AGENTS.md.template` 为准复查）")
    lines += [
        "",
        "## 2. 升级动作",
        "- [ ] 读 `.agov/CHANGELOG.md` 中晚于上次安装版本的所有条目，逐条执行「升级」行"
        "（跨多个版本从旧到新；文档数据变更后运行 `py -3 .agov/docs/ai_doc.py sync` 重建派生）",
        "",
        "## 3. 宿主接线核对",
        "- [ ] 按 `.agov/README.md` 第 2 步与 `.agov/host/` 模板核对宿主配置（命令串有改动时重新信任："
        "Codex `/hooks`、Trae 设置、WorkBuddy 重启或开新会话、pi project trust）",
        "",
        "## 4. 验收",
        "- [ ] `py -3 .agov/scripts/finalize.py` 返回 0（刷新 `.agov/UPSTREAM.md` 与 setup 状态）",
        "- [ ] `py -3 .agov/scripts/verify.py --target .` 全部 PASS",
        "- [ ] `py -3 .agov/hook/selftest.py` 通过",
        "- [ ] `py -3 .agov/docs/selftest_docs.py` 通过",
        "- [ ] `py -3 .agov/docs/ai_doc.py --read-only check` 0 项不通过",
        "- [ ] `py -3 .agov/hook/doctor.py` 有宿主调用记录",
    ]
    return "\n".join(lines) + "\n"


def render_upstream(text: str, assets: Path, target: Path, previous: str = "",
                    current: str = "") -> str:
    """填充接入说明模板：只取产物内稳定信息，不写本机绝对路径或当前时间。"""
    version = current or _changelog_date(assets / ".agov" / "CHANGELOG.md")
    align = installation.agents_align_text(target, target / AGENTS_REF)
    values = {
        "{{VERSION}}": version,
        "{{CHANGE_NOTE}}": change_note(previous, version),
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
                    previous: str = "", current: str = "") -> tuple:
    """生成/刷新 .agov/UPSTREAM.md（接入清单）；返回 (结果说明, 是否有变化)。"""
    src = ASSETS / "UPSTREAM.md.template"
    if not src.is_file():
        return "缺少模板 assets/UPSTREAM.md.template（请用重新打包的产物）", False
    text = render_upstream(src.read_text(encoding="utf-8"), ASSETS, target, previous, current)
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

    current_version = _changelog_date(ASSETS / ".agov" / "CHANGELOG.md")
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

    upstream_previous = "" if previous_version == current_version else previous_version
    upstream_result, upstream_changed = ensure_upstream(
        target, args.dry_run, plan, upstream_previous, current_version)
    agents_ref_result, agents_ref_changed = ensure_agents_reference(target, args.dry_run, plan)
    workflows_result, workflows_changed = ensure_workflows(target, args.dry_run, plan)
    manuals_copied, manuals_skipped = copy_manuals(target, args.dry_run, plan)
    extras_changed = ensure_agov_extras(target, args.dry_run, plan)

    agents = installation.agents_state(target)
    align_todos = installation.agents_align_todos(target, target / AGENTS_REF)
    if fresh:
        mode = "fresh"
    elif previous_version and previous_version != current_version:
        mode = "upgrade"
    elif upgrade or args.upgrade:
        mode = "refresh" if previous_version == current_version else "upgrade"
    else:
        mode = "upgrade"
    needs_setup = fresh or args.upgrade or bool(align_todos) or agents != "managed"

    todo_changed = False
    if not only and not fresh:
        todo_text = upgrade_todo_text(previous_version, current_version, align_todos, agents)
        todo_dst = target / ".agov" / "UPGRADE-TODO.md"
        old_todo = (todo_dst.read_text(encoding="utf-8", errors="replace")
                    if todo_dst.is_file() else None)
        if old_todo != todo_text:
            put_file(target, todo_dst, todo_text.encode("utf-8"), args.dry_run, plan)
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
        for rel in extras_changed:
            if rel not in changed:
                changed.append(rel)
    else:
        if (copied or scripts_copied or upstream_changed or agents_ref_changed
                or workflows_changed or manuals_copied or extras_changed or todo_changed):
            changed.append(".agov")

    source = _snapshot_digest(ASSETS / "SNAPSHOT.txt")
    record = installation.inventory(plan, ASSETS, copy_only or list(installation.COMPONENTS),
                                    source, {})
    record["package_version"] = current_version
    record["previous_version"] = previous_version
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
    elif mode == "fresh":
        say("agov 已就绪（新装 %s）→ .agov/README.md" % current_version)
    elif mode == "upgrade":
        say("agov 已升级（%s → %s）→ .agov/README.md" % (previous_version or "未知", current_version))
    else:
        say("agov 已刷新（%s）→ .agov/README.md" % current_version)
    say("对 AI 说：看一眼 .agov")
    if legacy_note:
        say(legacy_note)
    return 0 if selftest_ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print("安装未完成：%s" % exc, file=sys.stderr)
        sys.exit(2)
