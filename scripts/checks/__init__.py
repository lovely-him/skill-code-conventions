"""skill 提供的通用检查。`skill:<组>/<检查名>` 就指向这里的键。

新增一条检查 = 在对应模块里写一个纯函数 + 在 CHECKS 里登记。
函数签名统一：`(root: Path) -> list[dict]`，返回空列表表示没问题。
"""

from . import general

CHECKS = {
    "general/no-vague-file-names": general.no_vague_file_names,
    "general/no-hardcoded-secrets": general.no_hardcoded_secrets,
    "general/no-doc-section-refs": general.no_doc_section_refs,
}
