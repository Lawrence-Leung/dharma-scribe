# 本地课程工作手册

不启用 Agent 也能完成本手册全部步骤。命令行使用已安装的 dharma-scribe。源码启动和不同平台的路径写法见[平台说明](platforms.md)。[音频与参考资料](inputs.md)、[识别](asr.md)、[评测](collation.md)、[核听](review.md)、[整理](editorial.md)、[出版](publishing.md)分别说明真实数据处理。

## 先看当前状态

```demo
dharma-scribe workflow status "{course}"
dharma-scribe workflow settings "{course}"
```

以现有课程目录替换 {course}。status 返回相对路径和下一步建议，不运行识别、不修改核听库。settings 展示预设、课程实际值和不同于默认值的覆盖项。后者可能涉及内部说明，只在本机查看。新工程从下一节开始。

| next.action | 处理方式 |
|---|---|
| inventory、references、glossary | 检查已有输入，按缺少的阶段建索引 |
| benchmark、evaluate | 先验证模型，再试转写。人工判定是否做全量 |
| paused | 已请求暂停，待当前片段完成。核实资源和进程后，移走该运行目录中的 pause.request 再续跑 |
| check-worker、resume | 核实原进程是否仍在运行。只续跑同一个运行目录 |
| collate | 复用现有结果。不要重做全量识别 |
| review、resolve | 在给出的片段或校验清单处停下。人工裁定或复评后重查 |
| edit、validate、publish | 依据当前上游版本逐项处理 |
| inspect、proof、complete | 分别表示检查异常、已有内部校样、当前版本已生成。均不触发后台操作 |

人工判断以 next.manual 为准。退出码 0 表示命令成功，仍可能需要人工决定。3 要查看检查项，1 或 2 先修复错误。存在多个全量版本时按明确的运行目录选取，沿用原版本时不重新启动 transcribe。incomplete 也记录历史中断；后续成功的同类版本可继续使用，unresolved 表示仍待检查的目录。状态查询依据现有清单、任务和库，不能发现全部新增外部文件，新增或移动输入后应主动核对上游。

## 真实课程的模板与覆盖

使用 `dharma-scribe init "{course}" --title "{title}" --preset single` 建课。只在新的空目录执行。blank 为不限定轨道的默认模板，single 使用 talk，paired 使用 course 和 meditation，预设留存切片并对颂词分行。填写 project.yaml 的 lessons，例如 `[{"id":"01","title":"第一讲"}]`。允许逐讲指定 tracks。用不同的工程根目录隔离课程。

