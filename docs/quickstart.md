# 法音录首次安装与快速入门

本页适用于 Windows 内部试用包 1.0.0rc1。准备一台有 Python 3.12 的电脑，使用普通账户。只练习虚构小课即可，无需显卡、模型、真实录音或 PDF 字体。演练会在本机开一个临时核听服务。

## 1. 核对压缩包

拿到 ZIP 和同级 SHA256SUMS.txt，在下载目录的 PowerShell 执行以下命令。将输出与清单中 ZIP 对应的一行比对。两者不一致时先停止，索取原包。

```powershell
Get-FileHash .\dharma-scribe-1.0.0rc1-windows.zip -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
Expand-Archive .\dharma-scribe-1.0.0rc1-windows.zip -DestinationPath .\法音录试用
Set-Location .\法音录试用
```

如已解压，直接打开含 wheel、安装说明和 dharma-scribe 子目录的那一层。不要在压缩包浏览窗口中运行。试用目录、环境和课程目录应相互独立。重复练习时选新的空目录。

## 2. 安装基础包

以下命令以当前解压目录为起点。若没有 py 启动器，用已安装的 Python 3.12 解释器替代第一行中的 `py -3.12`。

```powershell
py -3.12 -m venv ..\法音录环境
$py = (Resolve-Path ..\法音录环境\Scripts\python.exe).Path
$ds = (Resolve-Path ..\法音录环境\Scripts).Path
$env:PYTHONUTF8 = "1"
$env:Path = "$ds;$env:Path"
& $py -m pip install --no-index --no-deps .\dharma_scribe-1.0.0rc1-py3-none-any.whl
dharma-scribe --version
dharma-scribe interfaces
dharma-scribe doctor --json
```

应显示 `1.0.0rc1`。接口、工程、核听库、备份及运行计划版本均为 1。可选组件未准备时 doctor 可能提示 WARN。关闭窗口后重新打开，请回到解压目录并重设 `$py`、`$ds`、`PYTHONUTF8` 和 `Path`。无需重建环境。

## 3. 准备音频工具

另备与当前 Python 和 Windows 架构匹配的 NumPy wheel，以及已经验证来源的 FFmpeg。下例将它们放在解压目录旁边的“离线依赖”和“工具”文件夹。替换为本机实际路径。若 Python 环境已有 NumPy，跳过第一行。若 FFmpeg 已在 Path，可省略第二行并直接执行 `ffmpeg -version`。

```powershell
& $py -m pip install --no-index --find-links ..\离线依赖 numpy
$env:DHARMA_SCRIBE_FFMPEG = (Resolve-Path ..\工具\ffmpeg.exe).Path
& $py -c "import numpy; print(numpy.__version__)"
& $env:DHARMA_SCRIBE_FFMPEG -version
```

## 4. 选择演练方式

**独立试用的师兄**请直接使用[手动试用单](trial.md)。从[操作手册的两讲演练](workflow.md#两讲演练)开始，每步用自己的试验目录替换花括号。保留每个命令返回的 output 值。

**准备环境的同事**可以先做自动自检。测试脚本会为两个虚构课程分别模拟提交、保存草稿、复评、导出、恢复及 EPUB 出版，只接受新目录。

```powershell
& $py .\dharma-scribe\scripts\rehearse.py ..\两讲自检
Get-Content ..\两讲自检\comparison.json -Encoding UTF8
```

成功时应有 segments 2、handoffs 17、submitted 2、drafts 0、flagged 0，matches 有 7 项。两条路径各有一份 EPUB，分别在“命令行”和“操作说明”课程的 dist 下。两讲音频为合成提示音，文字由脚本预设。自检通过说明程序可运行，真人独立操作及真实语音效果另行验证。

[完整手册](manual.md) · [排错](troubleshooting.md) · [升级与恢复](upgrade.md)
