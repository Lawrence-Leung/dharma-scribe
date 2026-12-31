# 通用核听台

核听台使用 Python 标准库及浏览器，不需要安装 ASR 或在线服务。以一门已经建好的课程和一次 collate 输出为输入。只在本机打开，服务地址绑定 127.0.0.1。不要将服务转发至外网。

## 一、启动与使用

```powershell
$course = "../我的课程"
$collation = "../我的课程/indexes/核对运行目录"
dharma-scribe review serve $course --collation $collation --mode compare --references "../文献索引目录/references.json" --desk main --open
```

独立盲听请使用新的库名。不同核听人需要独立盲测时分别指定不同名称。用 Ctrl+C 停止服务。

```powershell
dharma-scribe review serve $course --collation $collation --mode blind --desk independent --port 0 --open
```

- 默认使用 main 库，默认端口 8765，端口 0 由系统分配。库名仅用英文、数字、短横线和下划线。关闭后使用同一课程和库名重开。切换课程或重新切分后若片段标识已改变，请另建核听库。
- 候选稿默认按核对结果中的配置名排列。可在 project.yaml 增设 review_profiles 数组，或传 `--profiles nano-global nano-two seaco-two` 选择已有配置。原始六稿也可由六个配置的 collate 结果载入。导入旧人工记录不会生成模型候选。
- 盲听提交前只显示片段和自己的记录，服务器不返回机器稿、差异、分级和参考资料。提交后才显示本段对照。已提交片段不会重新变成盲听。校勘模式提供首稿对照高亮，〔缺 …〕为相对首稿少出的文字，勾选「查看原文」可读取未经去空白处理的候选。
- 校勘模式支持上一段、下一段文本和选配的参考索引。讲次优先来自片段的 lesson 字段，否则使用录音 ID 第一个短横线前的部分。参考资料展示该讲关联的原颂、页码与科判 ID。共同窗口内可能有多段，核听台列出窗口编号，播放和提交均针对当前片段。
- 播放前按切片 SHA-256 校验。可直接播放已保存的 16 kHz 单声道 PCM16 WAV。使用 v0.3 原音回切时需保留源文件、校验信息、样本边界和本机 FFmpeg。
- 片段区可按编号、音轨、完成状态及分级筛选。「重点待核」选出已入队但未提交的 P0、P1 和一致段抽查。另用「存疑复评」查看已提交且存疑的记录。存疑已计完成一次，复评后不会多计；未提交草稿不计完成。
- 切换片段时把未保存文字写入草稿，关闭前请主动保存。页面重开优先定位有草稿的片段。修改已交稿会保存原版本。复评通过时取消「存疑」后提交。版本不一致时拒绝覆盖，请先复制当前文字再刷新。时长不参与完成判定。

| 快捷键 | 操作 |
| --- | --- |
| Alt + K 或 Alt + 空格 | 播放、暂停 |
| Alt + J / L | 后退、前进 3 秒 |
| Alt + ← / → | 上一段、下一段 |
| Ctrl + S | 存草稿 |
| Ctrl + Enter | 提交或复评后前进 |

## 二、功能对应

| 功能 | 旧六组台 v2.1 | 旧三稿台 v3.2 | 通用核听台 |
| --- | --- | --- | --- |
| 候选与显示 | 六种识别配置，独立稿与揭示对照 | 三稿并排校勘 | 动态配置数量、独立盲听或直接校勘、原文及差异 |
| 播放与导航 | 片段、跳转、快捷键 | 同轨回听及逐段切换 | 倍速、循环、前后 3 秒、键盘导航、同轨上下文 |
| 组织 | 预选盲听、全体、第二轮 | 分级、分层抽查、存疑复评 | 读取核对分层与抽中标记，按片段、轨道和状态组合筛选 |
| 提交 | 独立稿、复核稿和历史 | 草稿、正式、通过或存疑 | 保存草稿、提交、复评、放弃草稿，版本检查和历史 |
| 统计 | 片段完成与分类 | 已交数量、存疑、草稿 | 同一片段只计一次，草稿和存疑另列，取消计时要求 |
| 导出 | CSV 和 SQLite | CSV、数据库、抽查信息 | 已交 CSV、冲突 CSV、SQLite 快照和带校验值的清单 |

