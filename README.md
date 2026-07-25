# 多 Agent 文件安全控制层 (MAEF)

专为文件批量操作设计的安全控制层。将文件迁移、分类、格式治理等任务分解为 **阶段(stage) > 批次(batch) > 任务(task)** 的层级结构，多个 Agent 按角色并行执行，支持跨 session 恢复和阶段级人工确认。

**当前版本**: 1.4.0

## 核心能力

- **多角色并行** — 多个 Agent 同时工作，各自独立上下文，互不干扰
- **跨 session 恢复** — session 中断后，新 session 只需读取 ~50 行状态文件即可续传
- **无人值守自执行** — 读取任务列表 → 执行 → 记录状态 → 输出报告和建议 → 暂停等待确认
- **轻量级状态恢复** — CURRENT.md 记录全局进度，不需要读全部历史上下文
- **Worker 超时检测** — 心跳文件机制 + 超时阈值，自动感知 Worker 崩溃
- **幂等性保障** — done_marker 验证 + rerun_policy 配置，恢复时避免重复执行
- **进度可视化** — ASCII 进度条 + `maef_utils.py status` 命令
- **Hooks 扩展** — 批次/阶段完成回调，集成 Git commit、告警通知等

## 快速开始

### 安装

将 `multi-agent-execution-framework/` 目录复制到你的 skills 路径：

```bash
# Claude Code (Windows)
cp -r ./multi-agent-execution-framework ~/.claude/skills/

# Claude Code (macOS/Linux)
cp -r ./multi-agent-execution-framework ~/.claude/skills/

# Codex
cp -r ./multi-agent-execution-framework ~/.agents/skills/
```

或使用 Python 脚本初始化新项目：

```bash
python scripts/new_project.py /path/to/project --name "我的项目"
```

### 使用

对任意多步骤项目，在项目根目录创建两个文件：

1. **CURRENT.md** — 全局状态快照（~50 行）
2. **TASKS.md** — 任务队列

然后说 **"自动执行"** 或 **"继续执行"**，框架会自动检测是新建项目还是恢复中断。

### 最小可运行示例

假设你要把 `inbox/` 下的 60 个文件分类到 `inbox/a/` 和 `inbox/b/`：

```
project/
├── CURRENT.md          ← 状态文件
├── TASKS.md            ← 任务队列
├── inbox/              ← 源文件
│   ├── file-001.md
│   ├── file-002.md
│   └── ... (共 60 个)
├── references/         ← 阶段定义（从 skill 目录复制模板）
│   └── phases/
│       └── stage-1-classify.md
├── inbox/a/            ← 目标目录 A
└── inbox/b/            ← 目标目录 B
```

**CURRENT.md 内容：**

```yaml
---
创建时间: 2026-07-25
更新时间: 2026-07-25T14:30:00
项目名: 文件分类实验
当前阶段: Stage-1
已完成批次: [batch-001]
系统状态: IDLE
风险等级: 低
---
```

**TASKS.md 内容：**

```markdown
## 进行中
- [ ] batch-002
  - 角色: Migrator-Agent
  - 范围: inbox/file-021.md ~ file-040.md
  - 安全级别: BACKUP
  - 并行: true
```

执行后，框架会：
1. 读 CURRENT.md → 发现已完成 batch-001
2. 加载 stage-1 阶段定义
3. 从 batch-002 继续处理剩余文件
4. 完成后更新 CURRENT.md 并输出验收报告
5. 暂停等待用户确认是否进入下一阶段

**完整文档**: 见 `references/` | **SKILL.md**: [SKILL.md](SKILL.md)

## 架构概览

```
Project
  └── Stage-1 (只读盘点)     ← 阶段级人工确认
        ├── Batch-1 (Agent-A) ← 并行
        ├── Batch-2 (Agent-B) ← 并行
        └── Batch-3 (Agent-C) ← 等 A/B 完成
      └── Stage-2 (建目录)     ← 阶段级人工确认
```

## 三级安全体系

| 级别 | 行为 | 示例 |
|------|------|------|
| AUTO | 自动执行 | 扫描、统计、生成报告 |
| BACKUP | 备份后执行 | 批量移动、格式修复 |
| CONFIRM | 停止等确认 | 删除、覆盖、Git 写操作 |

## 预置 Agent 角色

| 角色 | 职责 | 安全级别 |
|------|------|---------|
| Scanner-Agent | 只读扫描、统计 | AUTO |
| Builder-Agent | 创建目录、生成控制文件 | BACKUP |
| Migrator-Agent | 复制/移动文件 | BACKUP |
| Auditor-Agent | 验证结果、复扫 | AUTO |
| Fixer-Agent | 修复格式、补齐元数据 | BACKUP |
| Coordinator-Agent | 主控、状态维护、报告汇总 | CONFIRM |

## 目录结构

```
multi-agent-execution-framework/
├── SKILL.md                          # 主入口
├── README.md                         # 项目说明
├── CHANGELOG.md                      # 变更日志
├── LICENSE.txt                       # MIT 许可证
├── .gitignore                        # Git 忽略规则
├── scripts/                          # Python 工具脚本
│   ├── maef_utils.py                 # 工具函数集（备份/哈希/锁/日志/进度等）
│   ├── validate_state.py             # 状态文件校验工具（Schema 驱动）
│   └── new_project.py                # 项目初始化工具（含 sanitize）
├── schemas/                          # 状态文件 schema
│   ├── CURRENT.schema.yaml
│   └── TASKS.schema.yaml
└── references/
    ├── recovery-protocol.md          # 跨 session 恢复协议
    ├── agent-role-registry.md        # Agent 角色注册与通信（6 个预置角色）
    ├── safety-boundaries.md          # 三级安全体系 + 执行锁
    ├── ownership-and-locking.md      # 项目所有权与锁机制
    ├── stage-model.md                # 阶段/批次/任务层级模型
    ├── python-utilities.md           # Python 工具函数文档
    ├── credentials-security.md       # 凭证安全
    ├── report-templates/             # 报告模板
    │   ├── execution-report.md       # 批次执行报告（完整版）
    │   ├── execution-report-lite.md  # 批次执行报告（精简版）
    │   ├── acceptance-report.md      # 阶段验收报告
    │   └── issue-report.md           # 问题/阻塞报告
    ├── templates/                    # 项目级模板
    │   ├── CURRENT-template.md       # 状态文件模板
    │   ├── TASKS-template.md         # 任务队列模板
    │   └── stage-template.md         # 阶段定义模板
    └── examples/                     # 使用示例
        ├── minimal-running-example.md
        ├── knowledge-base-migration-example.md
        └── obsidian-integration.md   # Obsidian CLI 集成示例
```

## 兼容性

- ✅ 需要 Python 3.8+、本地文件系统读写权限、Git（可选）
- ✅ 跨平台：Windows / macOS / Linux
- ✅ 特别适用于 Obsidian 知识库迁移、文件分类整理、Markdown 格式治理等批量文件操作场景

## 许可证

[MIT License](LICENSE.txt)
