# 版本、备份、迁移与回退

## 兼容范围

运行 `dharma-scribe interfaces` 读取当前格式。软件版本和数据版本分开管理。本候选版沿用 v0.9 工程与核听表结构，无需批量改写已有文件。

| 对象 | 本版约定 | 兼容处理 |
|---|---|---|
| 命令行 1 | 命令、选项、参数类型、必填项、枚举及默认值见 [cli-v1.json](../tests/cli-v1.json) | 同一主版本保留已有调用，新选项或 JSON 字段可增加。调用方按字段名取值 |
| 工程 1 | project.yaml 中 schema_version 为整数 1，保留 course_id | 读取旧版，未知版本拒绝 |
| 核听库 1 | SQLite meta 中 schema 为字符串 1，course 与原课程 ID 相同 | 保留 notes、history、imports、evidence、legacy_history、conflicts 与 meta |
| 备份 1 | manifest.json 内含 backup_schema、review_schema、course_id、desk、version、stats、files | 兼容 v0.9 的无格式号清单，verify 返回 backup_schema 0。CSV 为 UTF-8 BOM，完整恢复依赖 SQLite |
| 转写计划 1 | plan.json 中 plan_schema 为 1 | 旧计划未标号时按原格式校验，保留原摘要。禁止手改计划、状态库和结果 |
| 旧核听台导入 | v2、v3 正式 CSV 或已关闭的 SQLite 快照 | 先预览，再按需应用。新台备份走 restore，不能当旧快照导入 |

程序帮助文字、报告排版和内部 Python 函数不属于命令兼容约定。退出码 0 表示命令完成，1 表示输入或执行错误，2 表示参数无效，3 表示有检查项，130 表示用户中止。核听台与普通命令输出形式不同，调用示例见[手册](workflow.md)。

## 升级前

1. 保存草稿并停止核听服务。若有识别任务，优先沿用原环境完成。需要暂停时见[任务恢复](asr.md)。确认当前已经没有写入进程。
2. 记录旧包、旧环境、命令版本与默认库名。以旧环境逐库导出，另存整门课程以及原音、参考资料、字体、模型版本和外部输入位置。保留只读副本。核听备份不含音频、成书和模型。
3. 新建独立 Python 环境，按[安装说明](quickstart.md)安装候选版。先用两讲演练核查。不要覆盖旧环境或在原课程上执行 init。

## 标准备份与恢复演练

示例中的课程路径和库名须替换。已导出时可将 `$snapshot` 直接设为原导出目录中的 review.sqlite3。每个库独立导出，核对统计后再关闭旧环境。

```powershell
$course = (Resolve-Path "..\课程甲").Path
$backup = dharma-scribe review export $course --desk main | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "导出失败" }
$snapshot = Join-Path $backup.output "review.sqlite3"
dharma-scribe review verify $course $snapshot
if ($LASTEXITCODE -ne 0) { throw "核验失败，停止恢复" }
dharma-scribe review restore $course $snapshot --desk restored01
dharma-scribe workflow status $course --desk restored01
```

- 升级 v0.9 时，在旧环境运行到导出并记下 `$snapshot`，切换到候选环境后再执行 verify。只读核验要求 review.sqlite3、submitted.csv、conflicts.csv 及 manifest.json 四文件齐全，比较三个摘要、课程 ID、库版本、完整性和记录统计。清单不证明提供者身份。
- restore 只向新库名写入。带清单时检查 SQLite 摘要和统计，CSV 损坏不会阻止单独救回完整数据库。只有裸库时兼容旧流程，返回 manifest_checked 为 false，来源与内容须另核。优先保留完整导出目录。
- 用原核对目录和 `--desk restored01` 重开核听台。对照 completed、drafts、flagged、history、legacy_history、imports、conflicts，并抽查一条草稿和复评记录。恢复不会替换 main；决定使用新库时，核听、整理和状态查询均明确指定同一个库。

## 迁移与回退

- 同机升级优先保持工程和外部资源的原路径。更换主机时先复制整门课程及外部资源，尽量保持原路径。既有产物可能记录绝对路径，迁移后先运行 doctor 与 workflow status，检查 changed、inspect 及未完成目录。不能靠批量替换路径或摘要续算。
- 路径确实改变时保留旧版本，按原始分段重新清点，逐段核对音轨、样本范围与 WAV 摘要。只有确认片段身份相同才可沿用核听库。未确认时另用新库，勿将相同编号当成相同录音。旧版导入映射见[核听台](review.md)。
- 回退时先将新工作另行导出，停服务，切回原解释器、旧包和完整旧工程。先核实版本、库名和统计。只有在副本中成功验证后才恢复新备份；不把新生成的任务交给旧版续跑。若模型、依赖或适配器已变更，保留旧结果并另建运行。
