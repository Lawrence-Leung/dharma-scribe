---
name: dharma-transcribe
description: 在试转写通过后按本地配置执行批量识别，查询原任务进度或安全续跑。
---

# dharma-transcribe

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要已核验的音频索引、词表目录、缓存与设备。先查 workflow status。仅当需要新的运行且尚无可用全量结果时使用 transcribe。{run} 为其 output。

## 命令

```text
dharma-scribe transcribe "{course}" --index "{audio}" --glossary "{glossary}" --models "{models}" --profile triple --limit 10
dharma-scribe status "{run}"
dharma-scribe resume "{run}" --models "{models}"
```

## 输出与验收

runs/transcribe-* 的 plan.json 固定配置和时间轴，state.sqlite3 记录进度，results 逐项落盘。检查 states.success 等于 total、失败及未执行均为零。三配置总数为片段数乘三。旧版按段指定完整词表时用 --segment-terms 指定全量映射，核对 plan.json 中各段的 hotwords。完成后转 dharma-collate。

## 人工判断

模型、设备、热词和时间轴改变时先说明影响，由负责人决定是否另开版本。若重复执行 transcribe 将新建运行，不能用于恢复。

## 异常恢复

若状态为 paused，保留现场，待负责人确认后移走 pause.request。进程活跃时只查询。确认写入已停，再对同一目录 resume。它复核已有摘要，保留有效结果，异常旧件隔离到 history。计划或依赖不符时先保留现场。

## 虚构微型课演练

仅用内置测试信号。首批两项完成后查台账，再续跑同一版本。

```demo
dharma-scribe transcribe "{course}" --index "{audio}" --glossary "{glossary}" --limit 2 --simulate
dharma-scribe status "{run}"
dharma-scribe resume "{run}"
```
