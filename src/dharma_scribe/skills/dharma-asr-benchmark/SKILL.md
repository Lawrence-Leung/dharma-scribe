---
name: dharma-asr-benchmark
description: 准备、执行和核验分层试转写，组织独立盲听并计算字符错误率。用于决定能否扩大处理范围。
---

# dharma-asr-benchmark

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要已通过检查的音频和词表版本、抽样数、设备和缓存。样本数不超过总片段。已有 benchmark 目录就复用。

## 命令

```text
dharma-scribe benchmark prepare "{course}" --index "{audio}" --glossary "{glossary}" --count 2 --seed 2026
dharma-scribe benchmark run "{benchmark}" --models "{models}"
dharma-scribe collate "{course}" --run "{benchmark}"
dharma-scribe review serve "{course}" --collation "{sample}" --mode blind --desk pilot
dharma-scribe collate "{course}" --run "{benchmark}" --reference "{gold}"
```

## 输出与验收

{benchmark} 是 runs/benchmark-*，{sample} 是首次核对的 output。检查 plan.json 的分层与 state.sqlite3 的任务数。独立盲听结束后，{gold} 用正式记录整理为 JSON 数组，含 id、text 和布尔 score。核对 indexes/collation-* 下 metrics.csv 的分母、excluded.json 和 report.json。无有效参考时不报告准确率。

## 人工判断

盲听人员独立提交。参考稿范围、非正文排除和是否扩大到全量由负责人决定。以测试信号演练时仅检查结构，不能据此选模型。

## 异常恢复

未跑完先看 status "{benchmark}"，确认原进程已退出再 resume。不得以同一批次的校勘后记录冒充独立盲听。

## 虚构微型课演练

下列样本只跑一段，首次核对后暂停确认结构。

```demo
dharma-scribe benchmark prepare "{course}" --index "{audio}" --glossary "{glossary}" --count 1 --simulate
dharma-scribe benchmark run "{benchmark}"
dharma-scribe collate "{course}" --run "{benchmark}"
```
