---
name: dharma-edit
description: 将核听结果整理为逐讲阅读稿并核查正文、科判、术语、未决项和来源。
---

# dharma-edit

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要含预校勘的核对目录、对应的正式核听库和本课整理规则。已有草稿或存疑先回核听。可用 --lesson 指定单讲试跑，交付前重做全书。

## 命令

```text
dharma-scribe edit prepare "{course}" --collation "{collation}"
dharma-scribe validate manuscript "{course}" "{manuscript}"
```

## 输出与验收

检查 manuscript/edit-* 的 index.md、各讲 JSON、Markdown、CSV 与 queue.json。{manuscript} 为完整版本目录。reports/validation-* 内的 trace.csv 应能从合并段回查音轨，checks.csv 汇总异常。

## 人工判断

正文改动交负责人。人工修订在 configs/revisions.json 留下 basis、status、text 和 reason。不要自动生成 approved 裁定，不用工作草稿或模型投票替代正式记录。

## 异常恢复

校验码 3 先读 issues.json。来源变化先查输入摘要，修订依据变化先核实旧裁定。复评后仍用同一 collation 与 desk 重做整理和校验，保留旧版本。

## 虚构微型课演练

只用于按手册创建的独立演练课程。

```demo
dharma-scribe edit prepare "{course}" --collation "{collation}"
dharma-scribe validate manuscript "{course}" "{manuscript}"
```
