---
name: dharma-reference-index
description: 在本地建立讲义、科判、所依文本和词表索引。用于新课、增补文献或术语表更新。
---

# dharma-reference-index

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要课程根目录、获准使用的本地参考资料和词条来源。把文献放入 sources/references，关联表放 configs。无文献可只做 glossary build 并省略 --references。

## 命令

```text
dharma-scribe references build "{course}" --outline "{course}/configs/outline.csv" --verses "{course}/configs/verses.csv" --links "{course}/configs/links.csv"
dharma-scribe glossary build "{course}" --references "{references}/references.json"
```

## 输出与验收

{references} 为前一步 output。核对 indexes/references-* 下的 references.json 及段落页码、科判、所依文本、讲次多对多关系。configs/global.csv、local.csv 合成 glossary/glossary-* 内的 evidence.json 和 prompts.json。两种提示词应同源。

## 人工判断

不得将 candidate 冒充 confirmed。重名、异写、原文不符、未匹配讲次由负责人核定。无颂不虚构关联。

## 异常恢复

检查 issues.json，修正循环父级、无效编号或互斥词条，再生成新版本。保留原有运行、人工记录和旧词表，列明新增词条的适用讲次。

## 虚构微型课演练

只用于按手册创建的独立演练课程。

```demo
dharma-scribe references build "{course}"
dharma-scribe glossary build "{course}" --references "{references}/references.json"
```
