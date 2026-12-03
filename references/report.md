# 报告格式

审查只产出报告，**不改代码**。报告要能被人直接拿去改，所以每条必须能落到一行代码上。

报告写到工程内的 `.audit/`，不进版本库（工程 `.gitignore` 里加一行 `.audit/`）。

## 分两栏，因为处理方式不同

| 栏 | 内容 | 谁处理 |
| --- | --- | --- |
| 机械可改 | 改法唯一、不需要权衡的 | 直接改 |
| 需要决策 | 有多种改法，或要动架构、要拍板的 | 由人拍板 |

分栏依据是「改法是否唯一」，不是「属于哪条规则」。同一条规则在不同位置可以落在不同栏——重名函数改个名是机械可改，两个模块职责重叠要拆是决策。

## report.md

```markdown
# 规范审查 · <项目> · <范围>

共 N 条：机械可改 X 条 / 需要决策 Y 条

## 一、机械可改（X）

| 编号 | 位置 | 证据 | 怎么改 |
| --- | --- | --- | --- |
| R-STRUCT-01 | src/utils.py:1 | 文件名 utils.py | 按职责命名，或拆到具体业务模块里 |

## 二、需要决策（Y）

### R-STRUCT-02 · 一个文件一件事
- 位置：`src/a.py:40`
- 证据：这个文件同时管摄像头采集与告警判定
- 待定：拆成两个模块，还是保留但明确边界

## 三、覆盖情况

- 已脚本化：12 条
- 靠 AI 兜：5 条，已判 5 条
- 判过、无发现：R-STRUCT-04、R-CONF-02
```

每条的硬要求：

- **位置**必须精确到 `文件:行号`。给不出行号的，说明还没找到证据，不许写进报告。
- **证据**是代码里真实存在的片段，不是对代码的转述。
- **怎么改 / 待定**要给出可执行的动作。「不符合规范」「建议优化」不算。

## report.json

```json
{
  "project": "项目名",
  "scope": "全仓库",
  "coverage": { "script": 12, "ai": 5 },
  "judged": ["R-STRUCT-04", "R-DOC-03"],
  "judged_clean": ["R-STRUCT-04"],
  "findings": [
    {
      "rule": "R-STRUCT-01",
      "title": "一个文件一件事",
      "source": "script",
      "kind": "mechanical",
      "blocking": true,
      "file": "src/utils.py",
      "line": 1,
      "evidence": "文件名 utils.py",
      "hint": "按职责命名，或拆到具体业务模块里"
    }
  ]
}
```

字段只有这些，多一个都不要加：

| 字段 | 含义 |
| --- | --- |
| `source` | `script` 或 `ai`——这条是谁发现的 |
| `kind` | `mechanical` 或 `judgment`——改法是否唯一。默认由 `source` 推（脚本→机械，AI→决策），脚本也能给出 `judgment` |
| `blocking` | 由规则的检查形式推：脚本判的阻断，`ai` 判的只提示 |
| `coverage` | 规则条数按检查形式统计，不是问题条数 |
| `judged` | AI 判过的 `ai` 规则编号 |
| `judged_clean` | 判过且无发现的，从 `judged` 里分出来，免得「查了没问题」和「还没查」混为一谈 |

**`level` 不入库**：它是 `source` 推出来的冗余，存下来早晚会跟 `source` 打架。

## 两段式

脚本判不了 `ai` 规则，所以流程是：

```
audit.py scan    →  .audit/scan.json（脚本结论 + 待判规则清单）
                     ↓ AI 按判据逐条判，写 .audit/ai.json
audit.py report  →  .audit/report.json + .audit/report.md
```

`ai.json` 是对象，两半都要写：

```json
{
  "judged": ["R-STRUCT-04", "R-DOC-03"],
  "findings": [
    { "rule": "R-DOC-03", "file": "README.md", "line": 19, "evidence": "…", "hint": "…" }
  ]
}
```

- `judged` 列判过哪些 `ai` 规则，**包括没发现问题的**——没有它，报告分不清「查了没问题」和「还没查」。
- `findings` 每项字段与 `report.json` 的 `findings` 相同（`rule` / `file` / `line` / `evidence` / `hint`，可选 `kind`），不要自己编字段。
- `report` 发现某条 `ai` 规则既不在 `judged`、也没出现在 `findings` 里，**直接报错退出（2），不出半截报告**。

## 硬约束

- **问题必须有证据**：找不到位置就不报。宁可漏，不许编。
- **不许把「建议」写成问题**：报告里出现的每一条，都要能指出违反了哪条编号规则。没有对应规则的问题，先提规则，再提问题。
- **不许改代码**：审查与修改分成两次动作，由人决定什么时候开始改。
