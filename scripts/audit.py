#!/usr/bin/env python3
"""跑检查脚本，汇总成一份报告。

用法:
    python3 audit.py --root <工程根> [--checks <目录或入口>] [--json] [--out <文件>]

`--checks` 两种形态：
    目录    逐层跑目录下的 *.py（跳过 `_` 开头，它们是被调用的辅助）
    单个文件  把它当成工程自己的检查入口，整体跑一次

工程检查脚本契约:
    <脚本> --json <工程根>
    退出码 0 = 脚本跑通了（查出问题也算跑通）；非 0 = 脚本自身出错
    stdout: {"findings": [{"rule", "file", "line", "evidence", "hint"}]}

入口以「直接执行」方式启动：要么可执行且带 shebang，要么是 `.py`（无可执行位时
回退到当前解释器）。

退出码:
    0 = 检查跑完（有没有违规都算跑完）
    2 = 检查工具本身出错（脚本崩溃、输出不是 JSON、缺字段）
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks import CHECKS  # noqa: E402

REQUIRED = ("file", "line", "evidence")


class ToolError(Exception):
    """检查工具自身坏了，与「查出问题」不是一回事。"""


def discover(checks: Path) -> list[Path]:
    """`--checks` 指向目录时取其中每个 *.py；指向文件时它就是唯一入口。"""
    if checks.is_file():
        return [checks]
    if not checks.is_dir():
        return []
    return sorted(path for path in checks.glob("*.py") if not path.name.startswith("_"))


def run_builtin(root: Path) -> list[dict]:
    findings: list[dict] = []
    for name, check in CHECKS.items():
        for item in check(root):
            item.setdefault("rule", name)
            findings.append(item)
    return findings


def _command(script: Path) -> list[str]:
    """可执行的直接跑；`.py` 没执行位时回退到当前解释器。"""
    if os.access(script, os.X_OK):
        return [str(script)]
    if script.suffix == ".py":
        return [sys.executable, str(script)]
    return [str(script)]


def run_script(script: Path, root: Path) -> list[dict]:
    try:
        proc = subprocess.run(
            _command(script) + ["--json", str(root)],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=600,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"{script.name} 超时未结束") from exc
    except OSError as exc:
        raise ToolError(f"{script.name} 启动不了（要可执行位 + shebang）：{exc}") from exc

    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip()[-800:]
        raise ToolError(f"{script.name} 退出码 {proc.returncode}：{tail}")

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ToolError(f"{script.name} 的 stdout 不是合法 JSON：{exc}") from exc

    findings = payload.get("findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list):
        raise ToolError(f"{script.name} 的输出缺少 findings 数组")

    for item in findings:
        for key in REQUIRED:
            if key not in item:
                raise ToolError(f"{script.name} 的 finding 缺字段 {key}：{item!r}")
        item.setdefault("rule", script.stem)
        item.setdefault("hint", "")
    return findings


def render_markdown(root: Path, scripts: list[Path], findings: list[dict]) -> str:
    lines = [
        "# 规范检查报告",
        "",
        f"- 工程：`{root}`",
        f"- 内置通用检查：{len(CHECKS)} 项",
        f"- 工程检查脚本：{len(scripts)} 个"
        + (f"（{', '.join(path.name for path in scripts)}）" if scripts else ""),
        f"- 发现：{len(findings)} 条",
        "",
    ]
    if not findings:
        lines.append("未发现违规。")
        return "\n".join(lines) + "\n"

    lines += ["| 规则 | 位置 | 证据 | 建议 |", "| --- | --- | --- | --- |"]
    for item in findings:
        evidence = str(item.get("evidence", "")).replace("|", "\\|").strip()
        hint = str(item.get("hint", "")).replace("|", "\\|").strip()
        location = f"{item.get('file')}:{item.get('line')}"
        lines.append(f"| {item.get('rule', '')} | `{location}` | `{evidence}` | {hint} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="跑检查脚本并汇总成报告")
    parser.add_argument("--root", required=True, help="工程根目录")
    parser.add_argument("--checks", help="工程检查目录或入口（默认 <工程根>/tools/checks）")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON 而不是 markdown")
    parser.add_argument("--out", help="写入文件，而不是打到 stdout")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"工程根不存在：{root}", file=sys.stderr)
        return 2

    checks_dir = Path(args.checks).expanduser().resolve() if args.checks else root / "tools" / "checks"
    scripts = discover(checks_dir)

    try:
        findings = run_builtin(root)
        for script in scripts:
            findings.extend(run_script(script, root))
    except ToolError as exc:
        print(f"检查工具出错：{exc}", file=sys.stderr)
        return 2

    findings.sort(
        key=lambda item: (str(item.get("file", "")), int(item.get("line", 0) or 0), str(item.get("rule", "")))
    )

    if args.json:
        text = json.dumps({"root": str(root), "findings": findings}, ensure_ascii=False, indent=2) + "\n"
    else:
        text = render_markdown(root, scripts, findings)

    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"已写入 {out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
