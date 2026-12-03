---
project: violating-fixture
stack: python
---

# CONVENTIONS — violating fixture

> 靶场：故意违规。用来验证检查脚本**能报出来**。

## 规则

#### R-STRUCT-01 · 一个文件一件事
**规则**：文件名读出来就该知道里面是什么。出现 `utils` / `helpers` / `common` / `base` / `misc`，说明还没想清楚归属。
**判据**：模块文件名为上述禁词之一。
**检查**：`skill:general/no-vague-file-names`

#### R-CONF-01 · 凭据不进代码
**规则**：口令、密钥只放 `.env`，代码里不许出现字面量。
**判据**：源码里口令类变量被赋值成字符串字面量。
**检查**：`skill:general/no-hardcoded-secrets`

#### R-DOC-01 · 代码不引用别处文档的节号
**规则**：代码里的说明要自包含。
**判据**：代码文件里出现文档名紧跟节号。
**检查**：`skill:general/no-doc-section-refs`
**反例**：`# 字段含义见 docs/schema.md §4`

#### R-DOC-02 · 注释不复述代码
**规则**：注释只写代码本身看不出来的东西。
**判据**：注释在重复函数名／参数名／显而易见的控制流，且没有给出新信息。
**检查**：`ai`
**反例**：`# 设置宽度` 写在 `width = 100` 上面。
