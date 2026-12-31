# 音频、参考资料与热词

在独立的课程目录保存配置和结果，原音和讲义可以放在课程之外。以下示例使用安装后的命令。运行源码时用 `python -m dharma_scribe` 替代 `dharma-scribe`。文件名与配置均用 UTF-8，CSV 可带 BOM。所有命令行相对路径以当前工作目录为起点。

## 一、最短试跑

```powershell
dharma-scribe init "../试验 小课" --demo
dharma-scribe references build "../试验 小课"
dharma-scribe doctor "../试验 小课"
```

示例只有虚构文字，没有真实音频。建空白课请去掉 `--demo`。各次运行都在 indexes 或 glossary 下新建带 UTC 时间和随机后缀的目录。标准输出包含 output 路径。manifest.json 最后写入，含课程 ID、软件版本、配置和输入表哈希及统计。没有 manifest 的目录为未完成运行。退出码 3 时先查看 issues.json，再修订输入重跑，旧输出留存。

## 二、音频清点与分段

音频组通过 `python -m pip install ".[audio]"` 安装 NumPy。FFmpeg 需本机另备，放入 PATH 或用环境变量 DHARMA_SCRIBE_FFMPEG 设置可执行文件的路径。无需 ffprobe。运行时一次将一整条录音解码到内存，约每小时 110 MiB 的 16 kHz 单声道 PCM，另需解码和分析内存。

在 project.yaml 的 JSON 配置中设置 tracks 和 lessons，保留其余字段。例如单轨课程用 `"tracks": ["talk"]`。要检测整讲缺失，需先列出全部预期讲次。双轨课程也可为个别讲次指定单轨。

```json
{
  "tracks": ["talk","rest"],
  "lessons": [{"id":"01"},{"id":"02","tracks":["talk"]}]
}
```

默认递归读取 sources/audio 中的 MP3 和 WAV，排除以 ._ 起始的伴生文件。按文件名数字推测讲次，多轨时查找相对路径中的轨道名。对于日期、数字混排、名称歧义，优先使用课程内 configs/mapping.json 或 `--mapping` 指定的人工映射。键为相对于音频根目录的路径，使用正斜杠。讲次、轨道和录音 ID 均用字符串。建议长期使用稳定的录音 ID。

```json
{
  "讲授/上篇.mp3": {"lesson":"01","track":"talk","id":"a1"},
  "静坐/上篇.wav": {"lesson":"01","track":"rest","id":"b1"},
  "讲授/下篇.mp3": {"lesson":"02","track":"talk","id":"a2"}
}
```

```powershell
dharma-scribe inventory "../我的课程" --source "../录音目录" --target 17 --overlap 120 --clips
```

- inventory.json 保存源路径、文件 SHA-256、原采样率、实际解码时长、样本数和 PCM 校验值。pairs.json 按讲次列出各轨录音 ID。
- issues.json 标出同一文件内容、同槽冲突、未配对、预期缺轨、映射无实物、解码失败及次序异常。错序检查比较同轨文件自然排序与预期讲序，不推断录音内讲授内容或真实日期。人工映射优先，重复文件不会被自动删除。
- segments.json 使用单声道、16 kHz、16 位有符号小端 PCM。start/end 为原始解码时间轴上的左闭右开样本位置，另有对应毫秒。clip_start/clip_end 是含上下文的切片边界；拼接使用主区间，不能重复拼接扩展部分。每条都有 WAV 哈希。可选 `--clips` 只导出主方案 WAV，按哈希命名。
- energy-v1 以 20 毫秒为一帧，在目标时长约三分之二至三分之四间寻找低能量停顿，接近目标者优先。长静音不跳过，持续发声按目标附近切分，短尾与上一段合并。短音频保持完整。目标 2–180 秒，每侧扩展 0 至目标时长的四分之一。禅修的长停顿保留在时间轴内，可选择更长的目标时长。

### 保留既有时间轴

```powershell
dharma-scribe inventory "../我的课程" --source "../录音目录" --baseline "../旧运行/segments.json" --target 19 --overlap 180
```

也可传入包含录音ID、片段ID、起样本、止样本不含、WAV_SHA256 的旧分段 CSV。按原轨道内顺序校验连续性、覆盖和每段 WAV 哈希。旧分段为主，新策略写到 candidate.json，diff.json 对每个旧段列出所有相交新段。same_interval 表示主区间相同，reusable 还要求 WAV 校验值相等。哈希一致只表示音频相同，不代表人工稿自动获准迁移。遇到源文件或解码器变化请先核对版本和原件哈希。切勿将失败的部分结果当作完整基线。

## 三、讲义与校对文本

```powershell
dharma-scribe references build "../我的课程" --source "../讲义/段落.csv" --outline "../讲义/科判.csv" --verses "../讲义/原颂.csv" --links "../讲义/讲次.csv"
```

四个参数均可省略。默认从 sources/references 导入正文，可用 --source 指定单文件或目录。多文献的显式段落 ID 必须唯一。结构表宜另放 configs。支持下列格式：

- CSV 段落表使用 id、text、page、page_end、pdf_page、pdf_end、section、note。正文 text 必需。也识别旧表的段落ID、段落原文含注号、书页起止、PDF页起止及原注。
- TXT 和 Markdown 按非空行定位，保留行号，支持 `〔书页 001 · PDF 005〕` 形式的页标。EPUB 按书脊顺序定位 XHTML 章节及元素，不虚构固定页码。PDF 原件需先提供校对后的文字或索引，本版不做 OCR。
- 科判表使用 id、parent、title、path。原颂表使用 id、text、section、paragraph、page、pdf_page。讲次表使用 lesson、unit，每行一对。一个原颂可对应多讲，一讲可含多颂。无颂讲次使用空 unit 或仅在课程配置中声明。
- references.json 保存 paragraphs、sections、units、lessons 和 notes。自动定位只接受忽略空白后唯一匹配的段落；重复、缺失、异文、无效上级及未分配条目进入待核清单。正文、原颂和异文均保留，不以讲义原课次推断辅导讲次。原注可通过编号反查所属段落。

## 四、热词

全局表默认 configs/global.csv，逐讲表默认 configs/local.csv。全局表至少要有表头。词条本身必填，异写用竖线分隔，仅作证据。逐讲词可直接指定 lesson，也可指定 unit 并通过参考索引展开到多讲。不要将易混词当成自动替换规则。

```csv
term,status,source,aliases
窗台,enabled,试课底稿,窗臺
雨声,candidate,初听,
```

```csv
term,lesson,status,source
屋檐,01,confirmed,复核
窗台,02,exclude,第二讲排除
```

```powershell
dharma-scribe glossary build "../我的课程" --global-file "../我的课程/configs/global.csv" --local-file "../我的课程/configs/local.csv" --references "../文献运行目录/references.json"
```

- confirmed 表示人工确认，enabled 表示配置启用，candidate 为待选，exclude 表示排除。缺省为 candidate。仅在明确加 `--candidates` 时导出候选。逐讲排除可屏蔽全局词，同一范围有冲突时排除优先并报待核。
- evidence.json 记录来源文件、行号、适用范围、原段落、原注、异写及状态。prompts.json 按全局键 * 和讲次键导出 Nano 的 hotwords 数组与 SeACo 的 hotword 空格串。无词时后者为 null。含空格条目不自动拆词，列入待核。输出不调用 ASR。
