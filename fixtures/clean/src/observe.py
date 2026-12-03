"""靶场用的合格样例：文件名说明自己做什么。

提文档只提名字、不指节号，文档改版也不会失效。
"""


# 字段约定见 docs/schema.md
def normalize_label(value):
    return value.strip().lower()
