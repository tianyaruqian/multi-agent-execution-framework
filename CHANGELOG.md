# CHANGELOG

所有重要变更都会记录在这里。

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
- **V8 兼容声明**：删除未实现的 AGENT_QUEUE.md 向后兼容声明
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
- 初始版本，兼容 V8 架构（CURRENT.md / AGENT_QUEUE.md）
- 基于 `knowledge-base-migration` skill 的实际使用经验提炼为通用框架
