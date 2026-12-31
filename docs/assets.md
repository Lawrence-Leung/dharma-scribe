# 软件资产与提交前检查

所有软件文件均为本次新编。没有从旧工程复制脚本、配置、依赖环境、样例文字和模型。自有代码许可拟用 Apache-2.0，公开前确认归属。以下清单按路径覆盖源码树。

| 路径 | 来源及用途 | 复用方式 | 内部课程资料 |
| --- | --- | --- | --- |
| pyproject.toml、.gitignore | 新写的构建元数据、可选依赖清单及忽略规则 | 直接复用 | 无 |
| src/dharma_scribe 下的 Python 文件 | 入口、建课、诊断、清点分段、参考索引、词表、产物记录。读取旧表头但不含旧数据 | 直接复用 | 无 |
| src/dharma_scribe/skills | 十份独立操作说明，按需读取 | 随包安装，不同步账户 | 无 |
| src/dharma_scribe/profiles、templates/tables.json | 通用配置与空表头 | 随包安装 | 无 |
| src/dharma_scribe/simulation.py、scripts/rehearse.py | 生成合成信号、固定模拟结果与双路回放 | 回放脚本仅在源码中使用 | 无 |
| src/dharma_scribe/templates/project | 手写空白模板、虚构微型课程 | 随包安装 | 无 |
| src/dharma_scribe/asr | 新编的本地推理适配器、调度和恢复逻辑。registry.json 从本地下载元数据和模型卡提取公开来源、文件名、版本、大小、校验值与许可线索 | 仅分发代码与元数据，不含权重 | 无 |
| alignment.py、evaluation.py、collation.py | 本地时间对齐、差异规则、字符编辑距离与队列输出。仅依赖标准库 | 软件模块 | 无 |
| src/dharma_scribe/review | 新编的本地 HTTP 服务、SQLite 存储、迁移与离线网页。只读取旧表字段，未纳入真实记录 | 随包安装 | 无 |
| src/dharma_scribe/publishing | 读本结构、分页、PDF 和 EPUB 编排与回读。PDF 使用 ReportLab 和 pypdf，EPUB 使用标准库。字体须在课程配置中指定，软件包不带字库 | 随包安装 | 无 |
| scripts/check_assets.py | 新写的本地及 Git 索引检查 | 开发工具 | 无 |
| tests 下的 Python 文件 | 临时目录测试、合成音频与模拟负例 | 开发工具 | 无 |
| README.md、README.en.md、docs | 本版中英文操作说明、资产规则 | 随源码维护 | 无 |

Python 标准库用于核心功能，setuptools 和 wheel 用于构建。音频功能调用外部 FFmpeg 并使用 NumPy。可选依赖只声明包名，未将第三方程序、代码或授权文件随软件打包。安装和再分发前按实际选择的版本核查许可证。旧环境的安装清单仅作本地对照。

## 操作顺序

1. 在软件目录运行 `python scripts/check_assets.py`。默认扫描源码，跳过 Git 元数据、构建目录 build、.venv、egg-info、Python 与 pytest 缓存。大文件、不在允许范围的扩展名、二进制、LFS 指针、部分机器路径、疑似凭据或内部数据会阻止通过。单件超过 10 MiB 或总量超过 30 MiB 需复核。
2. 未来在独立软件仓库暂存后执行 `python scripts/check_assets.py --index`。此模式逐个读取 Git 索引中的实际对象，包含被强制加入的文件，不因工作区已修改而漏报旧内容。返回 0 表示未命中检查项，1 表示需复核，2 表示无法完成。尚未设置自动钩子。
3. 逐项人工复核文件名、全文、示例及日志。正则检查无法判断一般课程文字的来源。另行检查历史提交、附件与许可，扫描通过不等于获准推送。

真实资料、模型缓存、内部审计清单、私有测试报告和环境放在软件目录外。任何新增文件都需补充来源、用途与许可说明。
