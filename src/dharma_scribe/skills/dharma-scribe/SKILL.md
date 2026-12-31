---
name: dharma-scribe
description: 检查本地课程进度、定位中断任务、汇总待决事项并选择下一步。适用于开始或继续处理课程时。
---

# dharma-scribe

先读状态，再按 next.guide 选择操作。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

只需要现有课程根目录。还没有 project.yaml 时先读 dharma-project-init。用 workflow guide 不带参数列出全部入口，带名称阅读下一份说明。路径占位符一律替换为实际本地参数。

## 命令

```text
dharma-scribe workflow status "{course}"
dharma-scribe workflow settings "{course}"
dharma-scribe workflow guide dharma-review
```

## 输出与验收

两次检查均不写工程。保留返回的相对版本路径、运行编号、未完成数和 next。用课程根目录拼接相对路径。settings 可含私人配置，只在本机查看。不要根据文件夹名称猜进度。

| 当前任务 | 对应入口 |
|---|---|
| 建课、诊断、音频清点 | dharma-project-init |
| 文献与词表 | dharma-reference-index |
| 离线推理环境准备 | dharma-asr-setup |
| 抽样、盲听与评测 | dharma-asr-benchmark |
| 负责人同意全量处理，或已有全量运行需要续跑 | dharma-transcribe |
| 对齐与预校勘 | dharma-collate |
| 核听、复评与导出 | dharma-review |
| 逐讲整理、修订与校验 | dharma-edit |
| 数字出版与印刷 | dharma-publish |

## 人工判断

next.manual 为真时，向负责人说明待决定内容并停止自动推进。review 交给核听人员，evaluate 等待样本判读，check-worker 先核实写入进程，resolve 逐项查看校验。proof 是已有校样，complete 表示本次读本完成。

## 异常恢复

resume 只对返回的运行执行。多个版本或检查异常时先核对输入摘要、desk 和阶段清单，不自动选用另一课程或覆盖文件。每次调用后重查状态。退出码 3 要读 issues，1 或 2 先修复调用。返回建议不是对下载、对外发送或发布的授权。

## 虚构微型课演练

在演练的每次阶段切换前检查，记录停止位置和相对路径。

```demo
dharma-scribe workflow status "{course}"
dharma-scribe workflow settings "{course}"
```
