# 支持环境与资源准备

| 能力 | 本轮运行环境 | 覆盖范围 |
|---|---|---|
| Windows x64 核心与两讲演练 | Python 3.12.16，NumPy 2.3.5，FFmpeg 9.0.2 | 本地安装、命令行、核听服务、模拟识别、EPUB、备份与恢复 |
| 本地 ASR | Python 3.13.11，NumPy 2.2.6，FunASR 1.4.29，PyTorch 与 torchaudio 2.9.1+cu128，Transformers 4.57.6 | 已备模型与依赖的 CUDA 环境。真实模型加载与合成音推理检查不评价人声准确率 |
| PDF 排版 | Python 3.12.16，ReportLab 4.4.10、pypdf 6.21.4 | 自动测试及字体校验。实体纸样、设备表现按各课程另验 |
| Python 3.11 及其他版本 | 基础包声明 3.11 起 | 未遍历版本组合，个人试用优先选表中实测版本 |
| Linux、其他 GPU、纯 CPU 实际推理 | 未在本候选版验证 | 暂不作运行承诺 |

## 准备离线电脑

1. 核心 wheel 无第三方运行依赖。合成演练需要 NumPy 与 FFmpeg。单独用于核听的电脑可直接使用已校验的 WAV 切片。仅生成 EPUB 无需 PDF 字体或 ReportLab。
2. 在有权获取资源的环境分别准备与目标系统、Python 小版本和设备匹配的依赖及传递依赖。离线目录只放经过核查的文件。下面以已经进入对应虚拟环境为例。按用途选择安装，不用把两套环境混装。

```powershell
python -m pip install --no-index --find-links "..\离线依赖" numpy reportlab pypdf
python -m pip check
```

3. 推理环境另装同一 wheel。先按显卡和驱动选择匹配的 Torch 与 torchaudio 构建，准备好注册表要求的资源和 ASR 依赖。示例中的依赖目录须事先准备完整。不要在有网络的公用环境中打开内部工程以测试安装。

```powershell
python -m pip install --no-index --find-links "..\推理依赖" "funasr==1.4.29" "torch==2.9.1" "torchaudio==2.9.1" "transformers==4.57.6" numpy soundfile
python -m pip check
python -c "import torch,torchaudio; print(torch.__version__,torchaudio.__version__,torch.cuda.is_available())"
```

4. 将模型缓存放在软件和课程之外。缓存下有 nano 和 para 两个目录，路径及 SHA-256 按[模型注册表](../src/dharma_scribe/asr/registry.json)逐项核对。两个模型共 16 个文件，约 2.93 GiB，另预留切片和输出空间。需要自行获取时按[模型说明](asr.md)先核对来源及许可。不要把模型放入发行包。

```powershell
$env:DHARMA_SCRIBE_MODELS = (Resolve-Path "..\模型缓存").Path
dharma-scribe models verify
```

三配置预期 checked 为 16，issues 为 0。先跑短样本，确认任务 JSON 中的设备和峰值。CUDA 不可用时不要直接启动长任务。模型设备从计划中读取，变更设备需新建运行。

5. PDF 字体保存在课程侧，使用具有文档嵌入依据的静态 TrueType 字体。用 Get-FileHash 取得小写 SHA-256，填入 configs/publishing.json 的 fonts.body，按[字体与检查](publishing.md#字体与检查)记录依据。先制作少量试排页，检查罕用字、颂词和链接。EPUB 使用阅读器字体设置。
