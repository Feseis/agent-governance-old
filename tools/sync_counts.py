#!/usr/bin/env python3
"""规则层补丁应用后，把文档中的 selftest 用例计数同步为实际 @case 数并复查一致性。

用法：python tools/sync_counts.py [--root <仓库根>]
退出码：0 已同步且一致性通过 / 1 同步后仍不一致或无法确定旧计数
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_consistency as CC  # noqa: E402


def declared_counts(root: Path):
    """从文档读取当前声明值：hook README 的「N 组」与 AGENTS 的「文档回归 N」。"""
    hook_text = (root / ".agov" / "hook" / "README.md").read_text(
        encoding="utf-8", errors="replace")
    m = re.search(r"(\d+)\s*组", hook_text)
    docs_text = (root / "AGENTS.md").read_text(encoding="utf-8", errors="replace") \
        if (root / "AGENTS.md").is_file() else ""
    dm = re.search(r"文档回归\s*(\d+)", docs_text)
    return (int(m.group(1)) if m else None, int(dm.group(1)) if dm else None)


def replace_counts(text: str, old_hook, new_hook, old_docs, new_docs) -> str:
    if old_hook and old_hook != new_hook:
        text = text.replace("%d/%d" % (old_hook, old_hook), "%d/%d" % (new_hook, new_hook))
        text = text.replace("%d 组" % old_hook, "%d 组" % new_hook)
        text = text.replace("当前 %d；" % old_hook, "当前 %d；" % new_hook)
    if old_docs and old_docs != new_docs:
        text = text.replace("%d/%d" % (old_docs, old_docs), "%d/%d" % (new_docs, new_docs))
        text = text.replace("文档回归 %d" % old_docs, "文档回归 %d" % new_docs)
    return text


def sync(root: Path) -> tuple:
    hook_n = CC.count_cases(root / ".agov" / "hook" / "selftest.py")
    docs_n = CC.count_cases(root / ".agov" / "docs" / "selftest_docs.py")
    old_hook, old_docs = declared_counts(root)
    changed = []
    files = sorted(set(CC.COUNT_HOOK_FILES) | set(CC.COUNT_DOCS_FILES)
                   | {".agov/hook/README.md"})
    for rel in files:
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        new = replace_counts(text, old_hook, hook_n, old_docs, docs_n)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(rel)
    changelog = root / "skill" / "CHANGELOG.md"
    if changelog.is_file() and old_hook and old_hook != hook_n:
        text = changelog.read_text(encoding="utf-8")
        head, sep, rest = text.partition("\n---\n")
        new_head = replace_counts(head, old_hook, hook_n, old_docs, docs_n)
        if new_head != head:
            changelog.write_text(new_head + sep + rest, encoding="utf-8")
            changed.append("skill/CHANGELOG.md")
    return changed, hook_n, docs_n, old_hook, old_docs


def main() -> int:
    parser = argparse.ArgumentParser(description="同步文档中的 selftest 用例计数")
    parser.add_argument("--root", default="", help="仓库根（默认源仓库）")
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else ROOT
    changed, hook_n, docs_n, old_hook, old_docs = sync(root)
    print("[sync-counts] 规则自测 %s → %d/%d；文档回归 %s → %d/%d；更新文件 %d 个" % (
        old_hook, hook_n, hook_n, old_docs, docs_n, docs_n, len(changed)))
    for rel in changed:
        print("  " + rel)
    errors = CC.check(root)
    if errors:
        print("[sync-counts] 同步后仍不一致（%d 项）：" % len(errors))
        for item in errors:
            print("  - %s" % item)
        return 1
    print("[sync-counts] 文档协议一致性 PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
