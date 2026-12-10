#!/usr/bin/env python3
"""内置检查的自检：违规的必须报得出，合格的必须零误报，skill 自己也得干净。

用法: selfcheck.py
退出码: 0 通过 / 1 有检查判错了
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))

from checks import CHECKS  # noqa: E402

# 每个样例目录期望的条数；没列出的检查一律期望 0 条
EXPECTED = {
    "violating": {"general/shell_entry_shape": 2, "general/mixed_layout": 1},
    "clean": {},
}


def self_audit() -> list[str]:
    """拿全部内置检查审 skill 自己：examples 是故意写坏的，不算。"""
    root = Path(__file__).resolve().parent
    wrong = []
    for name, check in CHECKS.items():
        for item in check(root):
            if str(item.get("file", "")).startswith("examples/"):
                continue
            wrong.append(f"  skill 自身违反 {name}：{item['file']}:{item['line']}  {item.get('evidence', '')}")
    return wrong


def main() -> int:
    base = Path(__file__).resolve().parent / "examples"
    wrong = []
    for case, expected in EXPECTED.items():
        root = base / case
        for name, check in CHECKS.items():
            got = len(check(root))
            want = expected.get(name, 0)
            if got == want:
                print(f"  ok  {case:9s} {name:28s} {got} 条")
            else:
                wrong.append(f"  {case}/{name}: 期望 {want} 条，实际 {got} 条")
    own = self_audit()
    wrong += own
    if not own:
        print("  ok  skill 自身                   0 条")
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
