# 本地转写与恢复

以下命令在 PowerShell 中使用已安装的 dharma-scribe。也可在源码目录设置 PYTHONPATH 指向 src 后，以 python -m dharma_scribe 运行。建课、参考索引、模型清单和任务状态不需要加载 Torch。

## 1. 准备模型

在独立 Python 环境按所用设备配置 PyTorch 与 torchaudio，再安装 `python -m pip install ".[asr]"`。本版适配 FunASR 1.4.29、Torch 与 torchaudio 2.9.1、Transformers 4.57.6。使用与设备匹配的构建。FFmpeg 只在重建缺省切片时使用。缓存应在软件和课程目录以外。

```powershell
$env:DHARMA_SCRIBE_MODELS = (Resolve-Path "../模型缓存").Path
dharma-scribe models list
dharma-scribe models verify
dharma-scribe models verify --model nano
```

先读注册表所列来源、模型卡与许可。只有明确需要联网准备资源时才运行下列命令。可直接指定尚未创建的目录。缺件不会触发自动下载或云端推理。

```powershell
dharma-scribe models download --models "../新缓存" --model para --accept-license
```

- nano 代表 Fun-ASR-Nano-2512。按固定仓库版本获取，热词使用字符串列表，原始响应可含 timestamps 和 ctc_timestamps。
- para 代表 SeACo-Paraformer。按运行文件分别固定来源修订号和哈希，热词为空格串，原始响应可含 timestamp。各引擎时间字段按原样保留，不能直接视作同一制式。
- 注册表位于 src/dharma_scribe/asr/registry.json，只包括运行文件。下载只请求这些文件。已有内容不符时保留原件，改用空目录。远端版本若不可用，不回退到浮动分支。verify 同时核对文件大小与 SHA-256，逐项报告异常。只使用可信模型目录。
- 支持 cpu 和 cuda:N。内存占用随输入变化，本版单设备单任务串行。推理时设置本地模式、禁用自动更新及远端模型代码。要实施系统级网络隔离，请在已配好模型与依赖的隔离环境中运行。

## 2. 从 v0.2 输入准备样本

将变量换成实际课程、音频运行目录和词表运行目录。后两者都应有 manifest.json，属于同一课程且无未决异常。

```powershell
$course = "../我的课程"
$audio = "../我的课程/indexes/音频运行目录"
$terms = "../我的课程/glossary/词表运行目录"
$sample = dharma-scribe benchmark prepare $course --index $audio --glossary $terms --count 6 --seed 2026 --device cuda:0 | ConvertFrom-Json
dharma-scribe benchmark run $sample.output --limit 2
dharma-scribe status $sample.output
dharma-scribe resume $sample.output
```

音频入口优先采用显式 `--clips` 提供的外部目录，文件名为片段 ID 加 .wav。否则使用分段表中的 file；没有文件字段时，按 inventory.json 和原音路径重建切片。每次推理均校验 WAV 哈希。输入为单声道 16 kHz PCM16。外部切片与本课程目录保持分离。

抽样以讲次、轨道、音量等级和术语等级四个维度优先覆盖低频组合，同分时依据种子和片段 ID 决定。默认以 RMS 音量粗分音质，以逐讲增补词数量近似术语丰富程度。两者不能直接衡量噪声或真实发音密度。已有分段评估时可用 `--features` 指定 JSON，按全部片段 ID 给出 db 和 terms_per_minute，例如 `{"sample-1":{"db":-24.8,"terms_per_minute":3.2}}`。音量低于 −38 dB 归低档，高于 −16 dB 归高档。术语分 0、大于 0 且小于 5、至少 5 三档。快照保存抽样依据与实际选中片段。

## 3. 批量运行

```powershell
$job = dharma-scribe transcribe $course --index $audio --glossary $terms --profile triple --device cuda:0 --limit 3 | ConvertFrom-Json
dharma-scribe status $job.output
dharma-scribe resume $job.output
```

| profile | 顺序与词表 |
| --- | --- |
| nano-global | Nano 仅使用全局词 |
| nano-two | Nano 使用已合并本讲增补及排除的有效词表 |
| seaco-two | SeACo 使用同一份本讲有效词表 |
| triple | 依上述顺序执行，前两组复用同一模型实例 |

没有对应讲次词表时回退到全局。未启用的候选不会自行加入。若全局和本讲有效词表相同，两个 Nano 任务仍分开记账，不能当成独立模型。每次 transcribe 新建运行，继续已有任务必须使用 resume。limit 约束本次尝试的任务数，不限制总任务数。未指定设备时默认 CPU。

## 4. 查看结果与恢复

- runs 下的每个新目录包含 plan.json、state.sqlite3、results、history 和 worker.lock。计划记录输入路径及哈希、配置、原音定位、词表、模型注册表指纹和适配器哈希。首次执行时记录实际依赖版本。课程数据及日志仅在本地保存。
- status 读取台账，显示 pending、running、success、failed、当前片段、失败原因和已完成任务的推理耗时。状态查询不逐文件复算。首次调用 transcribe 还未返回时，可从课程的 runs 目录定位最新运行。退出码 0 表示本次无已记录失败，是否完成需看剩余数。
- Ctrl+C 后任务可能停在 running。进程退出后系统释放写锁，无需手动删除锁文件。resume 校验计划和所有结果，识别未提交完成、缺失或损坏的记录。损坏文件留在 history，合格结果保留。不要在运行中直接编辑数据库或结果。
- 结果名是补零的任务序号。JSON 包含 segment、profile、terms、模型环境、耗时、峰值显存、WAV 哈希、原始返回和校验值。SQLite 的 events 记录尝试、恢复与会话耗时。inference_seconds 只累计成功结果的模型调用时间。
- 缺模型或配置不兼容时查明原因，再以相同版本续跑。换词表、换模型、改切点或改设备均新建任务。使用不匹配的依赖版本或篡改计划会被拒绝。
