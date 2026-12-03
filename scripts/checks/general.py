"""与语言无关的通用检查。

每个检查都是纯函数：收仓库根，回 findings 列表；空列表表示没问题。
findings 里的每一项只有四个字段：file / line / evidence / hint。
"""

import re
import subprocess
from pathlib import Path

# 只跳「肯定不该审」的目录；具体工程想加，写进它自己的 project: 脚本里。
# tmp 类目录里通常是第三方检出或构建缓存，审它等于审别人的代码。
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".audit",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "dist-standalone",
    "build",
    "vendor",
    "tmp",
    ".tmp",
}

CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".c", ".h", ".sh"}

# 文件名看不出职责时最常撞上的几个词。够用即可——某个工程要加自己的禁词，
# 写在它自己的 project: 脚本里，不要往这里堆。
VAGUE_NAMES = {"utils", "util", "helpers", "helper", "common", "base", "misc"}


def _ignored_dirs(root):
    """仓库 .gitignore 整目录排除掉的目录；没装 git 就当没有。"""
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


def walk_sources(root):
    """遍历仓库里的源文件，跳过依赖、产物目录、子模块与 .gitignore 排除的目录。"""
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
        relative = path.relative_to(root)
        as_text = relative.as_posix()
        if any(as_text == module or as_text.startswith(module + "/") for module in nested | ignored):
            continue
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        yield path


def _relative(path, root):
    return str(Path(path).relative_to(root))


def no_vague_file_names(root):
    """文件名命中禁词（utils / helpers / common …）。"""
    findings = []
    for path in walk_sources(root):
        if path.suffix not in CODE_SUFFIXES:
            continue
        if path.stem.lower() in VAGUE_NAMES:
            findings.append(
                {
                    "file": _relative(path, root),
                    "line": 1,
                    "evidence": f"文件名 {path.name}",
                    "hint": "按职责命名，或拆到具体业务模块里",
                }
            )
    return findings


# 判「这个名字存的就是凭据」，不是「这个名字提到了凭据」：
# 要求口令词是标识符的收尾（DB_PASSWORD ✓、API_KEY ✓、JWT_SECRET_ENV_VAR ✗、
# PASSWORD_HASH_ALGORITHM ✗），否则存的是名字、算法、字段名这类东西。
SECRET_WORDS = {"PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "ACCESS_KEY", "PRIVATE_KEY"}

# 必须按「赋值目标」判，不能按「这一行提到了 password 且这行有字符串」判：
# 否则 add_argument("--password")、{"key": "password"} 这类全是误报。
ASSIGN = re.compile(
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)"
    r"\s*(?::[^=]{0,80})?(?::=|=|:)\s*(.+?)\s*$"
)
# 只认「值本身就是字面量」；不含 f-string——那是拼出来的，不是写死的
LITERAL_VALUE = re.compile(r"""^[rbuRBU]{0,2}(?:"([^"]*)"|'([^']*)')""")

COMMENT_START = ("#", "//", "*")


def _literal(rhs):
    """RHS 以字符串字面量开头就返回它的内容，否则 None。"""
    matched = LITERAL_VALUE.match(rhs)
    if not matched:
        return None
    return matched.group(1) if matched.group(1) is not None else matched.group(2)


def _names_secret(identifier):
    """标识符的收尾是不是口令词。"""
    parts = [part.upper() for part in re.split(r"[._]", identifier) if part]
    if not parts:
        return False
    return "_".join(parts[-1:]) in SECRET_WORDS or "_".join(parts[-2:]) in SECRET_WORDS


def no_hardcoded_secrets(root):
    """凭据、口令这类东西直接写成字面量。"""
    findings = []
    for path in walk_sources(root):
        if path.suffix not in CODE_SUFFIXES:
            continue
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
                    "hint": "移到 .env 或环境变量，并补 .env.example",
                }
            )
    return findings


# 指别处文档的具体节号：文档名后紧跟 §数字 或「第 N 节」
DOC_SECTION_REF = re.compile(r"[\w./\\-]+\.(?:md|markdown)\s*(?:§\s*\d|第\s*[\d.]+\s*节)", re.I)


def no_doc_section_refs(root):
    """代码里让读者跳去别处文档的具体节号。"""
    findings = []
    for path in walk_sources(root):
        if path.suffix not in CODE_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            matched = DOC_SECTION_REF.search(line)
            if not matched:
                continue
            findings.append(
                {
                    "file": _relative(path, root),
                    "line": number,
                    "evidence": matched.group(0),
                    "hint": "把判据就地写清楚，或只留文档名、不指节号",
                }
            )
    return findings
