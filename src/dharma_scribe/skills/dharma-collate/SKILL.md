---
name: dharma-collate
description: 对齐多模型转写、核对异文、检索证据并生成预校勘和人工核听队列。
---

# dharma-collate

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要完整运行或含相同课程标识的本地输入包。{references} 和 {glossary} 指各自索引版本。没有文献时去掉文献参数，保留 --precheck。

## 命令

```text
dharma-scribe collate "{course}" --run "{run}" --references "{references}/references.json" --glossary "{glossary}" --precheck
```

## 输出与验收

也可用 --input "{bundle}" 替换 --run。按需加 --rules、--books 或 --editorial。核对 indexes/collation-* 的 aligned.json、report.json、suggestions.csv、review.csv、focus.csv 和缺稿计数。各候选保留完整原稿，建议独立存放。

## 人工判断

否定、数字、人名、专名和引文边界仍由人听辨。引用命中仅作线索。切勿以多数结果自动覆盖已核内容。

## 异常恢复

先查输入是否完整。任务缺件回到原运行核验，不重新全量转写。修订文献或规则后另建核对版本。若只是试转写样本，返回 dharma-asr-benchmark。

## 虚构微型课演练

只用于按手册创建的独立演练课程。

```demo
dharma-scribe collate "{course}" --run "{run}" --references "{references}/references.json" --glossary "{glossary}" --precheck
```
