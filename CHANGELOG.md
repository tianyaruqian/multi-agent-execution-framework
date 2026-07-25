# CHANGELOG

所有重要变更都会记录在这里。

## [1.4.0] - 2026-07-25

### Fixed (P0) — 定位收窄与并行模型对齐

- **SKILL.md description 收窄**：从"通用多 Agent 框架"改为"面向 Obsidian、企业知识库迁移和批量文件操作的多 Agent 安全控制层"
- **移除 V8/AGENT_QUEUE 引用**：清理 SKILL.md 和 CHANGELOG 中的过时架构声明
- **定位声明统一**：README.md 和 SKILL.md 首段均改为"专为文件批量操作设计的安全控制层"
- **Hooks 安全化**：原始 Shell 命令替换为结构化 Action Registry（git_commit / desktop_notify / log / script / network_call）
- **触发条件**：新增 SKILL.md 触发条件章节（≥100 文件、跨 session、需安全控制等）

### Fixed (P1) — 核心可靠性

- **release_lock() TOCTOU 竞态**：改用临时文件 + os.replace() 原子释放，与 heartbeat_lock 实现一致
- **is_file_locked() 废弃**：重命名为 `_is_file_locked_unreliable()` 并从公共 API 移除；修复副作用（不再通过 open(file, 'a') 创建文件）
- **backup_files() 磁盘空间预检**：调用 `backup_estimate()` 检查可用空间，不足时提前抛出 RuntimeError
- **FORBIDDEN_TRANSITIONS 实现**：validate_state.py 现在检查终态任务依赖一致性（COMPLETED/CANCELLED 任务的依赖必须全部 COMPLETED）
- **依赖环检测异常处理**：修复 AttributeError 静默吞掉的问题，`has_deps` 现在正确处理非字符串依赖值
- **custom-roles-guide.md 标记 deprecated**：移至 `deprecated/` 目录，定位收窄后 6 个预置角色已足够

### Fixed (P2) — 体验优化

- **cleanup_backups() double .stat() bug**：`x.stat().stat().st_mtime` → `x.stat().st_mtime`
- **parse_tasks 逻辑去重**：提取共享 `parse_tasks()` 函数到 maef_utils.py，compute_progress() 和 validate_state.py 共用同一解析器
- **heartbeat 文档更新**：SKILL.md 心跳描述改为"事件驱动：每次写操作后更新"

### Changed

- `deprecated/custom-roles-guide.md` 新增 deprecation notice
- README.md 目录结构更新（移除 custom-roles-guide.md 条目）
- SKILL.md 标题改为"多 Agent 文件安全控制层 (MAEF)"

---

### Added (P0)

- **标准阶段定义模板增强** — `references/templates/stage-template.md` 增加 Worker 输入输出协议、超时/失败模式字段、DAG 依赖说明
- **new_project.py 自动生成示例阶段** — 初始化时自动创建 `references/phases/stage-1-example.md`，降低新用户上手门槛
- **SKILL.md 重写** — 新增 Worker 输入输出 manifest 协议、Workflow 工具集成指南（parallel/pipeline/phase）、MAEF vs Workflow 互补关系说明
- **SKIPPED 任务状态** — TASKS schema 和 validate_state.py 中新增 SKIPPED 状态，区分主动跳过与异常取消
- **批次失败模式** — graceful（尽力）/ atomic（原子）两种模式，在 stage-template 和 TASKS schema 中定义
- **Worker 心跳文件机制** — `.worker-heartbeat/batch-NNN` 目录 + 超时检测协议
- **Hooks/回调扩展机制** — CURRENT.md frontmatter 中可选配置 on_batch_complete / on_stage_complete / on_error 钩子
- **框架版本号** — CURRENT.md 新增 `框架版本` 字段，Schema 中定义格式

### Added (P1)

- **进度可视化** — `maef_utils.py status` 命令输出 ASCII 进度条和统计摘要；validate_state.py 校验完成后自动显示进度
- **Schema 动态加载** — validate_state.py 的 `--schema-dir` 参数现在真正生效：从 YAML Schema 动态提取合法状态枚举、禁止迁移对
- **TASKS.md 解析器增强** — 兼容 `* [ ]` 和 `1. [ ]` 列表语法，子字段使用 2+ 空格宽松缩进
- **幂等性验证** — validate_state.py 校验 done_marker 和 rerun_policy 字段合法性；恢复协议增加 done_marker 存在性检查
- **备份空间估算** — `maef_utils.py backup-dryrun` 命令输出预估大小和磁盘可用空间
- **事件驱动心跳** — `event_heartbeat()` 函数替代定时心跳，每次写操作后调用即可
- **安全边界文档更新** — safety-boundaries.md 标注事件驱动心跳推荐用法

### Fixed (P2)

- **is_file_locked 废弃** — 添加 DeprecationWarning，文档更醒目地标注"不可用于并发控制"
- **Windows 路径大小写** — detect_path_conflict() 使用 `os.path.normcase()` 确保跨平台一致性
- **new_project.py sanitize** — 项目名称自动清理 `{}`, `\n` 等注入字符
- **备份清理工具** — `maef_utils.py cleanup-backups --keep N [--older-than-days N]`
- **报告模板精简版** — 新增 execution-report-lite.md，小项目使用 3-5 个核心字段
- **验收报告模板更新** — 区分 COMPLETED/SKIPPED/ERROR 四类统计
- **执行报告模板更新** — 增加失败模式和超时时间字段
- **阶段模型 DAG 支持** — stage-model.md 增加 dependencies 字段和环检测说明
- **Obsidian CLI 集成示例** — 新增 references/examples/obsidian-integration.md，含 frontmatter 检查、WikiLink 断链修复、标签统计三个场景

