"""内置通用检查。

每个检查都是纯函数：`(root: Path) -> list[dict]`，空列表表示没问题。
finding 字段：`file` / `line` / `evidence` / `hint`；`rule` 由调用方按 `CHECKS` 的键补上。
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

# 只跳「肯定不该审」的目录。第三方依赖目录：IDF 的 managed_components、
# PIO 的 libdeps——审它们等于审别人的代码。
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    "vendor",
    "managed_components",
    "libdeps",
    ".cache",
}

CODE_SUFFIXES = {
    ".c", ".h", ".cc", ".cpp", ".hpp",
    ".py", ".sh", ".bash", ".js", ".ts", ".go", ".rs",
}

# 构建脚本按文件名纳入：它们的注释同样不许带文档锚点。
BUILD_NAMES = {"CMakeLists.txt"}
BUILD_SUFFIXES = {".cmake"}


def iter_code_files(root):
    """要审的代码文件：源码后缀 + 构建脚本。"""
    for path in walk_sources(root):
        if path.name in BUILD_NAMES or path.suffix in CODE_SUFFIXES or path.suffix in BUILD_SUFFIXES:
            yield path


def walk_sources(root):
    """遍历工程里的源文件，跳过依赖目录、产物目录、子模块与 .gitignore 排除的目录。"""
    root = Path(root)
    nested = {
        item.parent.relative_to(root).as_posix()
        for item in root.rglob(".git")
        if item.parent != root
    }
    ignored = _ignored_dirs(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if any(relative == module or relative.startswith(module + "/") for module in nested | ignored):
            continue
        if any(part in SKIP_DIRS for part in Path(relative).parts):
            continue
        yield path


def _ignored_dirs(root):
    """仓库 .gitignore 整目录排除掉的目录；不是 git 仓库就当没有。"""
    try:
        proc = subprocess.run(
            ["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if proc.returncode != 0:
        return set()
    return {item.rstrip("/") for item in proc.stdout.split("\0") if item}


def _relative(path, root):
    return Path(path).relative_to(root).as_posix()


# 注释里的文档锚点：别处文档名、章节符号、第 N 节、体系编号。
DOC_ANCHOR = re.compile(
    r"[A-Za-z0-9_./\\-]+\.md\b"
    r"|§"
    r"|第\s*[\d.]+\s*节"
    r"|\bL\d{2}\b"
    r"|\b[TCSF]-\d+\b"
    r"|\bR-(?:[A-Z]+-)?\d+\b"
)

# `#` 在 shell、python 与 CMake 里起注释，在 C 系里是预处理指令；反过来的 `//` 在
# python 里只出现在字符串的 URL 里。按文件选标记，免得把 URL 与预处理行当成注释。
HASH_COMMENT_SUFFIXES = {".py", ".sh", ".bash"}


def _uses_hash_comments(path):
    return path.name in BUILD_NAMES or path.suffix in BUILD_SUFFIXES or path.suffix in HASH_COMMENT_SUFFIXES


def _comment_text(line, path):
    """取一行的注释部分；没注释回空串。整行注释取整行，行尾注释取标记之后。"""
    marks = ("#",) if _uses_hash_comments(path) else ("//", "/*")
    stripped = line.lstrip()
    if stripped.startswith(("/*", "*") + marks):
        return stripped
    hits = [position for position in (line.find(mark) for mark in marks) if position != -1]
    return line[min(hits) :] if hits else ""


def _docstring_lines(path):
    """Python 的 docstring 等同于注释：返回 [(行号, 该行文本)]。"""
    if path.suffix != ".py":
        return []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError):
        return []
    lines = []
    holders = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if not isinstance(node, holders) or not node.body:
            continue
        first = node.body[0]
        if not isinstance(first, ast.Expr):
            continue
        value = first.value
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            continue
        for offset, line in enumerate(value.value.splitlines()):
            lines.append((first.lineno + offset, line))
    return lines


def no_doc_anchors(root):
    """注释里出现了指向别处文档的锚点。"""
    findings = []
    for path in iter_code_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        candidates = [(number, _comment_text(line, path)) for number, line in enumerate(text.splitlines(), start=1)]
        candidates += _docstring_lines(path)
        for number, comment in candidates:
            if not comment or "://" in comment or not DOC_ANCHOR.search(comment):
                continue
            findings.append(
                {
                    "file": _relative(path, root),
                    "line": number,
                    "evidence": comment.strip()[:120],
                    "hint": "锚点删掉：约束就地写清，出处只留文档名与版本",
                }
            )
    return findings


SECRET_WORDS = {"PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "ACCESS_KEY", "PRIVATE_KEY"}

# 按「赋值目标」判，不能按「这一行提到了 password 且有字符串」判：
# 否则 add_argument("--password")、{"key": "password"} 全是误报。
ASSIGN = re.compile(
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)"
    r"\s*(?::[^=]{0,80})?(?::=|=|:)\s*(.+?)\s*$"
)
LITERAL_VALUE = re.compile(r"""^[rbuRBU]{0,2}(?:"([^"]*)"|'([^']*)')""")

COMMENT_START = ("#", "//", "*")


def _literal(rhs):
    matched = LITERAL_VALUE.match(rhs)
    if not matched:
        return None
    return matched.group(1) if matched.group(1) is not None else matched.group(2)


def _names_secret(identifier):
    """标识符收尾是不是口令词：DB_PASSWORD ✓，JWT_SECRET_ENV_VAR ✗。"""
    parts = [part.upper() for part in re.split(r"[._]", identifier) if part]
    if not parts:
        return False
    return "_".join(parts[-1:]) in SECRET_WORDS or "_".join(parts[-2:]) in SECRET_WORDS


def no_hardcoded_secrets(root):
    """口令、密钥被直接写成字符串字面量。"""
    findings = []
    for path in iter_code_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(COMMENT_START):
                continue
            assignment = ASSIGN.match(line)
            if not assignment or not _names_secret(assignment.group(1)):
                continue
            content = _literal(assignment.group(2))
            if content is None or not content.strip():
                continue
            findings.append(
                {
                    "file": _relative(path, root),
                    "line": number,
                    "evidence": stripped[:120],
                    "hint": "移到 .env，并补 .env.example",
                }
            )
    return findings
