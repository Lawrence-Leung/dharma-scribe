# 多稿对齐、字错率与核听队列

先使用已有运行做比较。无需再次推理或下载模型。正式评测前用 status 检查转写是否齐全。collate 以只读方式核查计划、账本和已完成结果，不修改识别稿。

```powershell
dharma-scribe collate "../示例课" --run "../示例课/runs/运行目录"
dharma-scribe collate "../示例课" --input "../示例课/configs/drafts.json" --reference "../示例课/configs/gold.json" --rules "../示例课/configs/rules.json" --seed 2026 --audit-rate 0.125
```

两种入口任选其一。--reference、--rules、--seed、--audit-rate 和 --tolerance-ms 均可与任一入口使用。每次在课程 indexes 下建立新的 collation 目录。先查看 manifest.json、report.json 和 issues.json。返回 3 表示存在损坏、未就绪、未能定位等输入问题。正常的稿间差异和核听候选不产生错误退出码。

## 自备多稿数据

UTF-8 JSON 示例中 course_id 换为本课程实际值。parts 表示主时间轴，id 全局唯一。start、end 为原音在 16 kHz 单声道时间轴上的样本位置，左闭右开。file 可放本地 WAV 绝对路径；没有切片时填 source 原音路径并使用起止时间回听。

```json
{
  "course_id": "sample",
  "parts": [{"id":"s1","audio":"talk","start":0,"end":32000,"file":"sample.wav"}],
  "streams": {
    "first": {"family":"nano","rows":[{"id":"s1","audio":"talk","start":0,"end":32000,"text":"窗台上没有雨。"}]},
    "second": {"family":"nano","rows":[{"id":"s1","audio":"talk","start":0,"end":32000,"text":"窗台上没有雨"}]},
    "third": {"family":"para","rows":[{"audio":"talk","start":0,"end":16000,"text":"窗台上"},{"audio":"talk","start":16000,"end":32000,"text":"有雨"}]}
  }
}
```

- 同一模型的不同配置应填同一 family。工具逐对列差异并标明同源关系，不按票数选稿。单配置运行只能检查该配置；要发现整组缺失，需把预期配置列出并提供空 rows。
- 同轨按时间排序。主区间不得重叠。跨界切分取共同窗口，保留原始分块，不把整段识别文重复分给两个参考段。默认 100 毫秒边界容差，可在 0–1000 毫秒调整。对两边都覆盖至少 80% 的近似一对一错位标记复核。长段连续跨界可能合并成较大窗口。
- 检查时间重叠、缺口、错位及相邻稿尾稿首至少 4 个相同的规范化字符。真实念诵也可能重复，工具不自动删句。区间未匹配的原记录存入 issues.json。
- 空字符串表示实际空输出；没有对应时间记录表示缺稿。前者有有效参考时计删除，后者单列缺失，不虚构字错率。

## 课程规则与人工参考

rules.json 示例。names 为需要核对的词，suspect 为疑写到候选正写的关系，homophones 每组列出待检写法，quotes 放原句。

```json
{"names":["云先生"],"suspect":{"芸先生":"云先生"},"homophones":[["原来","园来"]],"quotes":["细雨落窗台，山间春意起。"]}
```

工具标记标点或格式、口语、同音候选、专名、数字、否定词、疑似漏句、引文等。规则基于字面匹配；同音候选限于给定词组，数字和否定词可能有误报。引文按标点分句，检查至少四字的完整句是否只在一侧命中。六字以上连续增删提示漏句。三稿一致但命中已知疑写也会入队。输出都是核听线索。

gold.json 以主片段 ID 关联，重复的相同记录只算一次；有冲突需先裁定。正文用 text，非计分记录填 score 为 false。groups 可定义历史批次或评测子集，versions 可保留指定子集的旧文本。

```json
[{"id":"s1","text":"窗台上没有雨。","score":true,"kind":"讲解","groups":["first-pass"],"versions":{"first-pass":"窗台上没有雨"}}]
```

规范化对双方做 NFKC、小写化并保留字母与数字，包括汉字。不去语气词、不改写数字或专名。每个完整窗口计算最少字符编辑次数。等代价时优先替换，再删除，再插入。各组分别累计后计算 CER = (S + D + I) / N。分组交叉时不能相加。合并窗口需要全部片段有可计分的人工参考，子集只收共同成员。没有参考则仅报告稿间差异，metrics 为空。

## 输出与回听

| 文件 | 用途 |
| --- | --- |
| aligned.json | 逐窗原稿、规范化副本、分块、配置对、差异位置及模型家族 |
| report.json、metrics.csv、scores.json | 汇总、分组统计与逐窗计数；CSV 中 CER 为小数 |
| references.json、excluded.json | 参考快照和非计分片段的非空输出情况 |
| examples.json、agreement-differences.json | 专名与引文候选错误样例、模型一致但与人工参考不同的窗口 |
| review.json、review.csv | P0 至 P2 与 P3 抽查项，附时间、理由及音频位置 |
| focus.csv | 排除已全覆盖人工记录的 P0、P1 与 P3 抽查项；P2 另按需查看 |

P0 优先核听否定词、数字、专名、引文、缺稿及错位。P1 复核重复、重叠、切分、空稿、长增删及只有一个模型家族的窗口。P2 是其他文字差异。P3 是两家模型的全部稿件规范化后一致且没有高优先级标记的窗口。按种子、音轨和片段标识排序，抽取 P3 数量乘比例后向上取整的窗口。默认比例 1/8。人工参考不参与抽样排序。

回听时从 CSV 查片段、文件和毫秒位置。合并窗口列出多个文件，按顺序听。若目录迁移导致旧路径失效，应按 WAV 哈希重新匹配。当前命令不写入任何人工裁定，可用[通用核听台](review.md)载入结果。
