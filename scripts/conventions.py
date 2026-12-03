"""解析 CONVENTIONS.md，把规则读成结构化数据。

规则文件是审查的唯一真相源，所以这里只做「读」和「校验语法」，
不做任何判定——判不动的写在这里，判得动的交给 audit.py 去调度。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

RULE_RE = re.compile(r"^####\s+(R-[A-Z]+-\d{2})\s*[·:：]\s*(.+?)\s*$")
FIELD_RE = re.compile(r"^\*\*(规则|判据|检查|反例|豁免)\*\*\s*[：:]\s*(.+?)\s*$")
CHECK_RE = re.compile(r"^(project|skill):(.+)$")

REQUIRED_FIELDS = ("规则", "判据", "检查")
CONVENTIONS_NAME = "CONVENTIONS.md"


class ConventionError(Exception):
    """规则文件本身不成立：后面的判定全都不可信，必须先修它。"""


@dataclass
class Rule:
    id: str
    title: str
    kind: str
    target: str
    fields: dict = field(default_factory=dict)

    @property
    def blocking(self):
        return self.kind != "ai"

    def describe(self):
        return {
            "rule": self.id,
            "title": self.title,
            "kind": self.kind,
            "target": self.target,
            "blocking": self.blocking,
            "judge": self.fields.get("判据", ""),
            "reason": self.fields.get("规则", ""),
        }


@dataclass
class Conventions:
    meta: dict
    rules: list

    @property
    def stack(self):
        raw = str(self.meta.get("stack") or "")
        return [item.strip() for item in raw.split(",") if item.strip()]


def find(root):
    """在仓库根下找规则文件。找不到就报错，不猜。"""
    path = Path(root) / CONVENTIONS_NAME
    if not path.is_file():
        raise ConventionError(f"没找到 {CONVENTIONS_NAME}（在 {root} 下）")
    return path


def _frontmatter(lines):
    if not lines or lines[0].strip() != "---":
        return {}, 0
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            meta = {}
            for line in lines[1:index]:
                key, sep, value = line.partition(":")
                if sep:
                    meta[key.strip()] = value.strip()
            return meta, index + 1
    raise ConventionError("frontmatter 没有闭合的 ---")


def _check_field(rule_id, raw):
    value = raw.strip().strip("`").strip()
    if value == "ai":
        return "ai", ""
    matched = CHECK_RE.match(value)
    if not matched:
        raise ConventionError(
            f"{rule_id} 的 **检查** 写成 {value!r}，只能是 `project:<路径>` / `skill:<检查名>` / `ai`"
        )
    return matched.group(1), matched.group(2).strip()


def load(path):
    """读并解析规则文件；语法不成立就抛 ConventionError。"""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    meta, start = _frontmatter(lines)

    rules = []
    current = None
    for number, line in enumerate(lines[start:], start=start + 1):
        matched = RULE_RE.match(line)
        if matched:
            current = {"id": matched.group(1), "title": matched.group(2), "fields": {}, "line": number}
            rules.append(current)
            continue
        if current is None:
            continue
        field_matched = FIELD_RE.match(line)
        if field_matched:
            current["fields"][field_matched.group(1)] = field_matched.group(2).strip()

    if not rules:
        raise ConventionError("一条规则都没解出来，检查规则标题是不是 `#### R-XXX-NN · 标题`")

    parsed = []
    seen = set()
    for item in rules:
        rule_id = item["id"]
        if rule_id in seen:
            raise ConventionError(f"{rule_id} 重复（第 {item['line']} 行）")
        seen.add(rule_id)
        for name in REQUIRED_FIELDS:
            if not item["fields"].get(name):
                raise ConventionError(f"{rule_id} 缺 **{name}**（第 {item['line']} 行）")
        kind, target = _check_field(rule_id, item["fields"]["检查"])
        parsed.append(
            Rule(
                id=rule_id,
                title=item["title"],
                kind=kind,
                target=target,
                fields=item["fields"],
            )
        )
    return Conventions(meta=meta, rules=parsed)


def check_targets(conventions, root, registry):
    """规则声明的检查目标都落地了吗：脚本在不在、通用检查认不认得。"""
    problems = []
    for rule in conventions.rules:
        if rule.kind == "project":
            if not (Path(root) / rule.target).is_file():
                problems.append(f"{rule.id} 指向的脚本不存在：{rule.target}")
        elif rule.kind == "skill" and rule.target not in registry:
            problems.append(f"{rule.id} 引用了未提供的通用检查：{rule.target}")
    return problems
