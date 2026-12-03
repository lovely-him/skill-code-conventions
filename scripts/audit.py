#!/usr/bin/env python3
"""按 CONVENTIONS.md 审代码。

脚本能判的当场判（project: / skill:），判不了的列成清单交给 AI（ai）。
两段式：

    audit.py scan      → .audit/scan.json（脚本结论 + 待 AI 判定的规则）
    [AI 按 references/format.md 判定，把结论写进 .audit/ai.json]
    audit.py report    → .audit/report.json + .audit/report.md（合并后的最终报告）
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import conventions  # noqa: E402
from checks import CHECKS  # noqa: E402

OUTPUT_DIR = ".audit"
SCAN_NAME = "scan.json"
AI_NAME = "ai.json"
REPORT_NAME = "report.json"
REPORT_MD = "report.md"

FINDING_FIELDS = ("file", "line", "evidence", "hint")
# 按后缀挑解释器；表外后缀要求脚本自己可执行、带 shebang
RUNNERS = {".py": [sys.executable], ".mjs": ["node"], ".js": ["node"], ".sh": ["bash"]}


def _output_dir(root):
    path = Path(root) / OUTPUT_DIR
    path.mkdir(exist_ok=True)
    return path


def _runner(script):
    prefix = RUNNERS.get(script.suffix)
    if prefix is None:
        if not os.access(script, os.X_OK):
            raise RuntimeError(f"{script.name} 后缀不在 {sorted(RUNNERS)} 里，也不可执行")
        prefix = [str(script)]
    return prefix


def _run_project(target, root):
    """project: 脚本的契约：`<脚本> --json <root>`，stdout 回 {"findings": [...]}。"""
    script = Path(root) / target
    proc = subprocess.run(
        _runner(script) + [str(script), "--json", str(root)],
        capture_output=True,
        text=True,
        cwd=str(root),
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"退出码 {proc.returncode}")
    payload = json.loads(proc.stdout or "{}")
    return payload.get("findings", [])


def _normalize(by_id, fallback, raw):
    rule_id = raw.get("rule") or (fallback.id if fallback is not None else None)
    rule = by_id.get(rule_id)
    if rule is None:
        raise RuntimeError(f"检查结果报了不存在的编号 {rule_id}")
    missing = [name for name in FINDING_FIELDS if name not in raw]
    if missing:
        raise RuntimeError(f"{rule.id} 的检查结果缺字段 {missing}")
    return {
        "rule": rule.id,
        "title": rule.title,
        "source": "script" if rule.kind != "ai" else "ai",
        "kind": raw.get("kind") or ("mechanical" if rule.kind != "ai" else "judgment"),
        "blocking": rule.blocking,
        "file": raw["file"],
        "line": int(raw["line"]),
        "evidence": str(raw["evidence"]),
        "hint": str(raw["hint"]),
    }


def _dispatch(rule, root):
    if rule.kind == "project":
        return _run_project(rule.target, root)
    if rule.kind == "skill":
        return CHECKS[rule.target](Path(root))
    raise RuntimeError(f"{rule.id} 是 ai 规则，不该进调度")


def scan(root):
    path = conventions.find(root)
    loaded = conventions.load(path)
    problems = conventions.check_targets(loaded, root, CHECKS)
    if problems:
        raise conventions.ConventionError("\n".join(problems))

    owners = {}
    for rule in loaded.rules:
        if rule.blocking:
            owners.setdefault((rule.kind, rule.target), []).append(rule)

    raw_by_target = {}
    for key, rules in owners.items():
        probe = rules[0]
        try:
            items = _dispatch(probe, root)
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"{probe.id} 的检查跑不起来：{exc}") from exc
        if len(rules) > 1 and any("rule" not in item for item in items):
            raise RuntimeError(
                f"{key[1]} 同时服务 {len(rules)} 条规则，它的检查结果必须带 rule 字段"
            )
        raw_by_target[key] = items

    findings = []
    pending = []
    coverage = {"script": 0, "ai": 0}
    by_id = {rule.id: rule for rule in loaded.rules}
    for rule in loaded.rules:
        coverage["script" if rule.blocking else "ai"] += 1
        if rule.kind == "ai":
            pending.append(rule.describe())
            continue
        for item in raw_by_target[(rule.kind, rule.target)]:
            if item.get("rule", rule.id) != rule.id:
                continue
            findings.append(_normalize(by_id, rule, item))

    payload = {
        "project": loaded.meta.get("project") or Path(root).resolve().name,
        "scope": "全仓库",
        "coverage": coverage,
        "findings": findings,
        "pending_ai": pending,
    }
    target = _output_dir(root) / SCAN_NAME
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"脚本判定 {len(findings)} 条，待 AI 判定 {len(pending)} 条 → {target}")
    for item in pending:
        print(f"  待判 {item['rule']} · {item['title']}")
    return 0


def _load_ai(root):
    path = Path(root) / OUTPUT_DIR / AI_NAME
    if not path.is_file():
        return [], []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"{path} 应形如 {{\"judged\": [...], \"findings\": [...]}}")
    return payload.get("judged", []), payload.get("findings", [])


def _sorted(findings):
    return sorted(findings, key=lambda item: (item["kind"], item["rule"], item["file"], item["line"]))


def _cell(text):
    """表格单元格：代码原文里的竖线和换行会把表格撑散。"""
    return str(text).replace("|", "\\|").replace("\n", " ")


def _render_markdown(payload):
    findings = payload["findings"]
    mechanical = [item for item in findings if item["kind"] == "mechanical"]
    judgment = [item for item in findings if item["kind"] == "judgment"]
    coverage = payload["coverage"]

    lines = [
        f"# 规范审查 · {payload['project']} · {payload['scope']}",
        "",
        f"共 {len(findings)} 条：机械可改 {len(mechanical)} 条 / 需要决策 {len(judgment)} 条",
        "",
        f"## 一、机械可改（{len(mechanical)}）",
        "",
    ]
    if mechanical:
        lines += ["| 编号 | 位置 | 证据 | 怎么改 |", "| --- | --- | --- | --- |"]
        for item in mechanical:
            lines.append(
                f"| {item['rule']} | {_cell(item['file'])}:{item['line']} "
                f"| {_cell(item['evidence'])} | {_cell(item['hint'])} |"
            )
    else:
        lines.append("（无）")

    lines += ["", f"## 二、需要决策（{len(judgment)}）", ""]
    if judgment:
        for item in judgment:
            lines += [
                f"### {item['rule']} · {item['title']}",
                f"- 位置：`{item['file']}:{item['line']}`",
                f"- 证据：{item['evidence']}",
                f"- 待定：{item['hint']}",
                "",
            ]
    else:
        lines.append("（无）")

    lines += [
        "",
        "## 三、覆盖情况",
        "",
        f"- 已脚本化：{coverage['script']} 条",
        f"- 靠 AI 兜：{coverage['ai']} 条，已判 {len(payload['judged'])} 条",
    ]
    if payload["judged_clean"]:
        lines.append(f"- 判过、无发现：{'、'.join(payload['judged_clean'])}")
    lines.append("")
    return "\n".join(lines)


def report(root):
    path = Path(root) / OUTPUT_DIR / SCAN_NAME
    if not path.is_file():
        raise RuntimeError(f"先跑 scan：{path} 不存在")
    payload = json.loads(path.read_text(encoding="utf-8"))
    pending_ids = {item["rule"] for item in payload.pop("pending_ai", [])}

    loaded = conventions.load(conventions.find(root))
    by_id = {rule.id: rule for rule in loaded.rules}

    judged, ai_raw = _load_ai(root)
    unknown = set(judged) - pending_ids
    if unknown:
        raise RuntimeError(f"ai.json 里判了不属于 ai 的规则：{sorted(unknown)}")

    judged_ids = set(judged)
    judged_findings = []
    for item in ai_raw:
        rule = by_id.get(item.get("rule"))
        if rule is None:
            raise RuntimeError(f"ai.json 里用了不存在的编号 {item.get('rule')}")
        if rule.blocking:
            raise RuntimeError(f"{rule.id} 是脚本规则，判定权不在 AI，别往 ai.json 里塞")
        judged_ids.add(rule.id)
        judged_findings.append(_normalize(by_id, None, item))

    missing = pending_ids - judged_ids
    if missing:
        raise RuntimeError(f"这些 ai 规则还没判：{sorted(missing)}")

    payload["findings"] = _sorted(payload["findings"] + judged_findings)
    payload["judged"] = sorted(judged_ids)
    payload["judged_clean"] = sorted(pending_ids - {item["rule"] for item in judged_findings})

    out = _output_dir(root)
    (out / REPORT_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / REPORT_MD).write_text(_render_markdown(payload), encoding="utf-8")

    blocking = [item for item in payload["findings"] if item["blocking"]]
    print(f"报告 {len(payload['findings'])} 条（阻断 {len(blocking)} 条）→ {out / REPORT_MD}")
    return 1 if blocking else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="按 CONVENTIONS.md 审代码")
    parser.add_argument("command", choices=("scan", "report"))
    parser.add_argument("--root", default=".", help="仓库根，默认当前目录")
    args = parser.parse_args(argv)

    try:
        if args.command == "scan":
            return scan(args.root)
        return report(args.root)
    except conventions.ConventionError as exc:
        print(f"规则文件不成立：\n{exc}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"审查跑不下去：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