| 文件 | 设置与用途 |
|---|---|
| configs/audio.json | target 为目标秒数，overlap 为两侧各扩展的毫秒数，clips 决定是否留存切片 |
| configs/asr.json | profile 和 device 作用于 benchmark prepare 和 transcribe，不改变已冻结的运行计划 |
| configs/review.json | 默认核听库、模式和端口。独立盲听另用新库，恢复必须显式指定新库名 |
| configs/editorial.json | 预校勘和整理规则，更新后从 collate 开始重建 |
| configs/global.csv、local.csv | 填写热词和课次适用范围。空表只含表头，不会加入示例词 |
| configs/outline.csv、verses.csv、links.csv | 需要科判及原文时填表，并通过 --outline、--verses、--links 传入 |
| configs/*.template.json | 按需复制去掉 .template 并填写。包括人工配对、参考书摘录、人工修订、出版信息。参考书用 --books 指定 |

软件内 profiles 保存基准。建课时写入可编辑的完整文件，修改已选预设名不会清空原有覆盖。命令行显式参数优先于课程文件，例如 --no-clips 可以临时关闭留存切片。audio 的清单、ASR 的 plan.json、collate 的 materials.json 和出版的 settings.json 记录本次实际参数。音频清单与 ASR 计划中的 settings 保留建课预设、课程覆盖 overrides 和本次调用差异 invocation。对旧工程只读检查，不为其补写模板。

## 两讲演练

下面各代码块只用于虚构课程。需要 NumPy 和 FFmpeg，不需模型、联网、PDF 字体或真实讲授音频。每次执行一条命令。将每步 JSON 中的 output 作为对应的后续路径，路径包含空格时保留引号。可在任意两步之间查询状态。不要把模拟结果当作真实识别效果。

### 1. 初始化和清点

```demo
dharma-scribe init "{course}" --demo
dharma-scribe doctor "{course}" --json
dharma-scribe inventory "{course}" --source "{course}/sources/demo-audio" --clips
```

仅使用 sources/demo-audio 里的两段合成测试音。确认音频清单为 2 讲、2 轨、2 段，记录 {audio}。

### 2. 文献与词表

```demo
dharma-scribe references build "{course}"
dharma-scribe glossary build "{course}" --references "{references}/references.json"
```

依次取得 {references} 和 {glossary}。本课无颂，允许零条热词。以下只查内置注册表。

```demo
dharma-scribe models list
```

### 3. 试转写和范围确认

```demo
dharma-scribe benchmark prepare "{course}" --index "{audio}" --glossary "{glossary}" --count 1 --simulate
dharma-scribe benchmark run "{benchmark}"
dharma-scribe collate "{course}" --run "{benchmark}"
```

将 prepare 的 output 记为 {benchmark}。确认 1 段 × 3 配置全部成功，查看核对报告。此处的扩大范围只针对虚构练习。真实课程须先由人核听样本并决定。

### 4. 中断和续跑

```demo
dharma-scribe transcribe "{course}" --index "{audio}" --glossary "{glossary}" --limit 2 --simulate
dharma-scribe status "{run}"
dharma-scribe resume "{run}"
```

首条返回的 output 是 {run}。确认首批完成 2 项、剩余 4 项。重开终端仍可用原路径 resume，完成后共 6 项。

### 5. 交叉核对与人工停点

```demo
dharma-scribe collate "{course}" --run "{run}" --references "{references}/references.json" --glossary "{glossary}" --precheck
```

使用本次返回的 {collation}，不能误用前面的样本核对目录。检查状态会提示第二讲的异文。下列两条命令之间要先进行人工练习，关闭核听服务后再导出。

```demo
dharma-scribe review serve "{course}" --collation "{collation}" --port 0
dharma-scribe review export "{course}"
```

浏览器打开终端显示的本机地址。虚构台词由演练者扮演核听人录入，音频只含测试信号。第一讲为“雨点落在窗台上。”，第二讲为“雨停了，瓦片还在滴水。”。提交第一段，第二段先存草稿，关闭服务后重查状态。应提示回到第二段。用同一条 serve 命令重开，确认文字仍在。提交第二段时勾选存疑；再重开复评，按虚构台词解除存疑。导出后应有两份正式记录，零草稿、零存疑。真实材料由核听人员独立裁定。

### 6. 整理、校验和交付

```demo
dharma-scribe edit prepare "{course}" --collation "{collation}"
dharma-scribe validate manuscript "{course}" "{manuscript}"
```

分别取得 {manuscript} 和 {validation}。检查两讲顺序、段落来源和未决数。只在本演练中已预填虚构出版信息。

```demo
dharma-scribe publish "{course}" --manuscript "{manuscript}" --validation "{validation}" --profile epub-reflowable
```

检查 dist 下的 manifest.json 和 EPUB，确认两讲皆可访问、无多余禅修册，状态为 complete。关闭 Agent 后直接使用同样的本地文件与命令即可续做。

### 7. 复验备份

第 5 步导出的目录记为 {export}。在同一课程中指定一个未使用的库名。自动演练会在导出后立即执行这两项检查，仍用原库完成整理。

```powershell
dharma-scribe review verify "{course}" "{export}/review.sqlite3"
dharma-scribe review restore "{course}" "{export}/review.sqlite3" --desk recovered
```

确认 files_checked 为 3，恢复结果 completed 为 2，drafts 和 flagged 都为 0。按第 5 步启动核听台时追加 `--desk recovered`，对照两段文字与状态。不要将导出文件交给旧版导入命令。

## 可选的项目内操作说明

运行 `dharma-scribe workflow guide` 列出十个入口，追加完整名称可直接阅读，如 `dharma-scribe workflow guide dharma-scribe`。说明随源码和 wheel 提供，不要求注册个人账号或开启外部服务。全部真实资料仅供本地处理，对外发送前须另行确认。
