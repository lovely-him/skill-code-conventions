# code-conventions — 代码规范：建立 · 抽取 · 审查

给任何工程一套**只有一个真相源**的编码规范，并让规范真的能判。

规范写在仓库根的 `CONVENTIONS.md`；每条规则要么挂一个检查脚本，要么标 `ai` 由审查时逐条判。审查只出报告，不改代码。

适用于 web 项目、前后端、嵌入式、脚本仓库——规则本身跟技术栈无关，跟「什么算违反」有关。

## 依赖

- Python 3.10+
- 纯标准库，没有第三方依赖

## 三个模式

| 模式 | 什么时候 | 入口 |
| --- | --- | --- |
| 立规范 | 新工程开工 | `assets/CONVENTIONS.template.md` |
| 抽取 | 老工程的约定散在各处 | `references/writing-rules.md` |
| 审查 | 重构前 / 交接前 / 定期 | `scripts/audit.py` |

## 审查怎么跑

```bash
python3 scripts/audit.py scan   --root <仓库根>   # 脚本能判的当场判
# AI 按 scan.json 里的 pending_ai 逐条判，结论写进 <仓库根>/.audit/ai.json
python3 scripts/audit.py report --root <仓库根>   # 合并成 report.md / report.json
```

`report` 在有阻断项时返回 1，否则 0。`scan`/`report` 返回 2 表示**工具或规则文件本身有问题**，跟代码好坏无关——这个区分很重要，否则「工具坏了」会被当成「代码坏了」。

工程的 `.gitignore` 里要有 `.audit/`。

## 三种检查方式

| 形式 | 谁来跑 | 例 |
| --- | --- | --- |
| `` `project:<路径>` `` | 工程自己的脚本 | 分层依赖、目录归属 |
| `` `skill:<组>/<名>` `` | 本仓库自带 | `general/no-vague-file-names` |
| `` `ai` `` | 审查时由 AI 判 | 注释是否复述代码 |

`project:` 脚本的契约：`<脚本> --json <仓库根>`，stdout 回 `{"findings":[...]}`，**退出码只表示工具跑没跑通**。工程里已有检查脚本的，写个薄包装对上契约即可。

自带检查目前有：

- `general/no-vague-file-names` — 文件名命中 `utils` / `helpers` / `common` / `base` / `misc` 等禁词
- `general/no-hardcoded-secrets` — 口令类变量被赋值成字符串字面量
- `general/no-doc-section-refs` — 代码里引用别处文档的具体节号

新增一条：在 `scripts/checks/` 里写纯函数 `(root) -> list[dict]`，然后在 `scripts/checks/__init__.py` 登记。

## 靶场自检

`fixtures/` 下有一对孪生仓库：`violating`（故意违规）与 `clean`（合格）。改完脚本跑一遍：

```bash
python3 scripts/verify.py
```

它同时验证两件事：违规的**报得出来**，合格的**不误报**。

没有靶场的检查，等于没有检查——代码读起来对，不代表它判得对。

## 目录

```
SKILL.md                     三个模式与红线（给 AI 读的入口）
references/format.md         CONVENTIONS.md 的格式与检查契约
references/report.md         报告格式与字段定义
references/writing-rules.md  怎么把规则写到判得动
scripts/audit.py             scan / report
scripts/conventions.py       规则文件解析与自检
scripts/checks/              skill 自带的通用检查
scripts/verify.py            靶场自检
assets/CONVENTIONS.template.md   新工程起点
assets/rules-catalog.md          通用规则候选库（按需挑选，不默认生效）
fixtures/                    违规 / 合格样例
```

## 为什么单独一个仓库

这个 skill 跟具体工程无关，也不该跟着某个工程的 `.git` 走。放在工程的 `.github/skills/code-conventions/` 下便于本机直接使用，同时它自己是独立仓库，可以推到别处、被别的工程复用。

## License

MIT
