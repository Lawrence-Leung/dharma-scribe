# 第三方组件与分发边界

本次 ZIP 包含项目自有程序、手册、测试、合成示例生成逻辑和本项目 wheel。自有代码许可暂拟 Apache-2.0，正式对外授权尚未确定。本版限内部试用。下表依据本次使用的本机发行元数据、许可文件、程序版本输出及模型注册表整理，列出直接组件，非完整的第三方依赖再分发清单。

| 组件和来源 | 本次版本 | 本地许可线索 |
|---|---|---|
| Python 标准库 | 3.12.16 / 3.13.11 | Python 发行版随附许可 |
| pip、setuptools、wheel | 26.3、84.2.1、0.48.0 | 构建与安装工具，MIT |
| NumPy | 2.3.5 / 2.2.6 | BSD 类，另查随附二进制库声明 |
| FFmpeg，Gyan essentials 构建 | 9.0.2 | 本机二进制 -L 显示 GPL 第 3 版或后续版本 |
| PyTorch / torchaudio | 2.9.1+cu128 | BSD-3-Clause / BSD-2-Clause，另查 CUDA 等随附组件 |
| FunASR / Transformers | 1.4.29 / 4.57.6 | MIT / Apache-2.0 |
| SoundFile | 0.14.0 | BSD-3-Clause，另查 libsndfile |
| ReportLab / pypdf | 4.4.10 / 6.21.4 | BSD / BSD-3-Clause |
| FunAudioLLM/Fun-ASR-Nano-2512 | 注册表固定修订，10 文件 | 登记的模型卡标示 Apache-2.0 |
| iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch | 注册表逐文件固定修订，6 文件 | 登记的模型卡标示 Apache-2.0 |

上述外部软件、依赖安装包、模型文件、字体、实际录音和整理稿均未打包。依赖由使用方按可信来源另备。各资源遵循各自的许可。模型来源、修订号及许可页面见[注册表](../src/dharma_scribe/asr/registry.json)。字体嵌入和课程传播权限按实际材料逐项确认。若后续决定随包提供第三方资源，须先复查具体构建的依赖、许可文本、归属与再分发条件。

[资产检查](assets.md) · [支持环境](environment.md)
