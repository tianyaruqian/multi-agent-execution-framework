# Agent 角色注册表

定义多 Agent 如何注册、分配、通信。

## 角色注册格式

每个 Agent 在 TASKS.md 中以任务项形式注册：

```markdown
- [ ] batch-003
  - 角色: Scanner-Agent
  - 职责: 扫描指定目录的文件并统计
  - 输入: D:\obsidian\待归类\*.md
  - 输出: references/phases/stage-1-batch-3-report.md
  - 状态: PENDING
  - 风险等级: 低
  - 安全级别: AUTO
  - 并行: true
  - 依赖: []
```

## 预置角色模板

### Scanner-Agent（扫描器）
- **职责**：只读扫描、统计、报告
- **安全级别**：AUTO
- **典型操作**：文件数统计、哈希计算、重复检测、关键词匹配
- **禁止操作**：写入、移动、删除任何文件

### Builder-Agent（构建器）
- **职责**：创建目录结构、生成控制文件
- **安全级别**：BACKUP
- **典型操作**：创建目录、写入 YAML frontmatter 文件
- **禁止操作**：覆盖已有文件、删除文件

### Migrator-Agent（迁移器）
- **职责**：复制/移动文件到目标位置
- **安全级别**：BACKUP
- **典型操作**：复制文件、路径映射表更新、迁移标记写入
- **禁止操作**：删除源文件（先保留，验收后再归档）、覆盖目标

### Auditor-Agent（审计员）
- **职责**：验证执行结果、复扫、对比
- **安全级别**：AUTO
- **典型操作**：Git diff、文件哈希对比、链接检查、重复检测
- **禁止操作**：修改任何业务文件

### Fixer-Agent（修复器）
- **职责**：修复格式、补齐 frontmatter、清理乱码
- **安全级别**：BACKUP
- **典型操作**：Edit 文件内容、PowerShell 批量替换
- **禁止操作**：删除文件、修改文件语义内容

### Coordinator-Agent（协调员）
- **职责**：主控、状态维护、报告汇总、人工确认接口
- **安全级别**：CONFIRM（涉及写操作时）
- **典型操作**：更新 CURRENT.md、TASKS.md、生成汇总报告
- **禁止操作**：未经授权执行任何写操作

## Agent 通信模式

### 共享文件（主要方式）

| 文件 | 写入方 | 读取方 | 用途 |
|------|--------|--------|------|
| CURRENT.md | Coordinator | 所有 Agent | 全局状态同步 |
| TASKS.md | Coordinator | 所有 Agent | 任务分配和状态追踪 |
| 执行报告/batch-*-report.md | 各 Worker | Coordinator/Auditor | 执行结果 |
| 执行报告/batch-*-path-mapping.csv | 各 Worker | Coordinator | 批次路径映射 |
| path-mapping.csv（总表） | Coordinator | Auditor | 全量路径变更记录 |

### 按需读取（次要方式）

- Auditor-Agent 读取 Migrator-Agent 的输出报告
- Coordinator-Agent 读取所有批次报告后汇总
- 新 Agent 启动时读取 CURRENT.md 了解全局状态

## 并行约束

```
批次 A (并行: true, 依赖: [])    ← 可与其他并行批次同时执行
批次 B (并行: true, 依赖: [])    ← 可与其他并行批次同时执行
批次 C (并行: false, 依赖: A,B)  ← 必须等 A 和 B 都完成后才能开始
批次 D (并行: true, 依赖: [])    ← 可与 A,B 同时执行
```

规则：
- 同一阶段的 `并行: true` 批次可以同时派发
- `并行: false` 的批次在同一阶段内串行执行
- 跨阶段永远串行，不并行

## 角色冲突检测

如果两个 Agent 的 `输入` 路径重叠且安全级别 >= BACKUP，标记为冲突：

```python
from scripts.maef_utils import detect_path_conflict

agent_a_input = "D:\\obsidian\\待归类\\"
agent_b_input = "D:\\obsidian\\待归类\\子目录\\"
if detect_path_conflict(agent_a_input, agent_b_input):
    print("路径有重叠 → 冲突，需串行")
```

冲突处理策略：
1. 缩小范围使两者不重叠
2. 将其中一个降为 AUTO 级别（只读）
3. 将两者合并为一个 Agent 的任务
