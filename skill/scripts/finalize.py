#!/usr/bin/env python3
"""接入收尾：AI 完成 AGENTS.md 与宿主接线后运行（随安装位于 .agov/scripts/）。

做三件事（只写 .agov/ 内的状态文件，不改仓库其他文件）：
  1. 刷新 .agov/UPSTREAM.md 的「给下游 AI：AGENTS.md 托管与对齐」段；
  2. 只读观察宿主配置摘要，更新 .agov/INSTALLATION.json 的 hosts 记录；
  3. 更新 setup（needs_setup / phase / agents）——AGENTS.md 已托管且无对齐待办即 done。

用法：py -3 .agov/scripts/finalize.py [--target <repo>]
退出码：0 已收尾（needs_setup=false）/ 1 仍有未完成项 / 2 参数或记录错误
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _installation as installation  # noqa: E402

ALIGN_BLOCK = re.compile(
    r"<!-- AGENTS_ALIGN_START -->.*?<!-- AGENTS_ALIGN_END -->", re.S)
HOST_LABELS = {"trae": "Trae", "codex": "Codex", "workbuddy": "WorkBuddy", "pi": "pi"}


def main() -> int:
    p = argparse.ArgumentParser(description="finish agov setup: refresh UPSTREAM and setup state",
                                allow_abbrev=False)
    p.add_argument("--target", default=".", help="目标仓库根目录（默认当前目录）")
    args = p.parse_args()
    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        print("目标目录不存在：%s" % target)
        return 2
    record_path = target / installation.INVENTORY
    try:
        record = installation.read_record(record_path)
    except Exception as exc:
        print("无法读取 %s：%s" % (record_path, exc))
        return 2
    if not record:
        print("未找到 %s：请先运行安装器" % installation.INVENTORY)
        return 2

    template = target / ".agov" / "AGENTS.md.template"
    agents = installation.agents_state(target)
    todos = installation.agents_align_todos(target, template)
    align_text = installation.agents_align_text(target, template)

    upstream = target / ".agov" / "UPSTREAM.md"
    if upstream.is_file():
        text = upstream.read_text(encoding="utf-8", errors="replace")
        block = "<!-- AGENTS_ALIGN_START -->\n%s\n<!-- AGENTS_ALIGN_END -->" % align_text
        new = ALIGN_BLOCK.sub(lambda _m: block, text) if ALIGN_BLOCK.search(text) else text
        if new != text:
            installation.replace(upstream, new.encode("utf-8"))

    hosts = dict(record.get("hosts") or {})
    for host in installation.HOST_NAMES:
        actual = installation.host_configuration(host, target)
        previous = hosts.get(host) or {}
        if actual:
            prev_conf = previous.get("configuration")
            prev_trust = str(previous.get("trust") or "")
            if prev_conf and prev_conf != actual and prev_trust.startswith("配置一致"):
                trust = "未知（配置已变化，需重新核对）"
                result = "配置已变化（待核对）"
            else:
                trust = "配置一致（待宿主重载生效）"
                result = trust
            hosts[host] = {"configuration": actual, "result": result, "trust": trust}
        else:
            hosts[host] = {"configuration": None, "result": "未检测到", "trust": "未知"}
    record["hosts"] = hosts

    detected_hosts = [h for h in installation.HOST_NAMES
                      if (hosts.get(h) or {}).get("configuration")]
    needs_setup = (agents != "managed") or bool(todos) or not detected_hosts
    setup = dict(record.get("setup") or {})
    setup.update({
        "needs_setup": needs_setup,
        "phase": "needs_setup" if needs_setup else "done",
        "agents": agents,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    record["setup"] = setup
    installation.replace(record_path, installation.encode(record))

    print("AGENTS.md：%s；对齐待办 %d 项" % (agents, len(todos)))
    for item in todos:
        print("  - %s" % item)
    detected = [HOST_LABELS.get(h, h) for h in detected_hosts]
    print("宿主配置（只读观察）：%s" % ("、".join(detected) if detected else "未检测到"))
    if needs_setup:
        if not detected_hosts:
            print("未检测到任何宿主配置：按 .agov/README.md 第 2 步写入 .agov/host/ 模板后重跑本脚本")
        else:
            print("仍有未完成项：按 .agov/README.md 补齐后重跑本脚本")
        return 1
    print("setup：done（.agov/UPSTREAM.md 已刷新）")
    print("验收：py -3 .agov/scripts/verify.py --target .")
    commit_paths = [".agov"]
    for rel in ("AGENTS.md", ".trae/hooks.json", ".codex/hooks.json",
                ".pi/extensions/agent-governance.ts"):
        if (target / rel).exists():
            commit_paths.append(rel)
    print('提交（人工终端或用户执行）：git -C "%s" add %s && git -C "%s" commit -m "chore(agent-governance): 接入 agov"'
          % (target, " ".join(commit_paths), target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
