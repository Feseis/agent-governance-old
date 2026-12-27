#!/usr/bin/env python3
"""宿主接线工具（维护者/人工终端用）：把 .agov/host/ 模板写入宿主配置。

安装器不再写 .agov/ 之外的任何文件；下游仓库的宿主接线由下游 AI 按
`.agov/README.md` 与 `.agov/host/` 模板完成。本脚本只给上游发布流程
（tools/release.py）与测试用，不随安装复制到目标仓库。

用法：
  python wire_hosts.py --target <repo> [--host all|none|trae,codex,workbuddy,pi]
                       [--templates <dir>] [--dry-run]
模板目录默认取 <包>/assets/.agov/host（打包产物）或 skill/assets/hooks（源仓库）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402
import _installation as installation  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
HOST_FILES = installation.HOST_FILES
HOST_COMMAND_FIELDS = {
    "trae": ("command",),
    "codex": ("command", "commandWindows"),
    "workbuddy": ("command",),
}
LEGACY_HOOK_SCRIPTS = {
    "UserPromptSubmit": "agent/hook/mode.py set --stdin-json",
    "PreToolUse": "agent/hook/gate.py",
}
DEFAULT_HOSTS = "trae,codex,workbuddy,pi"
PI_HOST = "pi"


def workbuddy_v1_command(event: str) -> str:
    script, tail = (("agent/hook/mode.py", " set --stdin-json")
                    if event == "UserPromptSubmit" else ("agent/hook/gate.py", ""))
    old_host = "AGENT_KIT_HOST"
    old_adapter = "AGENT_KIT_ADAPTER"
    return (
        'root=$(git rev-parse --show-toplevel 2>/dev/null || pwd); '
        '[ -f "$root/%s" ] || exit 0; '
        'py=; for p in python3 python; do c=$(command -v "$p" 2>/dev/null); '
        'case "$c" in ""|*[Ww]indows[Aa]pps*) ;; *) py="$c"; break;; esac; done; '
        'if [ -n "$py" ]; then ' + old_host + '=1 ' + old_adapter + '=workbuddy '
        '"$py" -X utf8 "$root/%s"%s; else ' + old_host + '=1 ' + old_adapter + '=workbuddy '
        'py -3 -X utf8 "$root/%s"%s; fi'
    ) % (script, script, tail, script, tail)


_OLD_HOST = "AGENT_KIT_HOST"
_OLD_ADAPTER = "AGENT_KIT_ADAPTER"
LEGACY_HOOK_COMMANDS = {
    "trae": {
        event: {"$env:" + _OLD_HOST + "='1'; py -3 " + script}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
    "codex": {
        event: {_OLD_HOST + "=1 py -3 " + script,
                "$env:" + _OLD_HOST + "='1'; py -3 " + script}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
    "workbuddy": {
        event: {_OLD_HOST + "=1 " + _OLD_ADAPTER + "=workbuddy py -3 " + script,
                _OLD_HOST + "=1 py -3 " + script,
                workbuddy_v1_command(event)}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
}


def template_dir(explicit: str = "") -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    product_host = HERE / "assets" / ".agov" / "host"
    if product_host.is_dir():
        return product_host
    return HERE / "assets" / "hooks"


def _canon_cmd(cmd: str) -> str:
    text = str(cmd or "")
    for old, new in (
        ("AGENT_KIT_HOST", "AGENT_GOVERNANCE_HOST"),
        ("AGENT_KIT_ADAPTER", "AGENT_GOVERNANCE_ADAPTER"),
        ("agent-kit requires", "agent-governance requires"),
        ("agent/hook", ".agov/hook"),
        ("agent\\hook", ".agov\\hook"),
    ):
        text = text.replace(old, new)
    return text


def _strip_adapter(cmd: str) -> str:
    text = _canon_cmd(cmd)
    text = re.sub(r"AGENT_GOVERNANCE_ADAPTER=\S+\s+", "", text)
    text = re.sub(r"AGENT_KIT_ADAPTER=\S+\s+", "", text)
    text = re.sub(r"\$env:AGENT_GOVERNANCE_ADAPTER\s*=\s*'[^']*';\s*", "", text)
    text = re.sub(r"\$env:AGENT_KIT_ADAPTER\s*=\s*'[^']*';\s*", "", text)
    return text


def _is_previous_template(host: str, cmd: str) -> bool:
    text = str(cmd or "")
    if host == "codex":
        old_posix = text.startswith(
            "root=$(git rev-parse --show-toplevel 2>/dev/null || pwd) && "
            "AGENT_GOVERNANCE_HOST=1 AGENT_GOVERNANCE_ADAPTER=codex python3 -X utf8 "
            "\"$root/.agov/hook/")
        old_ps = (text.startswith("$root = git rev-parse --show-toplevel 2>$null; ")
                  and "throw 'agent-governance requires Python 3.9+ on PATH'" in text
                  and "$env:AGENT_GOVERNANCE_ADAPTER = 'codex'" in text)
        return old_posix or old_ps
    if host == "trae":
        return (text.startswith("$root = git rev-parse --show-toplevel 2>$null; ")
                and "throw 'agent-governance requires Python 3.9+ on PATH'" in text
                and "$env:AGENT_GOVERNANCE_ADAPTER = 'trae'" in text)
    if host == "workbuddy":
        return ("AGENT_GOVERNANCE_ADAPTER=workbuddy" in text
                and (text.startswith('root="${CODEBUDDY_PROJECT_DIR:-$(pwd)}"; root=$(git -C "$root"')
                     or text.startswith("root=$(git rev-parse --show-toplevel 2>/dev/null || pwd); ")))
    return False


def merge_host_hook(host: str, event: str, bucket: list, group: dict) -> bool:
    """原位升级已分发的命令，保留同组的其他 hook 和用户配置；重复的旧分发条目收敛为一条。"""
    desired = group["hooks"][0]
    known_commands = LEGACY_HOOK_COMMANDS[host].get(event, set()) | {desired["command"]}
    known_norm = {_strip_adapter(c) for c in known_commands}
    fields = HOST_COMMAND_FIELDS[host]
    matched = None
    changed = False
    kept_groups = []
    for existing_group in bucket:
        if not isinstance(existing_group, dict) or not isinstance(
                existing_group.get("hooks"), list):
            kept_groups.append(existing_group)
            continue
        entries = existing_group["hooks"]
        kept_entries = []
        for entry in entries:
            if (isinstance(entry, dict) and entry.get("type") == "command"
                    and (entry.get("command") in known_commands
                         or _strip_adapter(entry.get("command")) in known_norm
                         or any(_is_previous_template(host, entry.get(field))
                                for field in ("command", "commandWindows")))):
                if matched is None:
                    matched = entry
                    kept_entries.append(entry)
                else:
                    changed = True
                continue
            kept_entries.append(entry)
        if entries and not kept_entries:
            changed = True
            continue
        if len(kept_entries) != len(entries):
            existing_group = dict(existing_group)
            existing_group["hooks"] = kept_entries
        kept_groups.append(existing_group)
    if changed:
        bucket[:] = kept_groups
    if matched is None:
        bucket.append(group)
        return True
    sync_keys = list(fields) + (["timeout"] if "timeout" in desired else [])
    updates = {key: desired[key] for key in sync_keys if key in desired}
    if any(matched.get(key) != value for key, value in updates.items()):
        matched.update(updates)
        changed = True
    return changed


def merge_one_settings(path: Path, target: Path, host: str, ours: dict, dry: bool) -> tuple:
    """把模板 hooks 合并进单个配置文件，返回 (状态说明, 是否写入)。"""
    external = host not in HOST_FILES
    if path.exists():
        try:
            cur = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "目标 %s 不是合法 JSON，已跳过（请手动合并模板 %s）" % (path.name, host), False
        if not isinstance(cur, dict):
            return "目标 %s 结构异常，已跳过" % path.name, False
        if host == "trae":
            cur.setdefault("version", 1)
        cur.setdefault("hooks", {})
        if not isinstance(cur["hooks"], dict) or any(
                not isinstance(cur["hooks"].get(event, []), list) for event in ours["hooks"]):
            return "目标 %s 事件结构异常，已跳过" % path.name, False
        changed = False
        for event, groups in ours["hooks"].items():
            bucket = cur["hooks"].setdefault(event, [])
            for group in groups:
                changed |= merge_host_hook(host, event, bucket, group)
        if not changed:
            return "已存在，未改动", False
        data = cur
    else:
        data = ours
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if external:
        old = installation.content(path)
        if old is not None and not dry:
            backup = path.with_name(path.name + ".bak-" + installation.digest(old)[:12])
            if not backup.exists():
                installation.replace(backup, old)
        if not dry:
            installation.replace(path, encoded)
        return str(path), True
    if not dry:
        installation.replace(path, encoded)
    return str(path), True


def template_file(templates: Path, name: str) -> Path:
    """模板文件：优先模板目录内；源仓库缺 trae/codex 模板时回落到仓库根 .trae/.codex。"""
    path = templates / name
    if path.is_file():
        return path
    fallback = {"trae.json": HERE.parent / ".trae" / "hooks.json",
                "codex.json": HERE.parent / ".codex" / "hooks.json"}.get(name)
    if fallback is not None and fallback.is_file():
        return fallback
    return path


def merge_extension(target: Path, host: str, templates: Path, dry: bool) -> str:
    src = template_file(templates, "%s.ts" % host)
    if not src.is_file():
        return "缺少模板 %s" % src
    dst = target / HOST_FILES[host]
    data = src.read_bytes()
    old = dst.read_bytes() if dst.is_file() else None
    if old == data:
        return "已存在，未改动"
    if not dry:
        installation.replace(dst, data)
    return str(dst)


def merge_hooks(target: Path, host: str, templates: Path, dry: bool) -> str:
    if host == PI_HOST:
        return merge_extension(target, host, templates, dry)
    src = template_file(templates, "%s.json" % host)
    if not src.is_file():
        return "缺少模板 %s" % src
    ours = json.loads(src.read_text(encoding="utf-8"))
    external = host not in HOST_FILES
    paths = installation.workbuddy_settings_paths() if external else [target / HOST_FILES[host]]
    written, messages = [], []
    for path in paths:
        result, did_write = merge_one_settings(path, target, host, ours, dry)
        if did_write:
            written.append(result)
        else:
            messages.append(result)
    if written:
        return written[0] if len(written) == 1 else "已写入：" + "、".join(written)
    if messages and all(msg == "已存在，未改动" for msg in messages):
        return "已存在，未改动"
    return "；".join(messages) if messages else "已存在，未改动"


def parse_hosts(text: str):
    raw = (text or "").strip().lower()
    if raw in ("", "all"):
        return list(HOST_FILES) + [installation.WORKBUDDY_HOST]
    if raw == "none":
        return []
    out = []
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in HOST_FILES and name != installation.WORKBUDDY_HOST:
            return None
        if name not in out:
            out.append(name)
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="wire host hooks from .agov/host templates",
                                allow_abbrev=False)
    p.add_argument("--target", default=".", help="目标仓库根目录（默认当前目录）")
    p.add_argument("--host", default=DEFAULT_HOSTS, help="all、none 或逗号分隔宿主")
    p.add_argument("--templates", default="", help="模板目录（默认包内 assets/.agov/host 或 skill/assets/hooks）")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        print("目标目录不存在：%s" % target)
        return 2
    hosts = parse_hosts(args.host)
    if hosts is None:
        print("--host 不支持：%s" % args.host)
        return 2
    templates = template_dir(args.templates)
    if not templates.is_dir():
        print("模板目录不存在：%s" % templates)
        return 2
    for host in hosts:
        result = merge_hooks(target, host, templates, args.dry_run)
        print("  %s：%s" % (host, result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
