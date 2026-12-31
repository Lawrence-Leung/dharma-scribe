---
name: dharma-review
description: 启动本地核听台，管理盲听、稿件对照、存疑复评、旧库迁移、备份和恢复。
---

# dharma-review

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要核对目录和与之相符的课程，用 workflow status 返回的 review.desk 填写 {desk}，也可省略 --desk 沿用本课默认库。独立盲听使用全新库名。需要复核底稿时加 --manuscript 和 --validation。

## 命令

```text
dharma-scribe review serve "{course}" --collation "{collation}" --mode compare --desk "{desk}" --port 0
dharma-scribe review export "{course}" --desk "{desk}"
```

## 输出与验收

启用本机回环服务。将终端地址交给核听人员。停止服务后核对 review 下的工作库及 export-* 中的 submitted.csv、review.sqlite3、conflicts.csv 和 manifest.json。正式记录与草稿分开计数。

## 人工判断

定位状态返回的 segment，停在此处等待人工操作。核听人员自行听辨、填写、提交或复评。不得由 Agent 揭示盲听候选、代填、自动通过或批量清空存疑。关闭后用同一库和核对目录重开，再查状态。

## 异常恢复

法音录备份先用 review verify "{course}" "{snapshot}" 核对三个文件，恢复到同一课程的新库。旧版 v2、v3 迁移前先运行 review import "{course}" "{snapshot}"，核对字段、映射和冲突，确认后加 --apply。已有提交先导出。旧片段映射用 --mapping。恢复用 review restore "{course}" "{snapshot}" --desk recovered，目标必须是新库。

## 虚构微型课演练

演练也要停在人工环节。测试音没有人声，仅由演练者按手册中的虚构台词录入。确认提交后再导出。

```demo
dharma-scribe review serve "{course}" --collation "{collation}" --port 0
dharma-scribe review export "{course}"
```
