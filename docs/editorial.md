# 预校勘、逐讲整理与底稿校验

流程只读取本地文件。版本目录含音频位置、私人记录、人工备注和引文，保存在课程内。软件本身不携带课程数据。以下命令用已安装的命令行，在 PowerShell 中执行。源码运行时可用 `python -m dharma_scribe` 替代 `dharma-scribe`。

## 最短流程

```powershell
$course = "..\课程 甲"
$run = "..\课程 甲\runs\上次转写"
$refs = "..\课程 甲\indexes\参考版本\references.json"
$terms = "..\课程 甲\glossary\词表版本"
$c = dharma-scribe collate $course --run $run --references $refs --glossary $terms --books "$course\configs\books.json" | ConvertFrom-Json
$m = dharma-scribe edit prepare $course --collation $c.output | ConvertFrom-Json
$v = dharma-scribe validate manuscript $course $m.output | ConvertFrom-Json
dharma-scribe review serve $course --collation $c.output --references $refs --manuscript $m.output --validation $v.output --open
```

- 先用 `references build`、`glossary build` 生成本课索引。没有这些资料时省去三个资料参数，使用 `--precheck` 即可。旧稿支持 `--input` 替换 `--run`。传入任一资料参数即启用预校勘。`--reference` 单数仍是评测用的人工作答，`--references` 复数是文献索引。`--rules` 负责多稿比较，`--editorial` 控制整理规则。
- 优先用明确的 `lesson`、`track`。旧时间轴没有这两列时，按音轨 ID 的首个短横线分隔。课程的 `lessons` 数组决定顺序，各讲可单独配置 `tracks`、`title` 和编注字符串数组 `annotations`。无颂时省略科颂区，多颂按关联次序逐对展示。可重复给出 `--lesson L01` 试跑部分讲次。局部校验只检查选定范围。文件序号与课程顺序一致。
- `edit prepare` 默认读取本课已有 main 库，其他核听库用 `--desk 库名` 选择，`review serve` 也要选同一库。只用正式记录，草稿留在 SQLite 中。先完成保存再整理。独立盲听请另选空库。核听台“预校勘待裁定”用于查看未解决的模型差异，“引语与称谓核查”按校验快照定位段落。展开“预校勘建议与候选出处”可见原稿、机器建议、风险和底稿段落。核听台不会自动把建议填成正式稿。
- 核听或修订后重新执行后面三步。参考文件、规则、转写或词表变化则从 `collate` 重新开始。初次生成时无 main 库，核听台启动才会新建。每次生成写新目录，历史版本保持原样。命令返回 3 表示报告已出且有检查项，1 表示操作失败。

## 本地资料与课程规则

`configs/books.json` 是可选的参考书段落数组，每项需带书名、可复核定位和文字。摘录要在书名或定位中明确版本与覆盖范围。示例为虚构文字。

```json
[{"title":"雨声笔记 · 节选","locator":"第一卷，第八段","text":"细雨落在屋檐上。"}]
```

每份候选转写分别检索。统一字符宽度、大小写并忽略标点和空格，按至少六个连续字符找同文，每类保留最长的三处。短原颂可按完整短句匹配。讲义和原颂保留页码及编号。词表只使用适用范围内的 `confirmed` 词条，连同异写、来源文件与行号展示。启用的模型热词不自动视作已确认。命中只说明文字相同，缺少连续同文也可能是意引、日常对话、不同版本或资料覆盖不足。

`configs/editorial.json` 为默认规则文件，也可用 `--editorial` 指定外部 JSON。以下展示一套中文课程的选项。

```json
{
  "profile": null,
  "punctuation": true,
  "repetition": false,
  "fillers": ["呃"],
  "addresses": {"老师": "师父"},
  "pause": "〔停顿〕",
  "chant": "〔藏语念诵〕",
  "verse_lines": true,
  "join": 160,
  "headings": {"course":"课程辅导","meditation":"禅修指导"}
}
```

默认首份可用稿作底，指定配置缺稿时留空提示。共同窗口不把整段抄给多个片段。标点规则限重复标点与汉字间半角逗号。重复规则仅处理限定的口头填充词，默认关闭。语气词处理独立且后接逗号的指定字。选中“呃”还会处理无标点的段首犹豫声，默认不删。引语和高风险异文不自动改词。称谓仅提示候选，学校教师等用法需看上下文。确认的念诵按标记显示，汉藏混合保留可辨文字，不生成藏文。`pause` 可设为全角空格，用于禅修留白。普通正文在同一音轨内按 `join` 字数上限合并，0 关闭，历史阅读稿优先保留原段界。

## 人工修订与版本

从 `manuscript/edit-*/lesson-XX.csv` 的“修订基准”列获取相应片段的指纹。将人工修订保存在 `configs/revisions.json` 或显式传入 `--revisions`。键为稳定片段 ID，换行表示另起段落。以下占位指纹需换成本次实际值。

```json
{"part-A":{"basis":"从对照表复制","status":"approved","text":"雨停了。","reason":"结合录音复核"}}
```

`approved` 代表编辑明确裁定，`archive` 用于沿用历史阅读文字，保留机器提示。指纹包含片段、时间和音频摘要，以及正式记录或原稿。新核听改变依据时保留旧修订记录并列为未决，核对后再更新指纹。正式存疑必须先到核听台复评。请勿直接把机器建议批量改成已核定。直接编辑生成的 Markdown 只改变该快照，校验会报告变动。

## 从阅读段回查

- `indexes/collation-*/suggestions.csv` 列出时间、建议和依据。`aligned.json` 保留所有模型原稿。`materials.json` 保存本次实际使用的规则、词条和文献。
- `manuscript/edit-*/index.md` 连接各讲 Markdown 和对照 CSV。每讲 JSON 的 `blocks[].ids` 可回查 `rows` 中的原稿、人工记录、修订和音轨。`queue.csv` 与 `queue.json` 保留机器提示及存疑。正文没有核听人或本机路径。
- `reports/validation-*/trace.csv` 每条记录对应一个段落和一个来源片段。同段多行即合并来源。时间为原轨毫秒。`quotations.csv` 汇总缺少连续证据的引语。`checks.csv`、`issues.json` 和 `manifest.json` 给出检查项、输入摘要和范围。`pending`、`quote_unverified`、`address_context` 分别按片段、引语、称谓出现段落计数，可重叠。`stale_input` 或 `stale_collation` 表示输入已变动。漏讲、错序、科颂不符、来源损坏或修订冲突需检查后再用作出版输入。