## 三、预检、迁移和回退

使用原应用正常关闭后导出的快照，先复制到独立目录。不要直接打开正在写入的旧库。工具以只读方式预检，拒绝存在 WAL 或回滚日志的未封存文件。默认只预检；用 --apply 写到独立核听库。未主动指定时不会按题名猜测旧 ID 与新 ID 的关系。

```powershell
dharma-scribe review import $course "../副本/六组.sqlite3" --mapping "../副本/对应.csv"
dharma-scribe review import $course "../副本/六组.sqlite3" --mapping "../副本/对应.csv" --desk migrated --apply
dharma-scribe review import $course "../副本/六组.csv" --mapping "../副本/对应.csv" --desk migrated --apply
dharma-scribe review import $course "../副本/三稿.sqlite3" --desk migrated --apply
dharma-scribe review export $course --desk migrated
```

对应表须有「试验ID」「全量ID」两列并保持一对一。建议先按录音和样本范围、切片哈希核实对应关系。v2 未指定对应表时保留旧编号，v3 直接用原编号。导入前核对来源所属课程及预检数量，旧格式没有统一课程 ID。CSV 仅支持这两代逐段正式导出，不要使用汇总表或空白模板。建议每个时间点先导入 SQLite，再导入带确认校正的配套 CSV。

| 来源 | 新库处理 |
| --- | --- |
| v2 notes.id、payload.blind、review、draft | 映射 uid，复核稿优先于独立稿，另存未交草稿。原始结构保存在 evidence |
| v2 CSV 片段ID、片段类型、复核稿、核听人确认校正 | 对应片段、分类、有效文字；同时间优先采用人工确认校正 |
| v3 notes.uid、rev、final、draft | 保留版本证据、提交、存疑标志及草稿，重复快照以有效保存时间较新者为准 |
| v3 CSV 分类、核听稿、本轮结论、保存时间 | 对应分类、正文、通过或存疑、时间戳。CSV 仅有草稿标记，缺正文时不能恢复草稿 |
| 旧 history、备注、核听人与预校版本 | 历史按来源、片段、序号和原载荷去重，原字段保存在 legacy_history 和 evidence |
| 新库 notes、history | 每个 uid 一条当前记录，本台修改前后状态另存 history，旧库修订号不直接当作新库版本 |

相同文件哈希跳过。不同快照按片段合并，同源记录按保存时间处理。跨版本保留后期三稿台裁定，本台已编辑内容优先于旧导入。无法排序或跨来源的内容冲突写入 conflicts。无效映射或解析失败不会提交半批记录。建议先用新库名试迁移，复核后再决定使用哪个库。

## 四、导出与恢复

导出目录位于课程 review 下，包含 submitted.csv、conflicts.csv、review.sqlite3、manifest.json。CSV 只含有效提交和另有草稿标志，正文不被临时草稿覆盖；有公式风险的字段加前导单引号。SQLite 备份包含原始文字、草稿、两代历史、来源证据、冲突和版本元数据。导出文件仅供内部保管。

```powershell
dharma-scribe review verify $course "../备份目录/review.sqlite3"
dharma-scribe review restore $course "../备份目录/review.sqlite3" --desk recovered
dharma-scribe review serve $course --collation $collation --desk recovered --open
```

导出前确认库已存在，拼错库名会被拒绝。整目录保存，先用 verify 检查摘要和统计。法音录自己的导出不可交给旧版 import。详见[迁移与回退](upgrade.md)。恢复校验数据库完整性、课程标识和结构版本，要求使用不存在的目标库名。回退时停止当前服务，改用原库名或恢复库名重开，不覆盖历史版本。
