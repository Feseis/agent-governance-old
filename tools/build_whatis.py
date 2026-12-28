#!/usr/bin/env python3
"""从提示词单一真源生成对外标识页 docs/what-is-agent-governance.html。

页面数据分两块：
- 静态清单（`<script id="whatis-data">`）：由 .agov/hook/prompts.py 从 prompts.json / mode.py /
  gate.py / host_runtime.py 真源导出（环节、文案模板、条件、样例、拦截样例）；确定性，
  `--check` 逐字比对，防漂移。
- 仓库快照（`<script id="whatis-snapshot">`）：生成时仓库动态段（偏好/待办/挂起/摘要/触发/静态文件字数）
  的实时值；易变，`--check` 不比对（派生文件不含易变状态），随 release / 重建刷新。

用法：
  python tools/build_whatis.py             # 重新生成页面
  python tools/build_whatis.py --check     # 校验入库页面静态部分是否仍与真源一致（过期退出 1）
  python tools/build_whatis.py --dump-data # 打印静态清单 JSON（排障）
  python .agov/hook/prompts.py dump --root <仓库>   # 查看任意仓库的实时提示词段清单（只读探针）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK_DIR = ROOT / ".agov" / "hook"
TEMPLATE = ROOT / "tools" / "whatis_template.html"
OUTPUT = ROOT / "docs" / "what-is-agent-governance.html"
PLACEHOLDER = "/*__WHATIS_DATA__*/null"
SNAPSHOT_PLACEHOLDER = "/*__WHATIS_SNAPSHOT__*/null"
SNAPSHOT_RE = re.compile(
    r'<script id="whatis-snapshot" type="application/json">.*?</script>', re.S)


def load_prompts():
    """导入规则层提示词清单模块（只读，不改任何状态）。"""
    if str(HOOK_DIR) not in sys.path:
        sys.path.insert(0, str(HOOK_DIR))
    try:
        import prompts  # noqa: E402
    except ImportError as exc:
        raise SystemExit("缺少 .agov/hook/prompts.py（提示词清单模块）：先应用 tools/*.patch 补丁"
                         "（人工终端 py -3 tools/release.py）；%s" % exc)
    return prompts


def build_data(root=None):
    prompts = load_prompts()
    errors = prompts.check()
    if errors:
        raise SystemExit("提示词文案校验失败：%s" % "；".join(errors))
    manifest = prompts.build_manifest(root, fixtures_only=True)
    snapshot = prompts.snapshot(root)
    return manifest, snapshot


def render_html(manifest: dict, snapshot: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    for marker in (PLACEHOLDER, SNAPSHOT_PLACEHOLDER):
        if marker not in template:
            raise SystemExit("模板缺少数据占位符：%s" % marker)
    payload = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    snap = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = template.replace(PLACEHOLDER, payload, 1)
    return html.replace(SNAPSHOT_PLACEHOLDER, snap, 1)


def normalize(html: str) -> str:
    """比对前剔除仓库快照块（易变状态不参与同源校验）。"""
    return SNAPSHOT_RE.sub("", html)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 / 校验 what-is-agent-governance 页面")
    parser.add_argument("--check", action="store_true", help="只比对静态部分，不写文件；不一致退出 1")
    parser.add_argument("--dump-data", action="store_true", help="打印静态清单 JSON")
    args = parser.parse_args()

    manifest, snapshot = build_data()
    if args.dump_data:
        print(json.dumps({"manifest": manifest, "snapshot": snapshot}, ensure_ascii=False, indent=2))
        return 0
    html = render_html(manifest, snapshot)
    if args.check:
        if not OUTPUT.is_file():
            print("FAIL 缺少 %s；运行 py -3 tools/build_whatis.py 重新生成" % OUTPUT.name)
            return 1
        current = OUTPUT.read_text(encoding="utf-8", errors="replace")
        if normalize(current) != normalize(html):
            print("FAIL %s 静态部分与真源不一致（页面过期）；运行 py -3 tools/build_whatis.py 重新生成"
                  % OUTPUT.relative_to(ROOT).as_posix())
            return 1
        print("PASS 标识页静态部分与提示词真源一致（环节 %d 个，文案 %d 条，消息样例 %d 条，拦截样例 %d 条）"
              % (len(manifest["stages"]), len(manifest["catalog"]),
                 len(manifest["sim"]["samples"]), len(manifest["stages"][3]["samples"])))
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    print("已生成 %s（%d 字节；环节 %d 个，文案 %d 条，消息样例 %d 条，拦截样例 %d 条）"
          % (OUTPUT.relative_to(ROOT).as_posix(), len(html.encode("utf-8")),
             len(manifest["stages"]), len(manifest["catalog"]),
             len(manifest["sim"]["samples"]), len(manifest["stages"][3]["samples"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
