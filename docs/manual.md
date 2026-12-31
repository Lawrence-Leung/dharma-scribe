# 法音录操作手册

从[首次安装](quickstart.md)开始。第一次接手别人的课程，先确认课程目录、核听库、任务目录和上一位经办人的停点。已有课程不执行 init。即使目录里出现多个同名阶段，也须按任务清单确认正确版本。

## 按工作查阅

| 要完成的工作 | 操作说明 | 交接时留下什么 |
|---|---|---|
| 安装与检查依赖 | [快速入门](quickstart.md)、[支持环境](environment.md)、[平台入口](platforms.md) | 软件版本、可选功能的检查结果 |
| 建课和演练 | [工作流程与两讲样例](workflow.md) | 配置、工程目录和状态 |
| 录音配对、参考书和词表 | [输入手册](inputs.md) | 音频索引、文献索引、词表的 output |
| 试转写和全量 | [识别手册](asr.md) | 运行目录、采用配置、是否已同意扩大范围 |
| 三稿比较和核听队列 | [校勘与评测](collation.md) | 核对目录、参考分母、优先级 |
| 盲听、复评和旧台导入 | [核听台](review.md) | 库名、未决片段、正式导出 |
| 修订、引文和校验 | [逐讲整理](editorial.md) | 修订依据、底稿、校验目录 |
| 导出 PDF 或 EPUB | [排版、字体和试印](publishing.md) | 版次、读本、试读意见 |
| 换机、升级与异常 | [备份与回退](upgrade.md)、[常见故障](troubleshooting.md) | 原始备份、目标新库、检查结果 |
| 内部验收 | [回归](regression.md)、[独立试用单](trial.md) | 故障复现、复测记录、待定事项 |

## 一门真实课程从哪里开始

先在软件目录之外建立新课程。以下为单轨小样，录音、文献和出版信息由本课程负责人提供，真实录音不使用 --simulate。命令按顺序单条执行，每条后检查 `$LASTEXITCODE`。非零时先看错误或 issues.json。路径参数如含空格须加引号。

```powershell
$course = "..\课程甲"
dharma-scribe init $course --preset single --title "课程甲"
dharma-scribe workflow settings $course
```

填写 project.yaml 的 lessons，例如 `[{"id":"01","title":"第一讲"}]`。将已获准使用的讲授录音命名为 01.wav 或 01.mp3 放入 sources/audio。有日期、混合编号或多轨时用 [mapping.json](inputs.md) 显式指定。将讲义放入 sources/references，无讲义可留空。词表在 configs 下，先核实讲次和专名再展开。保留原始文件，勿把其他课程的历史库直接放入新课。

```powershell
$audio = dharma-scribe inventory $course --clips | ConvertFrom-Json
$refs = dharma-scribe references build $course | ConvertFrom-Json
$terms = dharma-scribe glossary build $course --references "$($refs.output)/references.json" | ConvertFrom-Json
dharma-scribe workflow status $course
```

核对音轨、片段数、讲次、词表和异常数。记录以上三个 output。先按[支持环境](environment.md)选择能运行模型的解释器并核对缓存，以下例子使用本机首张可用 CUDA 显卡，必要时换为 cpu。

```powershell
dharma-scribe models verify
$sample = dharma-scribe benchmark prepare $course --index $audio.output --glossary $terms.output --count 1 --device cuda:0 | ConvertFrom-Json
dharma-scribe benchmark run $sample.output
dharma-scribe status $sample.output
$check = dharma-scribe collate $course --run $sample.output | ConvertFrom-Json
dharma-scribe review serve $course --collation $check.output --desk pilot --port 0 --open
```

播放原音，逐项核对专名、数字、否定和引文。试验库 pilot 与正式库 main 隔离。结束时先保存，再回到终端按 Ctrl+C。记录是否接受该配置。评测分数只覆盖有人工作为参照的片段。

## 获准后运行全量

多小时作业请从本机终端启动，保持供电和系统唤醒。终端关闭或系统重启后，按同一运行目录恢复。本版没有安装后台守护服务。任务未返回时从另一终端查 workflow status，记录 runs 下的运行目录。中断用 resume，重新调用 transcribe 会创建另一轮。

```powershell
$run = dharma-scribe transcribe $course --index $audio.output --glossary $terms.output --profile triple --device cuda:0 | ConvertFrom-Json
dharma-scribe status $run.output
$coll = dharma-scribe collate $course --run $run.output --references "$($refs.output)/references.json" --glossary $terms.output --precheck | ConvertFrom-Json
dharma-scribe review serve $course --collation $coll.output --desk main --mode compare --port 0 --open
```

全量核对前须确认总数、成功数一致且无失败。按[核听说明](review.md)处理疑点。核听后导出并核验，保留整套快照。

```powershell
$backup = dharma-scribe review export $course --desk main | ConvertFrom-Json
dharma-scribe review verify $course "$($backup.output)/review.sqlite3"
$book = dharma-scribe edit prepare $course --collation $coll.output --desk main | ConvertFrom-Json
$validation = dharma-scribe validate manuscript $course $book.output | ConvertFrom-Json
```

校验报告有异常时查看分类，返回相应步骤。核听或判定有改动须重新整理和校验。历史修订依据变化时旧稿保留，当前校样可能出现机器建议。特别检查低音量、静默、重复语句和引文，不自动把模型文字当成已核正文。

## 形成内部读本

把 configs/publishing.template.json 复制为 configs/publishing.json 并填写作者、版次与内部说明。已有配置则保留原件。无禅修轨先选择完整讲记，缺少许可明确的字体时可先用 EPUB。

```powershell
dharma-scribe publish $course --manuscript $book.output --validation $validation.output --profile epub-reflowable --proof
dharma-scribe workflow status $course
```

检查 manifest.json、目录链接、正文和版次。proof 表示仍须复核。正式交付由课程负责人决定。对外只取获准的读本，核听数据库、底稿和路径清单留在本机。
