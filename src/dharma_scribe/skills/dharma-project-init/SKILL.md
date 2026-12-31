---
name: dharma-project-init
description: 为新课程建独立目录，检查本地环境，清点音频和分段，定位重复、漏轨或配对问题。
---

# dharma-project-init

已有课程先运行 `dharma-scribe workflow status "{course}"`。目标不存在时才建课。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要空路径、课程名、讲次与预期轨道。现有工程只做状态检查。不要把旧工程当作空模板或把课程建在软件目录。

## 命令

```text
dharma-scribe init "{course}" --title "{title}" --preset single
dharma-scribe doctor "{course}" --json
dharma-scribe workflow settings "{course}"
dharma-scribe inventory "{course}" --clips
```

## 输出与验收

init 后先填写 project.yaml 的 lessons 和 tracks。blank 不预设讲次，single 用 talk，paired 用 course 和 meditation。原音放 sources/audio，或 inventory 指定 --source。出现异名时从 configs/mapping.template.json 复制为 mapping.json，以相对文件名为键，填 lesson 和 track。输出 indexes/audio-*，核对 inventory.json、pairs.json、segments.json 和 issues.json。

## 人工判断

轨道归属、课程顺序、录音缺失和重新分段需负责人确认。doctor 的 WARN 仅影响相应可选功能。

## 异常恢复

已存在文件时不要重复 init。修复配对后重跑 inventory 产生新版本。有旧时间轴用 --baseline 指定旧 segments.json，审阅 diff.json。缺少解码工具先配置本机 FFmpeg 和音频依赖。

## 虚构微型课演练

仅在新的空目录建示例。单独使用内置测试信号目录。

```demo
dharma-scribe init "{course}" --demo
dharma-scribe doctor "{course}" --json
dharma-scribe inventory "{course}" --source "{course}/sources/demo-audio" --clips
```
