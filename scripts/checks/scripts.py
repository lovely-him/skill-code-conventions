"""脚本形态的通用检查。

两个检查都是纯函数 `(root: Path) -> list[dict]`：

- `shell_entry_shape`：入口三段式。定义了 `main()` 的 shell 缺 `set -euo pipefail`、
  或缺 `main "$@"` 收尾；没有 `main()` 的 shell 却自己设了 strict（会污染调用方）。
  带 shebang 的 Python 入口定义了 `main()` 就要以 `sys.exit(main())` 收尾。
- `mixed_layout`：入口与辅助源码平铺在同一目录。「一个目录必须有入口」那半条要先
  知道工程把哪些目录当命令目录，属于工程自己的目录约定，不在通用检查范围内。

「入口」只看首行是不是 shebang：可执行位不可靠（从子模块、压缩包、Windows 检出过来
的文件经常平白无故带上 775），拿它当入口会把一堆源码误判成入口。
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from .general import walk_sources

SHELL_SUFFIXES = {".sh", ".bash"}

SOURCE_SUFFIXES = {
    ".c", ".h", ".cc", ".cpp", ".hpp",
    ".py", ".sh", ".bash", ".js", ".mjs", ".cjs", ".ts",
}

STRICT = re.compile(r"^[ \t]*set[ \t]+-[a-z]*e[a-z]*u[a-z]*o[ \t]+pipefail", re.MULTILINE)

MAIN_DEF = re.compile(r"^[ \t]*(?:function[ \t]+)?main[ \t]*\([ \t]*\)", re.MULTILINE)
MAIN_CALL = re.compile(r"^[ \t]*main[ \t]+\"?\$@\"?[ \t]*$", re.MULTILINE)
PY_MAIN = re.compile(r"^def[ \t]+main[ \t]*\(", re.MULTILINE)
PY_EXIT_MAIN = re.compile(r"sys\.exit\([ \t]*main[ \t]*\(", re.MULTILINE)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


@lru_cache(maxsize=None)
def _is_entry(path: Path) -> bool:
    """首行是 shebang 的，才是「当脚本跑」的那种。"""
    return _read(path).startswith("#!")


def _finding(path: Path, root: Path, line: int, evidence: str, hint: str) -> dict:
    return {
        "file": path.relative_to(root).as_posix(),
        "line": line,
        "evidence": evidence.strip()[:120],
        "hint": hint,
    }


def _line_of(text: str, pattern: re.Pattern) -> int:
    matched = pattern.search(text)
    return text[: matched.start()].count("\n") + 1 if matched else 1


def shell_entry_shape(root: Path) -> list[dict]:
    """入口三段式。"""
    findings = []
    for path in walk_sources(root):
        if path.suffix in SHELL_SUFFIXES:
            text = _read(path)
            has_main = bool(MAIN_DEF.search(text))
            strict = bool(STRICT.search(text))
            if has_main and not strict:
                findings.append(
                    _finding(path, root, 1, text.splitlines()[0] if text else path.name, "在文件头加 set -euo pipefail")
                )
            if has_main and not MAIN_CALL.search(text):
                findings.append(
                    _finding(path, root, len(text.splitlines()), path.name, "文件末尾用 main \"$@\" 收尾")
                )
            if not has_main and strict:
                findings.append(
                    _finding(
                        path,
                        root,
                        1,
                        "没有 main() 却被 set -euo pipefail 罩住",
                        "被 source 的库不设 strict，否则会改掉调用方的 shell 选项",
                    )
                )
        elif path.suffix == ".py" and _is_entry(path):
            text = _read(path)
            if PY_MAIN.search(text) and not PY_EXIT_MAIN.search(text):
                findings.append(
                    _finding(
                        path,
                        root,
                        _line_of(text, PY_MAIN),
                        PY_MAIN.search(text).group(0),
                        "入口以 sys.exit(main()) 收尾，退出码才传得出去",
                    )
                )
    return findings


def mixed_layout(root: Path) -> list[dict]:
    """入口与辅助源码混放在同一目录。"""
    by_dir: dict[Path, list[Path]] = {}
    for path in walk_sources(root):
        if path.suffix in SOURCE_SUFFIXES:
            by_dir.setdefault(path.parent, []).append(path)

    findings = []
    for directory, files in sorted(by_dir.items()):
        entries = [item for item in files if _is_entry(item)]
        if not entries:
            continue
        for helper in files:
            if helper in entries:
                continue
            findings.append(
                _finding(
                    helper,
                    root,
                    1,
                    helper.name,
                    "入口留目录根，其余源码进 lib/",
                )
            )
    return findings
