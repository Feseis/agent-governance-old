#!/usr/bin/env python3
"""规则减法审计（只读）：按 audit 命中数 + feedback 误拒候选，列出 0 命中/高误伤规则清单。

用法：
  py -3 tools/rule_audit.py                    # 默认读 .git/agent-governance 与 feedback
  py -3 tools/rule_audit.py --json             # 机器可读
  py -3 tools/rule_audit.py --audit-dir DIR --events-dir DIR

口径：
- 只读，不写任何文件、不改状态目录；
- 规则码生命周期元数据在此维护（deprecated/replaced_by/available_until），先标不删；
- 0 命中 = audit 与 feedback 的 deny 记录里都没出现过的规则码 → 候选降级观察再删；
- 高误伤 = 该规则 deny 记录里只读误拒候选占比 >= 50% → 候选放宽/去字样；
- 数据只作候选清单，删/放宽前按 references/01 结构判定 + deny-corpus 回放确认。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUDIT_DIR = ROOT / ".git" / "agent-governance"
sys.path.insert(0, str(ROOT / "evaluation"))
try:
    import friction_metrics as FM
except Exception:                                    # 评估脚本缺失时仍可只读统计
    FM = None

# 规则码 → 生命周期元数据（deprecated 先标不删；replaced_by 指向替代规则/机制）
RULES = {
    "R-PROTECTED": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-SHELL": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-PROTECTED": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-WRITE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-CMD": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-UNKNOWN": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PLAN-NOCMD": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-STATE-WRITE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-RECURSIVE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-DIR": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-WILDCARD": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-NOTARGET": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-ROOT": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-FS-PROTECTED": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-UNRESOLVED-TARGET": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GIT-PUSH": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GIT-REMOTE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GIT-REWRITE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GIT-PROTECTED": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-NET-NOAUTH": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PENDING-PROPOSED": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PROC-RECORD": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-PATCH-INPUT": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-DELEGATE-NOAUTH": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-NOEVENT": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-SESSION": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-NOSESSION": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-CRASH": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-STALE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-PLAN": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-NOSTATE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
    "R-GATE-BADSTATE": {"lifecycle": "active", "replaced_by": "", "available_until": ""},
}


def audit_sources(audit_dir: Path) -> list:
    """审计文件按旧→新：归档 audit-*.jsonl、audit.1.jsonl、当前 audit.jsonl。"""
    base = audit_dir
    return sorted(base.glob("audit-*.jsonl")) + [
        p for p in (base / "audit.1.jsonl", base / "audit.jsonl") if p.is_file()]


def read_jsonl(path: Path) -> tuple:
    recs, bad = [], 0
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    bad += 1
    except OSError:
        return [], -1
    return recs, bad


def load_audit(audit_dir: Path) -> dict:
    files = audit_sources(audit_dir)
    records, bad = [], 0
    for path in files:
        recs, b = read_jsonl(path)
        records.extend(recs)
        bad += max(b, 0)
    return {"files": [p.name for p in files], "records": records, "bad_lines": bad}


def load_feedback(events_dir: Path) -> dict:
    files = sorted(events_dir.glob("events-*.jsonl"))
    records, bad = [], 0
    for path in files:
        recs, b = read_jsonl(path)
        records.extend(recs)
        bad += max(b, 0)
    return {"files": [p.name for p in files], "records": records, "bad_lines": bad}


def build_report(audit_dir: Path, events_dir: Path) -> dict:
    audit = load_audit(audit_dir)
    feedback = load_feedback(events_dir)
    audit_denies = [r for r in audit["records"] if r.get("decision") == "deny"]
    fb_denies = [r for r in feedback["records"]
                 if r.get("kind") == "policy" and r.get("decision") == "deny"]
    audit_by_rule, fb_by_rule = {}, {}
    for rec in audit_denies:
        rule = str(rec.get("rule") or "")
        if rule:
            audit_by_rule[rule] = audit_by_rule.get(rule, 0) + 1
    for rec in fb_denies:
        rule = str(rec.get("rule") or "")
        if rule:
            fb_by_rule[rule] = fb_by_rule.get(rule, 0) + 1
    candidates = []
    if FM is not None:
        try:
            candidates = FM.scan_readonly_candidates(fb_denies).get("items", [])
        except Exception:
            candidates = []
    cand_by_rule = {}
    for item in candidates:
        rule = str(item.get("rule") or "")
        if rule:
            cand_by_rule[rule] = cand_by_rule.get(rule, 0) + 1
    known = set(RULES) | set(audit_by_rule) | set(fb_by_rule)
    rows = []
    for rule in sorted(known):
        a = audit_by_rule.get(rule, 0)
        f = fb_by_rule.get(rule, 0)
        c = cand_by_rule.get(rule, 0)
        meta = RULES.get(rule) or {"lifecycle": "active", "replaced_by": "", "available_until": ""}
        lifecycle = meta.get("lifecycle", "active")
        if lifecycle == "deprecated":
            advice = "已弃用：观察期后删除"
        elif a + f == 0:
            advice = "0 命中：候选降级观察，再删"
        elif c and f and c * 2 >= f:
            advice = "高误伤：候选放宽/去字样"
        else:
            advice = "保留"
        rows.append({"rule": rule, "audit_deny": a, "feedback_deny": f,
                     "readonly_candidates": c, "lifecycle": lifecycle,
                     "replaced_by": meta.get("replaced_by", ""),
                     "available_until": meta.get("available_until", ""),
                     "advice": advice})
    rows.sort(key=lambda r: (-(r["audit_deny"] + r["feedback_deny"]), r["rule"]))
    return {
        "audit": {"files": audit["files"], "records": len(audit["records"]),
                  "denies": len(audit_denies), "bad_lines": audit["bad_lines"]},
        "feedback": {"files": feedback["files"], "records": len(feedback["records"]),
                     "denies": len(fb_denies), "bad_lines": feedback["bad_lines"]},
        "readonly_candidates": len(candidates),
        "rows": rows,
    }


def render(report: dict) -> str:
    a, f = report["audit"], report["feedback"]
    lines = [
        "规则减法审计（只读；不改任何文件）",
        "数据源：audit %d 条记录（deny %d）；feedback %d 条事件（deny %d）；只读误拒候选 %d 条"
        % (a["records"], a["denies"], f["records"], f["denies"], report["readonly_candidates"]),
        "",
        "| 规则 | audit 拒绝 | feedback 拒绝 | 误拒候选 | 生命周期 | 建议 |",
        "| --- | ---: | ---: | ---: | --- | --- |",
    ]
    for r in report["rows"]:
        lines.append("| %s | %d | %d | %d | %s | %s |" % (
            r["rule"], r["audit_deny"], r["feedback_deny"], r["readonly_candidates"],
            r["lifecycle"], r["advice"]))
    zero = [r["rule"] for r in report["rows"] if r["advice"].startswith("0 命中")]
    hot = [r["rule"] for r in report["rows"] if r["advice"].startswith("高误伤")]
    lines += ["", "0 命中候选（先降级观察再删）：%s" % ("、".join(zero) if zero else "无"),
              "高误伤候选（放宽/去字样）：%s" % ("、".join(hot) if hot else "无")]
    return "\n".join(lines)


def main(argv: list = None) -> int:
    parser = argparse.ArgumentParser(description="规则减法审计（只读）")
    parser.add_argument("--audit-dir", default=str(DEFAULT_AUDIT_DIR))
    parser.add_argument("--events-dir", default="")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    audit_dir = Path(args.audit_dir)
    events_dir = Path(args.events_dir) if args.events_dir else audit_dir / "feedback"
    report = build_report(audit_dir, events_dir)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