---

## [1.3.0] - 2026-07-25

### Fixed (P0)
- **原子锁重写**：修复 64 路并发竞争下所有参与者失败的问题。`acquire_lock()` 现在直接对最终锁文件调用 `os.open(O_CREAT | O_EXCL)`，100 轮压力测试每轮恰好 1 个成功者
- **模板渲染修复**：`--skill-dir` 初始化现在使用 `{{ name }}` 统一占位符，模板文件为纯数据文件（无代码围栏）。初始化后自动调用 Validator
- **Validator 完善**：强制每个任务有 batch ID；依赖环检测（拓扑排序）；自依赖检测；CURRENT schema 运行中任务类型改为 [string, array]
- **最小示例落地**：`examples/minimal/` 包含 setup.py、run_workers.py、coordinate.py、verify.py，可端到端执行
- **锁文档与实现一致**：`ownership-and-locking.md` 的锁行为矩阵与代码同步；添加 lease 状态机文档

### Fixed (P1)
- **共享日志隔离**：`agent-role-registry.md` 通信表更新为 batch 独立文件
- **凭证规则收紧**：`credentials-security.md` 建议完全不输出密钥
- **is_file_locked 可靠性**：添加警告文档，不创建副作用文件
- **schema 注释**：移除已不存在的 `validate-state.ps1` 引用

## [1.2.0] - 2026-07-25

### Fixed (P0)
- **状态校验器重写**：`validate_state.py` 现在强制校验必填字段、batch ID 唯一性、依赖存在性、状态迁移合法性、CURRENT/TASKS 一致性。退出码 0/1/2 区分通过/错误/警告
- **原子锁机制**：`maef_utils.py` 锁使用 `os.open(O_CREAT | O_EXCL)` 原子创建，加入 `owner_token` 验证，`heartbeat`/`release` 均需 token，写锁采用临时文件 + `os.replace()`
- **凭证保护**：`.gitignore` 和 `new_project.py` 模板加入 `.env`、`*.key`、`*.pem` 规则
- **最小示例重构**：每个 batch 固定输入 manifest，Worker 写独立输出路径和 CSV，Coordinator 串行合并
- **安全分级修复**：`safety-boundaries.md` 重写为权限矩阵模型，AUTO 只允许只读+创建新文件，删除走 CONFIRM，回滚移动到隔离区

### Fixed (P1)
- **new_project.py**：移除死参数 `--skill-dir` 未使用问题（现在真正读取模板），创建 `references/phases/` 目录和 `隔离区/` 目录
- **工具函数边界**：Git 状态检查非仓库返回"不是 Git 仓库"，路径冲突使用 `Path.resolve()` + `relative_to()`，备份命名加入微秒，`batch_id` 格式校验
- **状态模型**：`运行中任务` 支持数组（多并行任务），多个 RUNNING 不再标记为异常
- **文档清理**：清除 agent-role-registry.md 中残留的 PowerShell 命令引用
- **路径安全边界**：SKILL.md 新增路径规范化、符号链接处理、批次范围冻结规则

### Changed
- `acquire_lock()` 返回 `owner_token`（str）或 `None`，不再返回 bool
- `release_lock()` 和 `heartbeat_lock()` 新增必填参数 `owner_token`
- 新增 `acquire_lock_force()` 用于强制接管过期锁
- CLI `lock release/heartbeat` 新增 `--token` 必填参数
- CLI `lock acquire` 新增 `--force` 可选参数

## [1.1.0] - 2026-07-25

### Changed
- **PowerShell → Python 迁移**：所有工具函数和代码示例从 PowerShell/Bash 统一迁移到 Python
- 合并 `powershell-utilities.md` 和 `bash-utilities.md` 为 `python-utilities.md`
- 所有 .md 文档中的代码块从 PowerShell 替换为 Python（跨平台兼容）
- README 安装说明改为跨平台写法
- 兼容性要求更新为 Python 3.8+

### Added
- `scripts/maef_utils.py` — 工具函数集（备份、哈希、锁、日志、冲突检测等），支持模块导入和 CLI
- `scripts/validate_state.py` — CURRENT.md / TASKS.md 状态文件校验工具
- `scripts/new_project.py` — 项目初始化工具（从模板创建 CURRENT.md + TASKS.md）

### Removed
- `references/powershell-utilities.md`（已合并到 python-utilities.md）
- `references/bash-utilities.md`（已合并到 python-utilities.md）

## [1.0.0] - 2026-07-25

### Added
- 多阶段 > 批次 > 任务层级执行模型
- 跨 session 恢复协议（CURRENT.md 驱动）
- 三级安全体系（AUTO / BACKUP / CONFIRM）
- 6 个预置 Agent 角色（Scanner/Builder/Migrator/Auditor/Fixer/Coordinator）
- 阶段级人工确认机制
- 三种报告模板（执行/验收/问题）
- PowerShell 工具函数集
- Bash 工具函数集（跨平台兼容）
- 项目所有权与锁机制
- 凭证与密钥管理规范
- 自定义角色扩展指南
- 最小可运行示例
- MIT License

### Notes
- 初始版本（CURRENT.md / TASKS.md 架构）
- 基于 `knowledge-base-migration` skill 的实际使用经验提炼为通用框架
