# 数字出版与印刷

出版命令只读逐讲底稿和配套校验报告，在独立课程的 `dist/publish-*` 内生成一个新版本。EPUB 使用 Python 标准库，PDF 需在本地安装 `python -m pip install ".[publishing]"` 并配置可嵌入的 TrueType 字体。准备完依赖后可离线运行。

## 准备输入

1. 完成全课 `edit prepare`，再对该目录执行 `validate manuscript`。局部讲次试跑不能直接出版。
2. 准备 `configs/publishing.json`。下例是虚构课程，可先生成 EPUB。讲记依照底稿中的讲次顺序编排，禅修册只选取指定轨道并保留本讲所依文本。单轨课用 `all` 时自动略过没有内容的禅修册。
3. 检查书名、署名、说明、版次、课程标识与底稿，确认没有把核听人的个人信息、私人路径或工作备注写进正文。内容仍需复核时只输出内部校样。

```json
{
  "title": "听雨小课",
  "subtitle": "讲授记录",
  "practice_title": "静坐练习",
  "author": "示例讲者",
  "credits": ["示例讲者　讲授"],
  "edition": "第一版",
  "notice": "仅供内部试读",
  "preface": ["按录音顺序整理。"],
  "practice_preface": ["留白表示静默。"],
  "meditation_track": "meditation",
  "headings": {"talk":"课程讲授","meditation":"静坐引导"},
  "profiles": {"pdf-b5-print":{"inner":26,"outer":22,"size":12.5,"leading":22}}
}
```

可用 `titles`、`dates` 按讲次 ID 指定标题和日期，用 `labels` 按所依文本编号指定展示名，用 `root_title` 指定原文篇名。`filenames` 可按预设指定文件主名，不含扩展名和目录。默认采用预设名。

## 从命令行出版

```powershell
$course = "..\课程 甲"
$m = "..\课程 甲\manuscript\底稿版本"
$v = "..\课程 甲\reports\校验版本"
dharma-scribe publish $course --manuscript $m --validation $v --profile epub-reflowable --proof
dharma-scribe publish $course --manuscript $m --validation $v --profile pdf-b5-print --proof
dharma-scribe publish $course --manuscript $m --validation $v --profile all --proof
```

可选 `--config` 指向其他配置。`--proof` 只允许核听待决、引语、异写和称谓提示，封面与卷首标记“内部试读”。课程不符、来源异常、正文变化、结构错误、输入摘要不符时仍须先修复并重新校验。通过全部校验后可省略该参数。

| 预设 | 读本 | 默认纸型或显示方式 | 正文与行距 |
|---|---|---|---|
| pdf-b5-print | 完整讲记 | 176 × 250 mm，双面 | 12.5 / 22 pt |
| pdf-a5-print | 完整讲记 | 148 × 210 mm，双面 | 12 / 21 pt |
| pdf-small | 完整讲记 | 约 294 × 392 pt，单面 | 12 / 19.5 pt |
| pdf-a6-meditation | 禅修册 | 105 × 148 mm，双面 | 11.6 / 19.7 pt |
| epub-reflowable | 完整讲记 | EPUB 3，随设备重排 | 相对字号 |
| epub-meditation | 禅修册 | EPUB 3，随设备重排 | 相对字号 |

每种预设在 `profiles` 下独立覆盖。PDF 的 `width height inner outer top bottom` 使用毫米，`size leading` 使用磅。`binding` 取 `duplex` 或 `single`，双面采用奇数页左侧装订、偶数页右侧装订。`heading subheading verse` 为字号倍率，`pause` 控制静默留白，`breaks` 设置原颂断行标点，空字符串表示不主动断行。PDF 目录最右列跳讲首，带“禅修”的链接跳本讲禅修。页码以封面为第一页。EPUB 按文档和段落锚点导航，不沿用纸书页码。

## 字体与检查

PDF 在配置中添加 `fonts` 对象。`body` 必填，`heading`、`verse`、`small` 缺省时沿用正文字体。各项结构如下。

```json
{
  "body": {
    "path": "fonts/reading.ttf",
    "sha256": "填写实际文件摘要",
    "embedding": "subset",
    "basis": "填写允许嵌入文档的实际许可条款或依据位置"
  }
}
```

相对路径以出版配置目录为基准。用 `Get-FileHash -Algorithm SHA256` 计算摘要并转为小写。选用静态 TrueType 字体或集合的第一张字面。请先阅读许可，再填入依据。程序检查摘要、OS/2 嵌入限制、字形覆盖和 PDF 中的嵌入子集，不能替代许可核实。EPUB 不携带系统字体，实际字形由设备决定。

- `manifest.json` 记录版本、底稿、输入摘要、版式参数、输出摘要与校验统计。`settings.json` 保留课程配置。`issues.json` 记录预设失败原因。退出码 3 表示存在失败的预设，检查后新建版本。未通过回读的文件不会移入成品位置。
- 各预设的 `checks.json` 记录页码或阅读顺序、导航和检查结果。PDF 还保存跨页位置、行数、版心和链接目标。`sources.json` 按段落锚点关联底稿与片段，配合 PDF 的 anchors 或 EPUB 对应讲次文档回查。完整讲记保留讲末编注，正文圈码和注释可相互跳转。
- 只取各预设中的 PDF 或 EPUB 作为读者文件。配置、清单、来源与反馈均留在本地。印刷使用原尺寸、长边翻转，避免重复装订偏移。先试印相邻奇偶页与深层科判，再确定书脊。通过 `feedback.csv` 记录纸张、机型、软件、字号和具体位置。浏览器抽测不能代替实体设备试读。
