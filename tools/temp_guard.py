#!/usr/bin/env python3
"""临时目录零残留守卫：登记前缀、运行前后快照比对、可重试清理。

用法：
  python tools/temp_guard.py          # 列出登记前缀的当前残留，有残留退出 1
  python tools/temp_guard.py --quiet  # 仅输出计数
  python tools/temp_guard.py --clean  # 清理系统 Temp 下登记前缀的直接子项（拒绝链接/根目录）
"""
from __future__ import annotations

import argparse
import contextlib
import gc
import os
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

# 所有自测/校验/打包临时目录前缀集中登记在这里；新增前缀必须同步登记，
# 否则守卫无法发现泄漏，也无法在清理脚本中识别。
PREFIXES = (
    "agenthook-",
    "agentdocs-",
    "agkit-ci-",
    "agkit-verify-",
    "agov-pyz-",
    "agov-zipapp-",
)


def temp_root() -> Path:
    return Path(tempfile.gettempdir())


def snapshot(prefixes=PREFIXES) -> set:
    """记录临时目录下登记前缀的条目名集合（只读）。"""
    try:
        names = os.listdir(temp_root())
    except OSError:
        return set()
    return {name for name in names if name.startswith(tuple(prefixes))}


def new_entries(before, prefixes=PREFIXES) -> list:
    """返回相对 before 快照新增的残留条目（排序）。"""
    return sorted(snapshot(prefixes) - set(before))


def _onerror(func, path, exc_info):
    """Windows 只读文件（如 .git 对象）先去掉只读位再删。"""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def remove_tree(path, attempts: int = 5, delay: float = 0.2) -> bool:
    """带重试删除目录/文件；成功（或本就不存在）返回 True。"""
    target = Path(path)
    for _ in range(max(1, attempts)):
        if not target.exists():
            return True
        gc.collect()
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target, onerror=_onerror)
        else:
            try:
                os.chmod(target, stat.S_IWRITE)
                target.unlink()
            except OSError:
                pass
        if not target.exists():
            return True
        time.sleep(delay)
    return not target.exists()


def _is_junction(path) -> bool:
    """Windows junction（目录联接）判定；无该 API 的平台返回 False。"""
    fn = getattr(os.path, "isjunction", None)
    if not fn:
        return False
    try:
        return bool(fn(path))
    except OSError:
        return True


def _is_link(path) -> bool:
    return os.path.islink(path) or _is_junction(path)


def _contains_link(path, depth: int = 0) -> bool:
    """目录树内是否存在符号链接/junction（含自身）；存在则拒绝递归清理。"""
    if depth > 64:
        return True
    try:
        if _is_link(path):
            return True
        if not os.path.isdir(path):
            return False
        with os.scandir(path) as items:
            for item in items:
                if _is_link(item.path):
                    return True
                if item.is_dir(follow_symlinks=False) and _contains_link(item.path, depth + 1):
                    return True
    except OSError:
        return True
    return False


def clean(prefixes=PREFIXES) -> tuple:
    """只清理系统 Temp 根下名字命中登记前缀的直接子项；拒绝 Temp 根、链接与越界目标。"""
    root = temp_root()
    try:
        root_abs = os.path.normcase(os.path.abspath(str(root)))
    except OSError:
        return [], [("Temp", "无法解析系统临时目录")]
    removed, kept = [], []
    for name in sorted(snapshot(prefixes)):
        if not name or os.sep in name or "/" in name or name in (".", ".."):
            kept.append((name, "非法条目名"))
            continue
        path = root / name
        parent = os.path.normcase(os.path.abspath(str(path.parent)))
        if parent != root_abs:
            kept.append((name, "不在系统临时目录根下"))
            continue
        if _contains_link(path):
            kept.append((name, "含符号链接或 junction"))
            continue
        if remove_tree(path):
            removed.append(name)
        else:
            kept.append((name, "清理失败"))
    return removed, kept


@contextlib.contextmanager
def temp_dir(prefix: str):
    """创建临时目录并在退出时清理；清理失败抛 RuntimeError，不静默。"""
    path = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield path
    finally:
        if not remove_tree(path):
            raise RuntimeError("临时目录清理失败：%s" % path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quiet", action="store_true", help="只输出数量")
    parser.add_argument("--clean", action="store_true",
                        help="清理系统 Temp 下登记前缀的直接子项（拒绝 temp 根/符号链接/junction）")
    args = parser.parse_args()
    if args.clean:
        removed, kept = clean()
        if args.quiet:
            print(len(removed))
        else:
            print("[temp-guard] 已清理登记前缀临时目录 %d 项" % len(removed))
            for name in removed[:30]:
                print("  " + name)
            if kept:
                print("[temp-guard] 跳过 %d 项（未删除）：" % len(kept))
                for name, reason in kept[:30]:
                    print("  %s：%s" % (name, reason))
        return 1 if kept else 0
    names = sorted(snapshot())
    if not names:
        if not args.quiet:
            print("[temp-guard] 登记前缀临时目录：0 项")
        else:
            print(0)
        return 0
    if args.quiet:
        print(len(names))
    else:
        print("[temp-guard] 登记前缀临时目录残留 %d 项：" % len(names))
        for name in names[:30]:
            print("  " + name)
        if len(names) > 30:
            print("  …… 其余 %d 项" % (len(names) - 30))
    return 1


if __name__ == "__main__":
    sys.exit(main())
