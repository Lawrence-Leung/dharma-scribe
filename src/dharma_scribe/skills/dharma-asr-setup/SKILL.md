---
name: dharma-asr-setup
description: 准备离线识别环境，检查模型注册表、依赖、缓存、许可证和文件完整性。
---

# dharma-asr-setup

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要软件源码目录、独立 Python 环境、课程路径和课程外的可信模型缓存。已有安装时跳过依赖安装。离线安装示例使用已准备的本地 wheel 目录。

## 命令

```text
python -m pip install --no-index --find-links "{wheels}" ".[audio,asr]"
dharma-scribe doctor "{course}" --models "{models}" --json
dharma-scribe models list
dharma-scribe models verify --models "{models}"
```

## 输出与验收

doctor 检查音频、设备与 ASR 依赖。models list 读注册表，verify 比对文件大小与摘要，结果在终端，不导出权重。要用的模型 issues 必须为 0。仅做模拟演练时不需要模型或 ASR 包。

## 人工判断

实际设备、授权和下载由负责人决定。只有明确同意联网且已接受相应许可时才使用 models download --models "{models}" --model nano --accept-license。不要发送录音、词表或配置。

## 异常恢复

缓存损坏时保留原件，改用可核验的独立缓存，再次 verify。没有可用设备时列出影响，不能私自切换云服务。

## 虚构微型课演练

只用于按手册创建的独立演练课程。

```demo
dharma-scribe models list
```
