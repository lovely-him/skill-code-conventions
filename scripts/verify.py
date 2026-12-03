#!/usr/bin/env python3
"""靶场自检：跑 fixtures 里的违规／合格样例，确认既报得出来、又不误报。

只跑本 skill 自带的东西，不碰任何真实工程。
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
FIXTURES = SKILL / "fixtures"
AUDIT = HERE / "audit.py"

EXPECTED = {
    "violating": {
        ("R-STRUCT-01", "src/utils.py", 1),
        ("R-CONF-01", "app.py", 3),
        ("R-CONF-01", "app.py", 4),
        ("R-DOC-01", "src/report.py", 4),
    },
    "clean": set(),
}

SIMULATED_AI = {
    "judged": ["R-DOC-02"],
    "findings": [
        {
            "rule": "R-DOC-02",
            "file": "app.py",
            "line": 1,
            "evidence": "模块 docstring 只是把文件名念了一遍",
            "hint": "要么写清这个模块负责什么，要么删掉",
            "kind": "judgment",
        }
    ],
}


def run(*args):
    proc = subprocess.run(
        [sys.executable, str(AUDIT), *args], capture_output=True, text=True
    )
    return proc.returncode, proc.stdout, proc.stderr


def scan(name):
    root = FIXTURES / name
    shutil.rmtree(root / ".audit", ignore_errors=True)
    code, out, err = run("scan", "--root", str(root))
    if code != 0:
        raise SystemExit(f"[{name}] scan 失败：{err.strip() or out.strip()}")
    payload = json.loads((root / ".audit" / "scan.json").read_text(encoding="utf-8"))
    found = {(item["rule"], item["file"], item["line"]) for item in payload["findings"]}
    if found != EXPECTED[name]:
        raise SystemExit(f"[{name}] 检出不符\n  期望 {sorted(EXPECTED[name])}\n  实际 {sorted(found)}")
    print(f"  ok  {name:<10} 检出 {len(found)} 条，待 AI {len(payload['pending_ai'])} 条")
    return root


def main():
    print("靶场自检：")
    sys.path.insert(0, str(HERE))
    from audit import _cell

    if _cell("a|b\nc") != "a\\|b c":
        raise SystemExit("表格单元格没转义竖线或换行，代码原文会把报告表格撑散")
    print("  ok  渲染      代码原文里的 | 与换行不会撑坏表格")

    violating = scan("violating")
    clean = scan("clean")

    code, _, err = run("report", "--root", str(clean))
    if code != 2 or "还没判" not in err:
        raise SystemExit(f"[clean] 未判 ai 规则时 report 应报错退出，实际 {code}：{err.strip()}")
    print("  ok  clean     还有 ai 规则没判，report 拒绝出报告")

    (violating / ".audit" / "ai.json").write_text(
        json.dumps(SIMULATED_AI, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    code, _, err = run("report", "--root", str(violating))
    if code != 1:
        raise SystemExit(f"[violating] report 应因阻断项返回 1，实际 {code}：{err.strip()}")
    markdown = (violating / ".audit" / "report.md").read_text(encoding="utf-8")
    for needle in ("机械可改（4）", "需要决策（1）", "R-CONF-01", "R-DOC-02"):
        if needle not in markdown:
            raise SystemExit(f"[violating] 报告缺 {needle!r}")
    print("  ok  violating  report 合并脚本与 AI 结论，返回 1")

    (clean / ".audit" / "ai.json").write_text(
        json.dumps({"judged": ["R-DOC-02"], "findings": []}, ensure_ascii=False), encoding="utf-8"
    )
    code, _, err = run("report", "--root", str(clean))
    if code != 0:
        raise SystemExit(f"[clean] report 应返回 0，实际 {code}：{err.strip()}")
    markdown = (clean / ".audit" / "report.md").read_text(encoding="utf-8")
    if "判过、无发现：R-DOC-02" not in markdown:
        raise SystemExit("[clean] 报告应显形「判过无发现」的规则")
    print("  ok  clean     判过无发现的规则在报告里显形，返回 0")

    for root in (violating, clean):
        shutil.rmtree(root / ".audit", ignore_errors=True)
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
