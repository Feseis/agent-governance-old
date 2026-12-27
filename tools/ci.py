#!/usr/bin/env python3
"""本地全量校验：测试、AGENTS.md 形态、打包哈希、个人信息扫描、临时安装验证。

用法：
  python tools/ci.py              # 全量校验
  python tools/ci.py --timings    # 同校验内容，额外打印每步耗时
退出码：0 全过 / 1 有不通过
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import temp_guard

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
MECHANISM_WORDS = ("末词", "末 token", "do 结尾", "以 do 结尾", "以独立 do",
                   "末尾加 do", "末尾加 /do")
MECHANISM_RE = re.compile(r"(?<![A-Za-z])/do(?![A-Za-z])")
SNAP_HEADER_PATH_RE = re.compile(r"(?i)[a-z]:[\\/]+|/(?:Users|home)/")
PERSONAL_PATH_RE = re.compile(
    r"(?i)[a-z]:[\\/]+users[\\/]|/(?:Users|home)/[A-Za-z0-9._-]+")
TEMPLATES = ("trae.json", "codex.json", "workbuddy.json", "pi.ts")


class CiError(Exception):
    pass


TIMINGS: list = []


def _record(label: str, start: float) -> None:
    TIMINGS.append((label, time.perf_counter() - start))


def timed(label: str, fn, *a, **kw):
    """记录一步耗时（--timings 打开时打印）。"""
    start = time.perf_counter()
    try:
        return fn(*a, **kw)
    finally:
        _record(label, start)


def print_timings(total: float) -> None:
    if not TIMINGS:
        return
    print("\n[ci] 耗时（--timings；顶层合计 %.1fs）" % total)
    for label, seconds in TIMINGS:
        print("  %6.1fs  %s" % (seconds, label))


def _env(extra: dict = None) -> dict:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if extra:
        env.update(extra)
    return env


def run(label: str, args: list, extra_env: dict = None) -> None:
    start = time.perf_counter()
    try:
        print("[ci] %s" % label)
        proc = subprocess.run(
            [PY] + [str(a) for a in args], cwd=str(ROOT),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=_env(extra_env), timeout=360)
        if proc.returncode != 0:
            if proc.stdout:
                print(proc.stdout.rstrip())
            if proc.stderr:
                print(proc.stderr.rstrip(), file=sys.stderr)
            raise CiError("%s 失败（退出码 %d）" % (label, proc.returncode))
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        print("  %s" % (lines[-1] if lines else "完成"))
    finally:
        _record("[ci] %s" % label, start)


def run_cmd(args: list, cwd: Path, extra_env: dict = None, timeout: int = 300):
    return subprocess.run([str(a) for a in args], cwd=str(cwd), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=_env(extra_env), timeout=timeout)


def sha12(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def check_agents() -> None:
    print("[ci] AGENTS.md 形态")
    sys.path.insert(0, str(ROOT / ".agov" / "hook"))
    try:
        import doctor                                       # noqa: E402
        issues = doctor.agents_issues(ROOT)
    finally:
        sys.path.pop(0)
    path = ROOT / "AGENTS.md"
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
        leak = [w for w in MECHANISM_WORDS if w in text]
        if MECHANISM_RE.search(text) and "/do" not in leak:
            leak.append("/do")
        if leak:
            issues.append("出现判定机制词：" + "、".join(leak))
    if issues:
        raise CiError("AGENTS.md 形态不通过：" + "；".join(issues))
    print("  通过")


def check_snapshot(pkg: Path) -> None:
    print("[ci] SNAPSHOT 哈希校验")
    snap = pkg / "assets" / "SNAPSHOT.txt"
    if not snap.exists():
        raise CiError("缺少 SNAPSHOT.txt")
    entries = []
    for line in snap.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-f]{12})\s+(.+)$", line)
        if m:
            entries.append((m.group(1), m.group(2).strip()))
    if not entries:
        raise CiError("SNAPSHOT.txt 没有文件条目")
    for digest, rel in entries:
        path = pkg / rel
        if not path.is_file():
            raise CiError("SNAPSHOT 指向的文件不存在：%s" % rel)
        if sha12(path) != digest:
            raise CiError("SNAPSHOT 哈希不一致：%s" % rel)
    actual = {p.relative_to(pkg).as_posix() for p in pkg.rglob("*") if p.is_file()}
    expected = {rel for _, rel in entries} | {"assets/SNAPSHOT.txt"}
    if actual != expected:
        raise CiError("产物文件清单不一致：多余 %s；缺少 %s" % (
            sorted(actual - expected), sorted(expected - actual)))
    print("  %d 个文件哈希一致" % len(entries))


def check_no_personal_paths(pkg: Path) -> None:
    print("[ci] 产物个人信息扫描")
    snap = pkg / "assets" / "SNAPSHOT.txt"
    for line in snap.read_text(encoding="utf-8").splitlines():
        if re.match(r"^[0-9a-f]{12}\s+(.+)$", line):
            continue
        if SNAP_HEADER_PATH_RE.search(line):
            raise CiError("SNAPSHOT 头部含本机路径：%s" % line)
    for path in sorted(pkg.rglob("*")):
        if not path.is_file() or path == snap:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hit = PERSONAL_PATH_RE.search(text)
        if hit:
            rel = path.relative_to(pkg).as_posix()
            raise CiError("产物含本机用户目录路径：%s（%s）" % (rel, hit.group(0)))
    print("  通过")


def check_source_no_personal_paths() -> None:
    print("[ci] 源码个人信息扫描")
    skip_dirs = {".git", ".screenshots", "__pycache__"}
    skip_prefixes = (
        ".agov/state",
        ".agov/docs/backup",
        "evaluation/pilot/workspaces",
        "evaluation/pilot/runs",
    )
    text_suffixes = {".md", ".py", ".json", ".sql", ".txt",
                     ".toml", ".yml", ".yaml", ".template"}
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if set(rel.parts[:-1]) & skip_dirs:
            continue
        rel_posix = rel.as_posix()
        if any(rel_posix == p or rel_posix.startswith(p + "/")
               for p in skip_prefixes):
            continue
        if rel.name.startswith(("AGENTS.md.bak-", "docs.db")):
            continue
        if path.suffix.lower() not in text_suffixes and rel.name != ".gitignore":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hit = PERSONAL_PATH_RE.search(text)
        if hit:
            raise CiError("源码含本机用户目录路径：%s（%s）" % (
                rel_posix, hit.group(0)))
    print("  通过")


def check_replay_audit() -> None:
    """回放 evaluation/corpus/deny-corpus.json（语料存在才运行）。"""
    corpus = ROOT / "evaluation" / "corpus" / "deny-corpus.json"
    if not corpus.is_file():
        print("[ci] 审计语料回放")
        print("  跳过（尚无 evaluation/corpus/deny-corpus.json）")
        return
    args = [ROOT / "evaluation" / "replay_audit.py", "--corpus", corpus]
    baseline = corpus.with_name("deny-baseline.json")
    if baseline.is_file():
        args += ["--baseline", baseline]
    try:
        run("审计语料回放", args)
    except CiError as exc:
        raise CiError("审计语料回放不通过（存在新增翻转）：%s" % exc)


def check_reachability(pkg: Path, target: Path) -> None:
    """复用临时安装，负例不改宿主配置，不额外执行目标命令。"""
    verify = runpy.run_path(str(pkg / "scripts" / "verify.py"))
    links = verify["local_links"]
    issues = verify["hook_issues"]
    fixture = target.parent / "worktree"
    fixture.mkdir()
    (fixture / ".git").write_text("gitdir: meta", encoding="utf-8")
    (fixture / "meta").mkdir()
    (fixture / "meta" / "commondir").write_text("..", encoding="utf-8")
    text = ("[手册](guide%20v1.md#example) [外链](https://example.org) [锚点](#intro)\n"
            "[跨仓库](../other/docs.md) `[示例](skip)`\n~~~\n[示例](skip)\n~~~")
    errors, skipped = links(fixture, text)
    if (verify["workspace_kind"](fixture) != "关联 worktree" or skipped != 2
            or len(errors) != 1 or "AGENTS.md:1" not in errors[0] or "guide%20v1.md" not in errors[0]):
        raise CiError("关联 worktree 失效链接定位异常：%s" % errors)
    (fixture / "guide v1.md").touch()
    if links(fixture, text)[0]:
        raise CiError("有效链接误报")
    if links(target, "[手册](.agov/hook/README.md) [脚本](.agov/docs/ai_doc.py)")[0]:
        raise CiError("安装目录内的文档与脚本应可达")
    for rel, field in ((".trae/hooks.json", "command"), (".codex/hooks.json", "commandWindows")):
        config = json.loads((target / rel).read_text(encoding="utf-8"))["hooks"]
        prompt, tool = config["UserPromptSubmit"], config["PreToolUse"]
        if not issues(target, {"UserPromptSubmit": tool, "PreToolUse": prompt}):
            raise CiError("%s 未识别两个事件的脚本错接" % rel)
        if field in prompt[0]["hooks"][0]:
            prompt[0]["hooks"][0][field] = "python scripts/missing.py"
            if "scripts/missing.py" not in " ".join(issues(target, config)):
                raise CiError("%s 未定位平台命令中缺失的脚本" % rel)
    path_issues = verify["path_issues"]
    abs_line = ('py -3 "C:' + '/' + 'Users' + '/' + 'demo'
                + '/agent-governance-installer/scripts/check_knowledge.py" --target .')
    abs_hits = path_issues(target, abs_line)
    if not abs_hits or "AGENTS.md:1" not in abs_hits[0] or "绝对路径" not in abs_hits[0]:
        raise CiError("未定位 AGENTS.md 命令中的本机绝对路径：%s" % abs_hits)
    missing_hits = path_issues(target, 'py -3 "scripts/missing.py" --target .')
    if not missing_hits or "不可达" not in missing_hits[0]:
        raise CiError("未定位 AGENTS.md 中不可达的脚本引用：%s" % missing_hits)
    if path_issues(target, 'py -3 "<agent-governance-installer>/scripts/check_knowledge.py" --target .'):
        raise CiError("占位写法 <agent-governance-installer> 被误报")
    if path_issues(target, 'py -3 .agov/scripts/check_knowledge.py --target . --strict'):
        raise CiError("目标仓库 .agov/scripts/ 内的校验脚本被误报为不可达")
    rel_line = 'py -3 "../agent-governance-installer/scripts/check_knowledge.py" --target .'
    if path_issues(target, rel_line):
        raise CiError("存在的相对安装包路径被误报")
    print("[ci] 关联 worktree 链接、事件错接、平台路径与绝对路径告警检查通过")


def _fill_agents_template(target: Path) -> Path:
    tpl = target / ".agov" / "AGENTS.md.template"
    text = re.sub(r"\{\{[^}]+\}\}", "demo", tpl.read_text(encoding="utf-8"))
    agents = target / "AGENTS.md"
    agents.write_text(text, encoding="utf-8")
    return agents


def _tick_todo(target: Path) -> Path:
    """模拟 AI 完成 TODO 后逐项勾选。"""
    todo = target / ".agov" / "TODO.md"
    todo.write_text(todo.read_text(encoding="utf-8").replace("- [ ]", "- [x]"), encoding="utf-8")
    return todo


def smoke_zipapp(pkg: Path, parent: Path) -> None:
    """单文件安装器（agov.pyz）：空仓库只多 .agov/ → AI 模拟接线 → finalize → 升级保留。"""
    print("[ci] 构建 agov.pyz 并冒烟")
    out = parent / "agov.pyz"
    proc = run_cmd([PY, ROOT / "tools" / "build_zipapp.py", "--source", str(pkg),
                    "--out", str(out)], ROOT, timeout=180)
    if proc.returncode != 0 or not out.is_file():
        raise CiError("agov.pyz 构建失败：%s" % (proc.stderr or proc.stdout))
    # 发布工作流不带 --source 直接构建：必须自带 SNAPSHOT.txt，否则安装后来源指纹缺失
    src_out = parent / "agov-from-source.pyz"
    proc_src = run_cmd([PY, ROOT / "tools" / "build_zipapp.py", "--out", str(src_out)],
                       ROOT, timeout=180)
    if proc_src.returncode != 0 or not src_out.is_file():
        raise CiError("agov.pyz（无 --source）构建失败：%s" % (proc_src.stderr or proc_src.stdout))
    with zipfile.ZipFile(src_out) as archive:
        if "assets/SNAPSHOT.txt" not in archive.namelist():
            raise CiError("agov.pyz（无 --source）缺少 assets/SNAPSHOT.txt")
    target = parent / "zipapp-target"
    target.mkdir(parents=True, exist_ok=True)
    first = run_cmd([PY, out, "--no-verify"], target)
    if first.returncode != 0:
        raise CiError("agov.pyz 全新安装失败：%s" % ((first.stdout or "") + (first.stderr or "")))
    entries = sorted(p.name for p in target.iterdir())
    if entries != [".agov"]:
        raise CiError("agov.pyz 新装应只新增 .agov/，实际根目录：%s" % entries)
    if (".agov/TODO.md" not in first.stdout or "看一眼 .agov" not in first.stdout
            or "并完成接入 do" not in first.stdout):
        raise CiError("agov.pyz 新装输出未指向 .agov/TODO.md 或缺少新固定指令：%s" % first.stdout)
    for rel in (".agov/hook/gate.py", ".agov/README.md", ".agov/TODO.md",
                ".agov/changelog/00-索引.md", ".agov/knowledge/agov-guide/00-索引.md",
                ".agov/.gitignore", ".agov/UPSTREAM.md", ".agov/INSTALL.md", ".agov/UPGRADE.md",
                ".agov/AGENTS-MIGRATION.md", ".agov/workflows/README.md",
                ".agov/scripts/finalize.py", ".agov/host/trae.json", ".agov/host/codex.json",
                ".agov/host/workbuddy.json", ".agov/host/pi.ts"):
        if not (target / rel).is_file():
            raise CiError("agov.pyz 未写入 %s" % rel)
    upstream_text = (target / ".agov" / "UPSTREAM.md").read_text(encoding="utf-8")
    if "<agent-governance-installer>" in upstream_text:
        raise CiError("agov.pyz 安装后 UPSTREAM.md 不应残留尖括号占位")
    if "agov.pyz" not in upstream_text:
        raise CiError("agov.pyz 安装后 UPSTREAM.md 应回填 agov.pyz 命令")
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    for comp_name in ("hook", "docs"):
        comp_source = ((record.get("components") or {}).get(comp_name) or {}).get("source") or ""
        if "SNAPSHOT.txt" not in comp_source:
            raise CiError("agov.pyz 安装后 %s 来源缺少 SNAPSHOT 指纹：%r" % (comp_name, comp_source))
    if not record.get("package_version") or not (record.get("setup") or {}).get("needs_setup"):
        raise CiError("新装 INSTALLATION.json 缺少 package_version 或 setup.needs_setup=true")
    upgrade_rec = record.get("upgrade") or {}
    if not upgrade_rec.get("seen_ids") or upgrade_rec.get("pending_ids"):
        raise CiError("新装 upgrade 记录异常：%r" % upgrade_rec)
    inst_verify = run_cmd([PY, target / ".agov" / "scripts" / "verify.py",
                           "--target", target, "--phase", "installer", "--skip-selftest"], target)
    if inst_verify.returncode != 0:
        raise CiError("安装阶段 verify 未通过：%s" % inst_verify.stdout)

    # 模拟下游 AI：建 AGENTS.md、写宿主配置、勾选 TODO、finalize 收尾
    agents_path = _fill_agents_template(target)
    wired = run_cmd([PY, ROOT / "skill" / "scripts" / "wire_hosts.py", "--target", target,
                     "--host", "trae,codex,pi,workbuddy",
                     "--templates", target / ".agov" / "host"], target)
    if wired.returncode != 0:
        raise CiError("模拟 AI 宿主接线失败：%s" % (wired.stdout + wired.stderr))
    prefinal = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if prefinal.returncode != 1 or "TODO" not in (prefinal.stdout or ""):
        raise CiError("TODO 未勾选时 finalize 应失败并提示 TODO：%s" % (prefinal.stdout + prefinal.stderr))
    _tick_todo(target)
    fin = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if fin.returncode != 0:
        raise CiError("finalize 未通过：%s" % (fin.stdout + fin.stderr))
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if (record.get("setup") or {}).get("phase") != "done":
        raise CiError("finalize 后 setup.phase 应为 done：%r" % record.get("setup"))
    if "已对齐，无需处理" not in (target / ".agov" / "UPSTREAM.md").read_text(encoding="utf-8"):
        raise CiError("finalize 未刷新 UPSTREAM.md 对齐状态")
    wired_hosts = {k: v for k, v in (record.get("hosts") or {}).items()
                   if (v or {}).get("configuration")}
    if not wired_hosts:
        raise CiError("finalize 后 INSTALLATION.json 未记录已接线宿主")
    for host_name, host_rec in wired_hosts.items():
        if not str(host_rec.get("trust") or "").startswith("配置一致"):
            raise CiError("finalize 后宿主 %s trust 应为配置一致：%r" % (host_name, host_rec))
    full = run_cmd([PY, target / ".agov" / "scripts" / "verify.py", "--target", target,
                    "--skip-selftest"], target)
    if full.returncode != 0:
        raise CiError("AI 接线后完整 verify 未通过：%s" % full.stdout)

    # 升级：模拟未托管 AGENTS.md + 项目自有 knowledge
    agents_path.write_text(agents_path.read_text(encoding="utf-8").replace(
        "<!-- agov:managed -->", "<!-- legacy project -->"), encoding="utf-8")
    know = target / ".agov" / "knowledge" / "mykb"
    know.mkdir(parents=True, exist_ok=True)
    (know / "00-索引.md").write_text("keep\n", encoding="utf-8")
    hooks_before = (target / ".codex" / "hooks.json").read_bytes()
    again = run_cmd([PY, out, "--no-verify"], target)
    if again.returncode != 0 or "agov 待升级" not in again.stdout or "并完成升级 do" not in again.stdout:
        raise CiError("agov.pyz 重跑未走升级路径：%s" % (again.stdout + again.stderr))
    if "<!-- legacy project -->" not in agents_path.read_text(encoding="utf-8"):
        raise CiError("agov.pyz 升级覆盖了 AGENTS.md 原文")
    if not (know / "00-索引.md").is_file():
        raise CiError("agov.pyz 升级丢失了 .agov/knowledge")
    if (target / ".codex" / "hooks.json").read_bytes() != hooks_before:
        raise CiError("agov.pyz 重跑不应改动已有宿主配置")
    todo = target / ".agov" / "TODO.md"
    if not todo.is_file() or "## 1 本次更新动作" not in todo.read_text(encoding="utf-8"):
        raise CiError("升级未生成 .agov/TODO.md")
    if "未托管" not in todo.read_text(encoding="utf-8"):
        raise CiError(".agov/TODO.md 未列出未托管 AGENTS.md 待办")
    # 迁移完成（补回托管标记）后先不勾 TODO：finalize 应失败；勾选后通过
    agents_path.write_text(agents_path.read_text(encoding="utf-8").replace(
        "<!-- legacy project -->", "<!-- agov:managed -->"), encoding="utf-8")
    blocked = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if blocked.returncode != 1:
        raise CiError("TODO 未勾选时 finalize 应返回 1：%s" % (blocked.stdout + blocked.stderr))
    _tick_todo(target)
    done = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if done.returncode != 0:
        raise CiError("迁移后 finalize 失败：%s" % (done.stdout + done.stderr))
    up_text = (target / ".agov" / "UPSTREAM.md").read_text(encoding="utf-8")
    if "已对齐，无需处理" not in up_text or "下游 AI 必做" in up_text:
        raise CiError("迁移后 finalize 未刷新 UPSTREAM.md 待办")
    print("  通过（新装只写 .agov/ + AI 模拟接线 + 升级保留 knowledge/AGENTS.md）")


def _find_posix_bash():
    """查找可用的 POSIX bash；Windows 上排除 System32 的 WSL 启动器并做可执行自检。"""
    candidates = []
    found = shutil.which("bash")
    if found:
        candidates.append(found)
    git = shutil.which("git")
    if git:
        gp = Path(git).resolve()
        for cand in (gp.parent.parent / "bin" / "bash.exe",
                     gp.parent.parent / "usr" / "bin" / "bash.exe",
                     gp.parent / "bin" / "bash.exe",
                     gp.parent / "usr" / "bin" / "bash.exe"):
            if cand.is_file():
                candidates.append(str(cand))
    if os.name == "nt":
        for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env_name)
            if base:
                for rel in ("Git/bin/bash.exe", "Git/usr/bin/bash.exe"):
                    cand = Path(base) / rel
                    if cand.is_file():
                        candidates.append(str(cand))
    seen = set()
    for cand in candidates:
        try:
            resolved = Path(cand).resolve()
        except OSError:
            resolved = Path(cand)
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        if os.name == "nt":
            if (resolved.name.lower() == "bash.exe"
                    and resolved.parent.name.lower() == "system32"):
                continue
        try:
            proc = subprocess.run(
                [cand, "-c", "printf agov-posix-ok"], capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0 and "agov-posix-ok" in (proc.stdout or ""):
            return cand
    return None


def probe_template_exit_guards(templates: Path, parent: Path) -> None:
    """T-030 回归断言：模板在 hook 脚本/解释器缺失时返回退出码 2；WorkBuddy 非受治理仓库仍放行。"""
    codex = json.loads((templates / "codex.json").read_text(encoding="utf-8"))["hooks"]
    wb = json.loads((templates / "workbuddy.json").read_text(encoding="utf-8"))["hooks"]
    posix_cmd = codex["UserPromptSubmit"][0]["hooks"][0]["command"]
    ps_cmd = codex["PreToolUse"][0]["hooks"][0]["commandWindows"]
    wb_cmd = wb["UserPromptSubmit"][0]["hooks"][0]["command"]
    empty = parent / "probe-empty"
    governed = parent / "probe-governed"
    nobin = parent / "probe-nobin"
    for path in (empty, governed):
        path.mkdir(parents=True, exist_ok=True)
    (governed / ".agov" / "hook").mkdir(parents=True, exist_ok=True)
    (governed / ".agov" / "hook" / "mode.py").write_text("print('probe')\n", encoding="utf-8")

    def fail(label, rc, out):
        raise CiError("T-030 模板退出码断言失败（%s）：实际 %d，输出 %s" % (
            label, rc, (out or "").strip()[-160:]))

    bash = _find_posix_bash()
    if bash:
        def run_bash(cmd, cwd, path_value=None):
            env = dict(os.environ)
            env.pop("CODEBUDDY_PROJECT_DIR", None)
            if path_value is not None:
                env["PATH"] = path_value
            proc = subprocess.run([bash, "-c", cmd], cwd=str(cwd), env=env,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=60)
            return proc.returncode, (proc.stderr or proc.stdout)

        rc, out = run_bash(posix_cmd, empty)
        if rc != 2:
            fail("Codex POSIX 缺 hook 脚本", rc, out)
        rc, out = run_bash(posix_cmd, governed, str(nobin))
        if rc != 2:
            fail("Codex POSIX 缺解释器", rc, out)
        rc, out = run_bash(wb_cmd, empty)
        if rc != 0:
            fail("WorkBuddy 非受治理仓库应放行", rc, out)
        rc, out = run_bash(wb_cmd, governed, str(nobin))
        if rc != 2:
            fail("WorkBuddy 缺解释器", rc, out)
    elif os.name == "nt":
        print("  [skip] 未找到可用 POSIX bash（已排除 WSL bash.exe），跳过 T-030 POSIX 模板探针")
    else:
        raise CiError("未找到 POSIX bash，无法执行 T-030 POSIX 模板探针")

    ps_exe = shutil.which("powershell") if os.name == "nt" else None
    if not ps_exe and os.name == "nt":
        candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
            "System32/WindowsPowerShell/v1.0/powershell.exe")
        ps_exe = str(candidate) if candidate.is_file() else None
    if ps_exe:
        def run_ps(cwd, path_value=None):
            env = dict(os.environ, AGOV_PROBE_CMD=ps_cmd)
            if path_value is not None:
                env["PATH"] = path_value
            proc = subprocess.run(
                [ps_exe, "-NoProfile", "-NonInteractive", "-Command",
                 "& ([scriptblock]::Create($env:AGOV_PROBE_CMD))"],
                cwd=str(cwd), env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=60)
            return proc.returncode, (proc.stderr or proc.stdout)

        rc, out = run_ps(empty)
        if rc != 2:
            fail("Codex PowerShell 缺 hook 脚本", rc, out)
        sysroot = os.environ.get("SystemRoot", r"C:\Windows")
        restricted = r"%s\System32;%s\System32\WindowsPowerShell\v1.0" % (sysroot, sysroot)
        rc, out = run_ps(governed, restricted)
        if rc != 2:
            raise CiError("T-030 模板退出码断言跳过或失败（Codex PowerShell 缺解释器）："
                          "实际 %d，输出 %s" % (rc, (out or "").strip()[-160:]))


def smoke_install(pkg: Path, parent: Path) -> None:
    target = parent / "target"
    target.mkdir(parents=True, exist_ok=True)
    wb_path = Path(os.environ["WORKBUDDY_CONFIG_DIR"]) / "settings.json"
    wb_path.parent.mkdir(parents=True, exist_ok=True)
    wb_original = {"theme": "keep-me", "sandbox": {"allowUnsandboxedCommands": False}}
    wb_path.write_text(json.dumps(wb_original, ensure_ascii=False), encoding="utf-8")

    # 1) 安装器只写 .agov/：根目录零新增
    run("安装到临时空目录", [pkg / "scripts" / "install.py", "--target", target, "--no-verify"])
    entries = sorted(p.name for p in target.iterdir())
    if entries != [".agov"]:
        raise CiError("安装器应只新增 .agov/，实际根目录：%s" % entries)
    for rel in (".agov/README.md", ".agov/TODO.md", ".agov/.gitignore", ".agov/UPSTREAM.md",
                ".agov/changelog/00-索引.md", ".agov/knowledge/agov-guide/00-索引.md",
                ".agov/INSTALL.md", ".agov/UPGRADE.md", ".agov/AGENTS-MIGRATION.md",
                ".agov/workflows/README.md", ".agov/AGENTS.md.template",
                ".agov/host/trae.json", ".agov/host/codex.json",
                ".agov/host/workbuddy.json", ".agov/host/pi.ts"):
        if not (target / rel).is_file():
            raise CiError("安装未写入 %s" % rel)
    scripts_dir = target / ".agov" / "scripts"
    for name in ("_paths.py", "_installation.py", "verify.py",
                 "check_knowledge.py", "check_all.py", "finalize.py"):
        if not (scripts_dir / name).is_file():
            raise CiError("安装未把脚本复制到 .agov/scripts/：缺少 %s" % name)
    upstream = target / ".agov" / "UPSTREAM.md"
    up_text = upstream.read_text(encoding="utf-8")
    if "上游" not in up_text or "下游" not in up_text or "{{" in up_text:
        raise CiError(".agov/UPSTREAM.md 内容不完整或残留占位符")
    bad_bits = ("C:" + "/", "C:" + "\\", "/" + "Users/", "/" + "home/")
    if any(bit in up_text for bit in bad_bits):
        raise CiError(".agov/UPSTREAM.md 含本机绝对路径")
    if "<agent-governance-installer>" in up_text or "../agent-governance-installer" not in up_text:
        raise CiError(".agov/UPSTREAM.md 未回填技能包相对路径")
    if "INSTALL.md" not in up_text or "UPGRADE.md" not in up_text:
        raise CiError(".agov/UPSTREAM.md 未给出三份手册的先读顺序")
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if not record.get("package_version") or not (record.get("setup") or {}).get("needs_setup"):
        raise CiError("新装 INSTALLATION.json 缺少 package_version 或 setup.needs_setup=true")
    run("安装阶段 verify（只查 .agov/）",
        [target / ".agov" / "scripts" / "verify.py", "--target", target,
         "--phase", "installer", "--skip-selftest"])

    # 2) 模拟下游 AI：AGENTS.md、宿主接线（模板在 .agov/host/）、finalize
    agents = _fill_agents_template(target)
    text = agents.read_text(encoding="utf-8")
    if "<!-- agov:managed -->" not in text:
        raise CiError("新装 AGENTS.md 模板缺少托管标记")
    if (".agov/scripts/check_knowledge.py" not in text):
        raise CiError("AGENTS.md 命令表未指向随安装入库的 .agov/scripts/ 校验脚本")
    templates = target / ".agov" / "host"
    run("模拟 AI 宿主接线（.agov/host 模板）",
        [ROOT / "skill" / "scripts" / "wire_hosts.py", "--target", target,
         "--host", "trae,codex,pi,workbuddy", "--templates", templates])
    if not (target / ".pi" / "extensions" / "agent-governance.ts").is_file():
        raise CiError("宿主接线未写入 pi 扩展 .pi/extensions/agent-governance.ts")
    if (target / ".codebuddy").exists():
        raise CiError("WorkBuddy 配置不应写进目标仓库 .codebuddy/")
    wb_initial = json.loads(wb_path.read_text(encoding="utf-8"))
    if (wb_initial.get("theme") != "keep-me"
            or wb_initial.get("sandbox") != wb_original["sandbox"]):
        raise CiError("WorkBuddy 用户级 settings.json 未保留原有设置键")
    if not list(wb_path.parent.glob("settings.json.bak-*")):
        raise CiError("WorkBuddy 用户级 settings.json 首次写入未备份原文件")
    for path in (".codex/hooks.json", ".trae/hooks.json"):
        hooks = json.loads((target / path).read_text(encoding="utf-8"))["hooks"]
        for event, groups in hooks.items():
            for entry in groups[0].get("hooks", []):
                for field in ("command", "commandWindows"):
                    cmd = entry.get(field)
                    if not isinstance(cmd, str):
                        continue
                    if "exit 2" not in cmd or "agent-governance requires Python 3.9+ on PATH" in cmd:
                        raise CiError("%s %s.%s 缺少脚本/解释器缺失退出码 2 兜底" % (path, event, field))
    probe_template_exit_guards(templates, parent)
    prefinal = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if prefinal.returncode != 1 or "TODO" not in (prefinal.stdout or ""):
        raise CiError("TODO 未勾选时 finalize 应失败并提示 TODO：%s" % (prefinal.stdout + prefinal.stderr))
    _tick_todo(target)
    fin = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if fin.returncode != 0:
        raise CiError("finalize 未通过：%s" % (fin.stdout + fin.stderr))
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if (record.get("setup") or {}).get("phase") != "done":
        raise CiError("finalize 后 setup.phase 应为 done：%r" % record.get("setup"))
    if "已对齐，无需处理" not in upstream.read_text(encoding="utf-8"):
        raise CiError("finalize 未刷新 UPSTREAM.md 对齐状态")

    # 3) AI 接线后完整验收
    check_reachability(pkg, target)
    run("完整 verify（AI 接线后）",
        [target / ".agov" / "scripts" / "verify.py", "--target", target, "--skip-selftest"])
    run("统一校验入口（目标仓库 .agov/scripts）",
        [target / ".agov" / "scripts" / "check_all.py", "--target", target])

    # 4) 同版本重跑：幂等，setup 保持 done，不动 AGENTS.md 与宿主配置
    agents_bytes = agents.read_bytes()
    codex_bytes = (target / ".codex" / "hooks.json").read_bytes()
    up_bytes = upstream.read_bytes()
    run("同版本重跑（幂等）",
        [pkg / "scripts" / "install.py", "--target", target, "--no-verify"])
    if agents.read_bytes() != agents_bytes or (target / ".codex" / "hooks.json").read_bytes() != codex_bytes:
        raise CiError("同版本重跑改动了 AGENTS.md 或宿主配置")
    if upstream.read_bytes() != up_bytes:
        raise CiError("同版本重跑改变了 .agov/UPSTREAM.md")
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if (record.get("setup") or {}).get("needs_setup"):
        raise CiError("同版本重跑后 setup.needs_setup 应为 false：%r" % record.get("setup"))

    # 5) 未托管 AGENTS.md 升级待办
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "<!-- agov:managed -->", "<!-- custom project -->"), encoding="utf-8")
    know = target / ".agov" / "knowledge" / "mykb"
    know.mkdir(parents=True, exist_ok=True)
    (know / "00-索引.md").write_text("keep\n", encoding="utf-8")
    run("重跑（未托管 AGENTS.md）",
        [pkg / "scripts" / "install.py", "--target", target, "--no-verify"])
    if "<!-- custom project -->" not in agents.read_text(encoding="utf-8"):
        raise CiError("重跑覆盖了自定义 AGENTS.md 原文")
    if not (know / "00-索引.md").is_file():
        raise CiError("升级丢失了 .agov/knowledge")
    todo = target / ".agov" / "TODO.md"
    if not todo.is_file() or "未托管" not in todo.read_text(encoding="utf-8"):
        raise CiError(".agov/TODO.md 未列出未托管 AGENTS.md 待办")
    record = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if not (record.get("setup") or {}).get("needs_setup"):
        raise CiError("未托管 AGENTS.md 时 setup.needs_setup 应为 true")
    if (record.get("upgrade") or {}).get("pending_ids"):
        raise CiError("同版本未托管重跑不应产生新增发布待办：%r" % record.get("upgrade"))
    # 补回托管标记后先不勾 TODO：finalize 应失败；勾选后收尾通过
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "<!-- custom project -->", "<!-- agov:managed -->"), encoding="utf-8")
    blocked = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if blocked.returncode != 1:
        raise CiError("TODO 未勾选时 finalize 应返回 1：%s" % (blocked.stdout + blocked.stderr))
    _tick_todo(target)
    fin = run_cmd([PY, target / ".agov" / "scripts" / "finalize.py", "--target", target], target)
    if fin.returncode != 0:
        raise CiError("迁移后 finalize 未通过：%s" % (fin.stdout + fin.stderr))
    if "已对齐，无需处理" not in upstream.read_text(encoding="utf-8"):
        raise CiError("迁移后 finalize 未刷新 UPSTREAM.md 待办")

    # 6) 宿主接线工具兼容旧命令（原 install.py --host 行为移入 wire_hosts.py）
    wb = json.loads(wb_path.read_text(encoding="utf-8"))
    wb_hooks = wb.get("hooks", {})
    custom = {"type": "command", "command": "echo custom-hook"}
    wb["hooks"]["Stop"] = [{"hooks": [custom]}]
    wb_hooks["PreToolUse"][0]["hooks"].append(custom)
    wb_expected = json.loads(json.dumps(wb, ensure_ascii=False))
    for event in ("UserPromptSubmit", "PreToolUse"):
        wb_hooks[event][0]["hooks"][0]["timeout"] = 10
    wb_hooks["PreToolUse"][0]["hooks"][0]["command"] = "AGENT_KIT_HOST=1 py -3 agent/hook/gate.py"
    wb_path.write_text(json.dumps(wb, ensure_ascii=False), encoding="utf-8")
    wire_wb = [ROOT / "skill" / "scripts" / "wire_hosts.py", "--target", target,
               "--host", "workbuddy", "--templates", templates]
    run("wire_hosts 原位升级旧 WorkBuddy 接线", wire_wb)
    if json.loads(wb_path.read_bytes()) != wb_expected:
        raise CiError("WorkBuddy 接线升级结果异常、timeout 未同步或未保留其他设置/自定义 hook")
    run("wire_hosts 重复执行 WorkBuddy 升级", wire_wb)
    if wb_path.read_bytes() != wb_expected and json.loads(wb_path.read_bytes()) != wb_expected:
        raise CiError("重复升级修改了 WorkBuddy 接线")
    hooks_path = target / ".codex" / "hooks.json"
    installed = json.loads(hooks_path.read_text(encoding="utf-8"))
    legacy = {
        "UserPromptSubmit": "AGENT_KIT_HOST=1 py -3 agent/hook/mode.py set --stdin-json",
        "PreToolUse": "$env:AGENT_KIT_HOST='1'; py -3 agent/hook/gate.py",
    }
    for event in legacy:
        installed["hooks"][event][0]["hooks"].append(custom)
    expected = json.loads(json.dumps(installed, ensure_ascii=False))
    for event, command in legacy.items():
        entry = installed["hooks"][event][0]["hooks"][0]
        entry["command"] = command
        entry["timeout"] = 10
        del entry["commandWindows"]
    hooks_path.write_text(json.dumps(installed), encoding="utf-8")
    wire_codex = [ROOT / "skill" / "scripts" / "wire_hosts.py", "--target", target,
                  "--host", "codex", "--templates", templates]
    run("wire_hosts 原位升级旧 Codex 接线", wire_codex)
    upgraded = hooks_path.read_bytes()
    if json.loads(upgraded) != expected:
        raise CiError("Codex 接线升级结果异常、timeout 未同步或未保留自定义 hook")
    run("wire_hosts 重复执行 Codex 升级", wire_codex)
    if hooks_path.read_bytes() != upgraded:
        raise CiError("重复升级修改了 Codex 接线")

    # 7) --only docs 维护路径：补回 UPSTREAM、保留 hook 来源、不写宿主配置
    upstream.unlink()
    run("只更新 docs 组件（补回接入清单）",
        [pkg / "scripts" / "install.py", "--target", target, "--only", "docs",
         "--force", "--host", "none", "--no-verify"])
    if not upstream.is_file():
        raise CiError("--only 升级未生成 .agov/UPSTREAM.md")
    inventory = json.loads((target / ".agov" / "INSTALLATION.json").read_text(encoding="utf-8"))
    if not inventory["components"]["hook"]["source"] or inventory["components"]["hook"]["result"] != "本次未选择":
        raise CiError("仅升级 docs 丢失既有 hook 的来源")
    if inventory["hosts"]["codex"]["result"] != "本次未操作":
        raise CiError("仅升级 docs 不应写宿主配置")
    run("组件实装复核", [pkg / "scripts" / "verify.py", "--target", target, "--inventory"])
    smoke_install_recovery(pkg, parent)


def smoke_install_recovery(pkg: Path, parent: Path):
    """真实文件中断后复验，分别覆盖同计划重试、冲突拒绝和回滚。"""
    library = runpy.run_path(str(pkg / "scripts" / "_installation.py"))
    publication = library["Publication"]
    journal = library["JOURNAL"]
    scope = publication._apply_locked.__globals__
    basename = Path(".agov/UPSTREAM.md")
    second = Path(".agov/INSTALLATION.json")
    identity = {"package": "fixture"}
    replace = scope["replace"]

    def interrupt(path, data):
        if path.name == second.name:
            raise OSError("模拟第二个文件写入失败")
        return replace(path, data)

    for action in ("resume", "rollback"):
        target = parent / action
        (target / ".agov").mkdir(parents=True)
        (target / basename).write_bytes(b"original")
        install = publication(target)
        install.put(basename, b"updated")
        install.put(second, b"new")
        scope["replace"] = interrupt
        try:
            install.apply(identity)
        except OSError:
            pass
        else:
            raise CiError("未触发安装中断")
        finally:
            scope["replace"] = replace
        if not (target / journal).is_file() or (target / basename).read_bytes() != b"updated":
            raise CiError("中断后未保存实际安装进度")
        (target / basename).write_bytes(b"user change")
        retry = publication(target)
        retry.put(second, b"new")
        try:
            retry.apply(identity)
        except ValueError:
            pass
        else:
            raise CiError("中断后覆盖了用户修改")
        (target / basename).write_bytes(b"updated")
        if action == "resume":
            retry.apply(identity)
            expected = b"updated"
        else:
            retry.rollback()
            expected = b"original"
        if (target / journal).exists() or (target / basename).read_bytes() != expected:
            raise CiError("恢复计划结果异常：" + action)
    print("[ci] 组件安装中断、重试、回滚")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timings", action="store_true",
                        help="打印每步耗时（排障/优化用；不改变校验内容）")
    args = parser.parse_args()
    tmp_root = None
    started = time.perf_counter()
    temp_before = temp_guard.snapshot()
    rc = 0
    try:
        run("hook 自检", [ROOT / ".agov" / "hook" / "selftest.py"])
        run("文档自检", [ROOT / ".agov" / "docs" / "selftest_docs.py"])
        timed("AGENTS.md 形态", check_agents)
        run("发布收尾脚本自检", [ROOT / "tools" / "release.py", "--help"])
        run("发布收尾脚本预演", [ROOT / "tools" / "release.py", "--dry-run",
                              "--skip-checks", "--skip-package"])
        run("文档协议一致性", [ROOT / "tools" / "check_consistency.py"])
        run("标识页与规则同源", [ROOT / "tools" / "build_whatis.py", "--check"])
        timed("个人信息扫描", check_source_no_personal_paths)
        if (ROOT / ".agov" / "docs" / "docs.db").exists():
            run("文档库校验", [ROOT / ".agov" / "docs" / "ai_doc.py", "check", "--verify"])
        else:
            print("[ci] 文档库校验")
            print("  跳过（尚无 docs.db）")
        run("知识库校验", [ROOT / "skill" / "scripts" / "check_knowledge.py",
                          "--target", ROOT, "--strict"])
        timed("审计语料回放", check_replay_audit)

        tmp_root = Path(tempfile.mkdtemp(prefix="agkit-ci-"))
        # WorkBuddy 写用户级 settings.json：临时安装必须重定向到隔离目录，不能碰本机真实配置。
        os.environ["WORKBUDDY_CONFIG_DIR"] = str(tmp_root / "workbuddy-home")
        pkg = tmp_root / "agent-governance-installer"
        # ci 开头已跑过 hook selftest，打包步骤不再重复跑同一套自检。
        run("打包", [ROOT / "tools" / "package.py", "--to", pkg, "--skip-selftest"])
        timed("SNAPSHOT 哈希校验", check_snapshot, pkg)
        timed("产物个人信息扫描", check_no_personal_paths, pkg)
        timed("agov.pyz 冒烟", smoke_zipapp, pkg, tmp_root)
        timed("临时安装冒烟", smoke_install, pkg, tmp_root)
        print("\n全部通过")
    except (CiError, subprocess.CalledProcessError) as exc:
        print("\n失败：%s" % exc, file=sys.stderr)
        rc = 1
    finally:
        if args.timings:
            print_timings(time.perf_counter() - started)
        if tmp_root and tmp_root.exists():
            if not temp_guard.remove_tree(tmp_root):
                print("[ci] 临时目录清理失败：%s" % tmp_root, file=sys.stderr)
                rc = rc or 1
        leaks = temp_guard.new_entries(temp_before)
        if leaks:
            print("[ci] 临时目录守卫失败：本次运行新增残留 %d 项：%s" % (
                len(leaks), "、".join(leaks[:10])), file=sys.stderr)
            rc = rc or 1
        elif not args.timings:
            print("[ci] 临时目录守卫通过：登记前缀零新增")
    return rc


if __name__ == "__main__":
    sys.exit(main())
