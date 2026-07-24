# 安全边界

定义哪些操作可以自动执行，哪些需要备份，哪些必须人工确认。

## 权限模型

每个操作的权限由两个维度决定：

| 维度 | 值 | 说明 |
|------|------|------|
| **操作类型** | read / create / modify / move / delete / git / network | 动作性质 |
| **目标状态** | new / existing / control-file | 目标是新文件、已有文件还是控制文件 |

## 三级安全体系

### L1: AUTO（自动执行）

允许的操作：
- **read** — 文件扫描、统计、分析、Git status 检查
- **create** — 创建全新的、无冲突的文件（报告、索引、映射表）
- **create** — 创建控制层文件（CURRENT.md, TASKS.md）——仅限文件不存在时

禁止的操作：
- **modify** — 修改已有文件（包括格式修复、frontmatter 补齐）
- **move** — 移动或重命名文件
- **delete** — 删除任何文件
- **git** — Git add/commit/push/reset
- **network** — 外部同步或上传

> **注意**：Coordinator 更新 CURRENT.md / TASKS.md 属于 **modify**（修改已有控制文件），
> 需要明确授权。见下方"控制文件写入规则"。

### L2: BACKUP（备份后执行）

触发条件：修改已有文件、批量操作、可能影响多个文件

必须先执行备份：

```python
from scripts.maef_utils import backup_files

dest = backup_files("<source-path>", "<project-root>/备份", "batch-001")
# 创建: <project-root>/备份/batch-001_20260725-143000/
```

允许的操作（在备份之后）：
- **modify** — 批量格式治理、WikiLink 修复、frontmatter 补齐
- **move** — 文件分类/移动（生成路径映射表）
- **modify** — 导入型文档二次整理

要求：
- 备份后执行
- 执行后复扫验证（哈希校验）
- 生成路径映射表
- 每个 batch 独立输出路径

### L3: CONFIRM（停止等待人工确认）

必须停止并等待人工确认的操作：
- **delete** — 删除任何文件（回滚时移动到隔离区，不直接删除）
- **modify** — 覆盖原始资料（无备份的覆盖）
- **move** — 大规模移动或重命名（>100个文件）
- **modify** — 修改一级知识库/项目目录结构
- **git** — Git add, commit, push, restore, reset
- **network** — 外部同步、云端上传
- **network** — 付费操作

## 控制文件写入规则

控制文件（CURRENT.md、TASKS.md）的写入有特殊规则：

| 文件 | 写入权限 | 说明 |
|------|---------|------|
| CURRENT.md | Coordinator-Agent only | 项目级状态，只有主控可写 |
| TASKS.md | Coordinator-Agent only | 任务队列，只有主控可写 |
| 执行报告/*.md | 各 Worker-Agent | 每个 batch 写自己的报告 |
| 执行报告/batch-*-path-mapping.csv | 各 Worker-Agent | 每个 batch 写自己的映射表 |
| path-mapping.csv（总表） | Coordinator-Agent | 汇总阶段串行合并 |

## 权限矩阵

| 角色 | read | create | modify | move | delete | git | network |
|------|------|--------|--------|------|--------|-----|---------|
| Scanner-Agent | ✅ | ✅ 报告 | ❌ | ❌ | ❌ | ❌ | ❌ |
| Builder-Agent | ✅ | ✅ 目录/文件 | ❌ | ❌ | ❌ | ❌ | ❌ |
| Migrator-Agent | ✅ | ✅ 报告/映射 | ❌ | ✅ 备份后 | ❌ | ❌ | ❌ |
| Auditor-Agent | ✅ | ✅ 报告 | ❌ | ❌ | ❌ | ❌ | ❌ |
| Fixer-Agent | ✅ | ✅ 报告 | ✅ 备份后 | ❌ | ❌ | ❌ | ❌ |
| Coordinator-Agent | ✅ | ✅ 汇总 | ✅ 控制文件 | ❌ | ❌ | ❌ CONFIRM | ❌ CONFIRM |

## 执行锁机制

防止多个 session 同时写入同一项目：

```python
from scripts.maef_utils import acquire_lock

token = acquire_lock("<project-root>", "Coordinator-Agent", "session-id")
if token:
    print("锁已获取，继续执行")
else:
    print("警告: 发现活跃执行锁，等待释放或人工干预")
```

锁在以下情况清除：
- 正常完成所有阶段 → 自动清除
- 用户手动删除锁文件
- `heartbeat_at` 超过 30 分钟未更新 → 视为异常，需 `--force` 接管

> **注意**：判断锁过期看 `heartbeat_at`，不是 `acquired_at`。Coordinator 每 5 分钟更新心跳。
> 详见 `ownership-and-locking.md`。

## 回滚策略

回滚时**移动到隔离区**，不直接删除：

| 级别 | 触发条件 | 操作 |
|------|---------|------|
| L1 单文件 | 单个文件迁移错误 | 移动到 `隔离区/batch-NNN/`，更新映射表 |
| L2 单批 | 整批次有问题 | 从备份恢复该批次所有文件，错误文件移入隔离区 |
| L3 全量 | 整个方案需要推翻 | 从备份目录恢复全部，需人工确认 |
