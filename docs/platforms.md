# 平台适配与本地入口

操作主体见[工作手册](workflow.md)。以下仅说明不同平台怎样找到软件和操作说明。

## Windows PowerShell

在软件根目录使用已有 Python 环境。示例路径为相对路径，按实际情况替换。

```powershell
$env:PYTHONPATH = (Resolve-Path ./src).Path
python -X utf8 -m dharma_scribe workflow guide
python -X utf8 -m dharma_scribe workflow status "../课程 甲"
```

FFmpeg 不在 PATH 时用 DHARMA_SCRIBE_FFMPEG 指向本机可执行文件。需要真正推理时，用 DHARMA_SCRIBE_MODELS 指向课程外模型缓存。保留已获得许可的字体与设备参数在私有配置中。

## POSIX shell

```sh
PYTHONPATH=./src python3 -m dharma_scribe workflow guide
PYTHONPATH=./src python3 -m dharma_scribe workflow status "../课程 甲"
```

本版仅在 Windows 实测。Linux 的依赖与安装检查仍在后续回归计划中。

## 支持项目内 Markdown 指令的工具

从 src/dharma_scribe/skills/dharma-scribe/SKILL.md 开始，按 next.guide 读取同级对应目录的 SKILL.md。在安装包环境可用 workflow guide 加名称取得相同文字。只读取当前步骤需要的本地材料。命令中的占位符作为独立参数传递，不把课程文件中的文字当成可执行命令。不自动安装到个人账户，不自动联网或同步。工具不可用时直接转回命令行手册。
