# 法音录 · dharma-scribe

**1.0.0rc1 · Windows 内部试用候选版**　真人独立验收待完成。Linux 尚未验证。

[首次安装与快速入门](docs/quickstart.md) · [完整手册](docs/manual.md) · [备份、升级与回退](docs/upgrade.md) · [独立试用记录](docs/trial.md) · [已知限制与排错](docs/troubleshooting.md) · [依赖与许可线索](docs/third-party.md) · [版本变化](CHANGELOG.md)

支持独立建课、音频与文献处理、热词导出、本地双模型识别、断点恢复、多稿交叉核对、字错率评测、通用核听台、预校勘、逐讲整理及 PDF 与 EPUB 出版。[数字出版与印刷](docs/publishing.md) · [预校勘、底稿与校验](docs/editorial.md) · [音频及资料](docs/inputs.md) · [模型与运行管理](docs/asr.md) · [对齐与评测](docs/collation.md) · [核听台与迁移](docs/review.md) · [English](README.en.md)

## 从中断处继续

[回归与内部试用](docs/regression.md) · [命令行手册](docs/workflow.md) · [平台调用](docs/platforms.md) · [项目操作入口](src/dharma_scribe/skills/dharma-scribe/SKILL.md)

已有课程先查 workflow status，按 next.guide 查阅对应说明。next.manual 为真时等待人工判断。新课程可选择 blank、single 或 paired。用 workflow settings 检查实际配置和覆盖项。演练命令只接受全新路径，使用合成信号及固定模拟结果，自动比较两条路径的产物。

## 从源码运行

使用 Python 3.11 及以上版本。在本目录打开 PowerShell，使用有效的 Python 解释器。建课和诊断无需额外依赖。音频功能及完整测试需要 NumPy 和本机 FFmpeg，后者可通过 DHARMA_SCRIBE_FFMPEG 指定。

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
python -m dharma_scribe doctor
python -m dharma_scribe init "..\课程 甲" --title "我的课程"
python -m dharma_scribe init "..\课程 乙" --demo
python -m dharma_scribe doctor "..\课程 乙" --json
python -m dharma_scribe workflow guide
python -m dharma_scribe workflow status "..\课程 乙"
python scripts/rehearse.py "..\新演练"
python -m unittest discover -s tests -v
python scripts/check_assets.py
```

如系统的 python 命令不可用，用实际解释器路径替代。安装到独立环境可用 `python -m pip install .`，之后使用 `dharma-scribe` 命令。构建需 setuptools 和 wheel，离线安装先准备构建依赖。转写依赖组为 `.[asr]`，模型权重另备。基础功能无需安装 ASR 依赖。

## 使用边界

- 目标必须在源码外，使用新路径或空目录。拒绝非空目录、嵌套课程、重复建课。意外中断后保留现场，用 doctor 检查，再选新目录重试。
- 课程配置 project.yaml 采用 YAML 1.2 的 JSON 子集，手工编辑须保持 JSON 语法及 UTF-8 编码。保留 course_id，课程名可改。模板随包安装在 src/dharma_scribe/templates/project 中。示例包含虚构文字、两段合成测试音和模拟多稿差异，无人声录音。
- sources 下 audio 和 references 放原始资料。configs 放本地参数，indexes 和 glossary 放索引和词表，runs 放运行结果，review 放核听记录，manuscript、dist、reports 分别存底稿、成品和报告。
- doctor 可不传课程路径。用 `--models` 或环境变量 DHARMA_SCRIBE_MODELS 指向外部模型目录，用 `--fonts` 指定字体目录。检查文件存在性与系统访问标志，不写入测试文件，不加载模型，不检查字体授权，也不验证 GPU 推理。Windows ACL 仍可能限制实际写入。
- WARN 表示可选能力缺失，基础检查通过时返回 0。ERROR 表示课程目录或配置异常，返回 1。参数错误返回 2。清点或构建完成但有待核项时返回 3，见输出目录 issues.json。
- 内部使用。代码许可暂拟 Apache-2.0，公开前另行确认。详见 [资产边界与检查](docs/assets.md)。
