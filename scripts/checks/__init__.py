"""内置通用检查。键名就是报告里的规则名。"""

from . import general

CHECKS = {
    "general/no_doc_anchors": general.no_doc_anchors,
    "general/no_hardcoded_secrets": general.no_hardcoded_secrets,
}

__all__ = ["CHECKS", "general"]
